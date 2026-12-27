"""No leftover git merge-conflict markers in the app's code, templates, styles or tests.

A half-resolved merge once left these markers in the exam workspace, and students saw them
in the page header. This catches it before a merge reaches dev."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKER = re.compile(r"^(<{7} |={7}$|>{7} )", re.MULTILINE)
CHECKED = ("app", "database", "tests", "worker", "scripts")
SUFFIXES = {".py", ".html", ".js", ".css", ".sql"}


def test_no_merge_conflict_markers():
    found = []
    for folder in CHECKED:
        for path in (ROOT / folder).rglob("*"):
            if path.suffix in SUFFIXES and path.is_file() and "__pycache__" not in path.parts:
                text = path.read_text(encoding="utf-8", errors="ignore")
                for match in MARKER.finditer(text):
                    line = text.count("\n", 0, match.start()) + 1
                    found.append(f"{path.relative_to(ROOT)}:{line}")
    assert not found, "Merge-conflict markers left in: " + ", ".join(found)
