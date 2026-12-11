"""DecisionTrace: graph-backed decision impact prototype."""
import argparse
import json
import sys
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent / 'data' / 'decisions.rl'
# Synthetic demonstration. No claims about actual users or products.
SEED = """
CREATE (e1:Evidence {id:'E1', title:'Offline storage test passed', status:'valid'}),
(e2:Evidence {id:'E2', title:'Target device storage assumption', status:'valid'}),
(e3:Evidence {id:'E3', title:'UI readability test passed', status:'valid'}),
(c1:Claim {id:'C1', title:'Offline cache is feasible'}),
(c2:Claim {id:'C2', title:'Target device can store the cache'}),
(c3:Claim {id:'C3', title:'Dashboard is readable'}),
(d1:Decision {id:'D1', title:'Ship offline cache'}),
(d2:Decision {id:'D2', title:'Release field pilot'}),
(d3:Decision {id:'D3', title:'Ship dashboard theme'}),
(e1)-[:SUPPORTS]->(c1), (e2)-[:SUPPORTS]->(c2), (e3)-[:SUPPORTS]->(c3),
(d1)-[:RELIES_ON]->(c1), (d1)-[:RELIES_ON]->(c2), (d3)-[:RELIES_ON]->(c3),
(d2)-[:DEPENDS_ON]->(d1)
"""
EVIDENCE = 'MATCH (e:Evidence) RETURN e.id AS id, e.title AS title, e.status AS status ORDER BY id'
DECISIONS = 'MATCH (d:Decision) RETURN d.id AS id, d.title AS title ORDER BY id'
# Downstream traversal bound. Decisions further than MAX_HOPS DEPENDS_ON hops are not flagged;
# BEYOND_LIMIT reports the first unflagged layer so the truncation is visible, not silent.
MAX_HOPS = 8
IMPACT = f"""
MATCH (e:Evidence)-[:SUPPORTS]->(c:Claim)<-[:RELIES_ON]-(direct:Decision)
MATCH (affected:Decision)-[:DEPENDS_ON*0..{MAX_HOPS}]->(direct)
WHERE e.status = 'withdrawn'
RETURN DISTINCT e.id AS evidence, c.id AS claim, direct.id AS direct, affected.id AS affected
ORDER BY evidence, claim, direct, affected
"""
BEYOND_LIMIT = f"""
MATCH (e:Evidence)-[:SUPPORTS]->(:Claim)<-[:RELIES_ON]-(direct:Decision)
WHERE e.status = 'withdrawn'
MATCH (beyond:Decision)-[:DEPENDS_ON*{MAX_HOPS + 1}]->(direct)
RETURN DISTINCT beyond.id AS id ORDER BY id
"""
REVIEW = {'direct': 'REVIEW REQUIRED (DIRECT)', 'downstream': 'REVIEW REQUIRED (DOWNSTREAM)', 'none': 'NO WITHDRAWAL FLAG'}
EDGES = 'MATCH (a)-[r]->(b) RETURN a.id AS source, type(r) AS relation, b.id AS target ORDER BY source, target'
CLAIMS = 'MATCH (c:Claim) RETURN c.id AS id, c.title AS title ORDER BY id'
# import-json exit status when the store was published but the report printed afterwards failed.
IMPORTED_REPORT_FAILED = 3


def rows(conn, query, params=None):
    return [dict(row) for row in conn.execute(query, params)]


def seed(conn):
    if conn.execute('MATCH (n) RETURN count(n) AS n').single()['n'] == 0:
        conn.execute(SEED)


def set_status(conn, evidence_id, status):
    if status not in ('valid', 'withdrawn'):
        raise ValueError('Unknown evidence status')
    found = rows(conn, 'MATCH (e:Evidence {id:$id}) RETURN e.id AS id', {'id': evidence_id})
    if len(found) != 1:
        raise ValueError(f'Expected one evidence item for {evidence_id}; found {len(found)}')
    conn.execute('MATCH (e:Evidence {id:$id}) SET e.status = $status', {'id': evidence_id, 'status': status})


def impact_kind(decision_id, impact):
    """'direct' if the decision itself relies on a claim with withdrawn evidence (takes precedence),
    'downstream' if it only depends on such a decision, else 'none'."""
    if any(r['direct'] == decision_id for r in impact):
        return 'direct'
    return 'downstream' if any(r['affected'] == decision_id for r in impact) else 'none'


def report(conn):
    """Read-only: builds the impact report without writing to the store."""
    impact = rows(conn, IMPACT)
    flagged = {r['affected'] for r in impact}
    decisions = []
    for d in rows(conn, DECISIONS):
        kind = impact_kind(d['id'], impact)
        decisions.append(dict(d, impact=kind, review=REVIEW[kind]))
    beyond = [r['id'] for r in rows(conn, BEYOND_LIMIT) if r['id'] not in flagged]
    return {'evidence': rows(conn, EVIDENCE), 'claims': rows(conn, CLAIMS), 'decisions': decisions,
            'impact_paths': impact, 'max_hops': MAX_HOPS, 'beyond_hop_limit': beyond, 'edges': rows(conn, EDGES)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=DEFAULT_DB)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('init')
    commands.add_parser('report')
    for name in ('withdraw', 'restore'):
        p = commands.add_parser(name)
        p.add_argument('evidence_id')
    p = commands.add_parser('import-json', help='validate a decisiontrace.graph v1 JSON file and publish it as a new store at --db')
    p.add_argument('json_file', type=Path)
    args = parser.parse_args()
    import relate
    if args.command == 'import-json':
        from graph_import import GraphImportError, import_graph
        try:
            counts = import_graph(args.json_file, args.db)
        except GraphImportError as exc:
            sys.exit(f'Import refused; nothing was written to {args.db}:\n{exc}')
        except (relate.Error, OSError) as exc:
            sys.exit(f'Import failed; nothing was written to {args.db}: {exc}')
        # The store now exists: say so before the report, so a report failure can't read as a failed import.
        print(f'Imported {counts["nodes"]} nodes and {counts["relationships"]} relationships into {args.db}',
              file=sys.stderr)
        try:
            with relate.connect(str(args.db), read_only=True) as conn:
                print(json.dumps(report(conn), indent=2, ensure_ascii=False))
        except Exception as exc:  # any report failure; KeyboardInterrupt/SystemExit still propagate
            print(f'The import succeeded and {args.db} was created, but the follow-up report failed: '
                  f'{type(exc).__name__}: {exc}\n'
                  f'Do not re-import; run `python app.py --db {args.db} report` instead.', file=sys.stderr)
            sys.exit(IMPORTED_REPORT_FAILED)
        return
    elif args.command == 'init':
        args.db.parent.mkdir(parents=True, exist_ok=True)
    elif not args.db.exists():
        sys.exit(f'No store at {args.db}; run `python app.py init` first.')
    # Only init and withdraw/restore write here; report never seeds or writes.
    with relate.connect(str(args.db), read_only=args.command == 'report') as conn:
        if args.command == 'init':
            seed(conn)
        elif args.command in ('withdraw', 'restore'):
            try:
                set_status(conn, args.evidence_id, 'withdrawn' if args.command == 'withdraw' else 'valid')
            except ValueError as exc:
                sys.exit(str(exc))
        print(json.dumps(report(conn), indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
