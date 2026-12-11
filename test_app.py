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
            db = str(Path(tmp) / 'cli.rl')

            def cli(*args):
                out = subprocess.run([sys.executable, str(APP), '--db', db, *args],
                                     check=True, capture_output=True, text=True).stdout
                return json.loads(out)

            cli('init')
            cli('withdraw', 'E2')
            result = cli('report')
            self.assertEqual(next(e['status'] for e in result['evidence'] if e['id'] == 'E2'), 'withdrawn')
            flags = {d['id']: d['review'] for d in result['decisions']}
            self.assertEqual(flags, {'D1': 'REVIEW REQUIRED', 'D2': 'REVIEW REQUIRED', 'D3': 'NO WITHDRAWAL FLAG'})
            self.assertEqual(cli('restore', 'E2')['impact_paths'], [])
            self.assertEqual(cli('report')['impact_paths'], [])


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

    def test_diamond_and_cycle_have_no_duplicate_rows(self):
        set_status(self.conn, 'EA', 'withdrawn')
        result = self.impact()
        keys = [tuple(sorted(r.items())) for r in result]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue({'T', 'L', 'R', 'Y1', 'Y2'} <= {r['affected'] for r in result})
        self.assertTrue(all(n == 1 for n in Counter(r['affected'] for r in result).values()))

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
            status, data = handle(db, 'GET', '/api/report')
            self.assertEqual((status, data['impact_paths']), (200, []))
            status, data = handle(db, 'POST', '/api/withdraw/E2')
            self.assertEqual(status, 200)
            self.assertEqual({r['affected'] for r in data['impact_paths']}, {'D1', 'D2'})
            self.assertIn(('D2', 'DEPENDS_ON', 'D1'), {(e['source'], e['relation'], e['target']) for e in data['edges']})
            self.assertEqual(handle(db, 'POST', '/api/withdraw/nope')[0], 400)
            self.assertEqual(handle(db, 'GET', '/api/unknown')[0], 404)
            status, data = handle(db, 'POST', '/api/restore/E2')
            self.assertEqual((status, data['impact_paths']), (200, []))


if __name__ == '__main__':
    unittest.main()
