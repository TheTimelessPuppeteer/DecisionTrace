"""Import a user-supplied decision graph (JSON, schema decisiontrace.graph v1) into a new Relate store.

The whole document is validated before anything is written. The graph is written to a temporary
store next to the destination, reopened read-only and verified, and only then published with an
atomic hard link that refuses to replace an existing file. Any failure removes the temporary store.
"""
import json
import os
import shutil
import tempfile
import unicodedata
from pathlib import Path

SCHEMA = 'decisiontrace.graph'
VERSION = 1
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_NODES = 10_000
MAX_RELATIONSHIPS = 50_000
MAX_ID_LENGTH = 200
MAX_TITLE_LENGTH = 500
MAX_REPORTED_ERRORS = 50
# Browsers rewrite '.' and '..' URL path segments (even as %2E), so the UI could never address these IDs.
RESERVED_IDS = ('.', '..')
STATUSES = ('valid', 'withdrawn')

# Node collections: JSON key -> (Relate label, allowed fields). Labels are fixed here, never read from input.
NODE_KINDS = {
    'evidence': ('Evidence', ('id', 'title', 'status')),
    'claims': ('Claim', ('id', 'title')),
    'decisions': ('Decision', ('id', 'title')),
}
# Allowed relationship types and directions: type -> (source label, target label).
RELATIONSHIPS = {
    'SUPPORTS': ('Evidence', 'Claim'),
    'RELIES_ON': ('Decision', 'Claim'),
    'DEPENDS_ON': ('Decision', 'Decision'),
}
TOP_LEVEL_KEYS = ('schema', 'version', 'description', 'evidence', 'claims', 'decisions', 'relationships')

# Fixed, fully parameterized statements; untrusted values only ever travel in $rows.
CREATE_NODES = {
    'Evidence': 'UNWIND $rows AS r CREATE (:Evidence {id: r.id, title: r.title, status: r.status})',
    'Claim': 'UNWIND $rows AS r CREATE (:Claim {id: r.id, title: r.title})',
    'Decision': 'UNWIND $rows AS r CREATE (:Decision {id: r.id, title: r.title})',
}
CREATE_RELATIONSHIPS = {
    'SUPPORTS': 'UNWIND $rows AS r MATCH (a:Evidence {id: r.source}), (b:Claim {id: r.target}) CREATE (a)-[:SUPPORTS]->(b)',
    'RELIES_ON': 'UNWIND $rows AS r MATCH (a:Decision {id: r.source}), (b:Claim {id: r.target}) CREATE (a)-[:RELIES_ON]->(b)',
    'DEPENDS_ON': 'UNWIND $rows AS r MATCH (a:Decision {id: r.source}), (b:Decision {id: r.target}) CREATE (a)-[:DEPENDS_ON]->(b)',
}
VERIFY_NODES = 'MATCH (n) RETURN labels(n) AS labels, n.id AS id, n.title AS title, n.status AS status'
VERIFY_RELATIONSHIPS = 'MATCH (a)-[r]->(b) RETURN type(r) AS type, a.id AS source, b.id AS target'


def _a(label):
    return f'an {label}' if label[0] in 'AEIOU' else f'a {label}'


class GraphImportError(ValueError):
    """Raised when an import is refused; `errors` lists every problem found."""

    def __init__(self, errors):
        self.errors = list(errors)
        shown = self.errors[:MAX_REPORTED_ERRORS]
        more = len(self.errors) - len(shown)
        super().__init__('\n'.join(shown + ([f'... and {more} more'] if more > 0 else [])))


def _reject_constant(name):
    raise ValueError(f'{name} is not valid JSON')


def _no_duplicate_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f'duplicate key {key!r} in a JSON object')
        obj[key] = value
    return obj


def load_document(path):
    """Read and parse the JSON file strictly (UTF-8, size-capped, no duplicate keys, no NaN/Infinity)."""
    path = Path(path)
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise GraphImportError([f'cannot read {path}: {exc.strerror or exc}']) from None
    if size > MAX_FILE_BYTES:
        raise GraphImportError([f'{path} is {size} bytes; the limit is {MAX_FILE_BYTES}'])
    try:
        text = path.read_text(encoding='utf-8')
    except UnicodeDecodeError as exc:
        raise GraphImportError([f'{path} is not valid UTF-8: {exc.reason} at byte {exc.start}']) from None
    except OSError as exc:
        raise GraphImportError([f'cannot read {path}: {exc.strerror or exc}']) from None
    if text.startswith('\ufeff'):
        raise GraphImportError([f'{path} starts with a byte-order mark; save it as UTF-8 without a BOM'])
    try:
        return json.loads(text, object_pairs_hook=_no_duplicate_keys, parse_constant=_reject_constant)
    except json.JSONDecodeError as exc:
        raise GraphImportError([f'malformed JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}']) from None
    except ValueError as exc:
        raise GraphImportError([f'malformed JSON: {exc}']) from None


