"""G-003 regression, demo store audit, and live Web UI + JS rendering acceptance tests."""
import hashlib
import http.client
import json
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import HTTPServer
from pathlib import Path

import relate

from tests.independent import get_target_dir, load_target_module

TARGET_DIR = get_target_dir()
app = load_target_module('app')
ui = load_target_module('ui')


def extract_script(html: str) -> str:
    match = re.search(r'<script>(.*?)</script>', html, re.DOTALL)
    if not match:
        raise AssertionError('No <script> tag found in UI HTML')
    return match.group(1)


def run_ui_js_render(html: str, payload: dict) -> dict:
    """Execute ui.py's actual inline <script> render(data) inside Node.js with a minimal DOM shim."""
    script = extract_script(html)
    # Strip top-level auto-boot lines so we can invoke render(data) deterministically
    script_defs = re.sub(r'\nload\(\);\s*$', '\n', script)
    driver = f"""
const vm = require('vm');
const elements = {{}};
function makeEl(id) {{
  return {{
    id,
    attrs: {{}},
    textContent: '',
    innerHTML: '',
    setAttribute(k, v) {{ this.attrs[k] = String(v); }},
  }};
}}
for (const id of ['err', 'hops', 'beyond', 'graph', 'evidence', 'decisions', 'paths']) {{
  elements[id] = makeEl(id);
}}
const context = {{
  document: {{
    documentElement: {{}},
    getElementById(id) {{ return elements[id] || (elements[id] = makeEl(id)); }},
    addEventListener() {{}},
  }},
  getComputedStyle() {{
    return {{ getPropertyValue(v) {{ return v; }} }};
  }},
  matchMedia() {{
    return {{ addEventListener() {{}} }};
  }},
  fetch: async () => ({{ ok: true, json: async () => ({{}}) }}),
  encodeURIComponent,
  Math,
  Object,
  String,
  Array,
}};
vm.runInNewContext({json.dumps(script_defs)}, context);
context.render({json.dumps(payload)});
console.log(JSON.stringify({{
  viewBox: elements.graph.attrs.viewBox || null,
  svgHtml: elements.graph.innerHTML,
  hops: elements.hops.textContent,
  beyond: elements.beyond.textContent,
  evidenceHtml: elements.evidence.innerHTML,
  decisionsHtml: elements.decisions.innerHTML,
  pathsHtml: elements.paths.innerHTML,
}}));
"""
    proc = subprocess.run(['node', '-e', driver], capture_output=True, text=True, timeout=15)
    if proc.returncode != 0:
        raise RuntimeError(f'Node JS execution failed: {proc.stderr.strip()}')
    return json.loads(proc.stdout)


class CommittedDemoStoreTest(unittest.TestCase):
    def test_committed_demo_db_readonly_integrity(self):
        demo_db = TARGET_DIR / 'data' / 'decisions.rl'
        self.assertTrue(demo_db.exists(), 'data/decisions.rl must exist in target commit')
        before_sha = hashlib.sha256(demo_db.read_bytes()).hexdigest()
        with relate.connect(str(demo_db), read_only=True) as conn:
            r = app.report(conn)
        after_sha = hashlib.sha256(demo_db.read_bytes()).hexdigest()
        self.assertEqual(before_sha, after_sha)
        self.assertEqual([e['id'] for e in r['evidence']], ['E1', 'E2', 'E3'])
        self.assertTrue(all(e['status'] == 'valid' for e in r['evidence']))
        self.assertEqual([c['id'] for c in r['claims']], ['C1', 'C2', 'C3'])
        self.assertEqual([d['id'] for d in r['decisions']], ['D1', 'D2', 'D3'])
        self.assertEqual(len(r['edges']), 7)
        self.assertEqual(r['impact_paths'], [])
        self.assertEqual(r['beyond_hop_limit'], [])


