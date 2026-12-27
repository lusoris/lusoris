#!/usr/bin/env python3
"""Render the folded upstream table and plain-text summary counts in README.md from upstream.json.

Usage: render.py            rewrite the table and the upstream counts, each between its two markers
       render.py --check    exit 1 when README.md differs from what the data gives, or the total is wrong
       render.py selftest
A project links to its own page, never to a single pull request: a link to one would post a reference into that
project's thread.
"""
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
START, END = "<!-- upstream:start -->", "<!-- upstream:end -->"
COUNT_START, COUNT_END = "<!-- upstream-count:start -->", "<!-- upstream-count:end -->"
GREEN = "2ea44f"
SINGLE_ITEM_RE = re.compile(r"/(?:pulls?|issues?)/\d+")


def single_item(project):
    return any(bool(SINGLE_ITEM_RE.search(project.get(k) or "")) for k in ("url", "merged_url"))


def badge(project):
    label, message = quote(project["name"].replace("-", "--"), safe=""), quote(f"{project['merged']} merged", safe="")
    logo = f"?logo={project['logo']}&logoColor=white" if project.get("logo") else ""
    return f"[![{project['name']}: {project['merged']} merged](https://img.shields.io/badge/{label}-{message}-{GREEN}{logo})]({project.get('merged_url', '')})"


def section(data):
    rows = "\n".join(f"| [{p['name']}]({p['url']}) | [{p['merged']}]({p.get('merged_url', '')}) |" for p in data["projects"])
    return f"{START}\n| Project | Merged |\n| :-- | --: |\n{rows}\n{END}"


def problems(data):
    out = []
    if sum(p["merged"] for p in data["projects"]) != data["merged_total"]:
        out.append("merged_total is not the sum of the projects")
    out += [f"{p['name']}: missing merged_url" for p in data["projects"]
            if not p.get("merged_url")]
    out += [f"{p['name']}: link names a single pull request or issue" for p in data["projects"]
            if single_item(p)]
    return out


def count_phrase(data):
    """Plain-text upstream counts for the summary, generated from the same data as the table."""
    return f"{COUNT_START}{data['merged_total']} of my pull requests are merged across {len(data['projects'])} projects{COUNT_END}"


def replace(text, block, start=START, end=END):
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
        raise SystemExit(f"README.md needs exactly one {start} before one {end}")
    return text[:text.index(start)] + block + text[text.index(end) + len(end):]


def render(text, data):
    """The page with both generated parts rewritten from the data."""
    return replace(replace(text, section(data)), count_phrase(data), COUNT_START, COUNT_END)


def refused(text, data):
    """True when render stops on this page instead of writing it."""
    try:
        render(text, data)
    except SystemExit:
        return True
    return False


def count_cases(data):
    """Plain-text upstream counts: agreeing with the table after a count change, and refused when a marker is missing or misplaced."""
    page = f"a {COUNT_START}old{COUNT_END} b\n{START}\nold\n{END}\n"
    done = render(page, data)
    more = dict(data, merged_total=4, projects=[*data["projects"], {"name": "E", "url": "https://example.org/e", "merged": 1, "merged_url": "https://example.org/e/pulls?q=is%3Amerged"}])
    moved = render(done, more)
    return [
        ("the plain-text sentence holds the total and the project count and keeps the text around it",
         done.startswith(f"a {COUNT_START}3 of my pull requests are merged across 2 projects{COUNT_END} b\n")),
        ("planted count change: sentence and table move together",
         "4 of my pull requests are merged across 3 projects" in moved and "| [E](https://example.org/e) |" in moved),
        ("rendering twice changes nothing, the sentence included", render(done, data) == done),
        ("no count marker is refused", refused(f"{START}\nold\n{END}\n", data)),
        ("a second count marker pair is refused", refused(page + f"{COUNT_START}x{COUNT_END}\n", data)),
        ("count markers in the wrong order are refused", refused(f"{COUNT_END}x{COUNT_START}\n{START}\n{END}\n", data)),
        ("no table marker is still refused", refused(f"{COUNT_START}x{COUNT_END}\n", data)),
    ]


PROFILE_ANCHORS = ("goals", "how-i-work", "upstream", "contact", "sponsoring")


