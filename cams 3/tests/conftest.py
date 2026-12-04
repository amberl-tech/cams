"""
Shared pytest setup for the CAMS test suite.

- Every test runs against a brand-new, empty SQLite file in a temp folder,
  so the real cams.db in the project is never touched.
- Each test's first docstring line is "ID | Area | Expected result"; the
  results are written to tests/results.json so tests/make_report.py can
  build the Excel test-results workbook.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

# db.py calls init_db() at import time using a relative "cams.db" path.
# Import it from inside a throwaway folder so the project's cams.db is untouched.
_IMPORT_DIR = tempfile.mkdtemp(prefix="cams_import_")
_old_cwd = os.getcwd()
os.chdir(_IMPORT_DIR)
import db  # noqa: E402
import services  # noqa: E402
os.chdir(_old_cwd)


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    """Point CAMS at a new empty database and seed the default admin."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "cams.db")
    db.init_db()
    services.seed_default_admin()
    yield tmp_path / "cams.db"


# ---------------------------------------------------------------- reporting
_RESULTS = []


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.when == "call" or (rep.when == "setup" and rep.outcome != "passed"):
        doc = (item.function.__doc__ or "").strip()
        first, _, rest = doc.partition("\n")
        parts = [p.strip() for p in first.split("|")]
        while len(parts) < 3:
            parts.append("")
        msg = ""
        if rep.outcome != "passed":
            crash = getattr(rep.longrepr, "reprcrash", None)
            msg = crash.message if crash else str(rep.longrepr)[-500:]
        _RESULTS.append({
            "id": parts[0],
            "area": parts[1],
            "expected": parts[2],
            "steps": " ".join(rest.split()),
            "test": item.nodeid,
            "outcome": rep.outcome,
            "message": msg,
        })


def pytest_sessionfinish(session, exitstatus):
    out = Path(__file__).parent / "results.json"
    # Merge with results from other runs (service tests and UI tests run separately)
    existing = []
    if out.exists() and os.environ.get("CAMS_APPEND_RESULTS"):
        existing = json.loads(out.read_text())
    seen = {r["test"] for r in _RESULTS}
    merged = [r for r in existing if r["test"] not in seen] + _RESULTS
    out.write_text(json.dumps(merged, indent=2))
