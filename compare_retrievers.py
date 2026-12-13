"""compare_retrievers.py - compare retrievers OFFLINE (free, no API calls).

Run:  python compare_retrievers.py
Needs: bundles/ folder built by build_bundles.py, and the workbook with a 'Questions' sheet
       (set OKF_SHEET in .env, or edit SHEET below). pip install openpyxl scikit-learn

For every retriever x variant it reports how often ALL the files a question needs
are in the top-k. In your runs, Mode A accuracy tracked this number almost exactly,
so this tells you the result of a Mode A run without spending any quota.
"""
import os
from pathlib import Path

import openpyxl
from dotenv import load_dotenv

from retrievers import rank

load_dotenv()
SHEET = os.environ.get("OKF_SHEET", "okf_synthetic_v1.xlsx")
VARIANTS = ["v1_plain", "v2_frontmatter", "v3_links", "v4_index", "v5_full"]
TYPES = ["single", "parallel", "chain"]
KS = [2, 3, 5]
CONFIGS = [("tfidf", False), ("tfidf", True), ("bm25", False), ("bm25", True)]


def load_variant(variant):
    folder = Path("bundles") / variant
    return {p.stem: p.read_text(encoding="utf-8") for p in sorted(folder.glob("*.md"))}


def load_questions():
    rows = list(openpyxl.load_workbook(SHEET)["Questions"].iter_rows(values_only=True))
    head = rows[0]
    out = []
    for r in rows[1:]:
        d = dict(zip(head, r))
        if d.get("question"):
            d["needed"] = [x.strip() for x in str(d["files_needed"]).split(",")]
            out.append(d)
    return out


def recall(docs, questions, method, strip, k):
    hit = {}
    for q in questions:
        got = rank(q["question"], docs, method, strip, k)
        hit.setdefault(q["type"], []).append(all(f in got for f in q["needed"]))
        hit.setdefault("all", []).append(all(f in got for f in q["needed"]))
    return {t: sum(v) / len(v) for t, v in hit.items()}


if __name__ == "__main__":
    questions = load_questions()
    bundles = {v: load_variant(v) for v in VARIANTS}
    print(f"{len(questions)} questions. Share of questions where ALL needed files are in the top-k\n")
    for method, strip in CONFIGS:
        label = f"{method}{' (link line not indexed)' if strip else ''}"
        print(f"=== {label}, k=2 ===")
        print(f"{'variant':<16}" + "".join(f"{t:>10}" for t in ["all"] + TYPES))
        for v in VARIANTS:
            r = recall(bundles[v], questions, method, strip, 2)
            print(f"{v:<16}" + "".join(f"{r.get(t, 0):>10.0%}" for t in ["all"] + TYPES))
        print()
    print("=== all questions at larger k (how many files would Mode A need to show?) ===")
    print(f"{'config':<34}" + "".join(f"{'k=' + str(k):>8}" for k in KS))
    for method, strip in CONFIGS:
        for v in ["v1_plain", "v3_links"]:
            cells = "".join(f"{recall(bundles[v], questions, method, strip, k)['all']:>8.0%}" for k in KS)
            print(f"{method + (' nolink' if strip else '') + ' / ' + v:<34}{cells}")