def profile_problems(text):
    """Keep shared section links and an evidence link in each featured project row."""
    errors = [f"expected one profile anchor: {name}" for name in PROFILE_ANCHORS
              if text.count(f'<a name="{name}"></a>') != 1]
    projects = text.partition("### Projects\n")[2].partition('<a name="how-i-work">')[0]
    rows = [line for line in projects.splitlines() if line.startswith("- ")]
    if not rows or any(not re.search(r"\]\(https://github\.com/[^/ ]+/[^/ ]+/blob/[^/ ]+/README\.md\)", row)
                       for row in rows):
        errors.append("each featured project needs a source README link")
    work = text.partition('<a name="how-i-work"></a>')[2].partition('<a name="upstream"></a>')[0]
    for source in ("AGENTS.md", "upstream.json"):
        if f"](https://github.com/lusoris/lusoris/blob/main/{source})" not in work:
            errors.append(f"missing work evidence: {source}")
    return errors


def profile_cases():
    """Check the published profile and fixtures with broken anchors or evidence links."""
    page = (ROOT / "README.md").read_text(encoding="utf-8")
    return [
        ("missing work evidence", bool(profile_problems(page.replace("/upstream.json)", "/)")))),
        ("profile links intact", not profile_problems(page)),
        ("lost section link", bool(profile_problems(page.replace('name="goals"', 'name="gone"')))),
        ("duplicate section link", bool(profile_problems(page + '<a name="contact"></a>'))),
        ("missing project evidence", bool(profile_problems(page.replace("/README.md)", "/)", 1)))),
    ]


def selftest():
    """Run the renderer and profile checks and report failing cases by name."""
    data = {"merged_total": 3, "projects": [{"name": "A-b", "url": "https://example.org/a", "merged_url": "https://example.org/a/pulls?q=is%3Amerged", "merged": 1, "logo": "x"},
                                            {"name": "C d", "url": "https://example.org/c", "merged_url": "https://example.org/c/pulls?q=is%3Amerged", "merged": 2, "logo": ""}]}
    page = f"top\n{START}\nold\n{END}\nbottom\n"
    done = replace(page, section(data))
    cases = [
        ("section is replaced, rest kept", done.startswith("top\n") and done.endswith("\nbottom\n") and "old" not in done),
        ("a dash in a name is escaped for the badge", "/badge/A--b-1%20merged-" in badge(data["projects"][0])),
        ("a space in a name is encoded", "/badge/C%20d-2%20merged-" in badge(data["projects"][1])),
        ("no logo, no logo parameter", "C%20d-2%20merged-2ea44f)" in badge(data["projects"][1])),
        ("rendering twice changes nothing", replace(done, section(data)) == done),
        ("a wrong total is found", problems(dict(data, merged_total=4)) == ["merged_total is not the sum of the projects"]),
        ("good data has no problem", problems(data) == []),
        ("a row renders name->url and count->merged_url", "| [A-b](https://example.org/a) | [1](https://example.org/a/pulls?q=is%3Amerged) |" in section(data)),
        ("a badge links merged_url", "](https://example.org/a/pulls?q=is%3Amerged)" in badge(data["projects"][0])),
        ("a missing merged_url is a problem", "X: missing merged_url" in problems({"merged_total": 1, "projects": [{"name": "X", "url": "https://example.org/x", "merged": 1}]})),
        ("/pulls?q=... passes", problems({"merged_total": 1, "projects": [{"name": "X", "url": "https://example.org/x", "merged_url": "https://github.com/o/r/pulls?q=is%3Amerged", "merged": 1}]}) == []),
        ("/pull/12 and /pulls/12 fail", "X: link names a single pull request or issue" in problems({"merged_total": 1, "projects": [{"name": "X", "url": "https://example.org/x", "merged_url": "https://github.com/o/r/pull/12", "merged": 1}]})
                                     and "X: link names a single pull request or issue" in problems({"merged_total": 1, "projects": [{"name": "X", "url": "https://example.org/x", "merged_url": "https://github.com/o/r/pulls/12", "merged": 1}]})),
    ]
    cases += count_cases(data) + profile_cases()
    bad = [name for name, ok in cases if not ok]
    if bad:
        raise SystemExit(f"selftest failed: {bad}")
    print(f"selftest ok: {len(cases)} cases")
    return 0


def main(argv):
    """Validate or refresh the README from upstream.json, or run the self-tests."""
    if argv[1:] == ["selftest"]:
        return selftest()
    data = json.loads((ROOT / "upstream.json").read_text(encoding="utf-8"))
    found = problems(data)
    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    found.extend(profile_problems(text))
    wanted = render(text, data)
    if argv[1:] == ["--check"]:
        if wanted != text:
            found.append("README.md is not what upstream.json gives; run tools/render.py")
        for line in found:
            print(line)
        return 1 if found else 0
    if argv[1:]:
        print(__doc__.strip())
        return 2
    if found:
        raise SystemExit("; ".join(found))
    readme.write_text(wanted, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