class LiveWebUiServerTest(unittest.TestCase):
    def _start_server(self, db_path: Path):
        server = HTTPServer(('127.0.0.1', 0), ui.make_handler(db_path))
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, port

    def _request(self, port: int, method: str, path: str, headers=None):
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
        try:
            conn.request(method, path, headers=headers or {})
            resp = conn.getresponse()
            body = resp.read().decode('utf-8')
            return resp.status, resp.getheader('Content-Type'), body
        finally:
            conn.close()

    def test_ui_live_http_render_withdraw_restore_persist(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'ui_live.rl'
            shutil.copy2(TARGET_DIR / 'data' / 'decisions.rl', db)

            srv1, port1 = self._start_server(db)
            try:
                st, ctype, html = self._request(port1, 'GET', '/')
                self.assertEqual(st, 200)
                self.assertIn('text/html', ctype)
                self.assertIn('<svg id="graph"', html)

                st, _, body = self._request(port1, 'GET', '/api/report')
                self.assertEqual(st, 200)
                self.assertEqual(json.loads(body)['impact_paths'], [])

                same_origin = {'Host': f'127.0.0.1:{port1}', 'Origin': f'http://127.0.0.1:{port1}'}
                st, _, body = self._request(port1, 'POST', '/api/withdraw/E2', headers=same_origin)
                self.assertEqual(st, 200)
                w_data = json.loads(body)
                self.assertEqual(
                    {d['id']: d['impact'] for d in w_data['decisions']},
                    {'D1': 'direct', 'D2': 'downstream', 'D3': 'none'},
                )
            finally:
                srv1.shutdown()
                srv1.server_close()

            # Restart server on same DB to confirm persistence across server restarts
            srv2, port2 = self._start_server(db)
            try:
                st, _, body = self._request(port2, 'GET', '/api/report')
                self.assertEqual(st, 200)
                p_data = json.loads(body)
                self.assertEqual(
                    {d['id']: d['impact'] for d in p_data['decisions']},
                    {'D1': 'direct', 'D2': 'downstream', 'D3': 'none'},
                )

                same_origin2 = {'Host': f'127.0.0.1:{port2}', 'Origin': f'http://127.0.0.1:{port2}'}
                st, _, body = self._request(port2, 'POST', '/api/restore/E2', headers=same_origin2)
                self.assertEqual(st, 200)
                self.assertEqual(json.loads(body)['impact_paths'], [])
            finally:
                srv2.shutdown()
                srv2.server_close()

    def test_ui_security_cross_origin_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'sec_origin.rl'
            shutil.copy2(TARGET_DIR / 'data' / 'decisions.rl', db)
            before_sha = hashlib.sha256(db.read_bytes()).hexdigest()

            srv, port = self._start_server(db)
            try:
                for bad_origin in ('http://evil.example', 'null'):
                    st, _, body = self._request(
                        port,
                        'POST',
                        '/api/withdraw/E2',
                        headers={'Host': f'127.0.0.1:{port}', 'Origin': bad_origin},
                    )
                    self.assertEqual(st, 403, f'Origin={bad_origin} must be refused')
                    self.assertIn('cross-origin', json.loads(body)['error'])
            finally:
                srv.shutdown()
                srv.server_close()
            self.assertEqual(hashlib.sha256(db.read_bytes()).hexdigest(), before_sha)

    def test_ui_security_spoofed_host_dns_rebinding_check(self):
        """Spoofed non-loopback Host header (DNS rebinding vector) must not bypass Origin check."""
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'sec_host.rl'
            shutil.copy2(TARGET_DIR / 'data' / 'decisions.rl', db)
            srv, port = self._start_server(db)
            try:
                st, _, _ = self._request(
                    port,
                    'POST',
                    '/api/withdraw/E2',
                    headers={'Host': f'evil.example:{port}', 'Origin': f'http://evil.example:{port}'},
                )
                self.assertEqual(st, 403, 'Non-loopback Host header must be rejected (UI-03)')
            finally:
                srv.shutdown()
                srv.server_close()

    def test_ui_url_encoded_evidence_id_round_trip(self):
        """UI JS uses encodeURIComponent(id); backend should unquote path segment."""
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'enc.rl'
            with relate.connect(str(db)) as conn:
                conn.execute("CREATE (:Evidence {id:'E 99', title:'Space ID', status:'valid'})")
            srv, port = self._start_server(db)
            try:
                st, _, _ = self._request(
                    port,
                    'POST',
                    '/api/withdraw/E%2099',
                    headers={'Host': f'127.0.0.1:{port}', 'Origin': f'http://127.0.0.1:{port}'},
                )
                self.assertEqual(st, 200, 'URL-encoded evidence IDs from JS encodeURIComponent should succeed (UI-04)')
            finally:
                srv.shutdown()
                srv.server_close()


class WebUiJsRenderEdgeCasesTest(unittest.TestCase):
    def test_ui_js_render_normal_withdrawn_and_beyond_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'js_norm.rl'
            shutil.copy2(TARGET_DIR / 'data' / 'decisions.rl', db)
            with relate.connect(str(db)) as conn:
                app.set_status(conn, 'E2', 'withdrawn')
                payload = app.report(conn)
            payload['beyond_hop_limit'] = ['D9']
            rendered = run_ui_js_render(ui.PAGE, payload)
            self.assertEqual(rendered['viewBox'], '0 0 960 290')
            self.assertEqual(rendered['svgHtml'].count('<rect '), 9)
            self.assertEqual(rendered['svgHtml'].count('marker-end="url(#arr)"'), 7)
            self.assertIn('t-direct', rendered['decisionsHtml'])
            self.assertIn('t-downstream', rendered['decisionsHtml'])
            self.assertIn('D9', rendered['beyond'])

    def test_ui_js_render_xss_escaping(self):
        payload = {
            'evidence': [{'id': 'E1', 'title': '<img src=x onerror=alert(1)>', 'status': 'valid'}],
            'claims': [{'id': 'C1', 'title': '<script>alert(2)</script>'}],
            'decisions': [{'id': 'D1', 'title': '"quoted" & bold', 'impact': 'none', 'review': 'NO WITHDRAWAL FLAG'}],
            'impact_paths': [],
            'max_hops': 8,
            'beyond_hop_limit': [],
            'edges': [],
        }
        rendered = run_ui_js_render(ui.PAGE, payload)
        self.assertNotIn('<img', rendered['svgHtml'])
        self.assertNotIn('<img', rendered['evidenceHtml'])
        self.assertIn('&lt;img', rendered['evidenceHtml'])

    def test_ui_js_render_empty_graph_edge_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'empty.rl'
            with relate.connect(str(db)) as conn:
                payload = app.report(conn)
            rendered = run_ui_js_render(ui.PAGE, payload)
            self.assertNotIn('Infinity', rendered['viewBox'] or '', 'Empty graph produces invalid -Infinity viewBox (UI-02)')

    def test_ui_js_render_missing_title_edge_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'notitle.rl'
            with relate.connect(str(db)) as conn:
                conn.execute("CREATE (:Evidence {id:'E1', status:'valid'})-[:SUPPORTS]->(:Claim {id:'C1'})<-[:RELIES_ON]-(:Decision {id:'D1'})")
                payload = app.report(conn)
            rendered = run_ui_js_render(ui.PAGE, payload)
            self.assertEqual(rendered['svgHtml'].count('<rect '), 3)


if __name__ == '__main__':
    unittest.main()
