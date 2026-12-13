"""build_bundles.py - generate the 5 knowledge-base variants from your sheet.

Run:  python build_bundles.py
Needs: pip install openpyxl
Put this file in the same folder as your .xlsx (or change SHEET below).

Rule that keeps the experiment fair: every variant must contain the SAME
facts. Only the structure (frontmatter, links, index) may differ.
"""
import shutil
from pathlib import Path

import openpyxl

SHEET = "okf_synthetic_v1.xlsx"
OUT = Path("bundles")


# ---------- helpers ----------

def load_entities(path=SHEET):
    """Return one dict per row of the 'OKF Entities' sheet."""
    ws = openpyxl.load_workbook(path)["OKF Entities"]
    rows = list(ws.iter_rows(values_only=True))
    header, data = rows[0], rows[1:]
    return [dict(zip(header, r)) for r in data if r[0]]


def check_links(entities):
    """Print any related_to that does not match a real entity."""
    names = {e["entity"] for e in entities}
    ok = True
    for e in entities:
        target = e.get("related_to")
        if target and target not in names:
            print(f"BROKEN LINK: {e['entity']} -> {target}")
            ok = False
    return ok


def write(variant, filename, text):
    """Write one file into bundles/<variant>/<filename>."""
    path = OUT / variant / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


# ---------- the 5 variants ----------

def build_v1_plain(entities):
    """V1: plain text files, nothing else."""
    for e in entities:
        title = f"# {e['entity']}"
        text = f"{title}\n\n{e['fact']}"
        write("v1_plain", f"{e['entity']}.md", text)


def build_v2_frontmatter(entities):
    """V2 = V1 + YAML frontmatter (type, owner) at the top of each file."""
    for e in entities:
        frontmatter = f"---\ntype: {e['type']}\nowner: {e['owner_team']}\n---\n\n"
        text = frontmatter + f"# {e['entity']}\n\n{e['fact']}"
        write("v2_frontmatter", f"{e['entity']}.md", text)


def build_v3_links(entities):
    """V3 = V1 + a markdown link to the related_to file."""
    for e in entities:
        text = f"# {e['entity']}\n\n{e['fact']}"
        target = e["related_to"]
        if target:
            text += f"\n\nRelated: [{target}]({target}.md)"
        write("v3_links", f"{e['entity']}.md", text)


def build_v4_index(entities):
    """V4 = V1 + index.md listing every file with a one-line summary."""
    lines = ["# Index", ""]
    for e in entities:
        write("v4_index", f"{e['entity']}.md", f"# {e['entity']}\n\n{e['fact']}")
        first = e["summary"]
        lines.append(f"- [{e['entity']}]({e['entity']}.md): {first}")
    write("v4_index", "index.md", "\n".join(lines))


def build_v5_full(entities):
    """V5 = frontmatter + links + index."""
    lines = ["# Index", ""]
    for e in entities:
        frontmatter = f"---\ntype: {e['type']}\nowner: {e['owner_team']}\n---\n\n"
        text = frontmatter + f"# {e['entity']}\n\n{e['fact']}"
        target = e["related_to"]
        if target:
            text += f"\n\nRelated: [{target}]({target}.md)"
        write("v5_full", f"{e['entity']}.md", text)
        first = e["summary"]
        lines.append(f"- [{e['entity']}]({e['entity']}.md): {first}")
    write("v5_full", "index.md", "\n".join(lines))


BUILDERS = [
    build_v1_plain,
    build_v2_frontmatter,
    build_v3_links,
    build_v4_index,
    build_v5_full,
]


if __name__ == "__main__":
    entities = load_entities()
    print(f"Loaded {len(entities)} entities")
    if not check_links(entities):
        raise SystemExit("Fix broken links in the sheet first.")

    if OUT.exists():
        shutil.rmtree(OUT)

    for build in BUILDERS:
        build(entities)
        print("built:", build.__name__)