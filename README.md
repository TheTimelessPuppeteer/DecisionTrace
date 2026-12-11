# DecisionTrace (working title)

Trace which AI-assisted project decisions need review when supporting evidence is withdrawn.

## Use case
A project team may rely on claims made from tests or assumptions. When one source is withdrawn, decisions depending on that claim and downstream decisions should be reviewed. DecisionTrace identifies this blast radius; it does not decide whether a claim is true or automatically reverse decisions. The sample data are fictional.

## How it uses Relate
- Mode: persistent single-file embedded graph, `data/decisions.rl`.
- Why: an inspectable, portable local store without a server or credentials.
- Graph: Evidence -SUPPORTS-> Claim <-RELIES_ON- Decision <-DEPENDS_ON- Decision.
- Cypher traverses dependencies up to eight hops after identifying withdrawn evidence. The demo uses a conservative flag: alternative evidence does not automatically remove a flag. No withdrawal flag does not imply correctness.
- Python package: `relate-db` (import `relate`). No runtime LLM or paid API required.

## Setup and run (macOS / Linux)
Requires Python 3.9+ on a supported platform; verify wheel availability for your platform.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
```

### Interactive demo on an independent copy (keeps the committed store pristine)
`withdraw` and `restore` write to the store they open, so run the demo against a copy. `demo/` is git-ignored.

```sh
mkdir -p demo && cp data/decisions.rl demo/decisions.rl   # fresh copy of the synthetic store
python app.py --db demo/decisions.rl withdraw E2
python app.py --db demo/decisions.rl report
python app.py --db demo/decisions.rl restore E2
python ui.py --db demo/decisions.rl   # local UI at http://127.0.0.1:8000 or http://localhost:8000 (Ctrl+C to stop)
```

To reset, copy `data/decisions.rl` over `demo/decisions.rl` again. `python app.py --db demo/other.rl init` also builds an equivalent fresh store. If you ran commands without `--db` and modified the committed store, restore it with `git checkout data/decisions.rl`.

Verified demo (relate-db 1.6.0, see `VERIFICATION.md`): E2 withdrawal flags D1 (`REVIEW REQUIRED (DIRECT)`) and D2 (`REVIEW REQUIRED (DOWNSTREAM)`); D3 remains `NO WITHDRAWAL FLAG`. Reopening the store in a new process preserves the withdrawal. Restoring E2 clears those flags.

The UI (`ui.py`, stdlib only, bound to 127.0.0.1) draws the Evidence → Claim → Decision graph from edges read from Relate, with Withdraw/Restore buttons and direct/downstream review flags. Use `--db` and `--port` to point it elsewhere. Every request must carry `Host: 127.0.0.1:<port>` or `Host: localhost:<port>`; other Host values are refused (403), which blocks DNS rebinding. Mutations from a browser must also send an `Origin` of `http://127.0.0.1:<port>` or `http://localhost:<port>`. Non-browser clients such as `curl` send no Origin and are accepted.

**Direct vs downstream.** *Direct*: the decision itself `RELIES_ON` a claim supported by withdrawn evidence. *Downstream*: the decision only `DEPENDS_ON` (transitively) a directly affected decision. If both apply, direct wins.

**Eight-hop limit.** Downstream traversal follows at most 8 `DEPENDS_ON` hops (`MAX_HOPS` in `app.py`). Decisions further away are **not flagged**. When this truncation happens, the report lists the first unflagged layer in `beyond_hop_limit`, and the UI shows a warning.

## Import your own decision graph
Describe your graph in JSON using the versioned format `decisiontrace.graph` v1. It is fully specified in [`docs/import-schema.md`](docs/import-schema.md); synthetic examples are in [`examples/custom.json`](examples/custom.json) and [`examples/north-star-team.json`](examples/north-star-team.json). Then import it into a **new** store:

```sh
python app.py --db demo/custom.rl import-json examples/custom.json
python app.py --db demo/custom.rl withdraw EV-LOAD     # flags DEC-INFRA (direct) and DEC-BETA, DEC-MKT, DEC-GA (downstream)
python ui.py --db demo/custom.rl
```

- **Validation:** the whole file is checked before anything is written. That covers:
  - required fields and types
  - IDs unique across all node kinds, and the reserved IDs `.` and `..`, which browsers rewrite in URLs
  - evidence status
  - relationship types and directions, duplicate relationships and dangling references
  - invalid Unicode: non-UTF-8 bytes, a BOM, unpaired surrogates and control characters (`Cc`). **Known limitation:** Unicode `Cf` format characters (such as BiDi override `U+202E`) are **not** rejected; HTML escaping in `ui.py` prevents HTML/script injection, **not** Unicode visual spoofing risks.

  All problems are reported at once.
