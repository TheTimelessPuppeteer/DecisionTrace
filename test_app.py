import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
import relate
from app import IMPACT, seed, set_status, report, rows
from ui import handle

APP = Path(__file__).resolve().parent / 'app.py'


def run_cli(db, *args):
    return subprocess.run([sys.executable, str(APP), '--db', str(db), *args], capture_output=True, text=True)


def cli(db, *args):
    proc = run_cli(db, *args)
    if proc.returncode:
        raise AssertionError(proc.stderr)
    return json.loads(proc.stdout)


class IntegrationTest(unittest.TestCase):
    def test_persistence_and_impact(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / 'test.rl')
            with relate.connect(db) as conn:
                seed(conn)
                seed(conn)
                self.assertEqual(len(report(conn)['decisions']), 3)
                self.assertEqual(report(conn)['impact_paths'], [])
                set_status(conn, 'E2', 'withdrawn')
            with relate.connect(db) as conn:
                result = report(conn)
                self.assertEqual({r['affected'] for r in result['impact_paths']}, {'D1', 'D2'})
                self.assertTrue(all(r['direct'] == 'D1' for r in result['impact_paths']))
                self.assertEqual(next(d['review'] for d in result['decisions'] if d['id']=='D3'), 'NO WITHDRAWAL FLAG')
                with self.assertRaises(ValueError):
                    set_status(conn, 'missing', 'withdrawn')
                set_status(conn, 'E2', 'valid')
                self.assertEqual(report(conn)['impact_paths'], [])

    def test_cli_persists_across_processes(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'cli.rl'
            cli(db, 'init')
            cli(db, 'withdraw', 'E2')
            result = cli(db, 'report')
            self.assertEqual(next(e['status'] for e in result['evidence'] if e['id'] == 'E2'), 'withdrawn')
            self.assertEqual({d['id']: d['impact'] for d in result['decisions']},
                             {'D1': 'direct', 'D2': 'downstream', 'D3': 'none'})
            self.assertEqual({d['id']: d['review'] for d in result['decisions']},
                             {'D1': 'REVIEW REQUIRED (DIRECT)', 'D2': 'REVIEW REQUIRED (DOWNSTREAM)',
                              'D3': 'NO WITHDRAWAL FLAG'})
            self.assertEqual((result['max_hops'], result['beyond_hop_limit']), (8, []))
            self.assertEqual(cli(db, 'restore', 'E2')['impact_paths'], [])
            self.assertEqual(cli(db, 'report')['impact_paths'], [])

    def test_report_is_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'ro.rl'
            for args in (['report'], ['withdraw', 'E2']):
                proc = run_cli(db, *args)
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn('run `python app.py init` first', proc.stderr)
                self.assertFalse(db.exists(), 'a missing store must not be created')
            cli(db, 'init')
            cli(db, 'withdraw', 'E2')
            before = hashlib.sha256(db.read_bytes()).digest()
            self.assertEqual(len(cli(db, 'report')['impact_paths']), 2)
            self.assertEqual(hashlib.sha256(db.read_bytes()).digest(), before, 'report must not write')
            proc = run_cli(db, 'withdraw', 'nope')
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn('Expected one evidence item for nope', proc.stderr)

    def test_execute_accepts_none_params(self):
        with relate.connect(':memory:') as conn:
            self.assertEqual([dict(r) for r in conn.execute('RETURN 1 AS x', None)], [{'x': 1}])
            with self.assertRaises(relate.ProgrammingError):
                conn.execute('RETURN $x AS x', None)


class TraversalTest(unittest.TestCase):
    """Synthetic graph: chain X0<-X1<-...<-X10, diamond T->{L,R}->X0, cycle Y1<->Y2 with Y1->X0,
    and X0 relying on two claims backed by two separate pieces of evidence."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = relate.connect(str(Path(self.tmp.name) / 'traversal.rl'))
        ex = self.conn.execute
        ex("CREATE (:Evidence {id:'EA', status:'valid'})-[:SUPPORTS]->(:Claim {id:'CA'}), "
           "(:Evidence {id:'EB', status:'valid'})-[:SUPPORTS]->(:Claim {id:'CB'}), "
           "(:Evidence {id:'EU', status:'valid'})-[:SUPPORTS]->(:Claim {id:'CU'})")
        ex("MATCH (a:Claim {id:'CA'}), (b:Claim {id:'CB'}) "
           "CREATE (x:Decision {id:'X0'}), (x)-[:RELIES_ON]->(a), (x)-[:RELIES_ON]->(b)")
        for i in range(1, 11):
            ex("MATCH (p:Decision {id:$p}) CREATE (:Decision {id:$i})-[:DEPENDS_ON]->(p)",
               {'p': f'X{i - 1}', 'i': f'X{i}'})
        ex("MATCH (x:Decision {id:'X0'}) CREATE (t:Decision {id:'T'}), (l:Decision {id:'L'}), (r:Decision {id:'R'}), "
           "(t)-[:DEPENDS_ON]->(l), (t)-[:DEPENDS_ON]->(r), (l)-[:DEPENDS_ON]->(x), (r)-[:DEPENDS_ON]->(x)")
        ex("MATCH (x:Decision {id:'X0'}) CREATE (y1:Decision {id:'Y1'}), (y2:Decision {id:'Y2'}), "
           "(y1)-[:DEPENDS_ON]->(y2), (y2)-[:DEPENDS_ON]->(y1), (y1)-[:DEPENDS_ON]->(x)")
        ex("MATCH (c:Claim {id:'CU'}) CREATE (:Decision {id:'U'})-[:RELIES_ON]->(c)")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def impact(self):
        return rows(self.conn, IMPACT)

    def test_eight_hop_boundary(self):
        set_status(self.conn, 'EA', 'withdrawn')
        affected = {r['affected'] for r in self.impact()}
        self.assertIn('X8', affected)
        self.assertNotIn('X9', affected)
        self.assertNotIn('X10', affected)
        # The truncation is reported, not hidden: X9 is the first unflagged layer.
        self.assertEqual(report(self.conn)['beyond_hop_limit'], ['X9'])

    def test_diamond_and_cycle_have_no_duplicate_rows(self):
        set_status(self.conn, 'EA', 'withdrawn')
        result = self.impact()
        keys = [tuple(sorted(r.items())) for r in result]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue({'T', 'L', 'R', 'Y1', 'Y2'} <= {r['affected'] for r in result})
        self.assertTrue(all(n == 1 for n in Counter(r['affected'] for r in result).values()))
        kinds = {d['id']: d['impact'] for d in report(self.conn)['decisions']}
        self.assertEqual(kinds['X0'], 'direct')
        self.assertTrue(all(kinds[d] == 'downstream' for d in ('T', 'L', 'R', 'Y1', 'Y2', 'X8')))
        self.assertEqual((kinds['X9'], kinds['U']), ('none', 'none'))

    def test_multiple_withdrawn_evidence_paths(self):
        set_status(self.conn, 'EA', 'withdrawn')
        set_status(self.conn, 'EB', 'withdrawn')
        result = self.impact()
        # One row per (evidence, claim) path for each affected decision, never more.
        self.assertTrue(all(n == 2 for n in Counter(r['affected'] for r in result).values()))
        self.assertEqual({(r['evidence'], r['claim']) for r in result}, {('EA', 'CA'), ('EB', 'CB')})
        set_status(self.conn, 'EA', 'valid')
        # Conservative: X0 stays flagged while any supporting evidence is withdrawn.
        self.assertIn('X0', {r['affected'] for r in self.impact()})

    def test_unrelated_decision_not_flagged(self):
        set_status(self.conn, 'EA', 'withdrawn')
        self.assertNotIn('U', {r['affected'] for r in self.impact()})
        set_status(self.conn, 'EU', 'withdrawn')
        self.assertEqual({r['affected'] for r in self.impact() if r['evidence'] == 'EU'}, {'U'})


class UiApiTest(unittest.TestCase):
    def test_withdraw_restore_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'ui.rl'
            self.assertEqual(handle(db, 'GET', '/api/report')[0], 503)
            self.assertFalse(db.exists(), 'UI must not create a store')
            with relate.connect(str(db)) as conn:
                seed(conn)
            status, data = handle(db, 'GET', '/api/report')
            self.assertEqual((status, data['impact_paths']), (200, []))
            status, data = handle(db, 'POST', '/api/withdraw/E2')
            self.assertEqual(status, 200)
            self.assertEqual({r['affected'] for r in data['impact_paths']}, {'D1', 'D2'})
            self.assertEqual([d['impact'] for d in data['decisions']], ['direct', 'downstream', 'none'])
            self.assertIn(('D2', 'DEPENDS_ON', 'D1'), {(e['source'], e['relation'], e['target']) for e in data['edges']})
            self.assertEqual(handle(db, 'POST', '/api/withdraw/nope')[0], 400)
            self.assertEqual(handle(db, 'GET', '/api/unknown')[0], 404)
            status, data = handle(db, 'POST', '/api/restore/E2')
            self.assertEqual((status, data['impact_paths']), (200, []))


if __name__ == '__main__':
    unittest.main()
