"""DecisionTrace: graph-backed decision impact prototype."""
import argparse
import json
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
IMPACT = """
MATCH (e:Evidence)-[:SUPPORTS]->(c:Claim)<-[:RELIES_ON]-(direct:Decision)
MATCH (affected:Decision)-[:DEPENDS_ON*0..8]->(direct)
WHERE e.status = 'withdrawn'
RETURN DISTINCT e.id AS evidence, c.id AS claim, direct.id AS direct, affected.id AS affected
ORDER BY evidence, claim, direct, affected
"""
EDGES = 'MATCH (a)-[r]->(b) RETURN a.id AS source, type(r) AS relation, b.id AS target ORDER BY source, target'
CLAIMS = 'MATCH (c:Claim) RETURN c.id AS id, c.title AS title ORDER BY id'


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


def report(conn):
    impact = rows(conn, IMPACT)
    flagged = {r['affected'] for r in impact}
    return {'evidence': rows(conn, EVIDENCE), 'claims': rows(conn, CLAIMS),
            'decisions': [dict(d, review='REVIEW REQUIRED' if d['id'] in flagged else 'NO WITHDRAWAL FLAG') for d in rows(conn, DECISIONS)],
            'impact_paths': impact, 'edges': rows(conn, EDGES)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=DEFAULT_DB)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('init')
    commands.add_parser('report')
    for name in ('withdraw', 'restore'):
        p = commands.add_parser(name)
        p.add_argument('evidence_id')
    args = parser.parse_args()
    import relate
    args.db.parent.mkdir(parents=True, exist_ok=True)
    with relate.connect(str(args.db)) as conn:
        seed(conn)
        if args.command in ('withdraw', 'restore'):
            set_status(conn, args.evidence_id, 'withdrawn' if args.command == 'withdraw' else 'valid')
        print(json.dumps(report(conn), indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
