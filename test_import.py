import copy
import hashlib
import http.client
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
import graph_import
from app import report, set_status
from graph_import import GraphImportError, import_graph
from test_app import render_page
from ui import handle, make_handler
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
EXAMPLE = ROOT / 'examples' / 'custom.json'
COMMITTED_DB = ROOT / 'data' / 'decisions.rl'
INJECTION = "x'}) MATCH (n) DETACH DELETE n //"

MINIMAL = {
    'schema': 'decisiontrace.graph',
    'version': 1,
    'evidence': [{'id': 'E1', 'title': 'Test passed', 'status': 'valid'}],
    'claims': [{'id': 'C1', 'title': 'Feature works'}],
    'decisions': [{'id': 'D1', 'title': 'Ship feature'}, {'id': 'D2', 'title': 'Announce feature'}],
    'relationships': [{'type': 'SUPPORTS', 'from': 'E1', 'to': 'C1'},
                      {'type': 'RELIES_ON', 'from': 'D1', 'to': 'C1'},
                      {'type': 'DEPENDS_ON', 'from': 'D2', 'to': 'D1'}],
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run_app(*args):
    return subprocess.run([sys.executable, str(ROOT / 'app.py'), *args], capture_output=True, text=True)


class ImportTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.dest = self.tmp / 'stores' / 'graph.rl'

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, doc, name='graph.json'):
        path = self.tmp / name
        path.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding='utf-8')
        return path

    def doc(self, **changes):
        doc = copy.deepcopy(MINIMAL)
        doc.update(changes)
        return doc

    def assert_nothing_published(self):
        self.assertFalse(os.path.lexists(self.dest), 'a failed import must not leave a destination store')
        if self.dest.parent.exists():
            self.assertEqual(list(self.dest.parent.iterdir()), [], 'staging files must be removed')

    def assert_refused(self, doc, *fragments):
        with self.assertRaises(GraphImportError) as ctx:
            import_graph(self.write(doc), self.dest)
        message = str(ctx.exception)
        for fragment in fragments:
            self.assertIn(fragment, message)
        self.assert_nothing_published()
        return ctx.exception


class SuccessfulImportTest(ImportTestCase):
    def test_example_round_trip_and_persistence(self):
        self.assertEqual(import_graph(EXAMPLE, self.dest), {'nodes': 13, 'relationships': 12})
        self.assertEqual(sorted(p.name for p in self.dest.parent.iterdir()), ['graph.rl'])
        source = json.loads(EXAMPLE.read_text(encoding='utf-8'))
        # Reopen in a new process: everything in the JSON is in the store, nothing else.
        proc = run_app('--db', str(self.dest), 'report')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data['evidence'], sorted(source['evidence'], key=lambda n: n['id']))
        self.assertEqual(data['claims'], sorted(source['claims'], key=lambda n: n['id']))
        self.assertEqual([{'id': d['id'], 'title': d['title']} for d in data['decisions']],
                         sorted(source['decisions'], key=lambda n: n['id']))
        self.assertEqual(sorted((e['relation'], e['source'], e['target']) for e in data['edges']),
                         sorted((r['type'], r['from'], r['to']) for r in source['relationships']))
        # Impact analysis works on the imported graph and the withdrawal persists.
        self.assertEqual(run_app('--db', str(self.dest), 'withdraw', 'EV-LOAD').returncode, 0)
        with relate.connect(str(self.dest), read_only=True) as conn:
            result = report(conn)
        self.assertEqual({d['id']: d['impact'] for d in result['decisions']},
                         {'DEC-INFRA': 'direct', 'DEC-BETA': 'downstream', 'DEC-MKT': 'downstream',
                          'DEC-GA': 'downstream', 'DEC-FLOW': 'none', 'DEC-PAY': 'none'})

    def test_cli_import_json(self):
        proc = run_app('--db', str(self.dest), 'import-json', str(EXAMPLE))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(json.loads(proc.stdout)['edges']), 12)
        proc = run_app('--db', str(self.dest), 'import-json', str(EXAMPLE))
        self.assertEqual(proc.returncode, 1)
        self.assertIn('already exists; refusing to overwrite', proc.stderr)

    def test_conservative_flag_with_two_supporting_evidence(self):
        import_graph(EXAMPLE, self.dest)
        with relate.connect(str(self.dest)) as conn:
            set_status(conn, 'EV-USAB', 'withdrawn')
            self.assertEqual(next(d['impact'] for d in report(conn)['decisions'] if d['id'] == 'DEC-FLOW'), 'direct')

    def test_unicode_and_empty_collections(self):
        doc = self.doc(evidence=[], relationships=[{'type': 'RELIES_ON', 'from': 'D1', 'to': 'C1'}],
                       claims=[{'id': 'C1', 'title': '可離線使用 ✓'}], decisions=[{'id': 'D1', 'title': 'Décision'}])
        self.assertEqual(import_graph(self.write(doc), self.dest), {'nodes': 2, 'relationships': 1})
        with relate.connect(str(self.dest), read_only=True) as conn:
            self.assertEqual(report(conn)['claims'], [{'id': 'C1', 'title': '可離線使用 ✓'}])