def _check_text(value, where, max_length, errors):
    if not isinstance(value, str):
        errors.append(f'{where} must be a string, got {type(value).__name__}')
    elif not value.strip():
        errors.append(f'{where} must not be empty')
    elif len(value) > max_length:
        errors.append(f'{where} is {len(value)} characters; the limit is {max_length}')
    elif any(unicodedata.category(ch) == 'Cs' for ch in value):
        errors.append(f'{where} contains an unpaired surrogate (\\ud800-\\udfff), which is not valid Unicode')
    elif any(unicodedata.category(ch) == 'Cc' for ch in value):
        errors.append(f'{where} must not contain control characters')
    else:
        return True
    return False


def validate(doc):
    """Validate a parsed document. Returns (nodes_by_label, relationships_by_type) or raises GraphImportError.

    nodes_by_label: {'Evidence': [{'id', 'title', 'status'}], 'Claim': [...], 'Decision': [...]}
    relationships_by_type: {'SUPPORTS': [{'source', 'target'}], ...}
    """
    errors = []
    if not isinstance(doc, dict):
        raise GraphImportError([f'the document must be a JSON object, got {type(doc).__name__}'])
    for key in doc:
        if key not in TOP_LEVEL_KEYS:
            errors.append(f'unknown top-level field {key!r} (allowed: {", ".join(TOP_LEVEL_KEYS)})')
    if doc.get('schema') != SCHEMA:
        errors.append(f'schema must be {SCHEMA!r}, got {doc.get("schema")!r}')
    version = doc.get('version')
    if type(version) is not int or version != VERSION:
        errors.append(f'version must be the integer {VERSION}, got {version!r}')
    if 'description' in doc and not isinstance(doc['description'], str):
        errors.append('description must be a string')

    nodes = {label: [] for label, _ in NODE_KINDS.values()}
    label_of = {}
    for key, (label, fields) in NODE_KINDS.items():
        items = doc.get(key)
        if not isinstance(items, list):
            errors.append(f'{key} is required and must be an array')
            continue
        for i, item in enumerate(items):
            where = f'{key}[{i}]'
            if not isinstance(item, dict):
                errors.append(f'{where} must be an object')
                continue
            for field in item:
                if field not in fields:
                    errors.append(f'{where} has unknown field {field!r} (allowed: {", ".join(fields)})')
            missing = [f for f in fields if f not in item]
            for field in missing:
                errors.append(f'{where}.{field} is required')
            node_id = item.get('id')
            id_ok = 'id' not in missing and _check_text(node_id, f'{where}.id', MAX_ID_LENGTH, errors)
            if 'title' not in missing:
                _check_text(item['title'], f'{where}.title', MAX_TITLE_LENGTH, errors)
            if label == 'Evidence' and 'status' not in missing and item['status'] not in STATUSES:
                errors.append(f'{where}.status must be one of {", ".join(STATUSES)}, got {item["status"]!r}')
            if id_ok and node_id in RESERVED_IDS:
                errors.append(f'{where}.id {node_id!r} is reserved: browsers rewrite "." and ".." in URLs, '
                              'so the UI could not address it')
            if id_ok:
                if node_id in label_of:
                    errors.append(f'{where}.id {node_id!r} is already used by {_a(label_of[node_id])}; '
                                  'node IDs must be unique across evidence, claims and decisions')
                else:
                    label_of[node_id] = label
            nodes[label].append({f: item.get(f) for f in fields})

    total_nodes = sum(len(v) for v in nodes.values())
    if total_nodes == 0 and not errors:
        errors.append('the graph has no evidence, claims or decisions')
    if total_nodes > MAX_NODES:
        errors.append(f'the graph has {total_nodes} nodes; the limit is {MAX_NODES}')

    relationships = {rel_type: [] for rel_type in RELATIONSHIPS}
    items = doc.get('relationships')
    if not isinstance(items, list):
        errors.append('relationships is required and must be an array')
        items = []
    if len(items) > MAX_RELATIONSHIPS:
        errors.append(f'the graph has {len(items)} relationships; the limit is {MAX_RELATIONSHIPS}')
        items = []
    seen = {}
    for i, item in enumerate(items):
        where = f'relationships[{i}]'
        if not isinstance(item, dict):
            errors.append(f'{where} must be an object')
            continue
        for field in item:
            if field not in ('type', 'from', 'to'):
                errors.append(f'{where} has unknown field {field!r} (allowed: type, from, to)')
        rel_type, source, target = item.get('type'), item.get('from'), item.get('to')
        problems = len(errors)
        if not isinstance(rel_type, str) or rel_type not in RELATIONSHIPS:
            errors.append(f'{where}.type must be one of {", ".join(RELATIONSHIPS)}, got {rel_type!r}')
        for field, value in (('from', source), ('to', target)):
            if field not in item:
                errors.append(f'{where}.{field} is required')
            elif not isinstance(value, str):
                errors.append(f'{where}.{field} must be a string node ID, got {type(value).__name__}')
            elif value not in label_of:
                errors.append(f'{where}.{field} references unknown node {value!r}')
        if len(errors) > problems:
            continue
        want_source, want_target = RELATIONSHIPS[rel_type]
        if (label_of[source], label_of[target]) != (want_source, want_target):
            errors.append(f'{where}: {rel_type} must go from {_a(want_source)} to {_a(want_target)}, '
                          f'got {label_of[source]} {source!r} -> {label_of[target]} {target!r}')
            continue
        if rel_type == 'DEPENDS_ON' and source == target:
            errors.append(f'{where}: decision {source!r} cannot depend on itself')
            continue
        key = (rel_type, source, target)
        if key in seen:
            errors.append(f'{where} duplicates relationships[{seen[key]}] ({rel_type} {source!r} -> {target!r})')
            continue
        seen[key] = i
        relationships[rel_type].append({'source': source, 'target': target})

    if errors:
        raise GraphImportError(errors)
    return nodes, relationships


