import hashlib
import http.client
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from collections import Counter
from http.server import HTTPServer
from pathlib import Path
import relate
from app import IMPACT, seed, set_status, report, rows
from ui import PAGE, check_request, handle, make_handler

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


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class UiPathDecodingTest(unittest.TestCase):
    """UI-04: percent-encoded evidence IDs are decoded after the path is parsed."""

    def test_encoded_ids_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'enc.rl'
            with relate.connect(str(db)) as conn:
                conn.execute("CREATE (:Evidence {id:'E 99', title:'Space', status:'valid'}), "
                             "(:Evidence {id:'A/B', title:'Slash', status:'valid'})")
            status, data = handle(db, 'POST', '/api/withdraw/E%2099')
            self.assertEqual(status, 200)
            self.assertEqual({e['id']: e['status'] for e in data['evidence']}, {'A/B': 'valid', 'E 99': 'withdrawn'})
            status, data = handle(db, 'POST', '/api/withdraw/A%2FB?x=1')
            self.assertEqual(status, 200)
            self.assertEqual(next(e['status'] for e in data['evidence'] if e['id'] == 'A/B'), 'withdrawn')
            self.assertEqual(handle(db, 'POST', '/api/restore/E%2099')[0], 200)

    def test_encoded_injection_stays_a_parameter(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'inj.rl'
            with relate.connect(str(db)) as conn:
                seed(conn)
            status, data = handle(db, 'POST', "/api/withdraw/E2'%7D)%20MATCH%20(n)%20DETACH%20DELETE%20n%20%2F%2F")
            self.assertEqual(status, 400)
            self.assertIn("E2'}) MATCH (n) DETACH DELETE n //", data['error'])
            with relate.connect(str(db), read_only=True) as conn:
                self.assertEqual(conn.execute('MATCH (n) RETURN count(n) AS n').single()['n'], 9)


class UiHostOriginTest(unittest.TestCase):
    """UI-03: Host validated on every request (DNS rebinding); strict Origin on browser mutations."""

    def test_check_request_rules(self):
        ok = [('GET', '127.0.0.1:8000', None), ('GET', 'localhost:8000', None), ('GET', 'LOCALHOST:8000', None),
              ('POST', '127.0.0.1:8000', None), ('POST', '127.0.0.1:8000', 'http://127.0.0.1:8000'),
              ('POST', 'localhost:8000', 'http://localhost:8000')]
        for method, host, origin in ok:
            self.assertIsNone(check_request(method, host, origin, 8000), (method, host, origin))
        refused = [('GET', 'evil.example:8000', None), ('GET', None, None), ('GET', '127.0.0.1:9999', None),
                   ('GET', '127.0.0.1', None), ('GET', '127.0.0.1.evil.example:8000', None),
                   ('POST', 'evil.example:8000', 'http://evil.example:8000'),
                   ('POST', '127.0.0.1:8000', 'http://evil.example'), ('POST', '127.0.0.1:8000', 'null'),
                   ('POST', '127.0.0.1:8000', 'http://127.0.0.1:9999'), ('POST', '127.0.0.1:8000', 'https://127.0.0.1:8000')]
        for method, host, origin in refused:
            self.assertEqual(check_request(method, host, origin, 8000)[0], 403, (method, host, origin))

    def test_live_server(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'live.rl'
            shutil.copy2(Path(__file__).resolve().parent / 'data' / 'decisions.rl', db)
            server = HTTPServer(('127.0.0.1', 0), make_handler(db))
            port = server.server_address[1]
            threading.Thread(target=server.serve_forever, daemon=True).start()

            def request(method, path, headers=None):
                conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
                try:
                    conn.request(method, path, headers=headers or {})
                    resp = conn.getresponse()
                    return resp.status, resp.read().decode('utf-8')
                finally:
                    conn.close()

            try:
                before = sha(db)
                for path in ('/', '/api/report'):
                    self.assertEqual(request('GET', path, {'Host': f'evil.example:{port}'})[0], 403)
                self.assertEqual(request('POST', '/api/withdraw/E2', {'Host': f'evil.example:{port}',
                                                                      'Origin': f'http://evil.example:{port}'})[0], 403)
                status, body = request('POST', '/api/withdraw/E2', {'Origin': 'null'})
                self.assertEqual((status, json.loads(body)['error']), (403, 'cross-origin request refused'))
                self.assertEqual(sha(db), before, 'refused requests must not write')
                # Ordinary localhost browser use still works.
                status, body = request('GET', '/', {'Host': f'localhost:{port}'})
                self.assertEqual(status, 200)
                self.assertIn('<svg id="graph"', body)
                status, body = request('POST', '/api/withdraw/E2', {'Origin': f'http://127.0.0.1:{port}'})
                self.assertEqual(status, 200)
                self.assertEqual([d['impact'] for d in json.loads(body)['decisions']], ['direct', 'downstream', 'none'])
                # Non-browser client (no Origin), e.g. curl.
                status, body = request('POST', '/api/restore/E2')
                self.assertEqual((status, json.loads(body)['impact_paths']), (200, []))
            finally:
                server.shutdown()
                server.server_close()


def render_page(payload):
    """Run the page's real render(data) in Node with a minimal DOM stub; return element state."""
    script = re.search(r'<script>(.*?)</script>', PAGE, re.S).group(1)
    script = script.replace('\nload();\n', '\n')
    driver = '''
const vm = require('vm');
const els = {};
const el = () => ({attrs: {}, textContent: '', innerHTML: '', setAttribute(k, v) { this.attrs[k] = String(v); }});
const ctx = {document: {documentElement: {}, getElementById: id => els[id] || (els[id] = el()), addEventListener() {}},
             getComputedStyle: () => ({getPropertyValue: v => v}), matchMedia: () => ({addEventListener() {}})};
vm.runInNewContext(%s, ctx);
ctx.render(%s);
console.log(JSON.stringify({viewBox: els.graph.attrs.viewBox, svg: els.graph.innerHTML,
                            evidence: els.evidence.innerHTML, decisions: els.decisions.innerHTML}));
''' % (json.dumps(script), json.dumps(payload))
    proc = subprocess.run(['node', '-e', driver], capture_output=True, text=True, timeout=15)
    if proc.returncode:
        raise AssertionError(proc.stderr)
    return json.loads(proc.stdout)


@unittest.skipUnless(shutil.which('node'), 'node not installed; JS render tests need Node.js')
class UiRenderTest(unittest.TestCase):
    """UI-01 / UI-02: the real inline render(data), fed reports produced by real Relate."""

    def report_for(self, *statements):
        with tempfile.TemporaryDirectory() as tmp:
            with relate.connect(str(Path(tmp) / 'r.rl')) as conn:
                for statement in statements:
                    conn.execute(statement)
                return report(conn)

    def test_missing_titles_use_fallback_label(self):
        data = self.report_for("CREATE (:Evidence {id:'E1', status:'withdrawn'})-[:SUPPORTS]->(:Claim {id:'C1'})"
                               "<-[:RELIES_ON]-(:Decision {id:'D1'})")
        self.assertIsNone(data['evidence'][0]['title'])
        out = render_page(data)
        self.assertEqual(out['svg'].count('<rect '), 3)
        for label in ('(untitled evidence)', '(untitled claim)', '(untitled decision)'):
            self.assertIn(label, out['svg'])
        self.assertIn('(untitled evidence)', out['evidence'])
        self.assertIn('(untitled decision)', out['decisions'])

    def test_titles_remain_escaped(self):
        data = self.report_for("CREATE (:Evidence {id:'E1', title:'<img src=x onerror=alert(1)>', status:'valid'}), "
                               "(:Decision {id:'D<1>', title:''})")
        out = render_page(data)
        for html in (out['svg'], out['evidence']):
            self.assertNotIn('<img', html)
            self.assertIn('&lt;img src=x onerror=alert(1)&gt;', html)
        self.assertIn('D&lt;1&gt;', out['decisions'])
        self.assertIn('(untitled decision)', out['decisions'])

    def test_empty_graph_has_finite_viewbox_and_message(self):
        out = render_page(self.report_for())
        self.assertEqual(out['viewBox'], '0 0 960 120')
        self.assertIn('This store has no evidence, claims or decisions.', out['svg'])
        self.assertIn('No evidence in this store.', out['evidence'])
        self.assertIn('No decisions in this store.', out['decisions'])

    def test_demo_graph_layout_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'demo.rl'
            shutil.copy2(Path(__file__).resolve().parent / 'data' / 'decisions.rl', db)
            with relate.connect(str(db)) as conn:
                set_status(conn, 'E2', 'withdrawn')
                out = render_page(report(conn))
        self.assertEqual(out['viewBox'], '0 0 960 290')
        self.assertEqual(out['svg'].count('<rect '), 9)
        self.assertNotIn('untitled', out['svg'])


if __name__ == '__main__':
    unittest.main()
