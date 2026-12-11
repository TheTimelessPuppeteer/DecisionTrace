import tempfile
import unittest
from pathlib import Path
import relate
from app import seed, set_status, report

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

if __name__ == '__main__':
    unittest.main()