class MalformedInputTest(ImportTestCase):
    def test_malformed_json(self):
        self.assert_refused('{"schema": "decisiontrace.graph",\n  "version": 1,', 'malformed JSON at line 2')

    def test_duplicate_keys_nan_and_non_object(self):
        self.assert_refused('{"schema": "a", "schema": "decisiontrace.graph"}', "duplicate key 'schema'")
        self.assert_refused(json.dumps(MINIMAL).replace('"version": 1', '"version": NaN'), 'NaN is not valid JSON')
        self.assert_refused('[]', 'must be a JSON object')

    def test_not_utf8_and_missing_file(self):
        path = self.tmp / 'latin1.json'
        path.write_bytes(json.dumps(MINIMAL).replace('Test passed', 'Test passé').encode('latin-1'))
        with self.assertRaises(GraphImportError) as ctx:
            import_graph(path, self.dest)
        self.assertIn('not valid UTF-8', str(ctx.exception))
        with self.assertRaises(GraphImportError) as ctx:
            import_graph(self.tmp / 'nope.json', self.dest)
        self.assertIn('cannot read', str(ctx.exception))
        self.assert_nothing_published()

    def test_oversized_file(self):
        with mock.patch.object(graph_import, 'MAX_FILE_BYTES', 50):
            self.assert_refused(MINIMAL, 'the limit is 50')

    def test_schema_version_and_fields(self):
        self.assert_refused(self.doc(schema='other'), "schema must be 'decisiontrace.graph'")
        self.assert_refused(self.doc(version=True), 'version must be the integer 1')
        self.assert_refused(self.doc(version='1'), 'version must be the integer 1')
        self.assert_refused(self.doc(version=2), 'version must be the integer 1')
        self.assert_refused(self.doc(extra=1), "unknown top-level field 'extra'")
        doc = self.doc()
        del doc['claims']
        self.assert_refused(doc, 'claims is required and must be an array')
        self.assert_refused(self.doc(evidence=[], claims=[], decisions=[], relationships=[]), 'has no evidence')

    def test_required_fields_and_types(self):
        error = self.assert_refused(
            self.doc(evidence=[{'title': 'no id', 'status': 'valid'}, {'id': 7, 'title': 'x', 'status': 'valid'},
                               {'id': ' ', 'title': 'x', 'status': 'valid'}, {'id': 'E4', 'status': 'valid'},
                               {'id': 'E5', 'title': 'x', 'status': 'valid', 'owner': 'me'}, 'E6',
                               {'id': 'E7', 'title': 'line\nbreak', 'status': 'valid'}],
                     relationships=[]),
            'evidence[0].id is required', 'evidence[1].id must be a string, got int', 'evidence[2].id must not be empty',
            'evidence[3].title is required', "evidence[4] has unknown field 'owner'", 'evidence[5] must be an object',
            'evidence[6].title must not contain control characters')
        self.assertGreaterEqual(len(error.errors), 7, 'all problems are reported in one pass')


