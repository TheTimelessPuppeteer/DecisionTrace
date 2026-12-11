# Verification log — DecisionTrace (Claude Code: C-001 to C-006; Antigravity: G-006 section)

**Current status (`main` at `e4235d4`, after PR #4):** the full suite runs **100 tests on real `relate-db==1.6.0`**:
- **99 ordinary passes:** `test_app` 17, `test_import` 40, independent baseline 12, regression/UI 9, import acceptance 21
- **1 owner-accepted expected failure:** `test_edge03_bidi_override_known_limitation`
- 0 unexpected failures, errors, skips or unexpected successes

Run the full suite from the repository root:
```sh
python -B -m unittest test_app test_import tests.independent.test_baseline_tc01_tc12 tests.independent.test_regression_and_ui tests.independent.test_import_acceptance
```

See [C-006](#c-006--final-merge-of-pr-4-and-re-verification) below. The sections after it are the historical per-task records, newest first, kept as test evidence; their "current status" lines describe the state at the time.

## C-006 — final merge of PR #4 and re-verification
Run on 2026-12-12 (Asia/Taipei) on macOS arm64 with Python 3.14.0, relate-db 1.6.0 and Node v22.23.1.

**Merge.**
- Before merging, PR #4 head was `fe42c5f5f2223a6b07dc1fd58da1736dc85b5f4a` (the approved SHA) and `main` was `e04591773e7d59a693b22756fa89c857a4ae54bd` (as expected). GitHub reported `MERGEABLE` / `CLEAN`.
- The merge ran as `gh pr merge 4 --merge --match-head-commit fe42c5f…`.
- Result: merge commit `e4235d46dbe667fad468f3f14c6ad1ecd6ae8dc3`, with parents `e045917` and `fe42c5f`. Its tree is identical to `fe42c5f`. PR #4 shows `MERGED`.
- All branches (`claude/core`, `claude/import`, `gemini/review`, `gemini/import-qa`) and tag `v0.1.0` (`35eda86`) were unchanged.

**Tests on merged `main`.** Run in an isolated `git archive e4235d4` export, with a fresh venv built from `requirements.txt`:
```
$ python -B -m unittest test_app test_import tests.independent.test_baseline_tc01_tc12 tests.independent.test_regression_and_ui tests.independent.test_import_acceptance
Ran 100 tests in 10.912s
OK (expected failures=1)
```
Counting from the `unittest` result object gave:
- 100 run, 99 ordinary passes
- 0 failures, 0 errors, 0 skipped, 0 unexpected successes
- 1 expected failure, `test_edge03_bidi_override_known_limitation`, failing for its intended reason: `AssertionError: 0 == 0 : BiDi override (U+202E, category Cf) should be rejected`

`data/decisions.rl` SHA-256 was `6ba70566963a8a42cf11abe682e74439489cf5653153a67e1e0246a3a45f6355` before and after.

**Documentation finalization** (branch `claude/final-docs`, documentation only):
- README: the working-title and draft markers are removed, and the AI disclosure is complete.
- The North Star dataset has one consistent description.
- `AGENTS.md` records the owner-approved data exception.
- G-005 report sections are marked as superseded by G-006.
- "Relate by Neo4j" naming is used throughout.
- The storyboard checklist numbering is fixed.
- The 100-test command is documented.
- [`docs/DECISIONS.md`](docs/DECISIONS.md) is the new decision log.
- No code, test, schema or data file changed.

## F-001 round 3 — EDGE-05 (ordinary exception after publish)
Run on 2026-12-12 (Asia/Taipei) on macOS arm64 with Python 3.14.0, relate-db 1.6.0 and Node v22.23.1, against PR #3 head `11c1b13`. Antigravity's acceptance suite was taken from `origin/gemini/import-qa` `e731367`.

**Reproduced.** `app.report` was patched to raise `RuntimeError('simulated post-publish read error')`, and `app.main()` ran `import-json`, as in Antigravity's EDGE-05. On `11c1b13` the `Imported 13 nodes and 12 relationships …` line was printed, then the `RuntimeError` escaped as a raw traceback with exit status 1. The store existed. The post-publish handler only caught `relate.Error` and `OSError`.

**Fix (`app.py`, one `except` clause).** The post-publish report block now catches `Exception`, so `BaseException`, `KeyboardInterrupt` and `SystemExit` still propagate. The message now names the exception type: `The import succeeded and PATH was created, but the follow-up report failed: RuntimeError: …`, followed by `Do not re-import; …`. It still goes to stderr, with exit status **3**. Nothing else changed: no schema, validation or publish change.

**Regression tests (`test_import.py`, `CliReportAfterImportTest`):**

| Test | Covers |
|---|---|
| `test_report_failure_after_publish_says_store_exists` | Now runs as subtests for both `relate.OperationalError` and `RuntimeError`. For each, it checks exit 3, the `Imported …` and `import succeeded … was created … RuntimeError: …` messages, the absence of "nothing was written" and "Traceback", and empty stdout. It then confirms the store is **intact**: a fresh process's `report` matches every evidence, claim, decision and edge in `examples/custom.json` exactly. |
| `test_interrupt_during_report_is_not_swallowed` (new) | A `KeyboardInterrupt` raised from the report propagates; it is not converted to exit 3. |

On an unmodified `11c1b13` export these give `FAILED (failures=1, errors=1)`. The `RuntimeError` subtest errors because the exception escapes. The `OperationalError` subtest fails only on the new type-name wording.

**Results:**
```
$ .venv/bin/python -B -m unittest -v                     # test_app (17) + test_import (40)
Ran 57 tests in 3.453s
OK
$ .venv/bin/python -B -m unittest discover -s tests/independent -v
Ran 21 tests in 3.506s
OK
```
78/78 pass, with 0 failures, 0 errors and 0 skipped. `data/decisions.rl` SHA-256 was `6ba70566…6355` before and after.

**Antigravity G-005 acceptance suite** (`e731367` `tests/independent/test_import_acceptance.py`) was run unmodified from a scratch export, with `DECISIONTRACE_TARGET_DIR` set to this worktree.

| Target | Result |
|---|---|
| `11c1b13` (before) | 21 run, `failures=1, errors=1`. EDGE-05 ERROR: the `RuntimeError` escaped. EDGE-03 FAIL. |
| this commit | 21 run, `failures=2`. EDGE-05 now FAILs on its own last assertion (details below). EDGE-03 FAIL is unchanged. The other 19 pass. |

These two remaining failures are **not fixed here, by design**:
- **EDGE-05:** the test asserts `'published' in str(ctx.exception)`. With exit status 3, `str(SystemExit(3))` is `'3'`. Putting the message in `SystemExit` (`sys.exit(msg)`) would force exit status 1, which conflicts with the requirement to keep exit 3 and report on stderr. The CLI behaviour the test targets does now work: the store exists, there's no traceback, exit is 3, and stderr says the import succeeded. I suggest the test capture stderr and assert `code == 3`. I did not modify Antigravity's test.
- **EDGE-03:** the test expects the bidirectional override U+202E (category `Cf`) to be rejected in IDs. The schema currently allows `Cf` characters (round 2 limitation), and this task forbids schema changes. This needs an owner/ChatGPT decision.

## F-001 round 2 — PR #3 review fixes (ChatGPT F1-01…F1-03)
Run on 2026-12-12 (Asia/Taipei) on macOS arm64 with Python 3.14.0, relate-db 1.6.0, Node v22.23.1 and headless Chrome 158.0.8127.109, against PR #3 head `dda0744`.

### Defects reproduced before fixing
Every defect below was reproduced on `dda0744` with real Relate. The browser findings came from real headless Chrome driven over the DevTools protocol, and the rendering findings from the page's real `render(data)` running in Node.

| ID | Reproduction on `dda0744` | Result |
|---|---|---|
| F1-01 | Imported evidence `__proto__` (withdrawn), claim `constructor`, and decisions `toString`, `valueOf` and `hasOwnProperty`, then rendered the real report. | **Defect.** 4 of 5 nodes were drawn: `__proto__` was missing because `nodes['__proto__'] = …` sets the object's prototype instead of adding a key. Its edge was still drawn. `constructor`, `toString` and the others rendered correctly. |
| F1-02 | Imported evidence `.`, `..` and `EV-OK`, then clicked Withdraw and Restore in Chrome. | **Defect.** Chrome sent `POST /api/withdraw/` for `.` and `POST /api/` for `..`, and the server returned 404 ("not found") both times. Chrome normalizes `%2E` and `%2e%2E` the same way (`new URL()` check), so percent-encoding is no workaround. `EV-OK` worked. |
| F1-03 | `app.main()` with `report()` made to raise `relate.OperationalError` after a successful import (fault injected only into the report; real Relate otherwise). | **Defect.** The command printed a raw traceback and exited 1, with no message, although the store had been published and was complete. Re-running would get "already exists". |
| FS | The input was a directory; the input had mode 000; a `--db` parent was a regular file; a `--db` parent had mode 555; `os.link` raised EPERM (injected). | **Defect (messages only).** Each case gave a raw Python traceback. Cleanup was **correct** every time: no destination and no staging directory. This corrects the F-001 limitation below, which said unsupported hard links "fail cleanly"; the cleanup was clean, but the message was a traceback. |
| Unicode | The JSON escape `"E\ud800"` (a lone surrogate) in an ID. | **Defect (late detection).** Validation accepted it. Relate did not store it verbatim, and post-write verification refused the import with "verification failed: expected 1 nodes, store has 1 or their properties differ". Nothing was published, but the message was misleading. |
| Unicode | U+0085 (a C1 control character) in an ID. | **Defect.** It was accepted and imported, although the schema says "no control characters". |
| Unicode | A UTF-8 BOM; UTF-16; raw UTF-8-encoded surrogate bytes. | Already refused before writing. The BOM message was Python-specific ("decode using utf-8-sig"). |

### Fixes
| File | Change |
|---|---|
| `ui.py` | `render()` now keys `kind`, `status` and `nodes` with `Map` instead of plain objects. No other UI change: the C-002 Host/Origin checks, path decoding and layout are untouched. |
| `graph_import.py` | `.` and `..` are rejected as IDs for every node kind, reported once with no follow-on "unknown node" errors. Unpaired surrogates (category `Cs`) and all `Cc` control characters, C0, DEL and C1, are rejected with clear messages. A BOM gets a clear message. An unreadable input, such as a directory or a permission error, gives "cannot read". Publishing behaviour is unchanged: validate, write to a temporary store, verify, `os.link`, clean up in `finally`. |
| `app.py` | `import-json` catches `OSError` as well as `relate.Error` and reports "Import failed; nothing was written". After publishing it prints `Imported N nodes and M relationships into PATH` to stderr **before** running the report. If the report then fails, it says the store was created, says not to re-import, and exits **3** (`IMPORTED_REPORT_FAILED`). The other commands are unchanged. |
| `docs/import-schema.md`, `README.md` | Documented the reserved IDs, the Unicode rules, the error and exit-code table, and that the size limits are **unbenchmarked**. |

### Test results
```
$ .venv/bin/python -B -m unittest -v                     # test_app (17) + test_import (39)
Ran 56 tests in 3.231s
OK
$ .venv/bin/python -B -m unittest discover -s tests/independent -v
Ran 21 tests in 3.453s
OK
```
**77/77 pass:** 0 failures, 0 errors, 0 skipped. `test_app.py` and `tests/independent/` were not modified. `data/decisions.rl` SHA-256 was `6ba70566…6355` before and after.

**New regression tests in `test_import.py` (10):**

| Test | Covers |
|---|---|
| `ImportedGraphUiTest.test_prototype_named_ids_render` | F1-01. All 5 nodes and 4 edges are drawn. The labels are present. The fills are correct, including withdrawn `__proto__` in red and direct/downstream decisions. There is a Restore button for `__proto__`, and the API restores it. |
| `ImportedGraphUiTest.test_accepted_ids_survive_browser_url_normalization` | F1-02. Node's WHATWG URL parser, the same algorithm browsers use, shows that `.` and `..` lose the ID. Ten accepted tricky IDs (`...`, `.a`, `%2e`, `%2E%2E`, `?x#y`, `a\b`, ` . `, `/`, `__proto__`, `EV 1/α`) are sent along the exact path the button would request and reach `handle()` intact, for both withdraw and restore. |
| `ValidationRulesTest.test_dot_ids_are_reserved` | F1-02. `.` and `..` are rejected in evidence, claims and decisions, with exactly one error each. |
| `CliReportAfterImportTest.test_report_failure_after_publish_says_store_exists` | F1-03. Exit 3 with the "Imported …" and "import succeeded … was created" messages, and never "nothing was written". The store reopens in a fresh process with all 12 edges. |
| `MalformedInputTest.test_malformed_unicode` | BOM, UTF-16, encoded surrogate bytes, an overlong sequence and a truncated sequence are refused before writing. Lone-surrogate escapes and U+0085 are refused at validation. A paired surrogate escape (😀) is stored verbatim. |
| `FilesystemErrorTest` (5) | An input that is a directory, or has mode 000, is refused. A `--db` parent that is a file is untouched. A `--db` parent at 0555 leaves nothing behind. `os.link` failing with EPERM, EXDEV or ENOTSUP removes staging. The CLI shows these errors without a traceback. |

`test_cli_import_json` gained one assertion, the `Imported 13 nodes and 12 relationships` line. No existing assertion was weakened.

**Confirmed that the new tests catch the defects.** The new `test_import.py`, run against an unmodified `git archive dda0744` export, gives `FAILED (failures=10, errors=2)` across 7 test methods: F1-01, F1-02 reserved IDs, F1-03, Unicode, the `Imported` line, and both CLI/read-error filesystem tests. Three tests also pass on `dda0744`:
- `test_destination_parent_is_a_file`
- `test_destination_directory_not_writable`
- `test_publish_failure_removes_staging`

This confirms that cleanup and destination protection were already intact and are preserved. `test_accepted_ids_survive_browser_url_normalization` also passes on `dda0744`, because those IDs were already accepted and handled. It guards the accepted set going forward.

### Real-browser verification after the fix
Run in headless Chrome 158 over the DevTools protocol, with the scratch driver `cdp_ids.mjs`. For each ID it clicks the row's real button, then reads that row's status and the error line.
- **Imported store with tricky IDs.** Evidence IDs `__proto__`, `constructor`, `...`, `%2e`, `?x#y`, `a\b`, ` . ` and `/`; claim `toString`; decisions `valueOf` and `hasOwnProperty`. Withdraw and then Restore passed for all 8 evidence items, every POST returned 200, and the graph drew 11 of 11 nodes. Server log excerpt: `POST /api/withdraw/%252e 200`, `POST /api/withdraw/%3Fx%23y 200`, `POST /api/withdraw/%20.%20 200`.
- **Copy of the demo store** (`data/decisions.rl` copied to scratch). Withdraw and then Restore passed for E1, E2 and E3, with 9 nodes drawn.
- **`.` and `..`.** `import-json` now refuses them with exit 1 and `evidence[0].id '.' is reserved: browsers rewrite "." and ".." in URLs, so the UI could not address it`, and creates no file.

### Remaining limitations (round 2)
- `.` and `..` are rejected rather than supported. Supporting them would mean moving the ID out of the URL path, which changes the API that Antigravity's suite tests.
- **Unicode normalization.** Visually identical IDs that differ in normalization, such as NFC `é` and NFD `e`+U+0301, count as different IDs. Bidirectional and other invisible format characters (category `Cf`) are allowed.
- **Size limits.** The limits (10 MB, 10,000 nodes, 50,000 relationships) remain **unbenchmarked** defaults.
- **Leftover directories.** After a filesystem failure, parent directories that `import-json` created for `--db` can remain, empty.
- **Simulated failures.** The `EPERM`, `EXDEV` and `ENOTSUP` link failures and the report failure are injected in tests. Every other filesystem case uses the real filesystem. A real filesystem without hard links was not available.
- **Root.** The permission tests skip when run as root; they were not skipped in this run.
- The F-001 limitations below still apply, apart from the corrected hard-link wording.

## F-001 — custom decision graph import (v0.2.0 work)
Run on 2026-12-11 (Asia/Taipei) on macOS arm64 with Python 3.14.0, relate-db 1.6.0 and Node v22.23.1.

### What was added
| File | Purpose |
|---|---|
| `graph_import.py` | New. It loads and validates a `decisiontrace.graph` v1 JSON document, writes it in one transaction to a temporary store, verifies that store, and publishes it with an atomic hard link. |
| `app.py` | New `import-json JSON_FILE` subcommand, which uses `--db` as the destination. The seed graph, the other commands and the report logic are unchanged. |
| `docs/import-schema.md` | Schema and rules. |
| `examples/custom.json` | Synthetic example: 4 evidence, 3 claims, 6 decisions, 12 relationships. |
| `test_import.py` | 29 tests. |
| `README.md` | New import section, limitations and AI disclosure. |

**Not changed:**
- `ui.py`, so every C-002 protection is intact
- `data/decisions.rl`, which keeps SHA-256 `6ba70566…6355` before and after all runs
- `test_app.py`, `tests/independent/` and `requirements.txt`

### Relate behaviour verified for the importer (probe, real relate-db 1.6.0)
- `UNWIND $rows AS r CREATE (:Label {id: r.id, ...})` works with a list-of-maps parameter.
- `autocommit = False` with `commit()` and `rollback()` behaves as expected: a rolled-back store has 0 nodes.
- Unicode and Cypher-injection strings are stored verbatim.
- `UNWIND … MATCH … CREATE` **silently skips** rows whose endpoint doesn't exist. This is why the importer validates every reference first and verifies the edge set afterwards.
- A closed `.rl` file can be published with `os.link`, which raises `FileExistsError` if the target exists.

### Test results
```
$ .venv/bin/python -m unittest -v                     # test_app (17) + test_import (29)
Ran 46 tests in 2.732s
OK
$ .venv/bin/python -B -m unittest discover -s tests/independent -v
Ran 21 tests in 3.382s
OK
```
0 failures, 0 errors, 0 skipped. Node is present, so the JS render tests ran.

| `test_import.py` class | Covers |
|---|---|
| `SuccessfulImportTest` (4) | Example round trip: every node and edge equals the JSON when reopened in a new process. Impact after withdrawing `EV-LOAD`. The CLI `import-json` command. The conservative flag with two supporting evidence. Unicode. Empty collections. |
| `MalformedInputTest` (6) | Truncated JSON (line/column reported). Duplicate keys. `NaN`. A non-object document. Non-UTF-8 input. A missing file. An oversized file. Bad schema or version (`true`, `"1"`, `2`). Unknown fields. Missing collections. An empty graph. Missing, mistyped, blank or control-character fields, all reported in one pass. |
| `ValidationRulesTest` (5) | Duplicate IDs within and across kinds. Invalid statuses (`Withdrawn`, `null`, `true`, a list). Invalid relationship types (including a list), wrong directions, self-dependency, missing or extra fields, duplicate relationships, and dangling `from`/`to`. |
| `InjectionResistanceTest` (3) | Cypher payloads in IDs and titles are stored verbatim. Relationship-type, label and field injection is rejected. A spy on `relate.connect` shows every executed statement is one of the fixed strings. |
| `DestinationProtectionTest` (4) | An existing store is refused and its bytes are unchanged. A dangling symlink is refused. A destination created during the import is not replaced (atomic link). `import-json` without `--db` cannot replace `data/decisions.rl`. |
| `FailureCleanupTest` (4) | Validation failure creates nothing, not even the parent directory. A real Relate `ProgrammingError` mid-write leaves no store and no staging files. A statement that silently creates nothing is caught by verification ("expected 12 relationships, store has 7"), with no store left behind. The CLI error message is checked. |
| `ImportedGraphUiTest` (3) | The API withdraws an ID containing a space, `/` and `α` via percent-encoding. On a live server, a spoofed Host gets 403, Host+Origin rebinding gets 403, and `Origin: null` gets 403, with no write. A same-origin POST succeeds. The real `render(data)` draws 13 nodes and 12 edges with a finite `viewBox`. |

**Mutation checks.** Each safeguard was disabled on a scratch copy, and the tests caught every change:

| Change to `graph_import.py` | Result |
|---|---|
| `os.link` replaced by `os.replace` | 1 failure (race test) |
| staging cleanup removed | 4 failures |
| post-write verification removed | 2 failures |
| duplicate-relationship check removed | 1 failure |

### Manual checks
```
$ python app.py --db demo/custom.rl import-json examples/custom.json   -> 13 nodes, 12 edges, all decisions 'none'
$ python app.py --db demo/custom.rl withdraw EV-LOAD                   -> DEC-INFRA direct; DEC-BETA, DEC-MKT, DEC-GA downstream; DEC-FLOW, DEC-PAY none
$ python app.py --db demo/custom.rl import-json examples/custom.json   -> "demo/custom.rl already exists; refusing to overwrite it." exit=1
```
**Real browser.** Headless Chrome, driven over the DevTools protocol, loaded `http://localhost:8769/` with `ui.py --db demo/custom.rl` and clicked Withdraw, then Restore, for `EV-LOAD`. Both POSTs returned 200 and the evidence status updated each time. A screenshot confirmed the imported graph, the flags and the impact table.

### F-001 limitations
- **No editing.** Import creates a new store only. There is no merge into an existing store, no re-import or update, and no editing.
- **Not stored:** `description` and any per-relationship metadata.
- **Crowded layout.** The UI uses a fixed three-column alphabetical layout. On larger imported graphs edges cross and `DEPENDS_ON` labels overlap. The UI works, but a redesign was out of scope.
- **Filesystem requirement.** Publishing needs a filesystem that supports hard links; the staging directory sits next to the destination. Where links are unsupported, the import leaves no destination and no staging files. *(Corrected in round 2: before round 2 the CLI showed a raw traceback in this case. It now prints "Import failed; nothing was written".)*
- **Limits not tuned.** The size limits (10 MB, 10,000 nodes, 50,000 relationships) are conservative defaults and were not benchmarked.
- **Self-loops.** `DEPENDS_ON` self-loops are rejected on import, even though the traversal itself handles them.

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
1. **No graph editing.** The CLI and UI can withdraw or restore evidence but cannot add or edit evidence, claims or decisions. Since F-001, a whole graph can be imported into a new store.
2. **No history.** Status changes overwrite the current state. There is no immutable audit trail of who withdrew what, or when.
3. **8-hop bound.** Deeper dependents are not flagged. Since round 2 this is disclosed in the UI and README, and the first unflagged layer is reported in `beyond_hop_limit`.
4. **Conservative flagging.** Alternative supporting evidence doesn't clear a flag (intended, per README).
5. **Single writer.** Relate allows one writing connection per store. The UI opens the store only per request, so CLI use works while the UI is idle. A truly simultaneous CLI and UI write was **not tested**.
6. **UI security is scoped to local use.** The server binds to 127.0.0.1 only. Host is validated on every request and Origin on browser POSTs. There is no authentication, CSRF token or TLS, and it isn't intended for network exposure. IPv6 `[::1]` is not served or accepted.
7. **Docs inconsistency.** The Relate Python reference mentions both 1.1.0 and 1.6.0. Only 1.6.0 was tested.
8. **Writes change store bytes.** `withdraw` and `restore` change the bytes of whatever store they open, even after `restore`, because the WAL grows. The README demo now uses the `demo/` copy. Running without `--db` still targets `data/decisions.rl`; reset it with `git checkout data/decisions.rl`.
9. **UI node IDs must be unique across kinds.** The UI keys graph nodes by `id`, so an Evidence and a Claim sharing an ID would overlap in the drawing. The synthetic data has no such collision. Not fixed (out of C-002 scope). Since F-001, imported graphs are guaranteed unique IDs by validation.
10. **Independent suite provenance.** Antigravity's G-003 test suite was run from an uncommitted working copy (hashes above), not from `gemini/review`. It should be committed by Antigravity for reproducibility.
11. **Pending (owner/other agents):**
   - Antigravity and ChatGPT independent review of C-002, and committing the G-003 suite to `gemini/review` (completed in PR #2 `35eda86`)
   - demo video
   - public repo `relate` topic (not yet set on GitHub About sidebar as of G-006 check)
   - Devpost submission
   - owner approval to merge `gemini/import-qa`
12. **Unicode BiDi (`Cf`) known limitation (owner-accepted):** `graph_import.py` rejects `Cc` control characters and `Cs` surrogates, but does **not** reject Unicode `Cf` format characters such as `U+202E`. HTML escaping in `ui.py` prevents HTML/script injection, **not** Unicode visual spoofing (BiDi reordering) risks. Tracked as `@unittest.expectedFailure` in `tests/independent/test_import_acceptance.py` (`test_edge03_bidi_override_known_limitation`).

## G-006 Final Integration Verification (Antigravity, `gemini/import-qa` merged with `origin/main` `e045917`)
- **Historical vs integrated scope:** Sections above record historical per-branch runs (`C-001`, `C-002`, `F-001`). On the integrated `gemini/import-qa` candidate (with `origin/main` `e045917` merged cleanly and `EDGE-03` BiDi split into a dedicated `@unittest.expectedFailure`), all suites ran against real `relate-db==1.6.0` (macOS arm64, Python `3.14.0`, Node.js `v22.23.1`):
  - Standard documented command `.venv/bin/python -B -m unittest -v`: `Ran 57 tests in 3.454s` — **`OK`** (`17` `test_app` + `40` `test_import`).
  - Full integrated suite (`test_app` + `test_import` + `tests/independent/`): **`Ran 100 tests in 10.398s` — `OK (expected failures=1)`**: `99` ordinary passes (`57` engineering + `21` baseline/UI + `16` `IQ-01`–`IQ-16` + `5` ordinary `EDGE` tests), `1` owner-accepted expected failure (`test_edge03_bidi_override_known_limitation`), `0` unexpected failures, `0` errors, `0` skips, `0` unexpected successes.
  - See [`IMPORT_ACCEPTANCE_REPORT.md`](IMPORT_ACCEPTANCE_REPORT.md) for full details.
