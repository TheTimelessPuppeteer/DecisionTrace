# Independent QA & Regression Test Suite (`tests/independent/`)

Reproducible tests created during DecisionTrace **G-003** regression acceptance testing against `relate-db==1.6.0`.

## Files
- `test_baseline_tc01_tc12.py`: Reproducible implementation of baseline cases `TC-01` through `TC-12` (with G-003 approved `impact` + `direct` precedence spec for `TC-06`).
- `test_regression_and_ui.py`: Read-only audit of `data/decisions.rl`, live HTTP server tests (`ui.py`), Host/Origin security tests, URL-encoding test, and Node.js execution of `ui.py`'s inline JS `render(data)` across normal, XSS, empty-graph, and missing-title edge cases.
- `test_import_acceptance.py`: Independent acceptance tests (`IQ-01`–`IQ-16` and `EDGE-01`–`EDGE-05`) for `decisiontrace.graph` v1 JSON import and `examples/north-star-team.json`.

## How to Run
Full suite: 100 tests, covering the engineering tests and all independent tests. Run it from the repository root. The expected result is `OK (expected failures=1)`, with the expected failure being `test_edge03_bidi_override_known_limitation`.

```sh
.venv/bin/python -B -m unittest test_app test_import tests.independent.test_baseline_tc01_tc12 tests.independent.test_regression_and_ui tests.independent.test_import_acceptance
```

Independent tests only (43) against the current working tree:

```sh
.venv/bin/python -B -m unittest discover -s tests/independent -v
```

Run against any isolated checkout / detached worktree by setting `DECISIONTRACE_TARGET_DIR`:

```sh
DECISIONTRACE_TARGET_DIR=/path/to/checkout .venv/bin/python -B -m unittest discover -s tests/independent -v
```

Notes:
- Requires `relate-db==1.6.0` in the active Python environment.
- JS rendering tests in `test_regression_and_ui.py` require `node` on `PATH`.
- All write/mutation tests operate strictly inside `tempfile.TemporaryDirectory()` and never modify `data/decisions.rl`.