class ValidationRulesTest(ImportTestCase):
    def test_duplicate_ids_within_and_across_kinds(self):
        self.assert_refused(self.doc(decisions=[{'id': 'D1', 'title': 'a'}, {'id': 'D1', 'title': 'b'}],
                                     relationships=[]), "decisions[1].id 'D1' is already used by a Decision")
        self.assert_refused(self.doc(claims=[{'id': 'E1', 'title': 'clash'}], relationships=[]),
                            "claims[0].id 'E1' is already used by an Evidence")

    def test_invalid_evidence_status(self):
        for status in ('Withdrawn', 'retracted', None, True, ['valid']):
            self.assert_refused(self.doc(evidence=[{'id': 'E1', 'title': 't', 'status': status}]),
                                'evidence[0].status must be one of valid, withdrawn')
        doc = self.doc(evidence=[{'id': 'E1', 'title': 't'}])
        self.assert_refused(doc, 'evidence[0].status is required')

    def test_invalid_relationship_types_and_directions(self):
        cases = [
            ({'type': 'supports', 'from': 'E1', 'to': 'C1'}, "type must be one of SUPPORTS, RELIES_ON, DEPENDS_ON, got 'supports'"),
            ({'type': ['SUPPORTS'], 'from': 'E1', 'to': 'C1'}, 'type must be one of'),
            ({'type': 'SUPPORTS', 'from': 'C1', 'to': 'E1'}, 'SUPPORTS must go from an Evidence to a Claim'),
            ({'type': 'SUPPORTS', 'from': 'E1', 'to': 'D1'}, 'SUPPORTS must go from an Evidence to a Claim'),
            ({'type': 'RELIES_ON', 'from': 'E1', 'to': 'C1'}, 'RELIES_ON must go from a Decision to a Claim'),
            ({'type': 'RELIES_ON', 'from': 'D1', 'to': 'D2'}, 'RELIES_ON must go from a Decision to a Claim'),
            ({'type': 'DEPENDS_ON', 'from': 'D1', 'to': 'C1'}, 'DEPENDS_ON must go from a Decision to a Decision'),
            ({'type': 'DEPENDS_ON', 'from': 'D1', 'to': 'D1'}, "decision 'D1' cannot depend on itself"),
            ({'type': 'SUPPORTS', 'from': 'E1'}, 'relationships[3].to is required'),
            ({'type': 'SUPPORTS', 'from': 'E1', 'to': 'C1', 'weight': 2}, "unknown field 'weight'"),
            ({'type': 'SUPPORTS', 'from': 1, 'to': 'C1'}, 'from must be a string node ID'),
        ]
        for rel, fragment in cases:
            with self.subTest(rel=rel):
                self.assert_refused(self.doc(relationships=MINIMAL['relationships'] + [rel]), fragment)

    def test_duplicate_relationship(self):
        self.assert_refused(self.doc(relationships=MINIMAL['relationships'] + [{'type': 'RELIES_ON', 'from': 'D1', 'to': 'C1'}]),
                            "relationships[3] duplicates relationships[1] (RELIES_ON 'D1' -> 'C1')")

    def test_missing_references(self):
        self.assert_refused(self.doc(relationships=[{'type': 'SUPPORTS', 'from': 'E404', 'to': 'C1'},
                                                    {'type': 'DEPENDS_ON', 'from': 'D2', 'to': 'D404'}]),
                            "relationships[0].from references unknown node 'E404'",
                            "relationships[1].to references unknown node 'D404'")


