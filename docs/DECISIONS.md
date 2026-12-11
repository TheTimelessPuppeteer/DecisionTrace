# Decision log

Owner-approved project decisions, in order. Dates are Asia/Taipei. Evidence for each entry is in the linked PR, tag or document. Task IDs: C = Claude Code, G = Antigravity, F = feature or dataset work, I = integration check.

| # | Date | Decision | Source / evidence |
|---|---|---|---|
| 1 | 2026-12-11 | **Collaboration rules.** Never delete existing data directories; run destructive tests on temporary or dedicated synthetic stores; one branch or worktree per agent, with no direct changes to `main`; evidence-based reporting; inspect every staged file before pushing; the owner approves merges and submission. | C-001 plan amendments A1–A5; [`AGENTS.md`](../AGENTS.md) |
| 2 | 2026-12-11 | **Storage.** Relate by Neo4j as a single-file embedded store (`.rl`), using real `relate-db==1.6.0` and never a mock. | C-001; [`requirements.txt`](../requirements.txt), [`VERIFICATION.md`](../VERIFICATION.md) |
| 3 | 2026-12-11 | **Impact semantics.** Conservative flagging: alternative evidence does not clear a flag. Classification is *direct* or *downstream*, and direct takes precedence. Downstream traversal is bounded at 8 `DEPENDS_ON` hops, and the first unflagged layer is disclosed in `beyond_hop_limit`. `report` is read-only. | C-001 round 2; G-003 TC-06 spec; README "Direct vs downstream" and "Eight-hop limit" |
| 4 | 2026-12-11 | **UI is local-only.** It binds to `127.0.0.1`, checks the Host header strictly on every request, and accepts browser POSTs only from a fixed set of Origins. There is no authentication and it is not for network exposure. | C-001 A5; C-002 (UI-01 to UI-04) |
| 5 | 2026-12-11 | **Pristine demo store.** The interactive demo runs on a `demo/` copy (git-ignored). The committed `data/decisions.rl` stays pristine, with SHA-256 `6ba70566…6355`. | C-002; README demo section |
| 6 | 2026-12-11 | **Baseline release.** PR #1 and PR #2 merged. Annotated tag `v0.1.0` created at `35eda86` after 38/38 tests passed in an isolated export. | I-002 |
| 7 | 2026-12-11 | **Graph import (F-001).** Custom graphs import through the versioned schema `decisiontrace.graph` v1. Import creates new stores only. The whole file is validated before anything is written; the graph is written to a temporary store, verified, and published with an atomic hard link that refuses to overwrite; every statement is fixed and parameterized. | F-001; [`docs/import-schema.md`](import-schema.md) |
| 8 | 2026-12-12 | **Reserved IDs.** `.` and `..` are rejected as node IDs because browsers rewrite these URL path segments. | PR #3 review F1-02 |
| 9 | 2026-12-12 | **Post-publish report failure.** If the follow-up report fails after a successful import, `import-json` exits **3**, reports on stderr that the store was created, and still propagates `KeyboardInterrupt` and `SystemExit`. | PR #3 round 3 (EDGE-05); C-004 |
| 10 | 2026-12-12 | **EDGE-03 accepted.** Unicode `Cf` format characters, such as BiDi override `U+202E`, are not rejected on import. Accepted as a documented, non-blocking known limitation with no schema change. It is tracked as the expected failure `test_edge03_bidi_override_known_limitation`. | C-004, C-006; G-006 |
| 11 | 2026-12-12 | **PR #3 merged** (F-001) at approved head `fbb569e`. Merge commit `e045917`. | C-004; PR #3 |
| 12 | 2026-12-12 | **North Star dataset accepted.** `examples/north-star-team.json` is a demonstration dataset modeled on DecisionTrace's public GitHub development history, with simulated evidence-withdrawal scenarios. It is a narrow, owner-approved exception to the synthetic-data rule. | C-006; [`AGENTS.md`](../AGENTS.md), [`NORTH_STAR_PROVENANCE.md`](f002/NORTH_STAR_PROVENANCE.md) |
| 13 | 2026-12-12 | **PR #4 merged** (F-002/G-005/G-006) at approved head `fe42c5f`. Merge commit `e4235d4`. The full suite is 100 tests: 99 ordinary passes and 1 expected failure. | C-005 review; C-006; PR #4 |
| 14 | 2026-12-12 | **LICENSE deferred.** The license decision is deferred until after the hackathon, so the repository currently has no LICENSE file. | C-006 |
| 15 | 2026-12-12 | **Feature freeze** is active. Only documentation and submission-readiness work is allowed. | C-006 |

Merges, releases, tags, repository settings (topics, visibility) and the Devpost submission each still need explicit owner approval.
