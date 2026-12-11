"""Independent G-005 / F-002 acceptance tests for custom JSON graph import (decisiontrace.graph v1)."""
import contextlib
import hashlib
import http.client
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import HTTPServer
from pathlib import Path
from unittest import mock

import relate

from tests.independent import get_target_dir, load_target_module
from tests.independent.test_regression_and_ui import run_ui_js_render

TARGET_DIR = get_target_dir()
REPO_ROOT = Path(__file__).resolve().parents[2]
NORTH_STAR_JSON = REPO_ROOT / 'examples' / 'north-star-team.json'

app = load_target_module('app')
graph_import = load_target_module('graph_import')
ui = load_target_module('ui')


def run_cli(db: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, '-B', str(TARGET_DIR / 'app.py'), '--db', str(db), *args],
        cwd=str(TARGET_DIR),
        capture_output=True,
        text=True,
        timeout=30,
    )


def write_json(directory: Path, name: str, data) -> Path:
    path = directory / name
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    return path


def minimal_doc(**overrides):
    doc = {
        'schema': 'decisiontrace.graph',
        'version': 1,
        'evidence': [{'id': 'E1', 'title': 'Ev 1', 'status': 'valid'}],
        'claims': [{'id': 'C1', 'title': 'Claim 1'}],
        'decisions': [{'id': 'D1', 'title': 'Dec 1'}],
        'relationships': [
            {'type': 'SUPPORTS', 'from': 'E1', 'to': 'C1'},
            {'type': 'RELIES_ON', 'from': 'D1', 'to': 'C1'},
        ],
    }
    doc.update(overrides)
    return doc


class NorthStarDatasetImportTest(unittest.TestCase):
    def test_iq01_north_star_import_counts_and_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            db = tmp_path / 'northstar.rl'
            proc = run_cli(db, 'import-json', str(NORTH_STAR_JSON))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(proc.stdout)
            self.assertEqual(len(report['evidence']), 6)
            self.assertEqual(len(report['claims']), 4)
            self.assertEqual(len(report['decisions']), 5)
            self.assertEqual(len(report['edges']), 15)
            self.assertEqual(report['impact_paths'], [])
            self.assertEqual([p.name for p in tmp_path.iterdir()], ['northstar.rl'])

    def test_iq02_north_star_scenarios_s1_s2_s3_restore_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'northstar.rl'
            self.assertEqual(run_cli(db, 'import-json', str(NORTH_STAR_JSON)).returncode, 0)

            # S-1 (simulated): withdraw E5 -> D1 direct, D2..D4 downstream, D5 none
            s1 = json.loads(run_cli(db, 'withdraw', 'E5').stdout)
            self.assertEqual(
                {d['id']: d['impact'] for d in s1['decisions']},
                {'D1': 'direct', 'D2': 'downstream', 'D3': 'downstream', 'D4': 'downstream', 'D5': 'none'},
            )
            # Reopen in new process to verify persistence, then restore E5
            s1_rep = json.loads(run_cli(db, 'report').stdout)
            self.assertEqual(next(e['status'] for e in s1_rep['evidence'] if e['id'] == 'E5'), 'withdrawn')
            self.assertEqual(json.loads(run_cli(db, 'restore', 'E5').stdout)['impact_paths'], [])

            # S-2 (simulated): withdraw E2 -> dual claim path (C1 & C2) to D1 direct, D2..D4 downstream, D5 none
            s2 = json.loads(run_cli(db, 'withdraw', 'E2').stdout)
            self.assertEqual({(p['claim'], p['direct']) for p in s2['impact_paths']}, {('C1', 'D1'), ('C2', 'D1')})
            self.assertEqual(
                {d['id']: d['impact'] for d in s2['decisions']},
                {'D1': 'direct', 'D2': 'downstream', 'D3': 'downstream', 'D4': 'downstream', 'D5': 'none'},
            )
            self.assertEqual(json.loads(run_cli(db, 'restore', 'E2').stdout)['impact_paths'], [])

            # S-3 (simulated): withdraw E6 -> only D5 direct, D1..D4 none
            s3 = json.loads(run_cli(db, 'withdraw', 'E6').stdout)
            self.assertEqual(
                {d['id']: d['impact'] for d in s3['decisions']},
                {'D1': 'none', 'D2': 'none', 'D3': 'none', 'D4': 'none', 'D5': 'direct'},
            )
            self.assertEqual(json.loads(run_cli(db, 'restore', 'E6').stdout)['impact_paths'], [])


