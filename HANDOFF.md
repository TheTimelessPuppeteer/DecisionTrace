# North Star AI Team — Engineering handoff

Deadline: 2026-12-12 10:00 Asia/Taipei. Working title DecisionTrace; scope provisional.

## Claude Code — implementation and verification
Read README.md, app.py, test_app.py. Install relate-db in a local virtualenv, report package version, execute the integration test against actual Relate and fix API/Cypher incompatibilities. Do not substitute another database or mock a pass. Confirm the closed/reopened persistent store and commit a sanitized example. Pin the verified package version. Add a small local UI if time allows: graph nodes and edges retrieved from Relate, withdrawal/restoration and direct/downstream flags. Keep CLI tests. Record exact commands, outputs, remaining limitations and file diffs. Do not publish without owner approval.

## Gemini / Antigravity — independent review
Read the official Devpost rules and Relate docs. Independently audit the use of Relate, the impact traversal (including duplicates, depth bound and unrelated decisions), the evidence semantics and the submission requirements. Compare relevant tools with cited evidence; do not claim novelty without research. In a separate copy or branch, reproduce the tests if possible and report exact results or blockers. Review actual changes by Claude after they exist. Propose the smallest high-value improvements, then draft a 90-second demo storyboard. Do not overwrite Claude's work or publish without owner approval.

## Shared reporting format
- Facts and verified commands/results
- Assumptions / unknowns / risks
- Changed files / commit hash, if any
- Reproduction steps
- Next blocking decision

## Submission gate
Actual Relate works; persistence verified; README; public GitHub repo with topic relate; disclosed tools; 1–2 minute demo accessible to judges; owner approves final submission. No fabricated execution evidence, user validation, reviews or performance claims.