def _write(conn, nodes, relationships):
    conn.autocommit = False
    for label, rows in nodes.items():
        if rows:
            conn.execute(CREATE_NODES[label], {'rows': rows})
    for rel_type, rows in relationships.items():
        if rows:
            conn.execute(CREATE_RELATIONSHIPS[rel_type], {'rows': rows})
    conn.commit()


def _verify(conn, nodes, relationships):
    """Compare the written store with the validated input, node by node and edge by edge."""
    expected_nodes = sorted(((label,), n['id'], n['title'], n.get('status')) for label, rows in nodes.items() for n in rows)
    actual_nodes = sorted((tuple(r['labels']), r['id'], r['title'], r['status']) for r in conn.execute(VERIFY_NODES))
    expected_rels = sorted((t, r['source'], r['target']) for t, rows in relationships.items() for r in rows)
    actual_rels = sorted((r['type'], r['source'], r['target']) for r in conn.execute(VERIFY_RELATIONSHIPS))
    problems = []
    if actual_nodes != expected_nodes:
        problems.append(f'verification failed: expected {len(expected_nodes)} nodes, store has {len(actual_nodes)} '
                        'or their properties differ')
    if actual_rels != expected_rels:
        problems.append(f'verification failed: expected {len(expected_rels)} relationships, '
                        f'store has {len(actual_rels)} or they differ')
    if problems:
        raise GraphImportError(problems)


def import_graph(json_path, dest):
    """Validate json_path and publish it as a new Relate store at dest. Returns {'nodes': n, 'relationships': m}.

    Refuses to overwrite dest. On any failure nothing is left at dest and the temporary store is removed.
    Raises GraphImportError for refused input or an existing dest, relate.Error or OSError if writing or
    publishing fails; all of these happen before dest exists.
    """
    import relate
    dest = Path(dest)
    nodes, relationships = validate(load_document(json_path))
    if os.path.lexists(dest):
        raise GraphImportError([f'{dest} already exists; refusing to overwrite it. Choose a new --db path.'])
    dest.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix='.decisiontrace-import-', dir=dest.parent))
    try:
        tmp_db = staging / 'graph.rl'
        with relate.connect(str(tmp_db)) as conn:
            _write(conn, nodes, relationships)
        with relate.connect(str(tmp_db), read_only=True) as conn:
            _verify(conn, nodes, relationships)
        try:
            # A hard link publishes atomically and, unlike rename, fails if dest appeared meanwhile.
            os.link(tmp_db, dest)
        except FileExistsError:
            raise GraphImportError([f'{dest} already exists; refusing to overwrite it. Choose a new --db path.']) from None
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return {'nodes': sum(len(v) for v in nodes.values()),
            'relationships': sum(len(v) for v in relationships.values())}