- **Write and publish:** the graph is written to a temporary store, verified, and only then published. An import never overwrites an existing path, including the committed `data/decisions.rl`. A failed import, including one caused by a filesystem error, leaves no store and no staging files.
- **Messages and exit codes:**
  - success: `Imported N nodes and M relationships into PATH` on stderr, then the report on stdout
  - exit 1: the import was refused or failed, and nothing was written
  - exit 3: the store **was** created but the report printed afterwards failed. Don't re-import; run `report` instead.
- **Size limits:** 10 MB, 10,000 nodes and 50,000 relationships. These are conservative, **unbenchmarked** defaults.
- **Injection safety:** statements are fixed strings, labels and relationship types come from a whitelist, and every value is a Cypher parameter.

## Where the data lives
`data/decisions.rl` is a committed synthetic demo store in its clean seeded state (all evidence valid). Relate keeps the WAL inside the single `.rl` file; no companion files were created. Tests use temporary stores and never touch it. Never commit real personal records or credentials. Use `--db /path/to/other.rl` before the subcommand to select a separate database. `init` is non-destructive and seeds an empty graph only. Only `init` creates or seeds a store. `report` opens the store read-only and never writes. `report`, `withdraw`, `restore` and `ui.py` refuse to run on a missing store instead of creating one.

## Status / limitations
Real Relate integration verified on macOS arm64, Python 3.14.0, relate-db 1.6.0 (`v0.1.0` baseline: 17 engineering tests + 21 independent tests; integrated `F-001`/`F-002`/`G-006` candidate: 100 tests total = 99 ordinary passes + 1 owner-accepted `@unittest.expectedFailure` for Unicode BiDi `Cf`, 0 unexpected failures/errors/skips; see `VERIFICATION.md` and `IMPORT_ACCEPTANCE_REPORT.md`). Other platforms not yet tested. You can import your own graph into a new store (`import-json`, merged on `main`), but there is no command to edit an existing graph beyond withdrawing or restoring evidence. No agent integration. The eight-hop bound is intentional for the demo, not suitable as an unlimited guarantee (see above). Status changes overwrite current state rather than maintaining an immutable history. Unicode `Cf` BiDi characters are not rejected on import (HTML escaping does not prevent visual spoofing). Product usefulness and novelty are hypotheses. Remaining Devpost submission gates: demo video and adding the `relate` topic on GitHub.

## References
- https://relatedb.ai/docs/get-started/python/
- https://relatedb.ai/docs/reference/api/python/
- https://relate.devpost.com/rules

## AI disclosure (draft; update before submission)
The human project owner sets direction and approves merges and submission. AI tools contributed as follows; each worked on its own branch or worktree.
- **ChatGPT**: initial product design, prototype code (`app.py`, the first `test_app.py`), first README and `HANDOFF.md`. It also reviewed and amended Claude Code's C-001 plan, reviewed Antigravity's G-003 acceptance results, specified the C-002 fixes, specified F-001, and reviewed PR #3 (findings F1-01 to F1-03).
- **Claude Code (Claude Opus 5.5)**, branch `claude/core`, tasks C-001 and C-002:
  - installed and ran real relate-db 1.6.0 and pinned the version
  - extended the tests
  - made `report` read-only and added direct/downstream classification and hop-limit disclosure
  - wrote `ui.py` and fixed the UI defects UI-01 to UI-04
  - wrote `AGENTS.md` and `VERIFICATION.md`, and updated this README
  - F-001, branch `claude/import`: custom graph import (`graph_import.py`, `import-json`, `docs/import-schema.md`, `examples/custom.json`, `test_import.py`), then fixes for ChatGPT's PR #3 review (F1-01 to F1-03, Unicode and filesystem errors)
- **Antigravity (Gemini)**, branches `gemini/review` and `gemini/import-qa`:
  - independent technical review (`REVIEW.md`, G-001) and independent test report (`INDEPENDENT_TESTS.md`, G-002)
  - G-003 regression acceptance (`REGRESSION_REPORT.md`, finding UI-01 to UI-04) and G-004 final acceptance (`FINAL_ACCEPTANCE.md`, 21/21 pass)
  - F-002 North Star dataset (`examples/north-star-team.json`, provenance, storyboard v2) and independent test suite (`tests/independent/`)
  - G-005/G-006 import & final integration acceptance (`IMPORT_ACCEPTANCE_REPORT.md`)