class ImportValidationAndAtomicityTest(unittest.TestCase):
    def _assert_import_refused(self, json_file: Path):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'refused.rl'
            proc = run_cli(db, 'import-json', str(json_file))
            self.assertNotEqual(proc.returncode, 0, f'Expected refusal for {json_file.name}')
            self.assertFalse(db.exists(), 'Destination store must not be created on refused import')
            self.assertEqual(list(Path(tmp).iterdir()), [], 'No staging directory may remain')
            return proc

    def test_iq03_malformed_json_utf8_and_top_level_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            bad_files = []
            p1 = t / 'syntax.json'
            p1.write_text('{bad json', encoding='utf-8')
            bad_files.append(p1)

            p2 = t / 'dup_keys.json'
            p2.write_text('{"schema":"decisiontrace.graph","schema":"decisiontrace.graph","version":1}', encoding='utf-8')
            bad_files.append(p2)

            p3 = t / 'nan.json'
            p3.write_text('{"schema":"decisiontrace.graph","version":NaN,"evidence":[],"claims":[],"decisions":[],"relationships":[]}', encoding='utf-8')
            bad_files.append(p3)

            p4 = t / 'non_utf8.json'
            p4.write_bytes(b'\xff\xfe\x00\x00')
            bad_files.append(p4)

            bad_files.append(write_json(t, 'missing_key.json', {'schema': 'decisiontrace.graph', 'version': 1}))
            bad_files.append(write_json(t, 'extra_key.json', minimal_doc(source_ref='disallowed')))
            bad_files.append(write_json(t, 'str_version.json', minimal_doc(version='1')))
            bad_files.append(write_json(t, 'bool_version.json', minimal_doc(version=True)))
            bad_files.append(write_json(t, 'empty_graph.json', minimal_doc(evidence=[], claims=[], decisions=[], relationships=[])))

            for bf in bad_files:
                self._assert_import_refused(bf)

    def test_iq04_invalid_node_fields_and_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            cases = [
                minimal_doc(evidence=[{'id': 'E1', 'title': 'Ev', 'status': 'unknown'}], relationships=[]),
                minimal_doc(evidence=[{'id': '   ', 'title': 'Ev', 'status': 'valid'}], relationships=[]),
                minimal_doc(evidence=[{'id': 'E1', 'title': 'Ev', 'status': 'valid', 'source_ref': 'extra'}], relationships=[]),
                minimal_doc(evidence=[{'id': 'E\x071', 'title': 'Ev', 'status': 'valid'}], relationships=[]),
                minimal_doc(evidence=[{'id': 'E' * 201, 'title': 'Ev', 'status': 'valid'}], relationships=[]),
            ]
            for idx, doc in enumerate(cases):
                self._assert_import_refused(write_json(t, f'bad_node_{idx}.json', doc))

    def test_iq05_missing_or_null_title_rejected_by_strict_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            self._assert_import_refused(
                write_json(t, 'null_title.json', minimal_doc(claims=[{'id': 'C1', 'title': None}], relationships=[]))
            )
            self._assert_import_refused(
                write_json(t, 'no_title.json', minimal_doc(decisions=[{'id': 'D1'}], relationships=[]))
            )

    def test_iq06_duplicate_id_same_kind(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = minimal_doc(
                evidence=[
                    {'id': 'E1', 'title': 'One', 'status': 'valid'},
                    {'id': 'E1', 'title': 'Two', 'status': 'valid'},
                ],
                relationships=[],
            )
            self._assert_import_refused(write_json(Path(tmp), 'dup_same.json', doc))

    def test_iq07_duplicate_id_cross_kind(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = minimal_doc(
                evidence=[{'id': 'X1', 'title': 'Ev X1', 'status': 'valid'}],
                claims=[{'id': 'X1', 'title': 'Claim X1'}],
                decisions=[],
                relationships=[],
            )
            self._assert_import_refused(write_json(Path(tmp), 'dup_cross.json', doc))

    def test_iq08_dangling_reference_and_unknown_relation(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            self._assert_import_refused(
                write_json(t, 'dangling.json', minimal_doc(relationships=[{'type': 'SUPPORTS', 'from': 'E1', 'to': 'NOPE'}]))
            )
            self._assert_import_refused(
                write_json(t, 'unknown_rel.json', minimal_doc(relationships=[{'type': 'CAUSES', 'from': 'E1', 'to': 'C1'}]))
            )
            self._assert_import_refused(
                write_json(t, 'lower_rel.json', minimal_doc(relationships=[{'type': 'supports', 'from': 'E1', 'to': 'C1'}]))
            )

    def test_iq09_invalid_relation_endpoint_kinds_and_self_loop(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            self._assert_import_refused(
                write_json(t, 'bad_dir1.json', minimal_doc(relationships=[{'type': 'DEPENDS_ON', 'from': 'E1', 'to': 'C1'}]))
            )
            self._assert_import_refused(
                write_json(t, 'bad_dir2.json', minimal_doc(relationships=[{'type': 'SUPPORTS', 'from': 'D1', 'to': 'E1'}]))
            )
            self._assert_import_refused(
                write_json(t, 'self_loop.json', minimal_doc(relationships=[{'type': 'DEPENDS_ON', 'from': 'D1', 'to': 'D1'}]))
            )
            self._assert_import_refused(
                write_json(
                    t,
                    'dup_rel.json',
                    minimal_doc(
                        relationships=[
                            {'type': 'SUPPORTS', 'from': 'E1', 'to': 'C1'},
                            {'type': 'SUPPORTS', 'from': 'E1', 'to': 'C1'},
                        ]
                    ),
                )
            )

    def test_iq10_long_chain_beyond_eight_hops(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            decs = [{'id': f'D{i}', 'title': f'Decision {i}'} for i in range(11)]
            rels = [{'type': 'SUPPORTS', 'from': 'E1', 'to': 'C1'}, {'type': 'RELIES_ON', 'from': 'D0', 'to': 'C1'}]
            rels.extend({'type': 'DEPENDS_ON', 'from': f'D{i}', 'to': f'D{i - 1}'} for i in range(1, 11))
            doc = minimal_doc(
                evidence=[{'id': 'E1', 'title': 'Root', 'status': 'withdrawn'}],
                decisions=decs,
                relationships=rels,
            )
            jf = write_json(t, 'long_chain.json', doc)
            db = t / 'long.rl'
            proc = run_cli(db, 'import-json', str(jf))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            r = json.loads(proc.stdout)
            self.assertEqual(r['beyond_hop_limit'], ['D9'])
            by_id = {d['id']: d['impact'] for d in r['decisions']}
            self.assertEqual(by_id['D0'], 'direct')
            for i in range(1, 9):
                self.assertEqual(by_id[f'D{i}'], 'downstream')
            self.assertEqual((by_id['D9'], by_id['D10']), ('none', 'none'))

    def test_iq11_existing_destination_refused_without_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            db = t / 'existing.rl'
            self.assertEqual(run_cli(db, 'init').returncode, 0)
            before_sha = hashlib.sha256(db.read_bytes()).hexdigest()
            proc = run_cli(db, 'import-json', str(NORTH_STAR_JSON))
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(hashlib.sha256(db.read_bytes()).hexdigest(), before_sha)

            dangling_link = t / 'dangling.rl'
            os.symlink(t / 'nonexistent_target.rl', dangling_link)
            proc2 = run_cli(dangling_link, 'import-json', str(NORTH_STAR_JSON))
            self.assertNotEqual(proc2.returncode, 0)
            self.assertTrue(os.path.lexists(dangling_link))

    def test_iq12_committed_demo_store_protected(self):
        demo_db = TARGET_DIR / 'data' / 'decisions.rl'
        before_sha = hashlib.sha256(demo_db.read_bytes()).hexdigest()
        proc = run_cli(demo_db, 'import-json', str(NORTH_STAR_JSON))
        self.assertNotEqual(proc.returncode, 0)
        after_sha = hashlib.sha256(demo_db.read_bytes()).hexdigest()
        self.assertEqual(before_sha, after_sha)

    def test_iq13_partial_failure_atomicity_and_staging_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            doc = minimal_doc(
                evidence=[
                    {'id': 'E1', 'title': 'Ev 1', 'status': 'valid'},
                    {'id': 'E2', 'title': 'Ev 2', 'status': 'valid'},
                ],
                relationships=[
                    {'type': 'SUPPORTS', 'from': 'E1', 'to': 'C1'},
                    {'type': 'SUPPORTS', 'from': 'E2', 'to': 'MISSING_CLAIM'},
                ],
            )
            jf = write_json(t, 'partial_bad.json', doc)
            db = t / 'atomic.rl'
            proc = run_cli(db, 'import-json', str(jf))
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse(db.exists())
            self.assertEqual([p.name for p in t.iterdir()], ['partial_bad.json'])

    def test_iq14_cypher_injection_payloads_safe(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            payload_id = "E1'}) MATCH (n) DETACH DELETE n //"
            doc = minimal_doc(
                evidence=[{'id': payload_id, 'title': "T'}) CREATE (:Decision {id:'PWN'}) //", 'status': 'valid'}],
                relationships=[{'type': 'SUPPORTS', 'from': payload_id, 'to': 'C1'}],
            )
            jf = write_json(t, 'inj.json', doc)
            db = t / 'inj.rl'
            proc = run_cli(db, 'import-json', str(jf))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            r = json.loads(proc.stdout)
            self.assertEqual([e['id'] for e in r['evidence']], [payload_id])
            self.assertEqual(len(r['decisions']), 1)

            bad_rel = write_json(
                t,
                'inj_rel.json',
                minimal_doc(relationships=[{'type': "SUPPORTS]->(c) DETACH DELETE c //", 'from': 'E1', 'to': 'C1'}]),
            )
            self._assert_import_refused(bad_rel)

    def test_iq15_xss_payload_escaped_in_ui_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            doc = minimal_doc(
                evidence=[{'id': 'E1', 'title': '<img src=x onerror=alert(1)>', 'status': 'valid'}],
                claims=[{'id': 'C1', 'title': '<script>alert(2)</script>'}],
            )
            jf = write_json(t, 'xss.json', doc)
            db = t / 'xss.rl'
            proc = run_cli(db, 'import-json', str(jf))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(proc.stdout)
            rendered = run_ui_js_render(ui.PAGE, report)
            self.assertNotIn('<img', rendered['svgHtml'])
            self.assertNotIn('<img', rendered['evidenceHtml'])
            self.assertIn('&lt;img', rendered['evidenceHtml'])


class PostImportWebUiTest(unittest.TestCase):
    def _start_server(self, db: Path):
        srv = HTTPServer(('127.0.0.1', 0), ui.make_handler(db))
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv, port

    def _req(self, port: int, method: str, path: str, headers=None):
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
        try:
            conn.request(method, path, headers=headers or {})
            resp = conn.getresponse()
            return resp.status, resp.read().decode('utf-8')
        finally:
            conn.close()

    def test_iq16_post_import_live_ui_north_star_s1_persist_and_security(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'ns_ui.rl'
            proc = run_cli(db, 'import-json', str(NORTH_STAR_JSON))
            self.assertEqual(proc.returncode, 0, proc.stderr)

            srv1, port1 = self._start_server(db)
            try:
                st, html = self._req(port1, 'GET', '/', {'Host': f'127.0.0.1:{port1}'})
                self.assertEqual(st, 200)
                st, body = self._req(port1, 'GET', '/api/report', {'Host': f'127.0.0.1:{port1}'})
                self.assertEqual(st, 200)
                rep = json.loads(body)
                rendered = run_ui_js_render(html, rep)
                self.assertNotIn('Infinity', rendered['viewBox'] or '')
                self.assertEqual(rendered['svgHtml'].count('<rect '), 15)
                self.assertEqual(rendered['svgHtml'].count('marker-end="url(#arr)"'), 15)
                self.assertNotIn('…', rendered['svgHtml'], 'All North Star titles should render without truncation')

                # Security checks remain active on imported store
                self.assertEqual(self._req(port1, 'GET', '/', {'Host': f'evil.example:{port1}'})[0], 403)
                self.assertEqual(
                    self._req(port1, 'POST', '/api/withdraw/E5', {'Host': f'127.0.0.1:{port1}', 'Origin': 'http://evil.example'})[0],
                    403,
                )

                # Simulated S-1: withdraw E5
                st, body = self._req(
                    port1, 'POST', '/api/withdraw/E5',
                    {'Host': f'127.0.0.1:{port1}', 'Origin': f'http://127.0.0.1:{port1}'},
                )
                self.assertEqual(st, 200)
                w_data = json.loads(body)
                self.assertEqual(
                    {d['id']: d['impact'] for d in w_data['decisions']},
                    {'D1': 'direct', 'D2': 'downstream', 'D3': 'downstream', 'D4': 'downstream', 'D5': 'none'},
                )
            finally:
                srv1.shutdown()
                srv1.server_close()

            # Restart server and verify persistence, then restore E5
            srv2, port2 = self._start_server(db)
            try:
                st, body = self._req(port2, 'GET', '/api/report', {'Host': f'localhost:{port2}'})
                self.assertEqual(st, 200)
                self.assertEqual(
                    {d['id']: d['impact'] for d in json.loads(body)['decisions']},
                    {'D1': 'direct', 'D2': 'downstream', 'D3': 'downstream', 'D4': 'downstream', 'D5': 'none'},
                )
                st, body = self._req(
                    port2, 'POST', '/api/restore/E5',
                    {'Host': f'localhost:{port2}', 'Origin': f'http://localhost:{port2}'},
                )
                self.assertEqual(st, 200)
                self.assertEqual(json.loads(body)['impact_paths'], [])
            finally:
                srv2.shutdown()
                srv2.server_close()


class ImportEdgeCasesAcceptanceTest(unittest.TestCase):
    """Additional edge-case acceptance tests (Requirement #8).
    Some assertions are expected to fail on preliminary commit dda0744 while Claude fixes them."""

    def test_edge01_js_prototype_special_ids_render_safely(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            doc = minimal_doc(
                evidence=[{'id': '__proto__', 'title': 'Proto Ev', 'status': 'valid'}],
                claims=[{'id': 'constructor', 'title': 'Constructor Cl'}],
                decisions=[{'id': 'toString', 'title': 'ToString Dec'}],
                relationships=[
                    {'type': 'SUPPORTS', 'from': '__proto__', 'to': 'constructor'},
                    {'type': 'RELIES_ON', 'from': 'toString', 'to': 'constructor'},
                ],
            )
            jf = write_json(t, 'proto_ids.json', doc)
            db = t / 'proto.rl'
            proc = run_cli(db, 'import-json', str(jf))
            if proc.returncode != 0:
                # Safe rejection at import is acceptable.
                return
            report = json.loads(proc.stdout)
            rendered = run_ui_js_render(ui.PAGE, report)
            self.assertEqual(rendered['svgHtml'].count('<rect '), 3)
            self.assertEqual(rendered['svgHtml'].count('marker-end="url(#arr)"'), 2)

    def test_edge02_url_dot_segment_ids_usable_or_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            doc = minimal_doc(
                evidence=[
                    {'id': '.', 'title': 'Dot Ev', 'status': 'valid'},
                    {'id': '..', 'title': 'DotDot Ev', 'status': 'valid'},
                ],
                relationships=[
                    {'type': 'SUPPORTS', 'from': '.', 'to': 'C1'},
                    {'type': 'SUPPORTS', 'from': '..', 'to': 'C1'},
                    {'type': 'RELIES_ON', 'from': 'D1', 'to': 'C1'},
                ],
            )
            jf = write_json(t, 'dot_ids.json', doc)
            db = t / 'dots.rl'
            proc = run_cli(db, 'import-json', str(jf))
            self.assertNotEqual(proc.returncode, 0, 'Reserved dot-segment IDs "." and ".." must be refused')
            self.assertIn('reserved', proc.stderr.lower())
            self.assertIn("'.'", proc.stderr)
            self.assertIn("'..'", proc.stderr)
            self.assertFalse(db.exists(), 'Destination store must not be created for reserved dot IDs')
            self.assertEqual([p.name for p in t.iterdir()], ['dot_ids.json'], 'No staging directory may remain')

    def test_edge03_unicode_legitimate_and_control_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            # Legitimate CJK + emoji must import, withdraw, restore, and render cleanly
            ok_doc = minimal_doc(
                evidence=[{'id': '證據-1', 'title': '測試通過 ✅', 'status': 'valid'}],
                claims=[{'id': '主張-1', 'title': '中文與 Emoji 相容'}],
                decisions=[{'id': '決策-1', 'title': '驗證 Unicode'}],
                relationships=[
                    {'type': 'SUPPORTS', 'from': '證據-1', 'to': '主張-1'},
                    {'type': 'RELIES_ON', 'from': '決策-1', 'to': '主張-1'},
                ],
            )
            db = t / 'unicode.rl'
            proc = run_cli(db, 'import-json', str(write_json(t, 'uni_ok.json', ok_doc)))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            w_rep = json.loads(run_cli(db, 'withdraw', '證據-1').stdout)
            self.assertEqual(w_rep['decisions'][0]['impact'], 'direct')
            rendered = run_ui_js_render(ui.PAGE, w_rep)
            self.assertIn('證據-1', rendered['svgHtml'])

            # C1 control (\x85, Unicode Cc) must be rejected without creating a store
            bad_doc = minimal_doc(
                evidence=[{'id': 'E\x851', 'title': 'Unsafe Unicode Cc', 'status': 'valid'}],
                relationships=[],
            )
            bad_db = t / 'c1_ctrl.rl'
            bad_proc = run_cli(bad_db, 'import-json', str(write_json(t, 'c1_ctrl.json', bad_doc)))
            self.assertNotEqual(bad_proc.returncode, 0, 'c1_ctrl control character (Cc) must be rejected')
            self.assertFalse(bad_db.exists(), 'Rejected C1 control import must not create a store')

    @unittest.expectedFailure
    def test_edge03_bidi_override_known_limitation(self):
        """Owner-accepted known limitation: Unicode Cf BiDi override (U+202E) is not rejected by Cc-only filter."""
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            bad_doc = minimal_doc(
                evidence=[{'id': 'E\u202e1', 'title': 'Unsafe BiDi Unicode', 'status': 'valid'}],
                relationships=[],
            )
            bad_proc = run_cli(t / 'bidi.rl', 'import-json', str(write_json(t, 'bidi.json', bad_doc)))
            self.assertNotEqual(bad_proc.returncode, 0, 'BiDi override (U+202E, category Cf) should be rejected')

    def test_edge04_filesystem_errors_handled_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            # Directory passed as json_file must not print raw Python Traceback
            proc_dir = run_cli(t / 'out1.rl', 'import-json', str(t))
            self.assertNotEqual(proc_dir.returncode, 0)
            self.assertNotIn('Traceback (most recent call last)', proc_dir.stderr)

            # Parent path is a regular file must not print raw Python Traceback
            blocking_file = t / 'not_a_dir'
            blocking_file.write_text('x', encoding='utf-8')
            proc_parent = run_cli(blocking_file / 'out2.rl', 'import-json', str(NORTH_STAR_JSON))
            self.assertNotEqual(proc_parent.returncode, 0)
            self.assertNotIn('Traceback (most recent call last)', proc_parent.stderr)

    def test_edge05_post_publish_report_failure_messaging(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            db = t / 'pub.rl'
            stderr_buf = io.StringIO()
            with mock.patch.object(app, 'report', side_effect=RuntimeError('simulated post-publish read error')):
                with mock.patch.object(sys, 'argv', ['app.py', '--db', str(db), 'import-json', str(NORTH_STAR_JSON)]):
                    with contextlib.redirect_stderr(stderr_buf):
                        with self.assertRaises(SystemExit) as ctx:
                            app.main()
            self.assertEqual(ctx.exception.code, 3)
            err = stderr_buf.getvalue()
            self.assertIn('import succeeded', err.lower())
            self.assertIn('was created', err.lower())
            self.assertIn('follow-up report failed', err.lower())
            self.assertIn('RuntimeError', err)
            self.assertTrue(db.exists(), 'Published store should remain intact')
            with relate.connect(str(db), read_only=True) as conn:
                rep = app.report(conn)
            self.assertEqual(len(rep['evidence']), 6)
            self.assertEqual(len(rep['claims']), 4)
            self.assertEqual(len(rep['decisions']), 5)
            self.assertEqual(len(rep['edges']), 15)


if __name__ == '__main__':
    unittest.main()
