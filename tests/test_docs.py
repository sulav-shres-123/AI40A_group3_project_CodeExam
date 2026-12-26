"""The documentation matches the application: endpoints, tables and links."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SKIP = {"venv", ".venv", "node_modules", ".git"}
PAGES = sorted(path for path in ROOT.rglob("*.md")
               if not SKIP & set(path.relative_to(ROOT).parts))


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def headings(text):
    """The anchors GitHub makes from the headings of a page."""
    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    found = set()
    for title in re.findall(r"^#+ +(.+?) *$", text, flags=re.MULTILINE):
        title = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", title).lower()
        found.add(re.sub(r"[^\w\- ]", "", title).replace(" ", "-"))
    return found


def test_every_api_endpoint_is_documented(app):
    documented = read("docs/api.md")
    routes = {re.sub(r"<\w+:(\w+)>", r"<\1>", rule.rule)
              for rule in app.url_map.iter_rules() if rule.rule.startswith("/api/")}
    assert routes
    assert sorted(route for route in routes if f"`{route}`" not in documented) == []


def test_every_table_is_documented():
    tables = re.findall(r"^CREATE TABLE (\w+)", read("database/schema.sql"), flags=re.MULTILINE)
    documented = re.findall(r"^\| `(\w+)` \|", read("docs/database.md"), flags=re.MULTILINE)
    assert sorted(documented) == sorted(tables)
    assert f"{len(tables)} tables" in read("docs/database.md")
    assert f"{len(tables)} tables" in read("docs/architecture.md")


@pytest.mark.parametrize("page", PAGES, ids=lambda path: path.relative_to(ROOT).as_posix())
def test_links_inside_the_repository_work(page):
    text = re.sub(r"```.*?```", "", page.read_text(encoding="utf-8"), flags=re.DOTALL)
    broken = []
    for link in re.findall(r"\]\(([^)\s]+)\)", text):
        if re.match(r"[a-z]+:", link):
            continue                                   # a website or an email address
        name, _, anchor = link.partition("#")
        target = (page.parent / name).resolve() if name else page
        if not target.exists():
            broken.append(link)
        elif anchor and target.suffix == ".md" \
                and anchor not in headings(target.read_text(encoding="utf-8")):
            broken.append(link)
    assert broken == []
