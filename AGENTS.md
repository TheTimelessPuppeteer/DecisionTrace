# AGENTS.md — North Star AI Team collaboration rules

These rules apply to every human and AI contributor (ChatGPT, Claude Code, Gemini/Antigravity, others).

## Branches and worktrees
- Each agent works on its own branch, in its own git worktree or copy, for example `claude/core` or `gemini/review`.
- Never commit, push or force-push to `main`. Changes reach `main` only through a pull request.
- Don't overwrite, rebase or force-push another agent's branch. Propose changes through your own branch or a PR comment.
- Don't run destructive operations on shared state, such as deleting data directories or resetting someone else's work. Use temporary directories or a dedicated synthetic database (`--db /tmp/...`) for destructive tests.

## Evidence-based reporting
- Report only what you actually ran. Include exact commands, exact output (or a faithful excerpt), the tool and package versions, and the platform.
- Never fabricate test results, execution logs, reviews, user validation, benchmarks or performance claims.
- Never mock or substitute the Relate database to make a test pass. If real Relate cannot run, report the blocker and the error output.
- Clearly separate verified facts from assumptions and unknowns. Mark expected-but-unverified results as such.
- Use the shared reporting format in `HANDOFF.md`: facts, assumptions/risks, changed files and commits, reproduction steps, next blocking decision.

## Data and secrets
- Never commit credentials, tokens, `.env` files, or real personal or customer data. All demo data must be synthetic.
  - **Owner-approved exception (C-006, 2026-12-12):** `examples/north-star-team.json` (the North Star dataset) is allowed. A demonstration dataset modeled on DecisionTrace's public GitHub development history, with simulated evidence-withdrawal scenarios.
    - The exception is limited to that file.
    - It contains only public project metadata, such as commit, PR and tag references and team-role names, and no personal or customer data.
    - Every other rule in this section still applies to it and to all other data.
- Before pushing, inspect every staged file (`git diff --cached --stat`, then review each file). That includes binary stores such as `data/decisions.rl`: check them for non-synthetic content and local paths.

## Approval gates
- Merging any PR into `main` requires owner approval.
- Final submission (Devpost entry, demo video publication, repository visibility or topic changes) requires owner approval.
- Disclose AI tool contributions accurately in the README. Record what each tool actually did.