class InjectionResistanceTest(ImportTestCase):
    def test_cypher_payloads_are_stored_verbatim(self):
        evil_title = "t'}) WITH 1 AS x MATCH (n) SET n.status = 'withdrawn' //"
        doc = self.doc(evidence=[{'id': INJECTION, 'title': evil_title, 'status': 'valid'}],
                       claims=[{'id': 'C1`) DETACH DELETE n //', 'title': '$rows'}],
                       relationships=[{'type': 'SUPPORTS', 'from': INJECTION, 'to': 'C1`) DETACH DELETE n //'},
                                      {'type': 'RELIES_ON', 'from': 'D1', 'to': 'C1`) DETACH DELETE n //'},
                                      {'type': 'DEPENDS_ON', 'from': 'D2', 'to': 'D1'}])
        self.assertEqual(import_graph(self.write(doc), self.dest), {'nodes': 4, 'relationships': 3})
        with relate.connect(str(self.dest), read_only=True) as conn:
            data = report(conn)
        self.assertEqual(data['evidence'], [{'id': INJECTION, 'title': evil_title, 'status': 'valid'}])
        self.assertEqual(data['claims'], [{'id': 'C1`) DETACH DELETE n //', 'title': '$rows'}])
        self.assertEqual(len(data['edges']), 3)

    def test_label_and_type_injection_rejected(self):
        self.assert_refused(self.doc(relationships=[{'type': 'SUPPORTS]->(b) DETACH DELETE b //', 'from': 'E1', 'to': 'C1'}]),
                            'type must be one of SUPPORTS, RELIES_ON, DEPENDS_ON')
        self.assert_refused({**self.doc(), 'Evidence) DETACH DELETE (n': []}, 'unknown top-level field')
        self.assert_refused(self.doc(evidence=[{'id': 'E1', 'title': 't', 'status': 'valid', 'label': 'Admin'}]),
                            "unknown field 'label'")

    def test_statements_are_fixed_strings(self):
        """No statement is formatted with input: every value reaches Relate through $rows."""
        seen = []
        real_connect = relate.connect

        class Spy:
            def __init__(self, conn):
                self.conn = conn

            def __getattr__(self, name):
                return getattr(self.conn, name)

            def __setattr__(self, name, value):
                if name == 'conn':
                    object.__setattr__(self, name, value)
                else:
                    setattr(self.conn, name, value)

            def __enter__(self):
                self.conn.__enter__()
                return self

            def __exit__(self, *exc):
                return self.conn.__exit__(*exc)

            def execute(self, query, params=None):
                seen.append(query)
                return self.conn.execute(query, params)

        doc = self.doc(evidence=[{'id': INJECTION, 'title': INJECTION, 'status': 'valid'}],
                       relationships=[{'type': 'SUPPORTS', 'from': INJECTION, 'to': 'C1'}])
        with mock.patch.object(relate, 'connect', lambda *a, **k: Spy(real_connect(*a, **k))):
            import_graph(self.write(doc), self.dest)
        allowed = (set(graph_import.CREATE_NODES.values()) | set(graph_import.CREATE_RELATIONSHIPS.values())
                   | {graph_import.VERIFY_NODES, graph_import.VERIFY_RELATIONSHIPS})
        self.assertTrue(seen)
        self.assertTrue(set(seen) <= allowed, set(seen) - allowed)


class DestinationProtectionTest(ImportTestCase):
    def test_existing_store_is_not_overwritten(self):
        shutil.copy2(COMMITTED_DB, self.tmp / 'existing.rl')
        before = sha(self.tmp / 'existing.rl')
        with self.assertRaises(GraphImportError) as ctx:
            import_graph(EXAMPLE, self.tmp / 'existing.rl')
        self.assertIn('already exists; refusing to overwrite', str(ctx.exception))
        self.assertEqual(sha(self.tmp / 'existing.rl'), before)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ['existing.rl'])

    def test_any_existing_path_is_refused(self):
        self.dest.parent.mkdir(parents=True)
        os.symlink(self.tmp / 'nowhere.rl', self.dest)  # dangling symlink
        with self.assertRaises(GraphImportError):
            import_graph(EXAMPLE, self.dest)
        self.assertTrue(self.dest.is_symlink())
        self.assertFalse((self.tmp / 'nowhere.rl').exists())

    def test_destination_created_during_import_is_not_replaced(self):
        def racing_verify(conn, nodes, relationships):
            self.dest.write_text('someone else got here first')

        with mock.patch.object(graph_import, '_verify', racing_verify):
            with self.assertRaises(GraphImportError) as ctx:
                import_graph(EXAMPLE, self.dest)
        self.assertIn('already exists', str(ctx.exception))
        self.assertEqual(self.dest.read_text(), 'someone else got here first')
        self.assertEqual(sorted(p.name for p in self.dest.parent.iterdir()), ['graph.rl'])

    def test_committed_demo_store_cannot_be_replaced(self):
        before = sha(COMMITTED_DB)
        proc = run_app('import-json', str(EXAMPLE))  # no --db: targets data/decisions.rl
        self.assertEqual(proc.returncode, 1)
        self.assertIn('already exists; refusing to overwrite', proc.stderr)
        self.assertEqual(sha(COMMITTED_DB), before)
        self.assertEqual(sorted(p.name for p in COMMITTED_DB.parent.iterdir()), ['decisions.rl'])


