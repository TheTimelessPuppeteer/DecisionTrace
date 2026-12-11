# Verification log — tasks C-001 and C-002 (Claude Code)

**Current status (C-002):**
- Claude suite: 17/17 pass.
- Antigravity's independent suite: 21/21 pass, unmodified.
- Both run against real `relate-db==1.6.0`.

See the [C-002](#c-002--ui-defects-from-antigravity-g-003-acceptance) section.

Run on 2026-12-11 (Asia/Taipei) on branch `claude/core`. Round 1 is the initial C-001 work; round 2 addresses the Antigravity review findings, against the **real** `relate-db` package. No mock or substitute database was used anywhere.

## Environment
| Item | Value |
|---|---|
| OS | macOS 27.2.1, arm64 |
| Python | 3.14.0 (python.org build) |
| relate-db | 1.6.0 (`relate.__version__` → `1.6.0`), wheel `cp39-abi3-macosx_11_0_arm64` from PyPI |

Not tested: Linux, Windows, Python versions other than 3.14.0, or relate-db versions other than 1.6.0.

## 1. Install
```sh
python3 -m venv .venv
.venv/bin/python -m pip install relate-db
.venv/bin/python -c "import relate; print(relate.__version__)"   # → 1.6.0
```
`requirements.txt` is now pinned to `relate-db==1.6.0`.

## 2. Original integration test (unmodified code)
The prototype's `app.py` and `test_app.py` passed against real Relate 1.6.0 **without any code change**:
```
test_persistence_and_impact (test_app.IntegrationTest.test_persistence_and_impact) ... ok
Ran 1 test in 0.034s
OK
```
Relate 1.6.0 supported every Cypher feature the prototype relied on:
- the zero-length variable-length pattern `-[:DEPENDS_ON*0..8]->`
- `RETURN DISTINCT`
- `type(r)`
- `ORDER BY` on aliases
- comma-separated `CREATE`
- `SET` with parameters
- `count()`
- `.single()`
- the `Record` row type, which is a `dict` subclass, so `dict(row)` works

**No API or Cypher incompatibilities were found, so `app.py` is unchanged.**

## 3. Extended tests (all against real Relate, in temporary directories)
Latest run, after round 2:
```
$ .venv/bin/python -m unittest -v
test_cli_persists_across_processes (test_app.IntegrationTest.test_cli_persists_across_processes) ... ok
test_execute_accepts_none_params (test_app.IntegrationTest.test_execute_accepts_none_params) ... ok
test_persistence_and_impact (test_app.IntegrationTest.test_persistence_and_impact) ... ok
test_report_is_read_only (test_app.IntegrationTest.test_report_is_read_only) ... ok
test_diamond_and_cycle_have_no_duplicate_rows (test_app.TraversalTest.test_diamond_and_cycle_have_no_duplicate_rows) ... ok
test_eight_hop_boundary (test_app.TraversalTest.test_eight_hop_boundary) ... ok
test_multiple_withdrawn_evidence_paths (test_app.TraversalTest.test_multiple_withdrawn_evidence_paths) ... ok
test_unrelated_decision_not_flagged (test_app.TraversalTest.test_unrelated_decision_not_flagged) ... ok
test_withdraw_restore_round_trip (test_app.UiApiTest.test_withdraw_restore_round_trip) ... ok

----------------------------------------------------------------------
Ran 9 tests in 0.815s

OK
```
9 passed, 0 failed. The round 1 run had 7 tests, all passing.

The traversal tests use their own synthetic graph:
- a chain `X0 ← X1 ← … ← X10`, where `X0` relies on claims `CA` and `CB`
- a diamond `T → L, R → X0`
- a cycle `Y1 ↔ Y2` with `Y1 → X0`
- an unrelated decision `U`

| Behavior | Verified result |
|---|---|
| 8-hop boundary | X8 (8 hops) is flagged. X9 and X10 are **not** flagged, and `beyond_hop_limit == ['X9']` reports the truncation. |
| Cyclic `DEPENDS_ON` | The query terminates, and Y1 and Y2 are each flagged exactly once. |
| Multiple dependency paths (diamond) | T is reached via L and via R, but `DISTINCT` returns it once per (evidence, claim) pair. |
| Duplicate rows | No duplicate result rows in any scenario. |
| Multiple withdrawn evidence | One row per (evidence, claim) path for each affected decision (EA/CA and EB/CB). |
| Conservative semantics | X0 stays flagged after EA is restored while EB is still withdrawn. |
| Unrelated decisions | U is not flagged by EA. U is flagged only by its own evidence, EU. |
| Direct vs downstream | X0 is `direct`. T, L, R, Y1, Y2 and X8 are `downstream`. X9 and U are `none`. |

**Mutation check.** The boundary test isn't vacuous: patching the query to `*0..9` makes `test_eight_hop_boundary` fail (`FAILED (failures=1)`).

**Documented behavior (by design, not a defect):** decisions more than 8 `DEPENDS_ON` hops from a directly relying decision are **not** flagged. Since round 2 this truncation is no longer silent (see below). No unsupported Relate behavior was hit during these tests.

## 4. Persistence across separate processes (CLI)
These commands ran against a throwaway store in the session scratch directory. Each command is a new Python process that opens and closes the `.rl` file. The output below is summarised from the JSON.
```
$ python app.py --db cli-demo.rl init
 decisions: {'D1': 'NO WITHDRAWAL FLAG', 'D2': 'NO WITHDRAWAL FLAG', 'D3': 'NO WITHDRAWAL FLAG'}
$ python app.py --db cli-demo.rl withdraw E2
 decisions: {'D1': 'REVIEW REQUIRED', 'D2': 'REVIEW REQUIRED', 'D3': 'NO WITHDRAWAL FLAG'}
 impact_paths: [('E2', 'C2', 'D1', 'D1'), ('E2', 'C2', 'D1', 'D2')]
$ python app.py --db cli-demo.rl report          # new process: withdrawal persisted
 evidence: {'E1': 'valid', 'E2': 'withdrawn', 'E3': 'valid'}
 decisions: {'D1': 'REVIEW REQUIRED', 'D2': 'REVIEW REQUIRED', 'D3': 'NO WITHDRAWAL FLAG'}
$ python app.py --db cli-demo.rl restore E2
 impact_paths: []
$ python app.py --db cli-demo.rl report          # new process: restore persisted
 evidence: {'E1': 'valid', 'E2': 'valid', 'E3': 'valid'}
 impact_paths: []
```
The same sequence is automated in `test_cli_persists_across_processes`.

## 5. Demo store `data/decisions.rl`
- `data/` did not exist, so `python app.py init` created it. No existing data was deleted.
- It's a single 36,864-byte file with no companion files, which matches the Relate docs: the `.rl` format holds the WAL internally.
- When reopened with `read_only=True` it contains exactly the 9 synthetic seed nodes and 7 relationships. All evidence is `valid`.
- A `strings` scan found only the synthetic seed titles and Relate metadata, with no user names, local paths, or secrets.

## 6. Local UI (`ui.py`)
`python ui.py [--db PATH] [--port 8000]` starts a stdlib HTTP server bound to **127.0.0.1 only** (confirmed with `lsof`: `127.0.0.1:8765`). It's single-threaded and opens and closes the Relate store on each request. The checks below ran against a throwaway store with `curl`:
```
GET /                    -> 200 text/html; charset=utf-8
GET /api/report          -> no flags, 7 edges
POST /api/withdraw/E2    -> flags D1, D2; 7 edges
POST /api/withdraw/ZZ    -> {"error": "Expected one evidence item for ZZ; found 0"} [400]
POST with foreign Origin -> {"error": "cross-origin request refused"} [403]
```
A headless Chrome screenshot confirmed the page renders the Evidence → Claim → Decision graph from the Relate edges:
- E2 is shown red (withdrawn).
- D1 is shown red (direct review).
- D2 is shown amber (downstream review).
- D3 is shown grey (no withdrawal flag).

## Round 2 — Antigravity review findings
| Finding | Verification / change |
|---|---|
| Is `conn.execute(query, None)` supported? | **Yes.** On relate-db 1.6.0, `execute(q, None)`, `execute(q)` and `execute(q, {})` behave identically. A statement that names `$x` with `None` params raises `relate.ProgrammingError: ParameterMissing`. Covered by `test_execute_accepts_none_params`. |
| `report` seeded an empty DB (a read wrote data) | **Fixed.** Only `init` creates or seeds a store. `report` opens with `relate.connect(..., read_only=True)`. `report`, `withdraw` and `restore` exit with `No store at …; run \`python app.py init\` first.` instead of creating a store. The UI does the same (HTTP 503) and serves reports read-only. Verified: the store's SHA-256 is unchanged after `report`, and a missing store is not created (`test_report_is_read_only`, `test_withdraw_restore_round_trip`). An unknown evidence id now exits 1 with a message instead of a traceback. |
| Distinguish direct and downstream impacts | **Done.** Each decision has `impact` set to `direct`, `downstream` or `none` (direct wins if both apply) and `review` set to `REVIEW REQUIRED (DIRECT)`, `REVIEW REQUIRED (DOWNSTREAM)` or `NO WITHDRAWAL FLAG`. The UI uses the server's `impact` value. |
| Disclose the 8-hop limit in the UI and README | **Done.** `MAX_HOPS = 8` in `app.py`. The report includes `max_hops` and `beyond_hop_limit`: unflagged decisions exactly `MAX_HOPS+1` hops away, found by a `*9` Cypher pattern, which works on Relate 1.6.0. The UI states the limit and shows a red warning when `beyond_hop_limit` is non-empty. The README has a dedicated section. |
| Record unsupported behavior | No unsupported Relate behavior was found in the patterns used. The relevant Relate facts verified are: `read_only=True` on a missing `.rl` raises `OperationalError: database not found`, and a write on a read-only connection raises `OperationalError: WriteOnReadOnlyAccessDatabase`. |

Round 2 manual checks (throwaway store):
```
$ python app.py --db missing.rl report      -> "No store at missing.rl; run `python app.py init` first."  exit=1, file not created
$ python ui.py --db missing.rl              -> same message, exit=1
$ python app.py --db demo.rl withdraw E2    -> D1 REVIEW REQUIRED (DIRECT), D2 REVIEW REQUIRED (DOWNSTREAM), D3 NO WITHDRAWAL FLAG; max_hops 8; beyond []
$ python app.py --db demo.rl withdraw ZZ    -> "Expected one evidence item for ZZ; found 0"  exit=1
GET /api/report                             -> [('D1','direct'), ('D2','downstream'), ('D3','none')]
```
A headless Chrome screenshot confirmed the UI shows the direct/downstream definitions and the 8-hop disclosure.

**Behavior change:** `report` on a missing store now errors instead of creating and seeding one. The README workflow (`init` first) is unchanged.

## C-002 — UI defects from Antigravity G-003 acceptance
The G-003 acceptance run on commit `8ad4560` reported:
- Claude suite: 9/9 PASS.
- Independent baseline: 12/12 PASS.
- Additional database/UI/HTTP tests: 5 PASS, 3 FAIL, 1 ERROR.

### Fixes (all in `ui.py`; `app.py` unchanged)
| ID | Defect | Fix |
|---|---|---|
| UI-01 | `n.title.length` threw `TypeError` on a node with no `title`, which blanked the whole UI. | `titleOf(node, kind)` returns the title, or a fallback such as `(untitled evidence)` / `(untitled claim)` / `(untitled decision)` for `null` or empty titles. It is used in the SVG and both tables. Output still goes through `esc()`. |
| UI-02 | An empty graph produced `viewBox="0 0 960 -Infinity"`. | The height falls back to a finite `120` when there are no nodes. The SVG shows "This store has no evidence, claims or decisions." and the tables show explicit empty rows. |
| UI-03 | DNS rebinding: a spoofed `Host: evil.example:<port>` with a matching `Origin` could withdraw evidence (HTTP 200). | `check_request()` runs on **every** GET and POST. Host must be `127.0.0.1:<port>` or `localhost:<port>`, where `<port>` is the actually bound port (`server.server_address[1]`), compared case-insensitively. Otherwise the server returns 403. A POST that carries an `Origin` must use one of the same fixed origins, `http://127.0.0.1:<port>` or `http://localhost:<port>`; `null`, other schemes, hosts or ports get 403 `cross-origin request refused`. Matching arbitrary Host/Origin pairs are no longer accepted. A POST without `Origin` (non-browser clients such as curl) is allowed, since browsers always send `Origin` on a POST. |
| UI-04 | `E%2099` wasn't decoded, so the server returned 400. | The path is parsed with `urllib.parse.urlsplit`, split on `/`, then each segment is decoded with `urllib.parse.unquote`. An encoded `/` (`A%2FB`) therefore stays inside one ID, and query strings are ignored. The ID is still passed only as the Cypher parameter `$id`. |

### Regression tests added to `test_app.py` (8 new; 17 total)
| Test | Covers |
|---|---|
| `UiRenderTest.test_missing_titles_use_fallback_label` | UI-01 |
| `UiRenderTest.test_titles_remain_escaped` | UI-01, escaping |
| `UiRenderTest.test_empty_graph_has_finite_viewbox_and_message` | UI-02 |
| `UiRenderTest.test_demo_graph_layout_unchanged` | control: the demo layout stays `0 0 960 290` with 9 nodes |
| `UiHostOriginTest.test_check_request_rules` | UI-03: 6 allowed and 10 refused Host/Origin combinations |
| `UiHostOriginTest.test_live_server` | UI-03 over real HTTP. Spoofed Host is refused on `GET /`, `GET /api/report` and `POST`. `Origin: null` is refused. Refused requests leave the store's SHA-256 unchanged. A `localhost` GET, a same-origin POST and a no-Origin POST all succeed. |
| `UiPathDecodingTest.test_encoded_ids_round_trip` | UI-04: `E%2099`, `A%2FB?x=1` |
| `UiPathDecodingTest.test_encoded_injection_stays_a_parameter` | UI-04: an encoded Cypher-injection payload returns 400, and the node count stays 9 |

The `UiRenderTest` tests run the page's real inline `render(data)` in Node.js v22.23.1 on reports produced by real Relate, and are skipped if `node` is absent.

**The tests detect the defects.** I ran the new tests against the old `ui.py` from 8ad4560, adding a no-op `check_request` stub only so the import resolves. Result: `FAILED (failures=6, errors=1)`. Every defect test fails; only the layout control passes.

### Results
```
$ .venv/bin/python -m unittest            # Claude suite, real relate-db 1.6.0
Ran 17 tests in 1.596s
OK
```

Antigravity independent suite (`tests/independent/`):
- **Not available on `gemini/review`.** `origin/gemini/review` is at `917b11f` (G-001/G-002 documents only).
- The G-003 suite exists only as **uncommitted** files in the Gemini worktree. I copied it read-only into a scratch directory, made no edits, and left the Gemini worktree and branch untouched.
- File hashes of the copy that was run (SHA-256):
  - `__init__.py`: `f5410c70e599fcc5…`
  - `test_baseline_tc01_tc12.py`: `a53e90452d776f2e…`
  - `test_regression_and_ui.py`: `4b58c85c37d10e71…`
- The hashes were re-verified as unchanged before the post-fix run.

```
$ DECISIONTRACE_TARGET_DIR=<claude worktree> python -B -m unittest discover -s tests/independent -t . -v
before C-002 (8ad4560): Ran 21 tests — FAILED (failures=3, errors=1)
  FAIL  test_ui_security_spoofed_host_dns_rebinding_check   200 != 403  (UI-03)
  FAIL  test_ui_url_encoded_evidence_id_round_trip          400 != 200  (UI-04)
  FAIL  test_ui_js_render_empty_graph_edge_case             '0 0 960 -Infinity' (UI-02)
  ERROR test_ui_js_render_missing_title_edge_case           TypeError: Cannot read properties of null (reading 'length') (UI-01)
after C-002:            Ran 21 tests in 3.448s — OK   (12/12 baseline TC-01..TC-12, 9/9 regression/UI)
```
This reproduces Antigravity's G-003 numbers exactly before the fix, and gives 21/21 after.

### Ordinary use still works (manual, on `demo/decisions.rl`, a copy)
```
$ python app.py --db demo/decisions.rl withdraw E2  -> D1 REVIEW REQUIRED (DIRECT), D2 REVIEW REQUIRED (DOWNSTREAM), D3 NO WITHDRAWAL FLAG
GET  http://localhost:8767/                     -> 200
GET  http://127.0.0.1:8767/api/report           -> 200
GET  with Host: evil.example:8767               -> 403 host not allowed
POST restore, Origin http://localhost:8767      -> 200
POST withdraw, no Origin (curl)                 -> 200
POST with Host+Origin evil.example:8767         -> 403 host not allowed
```
I also drove a **real headless Chrome** over the DevTools protocol at `http://localhost:8768/`, so the Origin was set by the browser:
- clicking Withdraw E1 changed E1 to `withdrawn` and D1 to "review: direct"
- clicking Restore E1 changed E1 back to `valid`
- server log: `POST /api/withdraw/E1 200`, `POST /api/restore/E1 200`

A screenshot confirmed the demo layout is unchanged. The SHA-256 of `data/decisions.rl` stayed the same throughout.

### Demo-copy workflow
The README now runs the interactive demo against `demo/decisions.rl`, a copy of the committed store; `demo/` is git-ignored. This keeps `data/decisions.rl` pristine.

## Changed files
| File | Change |
|---|---|
| `app.py` | Round 1: none (no incompatibilities found). Round 2: read-only `report`, no implicit seeding, `impact` field, `MAX_HOPS`/`beyond_hop_limit`, clean CLI errors. |
| `test_app.py` | C-001: 8 tests added (multi-process CLI, read-only report, `None` params, 4 traversal tests, UI API). C-002: 8 UI regression tests. The original test is unchanged. |
| `ui.py` | New: local-only visual UI and JSON API. C-002: UI-01 to UI-04 fixes (`check_request`, `allowed_hosts`, segment-wise `unquote`, `titleOf`, empty state). |
| `requirements.txt` | pinned to `relate-db==1.6.0` |
| `data/decisions.rl` | new: synthetic demo store (clean seeded state) |
| `AGENTS.md` | new: shared collaboration rules |
| `README.md` | Verified status, UI instructions, Host/Origin rules, demo-copy workflow, and an AI disclosure covering ChatGPT, Claude Code and Antigravity. |
| `.gitignore` | C-002: ignores `demo/` (the interactive demo copy). |
| `VERIFICATION.md` | new: this log |

## Unresolved issues and limitations
1. **No graph editing.** Only the built-in seed graph can be used. The CLI and UI can withdraw or restore evidence but cannot add or edit evidence, claims or decisions.
2. **No history.** Status changes overwrite the current state. There is no immutable audit trail of who withdrew what, or when.
3. **8-hop bound.** Deeper dependents are not flagged. Since round 2 this is disclosed in the UI and README, and the first unflagged layer is reported in `beyond_hop_limit`.
4. **Conservative flagging.** Alternative supporting evidence doesn't clear a flag (intended, per README).
5. **Single writer.** Relate allows one writing connection per store. The UI opens the store only per request, so CLI use works while the UI is idle. A truly simultaneous CLI and UI write was **not tested**.
6. **UI security is scoped to local use.** The server binds to 127.0.0.1 only. Host is validated on every request and Origin on browser POSTs. There is no authentication, CSRF token or TLS, and it isn't intended for network exposure. IPv6 `[::1]` is not served or accepted.
7. **Docs inconsistency.** The Relate Python reference mentions both 1.1.0 and 1.6.0. Only 1.6.0 was tested.
8. **Writes change store bytes.** `withdraw` and `restore` change the bytes of whatever store they open, even after `restore`, because the WAL grows. The README demo now uses the `demo/` copy. Running without `--db` still targets `data/decisions.rl`; reset it with `git checkout data/decisions.rl`.
9. **UI node IDs must be unique across kinds.** The UI keys graph nodes by `id`, so an Evidence and a Claim sharing an ID would overlap in the drawing. The synthetic data has no such collision. Not fixed (out of C-002 scope).
10. **Independent suite provenance.** Antigravity's G-003 test suite was run from an uncommitted working copy (hashes above), not from `gemini/review`. It should be committed by Antigravity for reproducibility.
11. **Pending (owner/other agents):**
   - Antigravity and ChatGPT independent review of C-002, and committing the G-003 suite to `gemini/review`
   - demo video
   - public repo `relate` topic
   - Devpost submission
   - owner approval to merge
