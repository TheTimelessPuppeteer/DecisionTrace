"""Independent QA & regression test suite for DecisionTrace (G-003)."""
import importlib.util
import os
import sys
from pathlib import Path


def get_target_dir() -> Path:
    """Return the DecisionTrace directory under test (defaults to repo root)."""
    override = os.environ.get('DECISIONTRACE_TARGET_DIR')
    if override:
        return Path(override).resolve()
    return Path(__file__).resolve().parents[2]


def load_target_module(name: str):
    """Load a module (e.g. 'app' or 'ui') from get_target_dir() without cross-contaminating."""
    target_dir = get_target_dir()
    target_str = str(target_dir)
    if target_str not in sys.path:
        sys.path.insert(0, target_str)
    spec = importlib.util.spec_from_file_location(name, target_dir / f'{name}.py')
    if spec is None or spec.loader is None:
        raise ImportError(f'Cannot load {name}.py from {target_dir}')
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod
