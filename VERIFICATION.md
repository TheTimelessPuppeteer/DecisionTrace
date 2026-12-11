# Verification log — task C-001 (Claude Code)

Run on 2026-12-11 (Asia/Taipei) on branch `claude/core`, against the **real** `relate-db` package. No mock or substitute database was used anywhere.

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
```
$ .venv/bin/python -m unittest -v
test_cli_persists_across_processes (test_app.IntegrationTest.test_cli_persists_across_processes) ... ok
test_persistence_and_impact (test_app.IntegrationTest.test_persistence_and_impact) ... ok
test_diamond_and_cycle_have_no_duplicate_rows (test_app.TraversalTest.test_diamond_and_cycle_have_no_duplicate_rows) ... ok
test_eight_hop_boundary (test_app.TraversalTest.test_eight_hop_boundary) ... ok
test_multiple_withdrawn_evidence_paths (test_app.TraversalTest.test_multiple_withdrawn_evidence_paths) ... ok
test_unrelated_decision_not_flagged (test_app.TraversalTest.test_unrelated_decision_not_flagged) ... ok
test_withdraw_restore_round_trip (test_app.UiApiTest.test_withdraw_restore_round_trip) ... ok

----------------------------------------------------------------------
Ran 7 tests in 0.583s

OK
```

The traversal tests use their own synthetic graph:
- a chain `X0 ← X1 ← … ← X10`, where `X0` relies on claims `CA` and `CB`
- a diamond `T → L, R → X0`
- a cycle `Y1 ↔ Y2` with `Y1 → X0`
- an unrelated decision `U`

| Behavior | Verified result |
|---|---|
| 8-hop boundary | X8 (8 hops) is flagged. X9 and X10 are **not** flagged. |
| Cyclic `DEPENDS_ON` | The query terminates, and Y1 and Y2 are each flagged exactly once. |
| Multiple dependency paths (diamond) | T is reached via L and via R, but `DISTINCT` returns it once per (evidence, claim) pair. |
| Duplicate rows | No duplicate result rows in any scenario. |
| Multiple withdrawn evidence | One row per (evidence, claim) path for each affected decision (EA/CA and EB/CB). |
| Conservative semantics | X0 stays flagged after EA is restored while EB is still withdrawn. |
| Unrelated decisions | U is not flagged by EA. U is flagged only by its own evidence, EU. |

**Mutation check.** The boundary test isn't vacuous: patching the query to `*0..9` makes `test_eight_hop_boundary` fail (`FAILED (failures=1)`).

**Documented behavior (by design, not a defect):** decisions more than 8 `DEPENDS_ON` hops from a directly relying decision are silently **not** flagged. No unsupported Relate behavior was hit during these tests.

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

## Changed files
| File | Change |
|---|---|
| `app.py` | none (no incompatibilities found) |
| `test_app.py` | added a CLI multi-process persistence test, 4 traversal tests and a UI API test. The original test is unchanged. |
| `ui.py` | new: local-only visual UI and JSON API |
| `requirements.txt` | pinned to `relate-db==1.6.0` |
| `data/decisions.rl` | new: synthetic demo store (clean seeded state) |
| `AGENTS.md` | new: shared collaboration rules |
| `README.md` | verified status, UI instructions, AI disclosure |
| `VERIFICATION.md` | new: this log |

## Unresolved issues and limitations
1. **No graph editing.** Only the built-in seed graph can be used. The CLI and UI can withdraw or restore evidence but cannot add or edit evidence, claims or decisions.
2. **No history.** Status changes overwrite the current state. There is no immutable audit trail of who withdrew what, or when.
3. **8-hop bound.** Deeper dependents are not flagged, and the UI doesn't warn about this.
4. **Conservative flagging.** Alternative supporting evidence doesn't clear a flag (intended, per README).
5. **Single writer.** Relate allows one writing connection per store. The UI opens the store only per request, so CLI use works while the UI is idle. A truly simultaneous CLI and UI write was **not tested**.
6. **UI security is minimal.** It binds to localhost only, with an `Origin` check on POST. There is no authentication, and it isn't intended for network exposure.
7. **Docs inconsistency.** The Relate Python reference mentions both 1.1.0 and 1.6.0. Only 1.6.0 was tested.
8. **The demo dirties the committed store.** Running the README demo against `data/decisions.rl` changes its bytes, even after `restore`, because the WAL grows. Use `git checkout data/decisions.rl` to reset it, or pass `--db` to use a separate store.
9. **Pending (owner/other agents):**
   - Gemini/Antigravity independent review
   - demo video
   - public repo `relate` topic
   - Devpost submission
   - owner approval to merge
