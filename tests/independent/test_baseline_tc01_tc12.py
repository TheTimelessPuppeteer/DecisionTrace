"""Baseline TC-01..TC-12 independent test suite adapted for G-003 regression acceptance."""
import hashlib
import importlib.metadata
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import relate

from tests.independent import get_target_dir, load_target_module

TARGET_DIR = get_target_dir()
app = load_target_module('app')


def run_cli(db: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, '-B', str(TARGET_DIR / 'app.py'), '--db', str(db), *args],
        cwd=str(TARGET_DIR),
        capture_output=True,
        text=True,
        timeout=30,
    )


class BaselineRegressionTest(unittest.TestCase):
    def test_tc01_relate_version_and_pinned_requirements(self):
        self.assertEqual(relate.__version__, '1.6.0')
        self.assertEqual(importlib.metadata.version('relate-db'), '1.6.0')
        req = (TARGET_DIR / 'requirements.txt').read_text(encoding='utf-8').strip()
        self.assertEqual(req, 'relate-db==1.6.0')

    def test_tc02_persistence_and_impact(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / 'tc02.rl')
            with relate.connect(db) as conn:
                app.seed(conn)
                app.seed(conn)
                self.assertEqual(len(app.report(conn)['decisions']), 3)
                self.assertEqual(app.report(conn)['impact_paths'], [])
                app.set_status(conn, 'E2', 'withdrawn')
            with relate.connect(db) as conn:
                result = app.report(conn)
                self.assertEqual({r['affected'] for r in result['impact_paths']}, {'D1', 'D2'})
                self.assertTrue(all(r['direct'] == 'D1' for r in result['impact_paths']))
                self.assertEqual(
                    next(d['review'] for d in result['decisions'] if d['id'] == 'D3'),
                    'NO WITHDRAWAL FLAG',
                )
                with self.assertRaises(ValueError):
                    app.set_status(conn, 'missing', 'withdrawn')
                app.set_status(conn, 'E2', 'valid')
                self.assertEqual(app.report(conn)['impact_paths'], [])

    def test_tc03_restore_persistence_and_single_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            db = tmp_path / 'tc03.rl'
            with relate.connect(str(db)) as conn:
                app.seed(conn)
                app.set_status(conn, 'E2', 'withdrawn')
            self.assertEqual([p.name for p in tmp_path.iterdir()], ['tc03.rl'])

            with relate.connect(str(db)) as conn:
                r1 = app.report(conn)
                self.assertEqual(next(e['status'] for e in r1['evidence'] if e['id'] == 'E2'), 'withdrawn')
                app.set_status(conn, 'E2', 'valid')
            self.assertEqual([p.name for p in tmp_path.iterdir()], ['tc03.rl'])

            with relate.connect(str(db)) as conn:
                r2 = app.report(conn)
                self.assertEqual(next(e['status'] for e in r2['evidence'] if e['id'] == 'E2'), 'valid')
                self.assertEqual(r2['impact_paths'], [])
            self.assertEqual([p.name for p in tmp_path.iterdir()], ['tc03.rl'])

    def test_tc04_cli_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'tc04.rl'
            init_res = json.loads(run_cli(db, 'init').stdout)
            self.assertEqual(init_res['impact_paths'], [])

            w_res = json.loads(run_cli(db, 'withdraw', 'E2').stdout)
            self.assertEqual({r['affected'] for r in w_res['impact_paths']}, {'D1', 'D2'})

            rep_res = json.loads(run_cli(db, 'report').stdout)
            self.assertEqual(
                {d['id']: d['impact'] for d in rep_res['decisions']},
                {'D1': 'direct', 'D2': 'downstream', 'D3': 'none'},
            )

            rest_res = json.loads(run_cli(db, 'restore', 'E2').stdout)
            self.assertEqual(rest_res['impact_paths'], [])

    def test_tc05_report_is_readonly_and_refuses_missing_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'tc05.rl'
            proc = run_cli(db, 'report')
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse(db.exists(), 'read-only report must not create a missing store')

            init_proc = run_cli(db, 'init')
            self.assertEqual(init_proc.returncode, 0)
            before_sha = hashlib.sha256(db.read_bytes()).hexdigest()
            rep_proc = run_cli(db, 'report')
            self.assertEqual(rep_proc.returncode, 0)
            after_sha = hashlib.sha256(db.read_bytes()).hexdigest()
            self.assertEqual(before_sha, after_sha, 'report must not modify the .rl file')

    def test_tc06_diamond_and_direct_precedence_approved_spec(self):
        """Approved G-003 spec: decisions carry `impact` with `direct` taking precedence over `downstream`.
        Note: `min_hops` is non-blocking and recorded as an optional enhancement gap if absent."""
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'tc06.rl'
            with relate.connect(str(db)) as conn:
                conn.execute("""
                CREATE (e2:Evidence {id:'E2', title:'Storage assumption', status:'withdrawn'}),
                       (c2:Claim {id:'C2', title:'Device can store'}),
                       (d1:Decision {id:'D1', title:'D1'}),
                       (d2:Decision {id:'D2', title:'D2 (both direct & downstream)'}),
                       (d3:Decision {id:'D3', title:'D3 (diamond downstream)'}),
                       (e2)-[:SUPPORTS]->(c2),
                       (d1)-[:RELIES_ON]->(c2),
                       (d2)-[:RELIES_ON]->(c2),
                       (d2)-[:DEPENDS_ON]->(d1),
                       (d3)-[:DEPENDS_ON]->(d1),
                       (d3)-[:DEPENDS_ON]->(d2)
                """)
                r = app.report(conn)

            decision_ids = [d['id'] for d in r['decisions']]
            self.assertEqual(len(decision_ids), len(set(decision_ids)))
            by_id = {d['id']: d for d in r['decisions']}
            self.assertEqual(by_id['D1']['impact'], 'direct')
            self.assertEqual(by_id['D1']['review'], 'REVIEW REQUIRED (DIRECT)')
            self.assertEqual(by_id['D2']['impact'], 'direct', 'direct must take precedence over downstream')
            self.assertEqual(by_id['D2']['review'], 'REVIEW REQUIRED (DIRECT)')
            self.assertEqual(by_id['D3']['impact'], 'downstream')
            self.assertEqual(by_id['D3']['review'], 'REVIEW REQUIRED (DOWNSTREAM)')

    def test_tc07_eight_hop_boundary_and_truncation_visibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'tc07.rl'
            with relate.connect(str(db)) as conn:
                conn.execute("""
                CREATE (e1:Evidence {id:'E1', title:'Root', status:'withdrawn'}),
                       (c1:Claim {id:'C1', title:'Root claim'}),
                       (d0:Decision {id:'D0', title:'Hop 0'}),
                       (d1:Decision {id:'D1', title:'Hop 1'}),
                       (d2:Decision {id:'D2', title:'Hop 2'}),
                       (d3:Decision {id:'D3', title:'Hop 3'}),
                       (d4:Decision {id:'D4', title:'Hop 4'}),
                       (d5:Decision {id:'D5', title:'Hop 5'}),
                       (d6:Decision {id:'D6', title:'Hop 6'}),
                       (d7:Decision {id:'D7', title:'Hop 7'}),
                       (d8:Decision {id:'D8', title:'Hop 8'}),
                       (d9:Decision {id:'D9', title:'Hop 9'}),
                       (d10:Decision {id:'D10', title:'Hop 10'}),
                       (e1)-[:SUPPORTS]->(c1),
                       (d0)-[:RELIES_ON]->(c1),
                       (d1)-[:DEPENDS_ON]->(d0),
                       (d2)-[:DEPENDS_ON]->(d1),
                       (d3)-[:DEPENDS_ON]->(d2),
                       (d4)-[:DEPENDS_ON]->(d3),
                       (d5)-[:DEPENDS_ON]->(d4),
                       (d6)-[:DEPENDS_ON]->(d5),
                       (d7)-[:DEPENDS_ON]->(d6),
                       (d8)-[:DEPENDS_ON]->(d7),
                       (d9)-[:DEPENDS_ON]->(d8),
                       (d10)-[:DEPENDS_ON]->(d9)
                """)
                r = app.report(conn)

            self.assertEqual(r['max_hops'], 8)
            self.assertEqual(r['beyond_hop_limit'], ['D9'])
            by_id = {d['id']: d['impact'] for d in r['decisions']}
            self.assertEqual(by_id['D0'], 'direct')
            for i in range(1, 9):
                self.assertEqual(by_id[f'D{i}'], 'downstream')
            self.assertEqual(by_id['D9'], 'none')
            self.assertEqual(by_id['D10'], 'none')

    def test_tc08_cycles_and_self_loop(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'tc08.rl'
            with relate.connect(str(db)) as conn:
                conn.execute("""
                CREATE (e1:Evidence {id:'E1', title:'Root', status:'withdrawn'}),
                       (c1:Claim {id:'C1', title:'Claim'}),
                       (d1:Decision {id:'D1', title:'D1'}),
                       (d2:Decision {id:'D2', title:'D2'}),
                       (e1)-[:SUPPORTS]->(c1),
                       (d1)-[:RELIES_ON]->(c1),
                       (d1)-[:DEPENDS_ON]->(d2),
                       (d2)-[:DEPENDS_ON]->(d1),
                       (d1)-[:DEPENDS_ON]->(d1)
                """)
                t0 = time.perf_counter()
                r = app.report(conn)
                elapsed_ms = (time.perf_counter() - t0) * 1000
            self.assertLess(elapsed_ms, 5000)
            self.assertEqual({d['id']: d['impact'] for d in r['decisions']}, {'D1': 'direct', 'D2': 'downstream'})
            self.assertEqual(r['beyond_hop_limit'], [])

    def test_tc09_multi_evidence_conservative_flag(self):
        """Conservative flag must hold when one of two supporting evidences is withdrawn.
        Note: exposing remaining_valid_evidence count is non-blocking in G-003."""
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'tc09.rl'
            with relate.connect(str(db)) as conn:
                conn.execute("""
                CREATE (e1:Evidence {id:'E1', title:'Valid backup', status:'valid'}),
                       (e2:Evidence {id:'E2', title:'Withdrawn primary', status:'withdrawn'}),
                       (c1:Claim {id:'C1', title:'Claim'}),
                       (d1:Decision {id:'D1', title:'D1'}),
                       (e1)-[:SUPPORTS]->(c1),
                       (e2)-[:SUPPORTS]->(c1),
                       (d1)-[:RELIES_ON]->(c1)
                """)
                r = app.report(conn)
            self.assertEqual(r['decisions'][0]['impact'], 'direct')
            self.assertEqual(r['decisions'][0]['review'], 'REVIEW REQUIRED (DIRECT)')

    def test_tc10_multiple_withdrawals_partial_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'tc10.rl'
            with relate.connect(str(db)) as conn:
                app.seed(conn)
                app.set_status(conn, 'E1', 'withdrawn')
                app.set_status(conn, 'E2', 'withdrawn')
                app.set_status(conn, 'E1', 'valid')
                r = app.report(conn)
            self.assertEqual(
                {d['id']: d['impact'] for d in r['decisions']},
                {'D1': 'direct', 'D2': 'downstream', 'D3': 'none'},
            )
            self.assertEqual({p['evidence'] for p in r['impact_paths']}, {'E2'})

    def test_tc11_duplicate_id_and_invalid_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'tc11.rl'
            with relate.connect(str(db)) as conn:
                app.seed(conn)
                with self.assertRaises(ValueError):
                    app.set_status(conn, 'E2', 'unknown')
                conn.execute("CREATE (:Evidence {id:'E1', title:'Duplicate E1', status:'valid'})")
                with self.assertRaises(ValueError) as ctx:
                    app.set_status(conn, 'E1', 'withdrawn')
                self.assertIn('found 2', str(ctx.exception))

    def test_tc12_cypher_injection_resistance(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'tc12.rl'
            with relate.connect(str(db)) as conn:
                app.seed(conn)
                before = conn.execute('MATCH (n) RETURN count(n) AS n').single()['n']
                with self.assertRaises(ValueError):
                    app.set_status(conn, "E2'}) MATCH (n) DETACH DELETE n //", 'withdrawn')
                after = conn.execute('MATCH (n) RETURN count(n) AS n').single()['n']
                self.assertEqual((before, after), (9, 9))


if __name__ == '__main__':
    unittest.main()