class FailureCleanupTest(ImportTestCase):
    def test_validation_failure_writes_nothing(self):
        self.assert_refused(self.doc(version=9), 'version')
        self.assertFalse(self.dest.parent.exists(), 'nothing is created before validation passes')

    def test_relate_error_during_write_leaves_no_store(self):
        broken = dict(graph_import.CREATE_RELATIONSHIPS, SUPPORTS='THIS IS NOT CYPHER')
        with mock.patch.object(graph_import, 'CREATE_RELATIONSHIPS', broken):
            with self.assertRaises(relate.ProgrammingError):
                import_graph(EXAMPLE, self.dest)
        self.assert_nothing_published()

    def test_verification_failure_leaves_no_store(self):
        # A statement that silently creates nothing (wrong label) must be caught by verification.
        broken = dict(graph_import.CREATE_RELATIONSHIPS,
                      DEPENDS_ON='UNWIND $rows AS r MATCH (a:Decision {id: r.source}), (b:Claim {id: r.target}) '
                                 'CREATE (a)-[:DEPENDS_ON]->(b)')
        with mock.patch.object(graph_import, 'CREATE_RELATIONSHIPS', broken):
            with self.assertRaises(GraphImportError) as ctx:
                import_graph(EXAMPLE, self.dest)
        self.assertIn('verification failed: expected 12 relationships, store has 7', str(ctx.exception))
        self.assert_nothing_published()

    def test_cli_failure_message(self):
        proc = run_app('--db', str(self.dest), 'import-json', str(self.write('{')))
        self.assertEqual(proc.returncode, 1)
        self.assertIn('Import refused; nothing was written to', proc.stderr)
        self.assertIn('malformed JSON at line 1', proc.stderr)
        self.assertFalse(os.path.lexists(self.dest))


class ImportedGraphUiTest(ImportTestCase):
    def test_api_operates_on_imported_graph(self):
        doc = self.doc(evidence=[{'id': 'EV 1/α', 'title': 'Spaced, slashed, unicode', 'status': 'valid'}],
                       relationships=[{'type': 'SUPPORTS', 'from': 'EV 1/α', 'to': 'C1'}] + MINIMAL['relationships'][1:])
        import_graph(self.write(doc), self.dest)
        status, data = handle(self.dest, 'GET', '/api/report')
        self.assertEqual((status, len(data['edges'])), (200, 3))
        status, data = handle(self.dest, 'POST', '/api/withdraw/' + quote('EV 1/α', safe=''))
        self.assertEqual(status, 200)
        self.assertEqual({d['id']: d['impact'] for d in data['decisions']}, {'D1': 'direct', 'D2': 'downstream'})

    def test_live_server_security_on_imported_graph(self):
        import_graph(EXAMPLE, self.dest)
        server = HTTPServer(('127.0.0.1', 0), make_handler(self.dest))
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
            before = sha(self.dest)
            self.assertEqual(request('GET', '/api/report', {'Host': f'evil.example:{port}'})[0], 403)
            self.assertEqual(request('POST', '/api/withdraw/EV-LOAD', {'Host': f'evil.example:{port}',
                                                                      'Origin': f'http://evil.example:{port}'})[0], 403)
            self.assertEqual(request('POST', '/api/withdraw/EV-LOAD', {'Origin': 'null'})[0], 403)
            self.assertEqual(sha(self.dest), before)
            status, body = request('POST', '/api/withdraw/EV-LOAD', {'Origin': f'http://localhost:{port}'})
            self.assertEqual(status, 200)
            self.assertEqual(next(d['impact'] for d in json.loads(body)['decisions'] if d['id'] == 'DEC-GA'), 'downstream')
        finally:
            server.shutdown()
            server.server_close()

    @unittest.skipUnless(shutil.which('node'), 'node not installed; JS render tests need Node.js')
    def test_page_renders_imported_graph(self):
        import_graph(EXAMPLE, self.dest)
        with relate.connect(str(self.dest)) as conn:
            set_status(conn, 'EV-LOAD', 'withdrawn')
            out = render_page(report(conn))
        self.assertEqual(out['viewBox'], '0 0 960 560')
        self.assertEqual(out['svg'].count('<rect '), 13)
        self.assertEqual(out['svg'].count('marker-end="url(#arr)"'), 12)
        self.assertNotIn('untitled', out['svg'])
        self.assertIn('review: direct', out['decisions'])


if __name__ == '__main__':
    unittest.main()
