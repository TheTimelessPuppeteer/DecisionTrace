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
python app.py init
python app.py withdraw E2
python app.py report
python app.py restore E2
python ui.py            # local UI at http://127.0.0.1:8000 (Ctrl+C to stop)
```

Verified demo (relate-db 1.6.0, see `VERIFICATION.md`): E2 withdrawal flags D1 (direct) and D2 (downstream); D3 remains unflagged. Reopening the store in a new process preserves the withdrawal. Restoring E2 clears those flags.

The UI (`ui.py`, stdlib only, bound to 127.0.0.1) draws the Evidence → Claim → Decision graph from edges read from Relate, with Withdraw/Restore buttons and direct/downstream review flags. Use `python ui.py --db /path/to/other.rl --port 8000` to point it elsewhere.

## Where the data lives
`data/decisions.rl` is a committed synthetic demo store in its clean seeded state (all evidence valid). Relate keeps the WAL inside the single `.rl` file; no companion files were created. Tests use temporary stores and never touch it. Never commit real personal records or credentials. Use `--db /path/to/other.rl` before the subcommand to select a separate database. `init` is non-destructive and seeds an empty graph only.

## Status / limitations
Real Relate integration verified on macOS arm64, Python 3.14.0, relate-db 1.6.0 (7 tests: persistence, multi-process CLI, 8-hop boundary, cycles, diamonds, duplicates, UI API); other platforms not yet tested. Only the built-in seed graph can be used; there is no command to add or edit evidence, claims or decisions. No agent integration. The eight-hop bound is intentional for the demo, not suitable as an unlimited guarantee. Status changes overwrite current state rather than maintaining an immutable history. Product usefulness and novelty are hypotheses. This is not yet a submission-ready project.

## References
- https://relatedb.ai/docs/get-started/python/
- https://relatedb.ai/docs/reference/api/python/
- https://relate.devpost.com/rules

## AI disclosure (draft; update before submission)
ChatGPT assisted with the initial design, code, documentation, and tests, and reviewed Claude Code's C-001 plan. Claude Code (Claude Opus 5.5) installed and ran real relate-db 1.6.0, extended the tests, wrote `ui.py`, `AGENTS.md` and `VERIFICATION.md`, and updated this README. Gemini/Antigravity review has not occurred yet.
