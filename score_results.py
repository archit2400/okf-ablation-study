"""score_results.py - score Mode A and Mode B results CSVs with RQ1-RQ3 metrics.

Run:  python score_results.py results_xxx.csv
      python score_results.py mode_a.csv mode_b.csv   (also prints paired Mode A vs B table)
Optional: set OKF_SHEET in .env (or pass --sheet name.xlsx) to check needed files and groundedness.
"""
import csv
import os
import re
import sys
from collections import defaultdict
from math import comb, sqrt
from pathlib import Path

import openpyxl
from dotenv import load_dotenv

load_dotenv()
VARIANTS = ["v1_plain", "v2_frontmatter", "v3_links", "v4_index", "v5_full"]
TYPES = ["single", "parallel", "chain"]


def is_correct(gold, answer):
    if not answer or answer.lower().startswith("not found") or answer.startswith("ERROR"):
        return False
    return re.search(rf"(?<!\w){re.escape(str(gold).strip())}(?!\w)", answer, re.IGNORECASE) is not None


def wilson(k, n, z=1.96):
    """95% confidence interval for a proportion."""
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, centre - half), min(1.0, centre + half)


def mcnemar_exact(b, c):
    """Two-sided exact p-value for discordant pairs b and c."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, p)


def holm_bonferroni(p_dict):
    """Adjust a dictionary of {label: raw_p} using Holm-Bonferroni."""
    items = sorted(p_dict.items(), key=lambda x: x[1])
    m = len(items)
    adj = {}
    prev = 0.0
    for idx, (k, p) in enumerate(items):
        val = min(1.0, max(prev, (m - idx) * p))
        adj[k] = val
        prev = val
    return adj


def load_needed(sheet):
    if not sheet or not Path(sheet).exists():
        return {}
    ws = openpyxl.load_workbook(sheet)["Questions"]
    rows = list(ws.iter_rows(values_only=True))
    head = rows[0]
    out = {}
    for r in rows[1:]:
        d = dict(zip(head, r))
        if d.get("question") and d.get("files_needed"):
            out[d["question"]] = [x.strip() for x in str(d["files_needed"]).split(",") if x.strip()]
    return out


def score_file(path, needed):
    rows = list(csv.DictReader(open(path, newline="", encoding="utf-8")))
    mode_b = "opened" in rows[0]
    for r in rows:
        ans = r["answer"]
        r["correct"] = is_correct(r["gold"], ans)
        r["never_opened"] = mode_b and ans.startswith("not found (never opened")
        r["step_limit"] = mode_b and ans.startswith("not found (step limit")
        r["protocol_fail"] = r["never_opened"] or r["step_limit"]

        seen = [x.strip() for x in (r["opened"] if mode_b else r["retrieved"]).split(";") if x.strip()]
        r["files_seen_count"] = len(seen)

        files = needed.get(r["question"])
        if files:
            r["needed_found"] = all(f in seen for f in files)
            r["grounded_correct"] = r["correct"] and r["needed_found"]
            r["ungrounded_correct"] = r["correct"] and not r["needed_found"]
        else:
            r["needed_found"] = ""
            r["grounded_correct"] = ""
            r["ungrounded_correct"] = ""

        if r.get("llm_calls") not in (None, ""):
            r["est_llm_calls"] = int(r["llm_calls"])
        elif mode_b:
            r["est_llm_calls"] = 6 if r["protocol_fail"] else len(seen) + 1
        else:
            r["est_llm_calls"] = 1

        if r.get("prompt_tokens") not in (None, ""):
            r["total_tokens"] = int(r["prompt_tokens"]) + int(r.get("completion_tokens") or 0)
        else:
            r["total_tokens"] = ""
    return rows, mode_b


def report(rows, mode_b, title):
    print("\n" + "=" * 88)
    print(f"{title}  ({'Mode B: navigation' if mode_b else 'Mode A: static retrieval'})")
    print("=" * 88)

    def table(label, keep):
        print(f"\n{label}")
        print(f"{'variant':<16}{'n':>4}{'correct':>9}{'acc':>7}   {'95% CI':<13}{'vs V1 (V1/this)':<18}{'p_raw':>7}{'p_holm':>8}")
        base = {r["question"]: r["correct"] for r in rows if r["variant"] == "v1_plain" and keep(r)}
        raw_ps = {}
        stats = {}
        for v in VARIANTS:
            sub = [r for r in rows if r["variant"] == v and keep(r)]
            if not sub:
                continue
            k = sum(r["correct"] for r in sub)
            lo, hi = wilson(k, len(sub))
            b = c = 0
            if v != "v1_plain" and base:
                b = sum(1 for r in sub if base.get(r["question"]) and not r["correct"])
                c = sum(1 for r in sub if (r["question"] in base) and not base[r["question"]] and r["correct"])
                raw_ps[v] = mcnemar_exact(b, c)
            stats[v] = (len(sub), k, lo, hi, b, c)

        adj_ps = holm_bonferroni(raw_ps)
        for v in VARIANTS:
            if v not in stats:
                continue
            n, k, lo, hi, b, c = stats[v]
            if v == "v1_plain" or not base:
                extra = ""
            else:
                extra = f"{b:>4} / {c:<10}{raw_ps[v]:>7.3f}{adj_ps[v]:>8.3f}"
            print(f"{v:<16}{n:>4}{k:>9}{k / n:>7.0%}   {lo:>4.0%}-{hi:<7.0%}{extra}")

    table("ALL QUESTIONS (Primary Accuracy)", lambda r: True)
    for t in TYPES:
        if any(r["type"] == t for r in rows):
            table(f"{t.upper()} questions only", lambda r, t=t: r["type"] == t)

    if any(r["needed_found"] != "" for r in rows):
        print("\nRQ1 RETRIEVAL & GROUNDEDNESS CHECK")
        print(f"{'variant':<16}{'needed_found':>14}{'grounded_acc':>14}{'ungrounded_guess':>18}")
        for v in VARIANTS:
            sub = [r for r in rows if r["variant"] == v and r["needed_found"] != ""]
            if sub:
                nf = sum(1 for r in sub if r["needed_found"]) / len(sub)
                gr = sum(1 for r in sub if r["grounded_correct"]) / len(sub)
                ug = sum(1 for r in sub if r["ungrounded_correct"])
                print(f"{v:<16}{nf:>13.0%}{gr:>13.0%}{ug:>15} / {len(sub)}")

    if mode_b:
        print("\nMODE B PROTOCOL FAILURES & COMPLETED-ONLY ACCURACY")
        print(f"{'variant':<16}{'never_opened':>14}{'step_limit':>12}{'total_fail':>12}{'completed_acc':>16}")
        for v in VARIANTS:
            sub = [r for r in rows if r["variant"] == v]
            if sub:
                no = sum(r["never_opened"] for r in sub)
                sl = sum(r["step_limit"] for r in sub)
                comp = [r for r in sub if not r["protocol_fail"]]
                c_acc = (sum(r["correct"] for r in comp) / len(comp)) if comp else 0.0
                print(f"{v:<16}{no:>10}/{len(sub):<3}{sl:>8}/{len(sub):<3}{no+sl:>8}/{len(sub):<3}"
                      f"{c_acc:>11.0%} ({sum(r['correct'] for r in comp)}/{len(comp)})")

    print("\nRQ3 COST & EFFICIENCY PER QUESTION")
    print(f"{'variant':<16}{'mean_files':>12}{'mean_calls':>12}{'mean_tokens':>14}")
    for v in VARIANTS:
        sub = [r for r in rows if r["variant"] == v]
        if sub:
            mf = sum(r["files_seen_count"] for r in sub) / len(sub)
            mc = sum(r["est_llm_calls"] for r in sub) / len(sub)
            toks = [r["total_tokens"] for r in sub if r["total_tokens"] != ""]
            mt = f"{sum(toks) / len(toks):>13.0f}" if toks else f"{'n/a':>14}"
            print(f"{v:<16}{mf:>12.2f}{mc:>12.2f}{mt}")


def report_cross_mode(rows_a, rows_b):
    print("\n" + "=" * 88)
    print("RQ2 PAIRED CROSS-MODE COMPARISON (Mode A vs Mode B on Shared Questions)")
    print("=" * 88)
    print(f"{'variant':<16}{'shared_n':>9}{'Mode A':>10}{'Mode B':>10}{'only-A / only-B':>18}{'p_raw':>8}{'p_holm':>8}")

    raw_ps = {}
    stats = {}
    for v in VARIANTS:
        map_a = {r["question"]: r["correct"] for r in rows_a if r["variant"] == v}
        map_b = {r["question"]: r["correct"] for r in rows_b if r["variant"] == v}
        shared = sorted(set(map_a) & set(map_b))
        if not shared:
            continue
        ka = sum(map_a[q] for q in shared)
        kb = sum(map_b[q] for q in shared)
        only_a = sum(1 for q in shared if map_a[q] and not map_b[q])
        only_b = sum(1 for q in shared if map_b[q] and not map_a[q])
        raw_ps[v] = mcnemar_exact(only_a, only_b)
        stats[v] = (len(shared), ka, kb, only_a, only_b)

    adj_ps = holm_bonferroni(raw_ps)
    for v in VARIANTS:
        if v not in stats:
            continue
        n, ka, kb, only_a, only_b = stats[v]
        print(f"{v:<16}{n:>9}{ka / n:>9.0%}{kb / n:>9.0%}{only_a:>8} / {only_b:<8}"
              f"{raw_ps[v]:>8.3f}{adj_ps[v]:>8.3f}")


if __name__ == "__main__":
    args = sys.argv[1:]
    sheet = os.environ.get("OKF_SHEET")
    if "--sheet" in args:
        i = args.index("--sheet")
        sheet = args[i + 1]
        del args[i:i + 2]
    if not args:
        raise SystemExit("Usage: python score_results.py results_file.csv [results_file2.csv ...] [--sheet sheet.xlsx]")

    needed = load_needed(sheet)
    mode_a_rows = None
    mode_b_rows = None

    for path in args:
        rows, mode_b = score_file(path, needed)
        if mode_b:
            mode_b_rows = rows
        else:
            mode_a_rows = rows
        report(rows, mode_b, Path(path).name)
        out = "scored_" + Path(path).name
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print(f"\nSaved {out}")

    if mode_a_rows is not None and mode_b_rows is not None:
        report_cross_mode(mode_a_rows, mode_b_rows)