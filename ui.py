"""DecisionTrace local UI: Relate-backed decision graph served on 127.0.0.1 only."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from app import DEFAULT_DB, report, set_status

ACTIONS = {'withdraw': 'withdrawn', 'restore': 'valid'}
LOOPBACK_NAMES = ('127.0.0.1', 'localhost')


def allowed_hosts(port):
    """Host header values accepted for a server bound to 127.0.0.1:port."""
    hosts = {f'{name}:{port}' for name in LOOPBACK_NAMES}
    return hosts | set(LOOPBACK_NAMES) if port == 80 else hosts


def check_request(method, host, origin, port):
    """Return (status, error) to refuse a request, or None to allow it.
    Host must be a loopback name with the server's own port (blocks DNS rebinding) on every request.
    Browser mutations must also carry an Origin from that same fixed set; arbitrary matching
    Host/Origin pairs are not accepted. Non-browser clients (curl) send no Origin."""
    if (host or '').lower() not in allowed_hosts(port):
        return 403, 'host not allowed: the UI only answers on 127.0.0.1 or localhost'
    if method == 'POST' and origin is not None and origin.lower() not in {f'http://{h}' for h in allowed_hosts(port)}:
        return 403, 'cross-origin request refused'
    return None


def handle(db, method, path):
    """Return (status, payload) for an API request; each call opens and closes the Relate store.
    Reports open it read-only; the store is never created or seeded here (use `python app.py init`)."""
    import relate
    # Split the parsed path first, then percent-decode each segment, so an encoded '/' stays inside an ID.
    parts = [unquote(part) for part in urlsplit(path).path.strip('/').split('/')]
    is_report = method == 'GET' and parts == ['api', 'report']
    is_action = method == 'POST' and len(parts) == 3 and parts[0] == 'api' and parts[1] in ACTIONS
    if not (is_report or is_action):
        return 404, {'error': 'not found'}
    if not Path(db).exists():
        return 503, {'error': f'No store at {db}; run `python app.py init` first.'}
    with relate.connect(str(db), read_only=is_report) as conn:
        if is_action:
            try:
                set_status(conn, parts[2], ACTIONS[parts[1]])
            except ValueError as exc:
                return 400, {'error': str(exc)}
        return 200, report(conn)


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>DecisionTrace</title>
<style>
:root{--bg:#f7f7f5;--card:#fff;--fg:#1d1d1b;--muted:#6b6b66;--line:#c9c9c3;--ok:#2f7d4f;--bad:#c0392b;--warn:#b7791f;--claim:#3b5b8c}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--card:#1f1f1d;--fg:#ececea;--muted:#9a9a94;--line:#4a4a45;--ok:#5fbf86;--bad:#ef6b5b;--warn:#e0a84a;--claim:#7fa2d6}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.45 system-ui,-apple-system,sans-serif}
main{max-width:1100px;margin:0 auto;padding:20px 16px}h1{font-size:20px;margin:0 0 4px}p.sub{margin:0 0 16px;color:var(--muted)}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px;margin-bottom:14px;overflow-x:auto}
h2{font-size:15px;margin:0 0 10px}svg{display:block;width:100%;min-width:640px;height:auto}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line)}th{color:var(--muted);font-weight:600}
button{font:inherit;padding:4px 10px;border-radius:6px;border:1px solid var(--line);background:var(--bg);color:var(--fg);cursor:pointer}
.tag{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600;color:#fff}
.t-direct{background:var(--bad)}.t-downstream{background:var(--warn)}.t-none{background:var(--muted)}.t-valid{background:var(--ok)}.t-withdrawn{background:var(--bad)}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}@media (max-width:760px){.grid{grid-template-columns:1fr}}
#err,#beyond{color:var(--bad)}.legend span{margin-right:12px}
</style></head><body><main>
<h1>DecisionTrace</h1>
<p class="sub">Withdraw a piece of evidence to see which decisions need review. Data is read live from the local Relate store. A flag means "review", not "wrong".</p>
<p id="err"></p>
<p class="sub" id="hops"></p>
<p id="beyond"></p>
<div class="card"><h2>Graph</h2><div class="legend">
<span class="tag t-valid">valid evidence</span> <span class="tag t-withdrawn">withdrawn</span>
<span class="tag t-direct">direct review</span> <span class="tag t-downstream">downstream review</span> <span class="tag t-none">no withdrawal flag</span></div>
<svg id="graph" viewBox="0 0 960 360" role="img" aria-label="Evidence, claim and decision graph"></svg></div>
<div class="grid">
<div class="card"><h2>Evidence</h2><table id="evidence"></table></div>
<div class="card"><h2>Decisions</h2><table id="decisions"></table></div>
</div>
<div class="card"><h2>Impact paths (from Relate Cypher traversal)</h2><table id="paths"></table></div>
</main>
<script>
const COLS = {Evidence: 130, Claim: 450, Decision: 770};
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const titleOf = (n, kind) => n.title == null || n.title === '' ? `(untitled ${kind.toLowerCase()})` : String(n.title);
const emptyRow = (cols, text) => `<tr><td colspan="${cols}">${text}</td></tr>`;

async function call(method, url) {
  const res = await fetch(url, {method});
  const body = await res.json();
  if (!res.ok) throw new Error(body.error || res.statusText);
  return body;
}

function render(data) {
  // Maps, not plain objects: imported IDs such as "__proto__" or "constructor" must stay ordinary keys.
  const kind = new Map(data.decisions.map(d => [d.id, d.impact]));
  document.getElementById('hops').textContent = `Direct = the decision itself relies on a claim whose evidence was withdrawn. ` +
    `Downstream = it depends (via DEPENDS_ON) on a directly affected decision, followed up to ${data.max_hops} hops; decisions further away are NOT flagged.`;
  document.getElementById('beyond').textContent = data.beyond_hop_limit.length
    ? `Warning: traversal stopped at ${data.max_hops} hops. Not flagged but reachable just beyond the limit: ${data.beyond_hop_limit.join(', ')}.` : '';
  const status = new Map(data.evidence.map(e => [e.id, e.status]));
  const nodes = new Map();
  const add = (kind, list) => list.forEach((n, i) => nodes.set(n.id, {...n, kind, x: COLS[kind], y: 50 + i * 90}));
  add('Evidence', data.evidence); add('Claim', data.claims); add('Decision', data.decisions);
  const list = [...nodes.values()];
  const h = list.length ? Math.max(...list.map(n => n.y)) + 60 : 120;
  const svg = document.getElementById('graph');
  svg.setAttribute('viewBox', `0 0 960 ${h}`);
  const fill = n => n.kind === 'Evidence' ? css(status.get(n.id) === 'withdrawn' ? '--bad' : '--ok')
    : n.kind === 'Claim' ? css('--claim')
    : kind.get(n.id) === 'direct' ? css('--bad') : kind.get(n.id) === 'downstream' ? css('--warn') : css('--muted');
  let out = `<defs><marker id="arr" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0L10,5L0,10z" fill="${css('--muted')}"/></marker></defs>`;
  for (const e of data.edges) {
    const a = nodes.get(e.source), b = nodes.get(e.target);
    if (!a || !b) continue;
    let d, lx, ly;
    if (a.x === b.x) {
      const bend = a.x + 150;
      d = `M${a.x + 95},${a.y} C${bend},${a.y} ${bend},${b.y} ${b.x + 95},${b.y}`;
      lx = bend - 30; ly = (a.y + b.y) / 2;
    } else {
      const dir = b.x > a.x ? 1 : -1;
      d = `M${a.x + dir * 95},${a.y} L${b.x - dir * 95},${b.y}`;
      lx = (a.x + b.x) / 2; ly = (a.y + b.y) / 2 - 6;
    }
    out += `<path d="${d}" fill="none" stroke="${css('--line')}" stroke-width="1.5" marker-end="url(#arr)"/>`;
    out += `<text x="${lx}" y="${ly}" font-size="10" text-anchor="middle" fill="${css('--muted')}">${esc(e.relation)}</text>`;
  }
  if (!list.length) {
    out += `<text x="480" y="56" font-size="14" text-anchor="middle" fill="${css('--muted')}">This store has no evidence, claims or decisions.</text>`;
    out += `<text x="480" y="80" font-size="12" text-anchor="middle" fill="${css('--muted')}">Run python app.py --db PATH init on an empty store to load the demo graph.</text>`;
  }
  for (const n of list) {
    const title = titleOf(n, n.kind);
    out += `<rect x="${n.x - 95}" y="${n.y - 26}" width="190" height="52" rx="8" fill="${fill(n)}"/>`;
    out += `<text x="${n.x}" y="${n.y - 6}" font-size="12" font-weight="700" text-anchor="middle" fill="#fff">${esc(n.kind)} ${esc(n.id)}</text>`;
    out += `<text x="${n.x}" y="${n.y + 12}" font-size="11" text-anchor="middle" fill="#fff">${esc(title.length > 28 ? title.slice(0, 27) + '…' : title)}</text>`;
  }
  svg.innerHTML = out;

  document.getElementById('evidence').innerHTML = '<tr><th>ID</th><th>Title</th><th>Status</th><th></th></tr>' +
    (data.evidence.length ? '' : emptyRow(4, 'No evidence in this store.')) +
    data.evidence.map(e => `<tr><td>${esc(e.id)}</td><td>${esc(titleOf(e, 'Evidence'))}</td><td><span class="tag t-${esc(e.status)}">${esc(e.status)}</span></td>` +
      `<td><button data-act="${e.status === 'withdrawn' ? 'restore' : 'withdraw'}" data-id="${esc(e.id)}">${e.status === 'withdrawn' ? 'Restore' : 'Withdraw'}</button></td></tr>`).join('');
  document.getElementById('decisions').innerHTML = '<tr><th>ID</th><th>Title</th><th>Flag</th></tr>' +
    (data.decisions.length ? '' : emptyRow(3, 'No decisions in this store.')) +
    data.decisions.map(d => {
      const k = d.impact;
      const label = {direct: 'review: direct', downstream: 'review: downstream', none: 'no withdrawal flag'}[k];
      return `<tr><td>${esc(d.id)}</td><td>${esc(titleOf(d, 'Decision'))}</td><td><span class="tag t-${k}">${label}</span></td></tr>`;
    }).join('');
  document.getElementById('paths').innerHTML = data.impact_paths.length
    ? '<tr><th>Withdrawn evidence</th><th>Claim</th><th>Directly relying decision</th><th>Affected decision</th></tr>' +
      data.impact_paths.map(p => `<tr><td>${esc(p.evidence)}</td><td>${esc(p.claim)}</td><td>${esc(p.direct)}</td><td>${esc(p.affected)}</td></tr>`).join('')
    : '<tr><td>No withdrawn evidence; no decisions flagged.</td></tr>';
}

async function load(method = 'GET', url = '/api/report') {
  try { document.getElementById('err').textContent = ''; render(await call(method, url)); }
  catch (e) { document.getElementById('err').textContent = e.message; }
}
document.addEventListener('click', ev => {
  const b = ev.target.closest('button[data-act]');
  if (b) load('POST', `/api/${b.dataset.act}/${encodeURIComponent(b.dataset.id)}`);
});
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => load());
load();
</script></body></html>
"""


def make_handler(db):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status, body, ctype):
            data = body.encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _dispatch(self, method):
            refused = check_request(method, self.headers.get('Host'), self.headers.get('Origin'),
                                    self.server.server_address[1])
            if refused:
                status, payload = refused[0], {'error': refused[1]}
            elif method == 'GET' and urlsplit(self.path).path in ('/', '/index.html'):
                return self._send(200, PAGE, 'text/html; charset=utf-8')
            else:
                status, payload = handle(db, method, self.path)
            self._send(status, json.dumps(payload, ensure_ascii=False), 'application/json; charset=utf-8')

        def do_GET(self):
            self._dispatch('GET')

        def do_POST(self):
            self._dispatch('POST')

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=DEFAULT_DB)
    parser.add_argument('--port', type=int, default=8000)
    args = parser.parse_args()
    if not args.db.exists():
        raise SystemExit(f'No store at {args.db}; run `python app.py init` first.')
    # Single-threaded server: Relate allows one writer per store, so requests are serialized.
    server = HTTPServer(('127.0.0.1', args.port), make_handler(args.db))
    print(f'DecisionTrace UI on http://127.0.0.1:{args.port}  (store: {args.db})')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
