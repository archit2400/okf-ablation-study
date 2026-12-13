"""make_dataset.py - generate a synthetic knowledge base and questions.

Run:   python make_dataset.py            (default seed 7)
       python make_dataset.py 42         (different seed = different world)
Needs: pip install openpyxl
Output: okf_synthetic_v1.xlsx  (sheets: 'OKF Entities', 'README', 'Questions')
        dataset_review.txt     (a random sample for you to check by hand)

Every name and number is invented, so a model cannot know the answers from
training. Gold answers are COMPUTED from the generated data, never typed.
"""
import random
import re
import sys

import openpyxl

SEED = int(sys.argv[1]) if len(sys.argv) > 1 else 7
OUT_FILE = "okf_synthetic_v1.xlsx"

N_TABLES, N_METRICS, N_DASH, N_ALERTS, N_LEGACY = 16, 16, 10, 10, 6

# how many questions to try per template (some may be dropped by the checks)
COUNTS = {
    "S_retention": 8, "S_key": 8, "S_window": 6, "S_page": 5, "S_refresh": 5, "S_retired": 5,
    "P_retention": 8, "P_window": 6, "P_page": 5,
    "C_metric_table_owner": 8, "C_metric_table_retention": 8,
    "C_dash_metric_window": 8, "C_dash_table_owner": 8,
    "C_alert_table_key": 8, "C_alert_metric_window": 8,
    "C_legacy_key": 6, "C_legacy_owner": 6,
}

SYLLABLES = ["ka", "lo", "mi", "ra", "ve", "su", "ti", "no", "pa", "zu", "be", "fo", "gi", "ha"]
NOUNS = ["ledger", "events", "sessions", "grid", "stream", "index",
         "archive", "log", "registry", "snapshots", "ticks", "manifest"]
KINDS = ["rate", "score", "ratio", "volume", "latency", "spread"]
TEAMS = ["Lantern", "Quarry", "Harbor", "Cinder", "Tundra", "Mosaic", "Beacon", "Anchor"]


def has_word(text, token):
    return re.search(rf"(?<!\w){re.escape(str(token))}(?!\w)", text) is not None


def build_world(rng):
    """Create all entities. Returns a dict name -> entity dict."""
    combos = [a + b for a in SYLLABLES for b in SYLLABLES if a != b]
    rng.shuffle(combos)
    words = iter(combos)

    def team_not(*banned):
        return rng.choice([t for t in TEAMS if t not in banned])

    ents = {}

    # tables
    ret = rng.sample(range(10, 400), N_TABLES)
    tables = []
    for i in range(N_TABLES):
        w, noun, key = next(words), rng.choice(NOUNS), next(words) + "_id"
        name = f"{w}_{noun}"
        while name in ents:
            noun = rng.choice(NOUNS)
            name = f"{w}_{noun}"
        team = rng.choice(TEAMS)
        ents[name] = dict(entity=name, type="table", team=team, ret=ret[i], key=key,
                          related_to=None,
                          fact=(f"Data table holding {w} {noun} records, keyed by {key}. "
                                f"History is kept for {ret[i]} days. Owned by the {team} team."),
                          summary=f"Data table ({w} {noun})")
        tables.append(name)

    # metrics (one per table, shuffled)
    win = rng.sample(range(2, 60), N_METRICS)
    metrics = []
    for i, t in enumerate(rng.sample(tables, N_METRICS)):
        name = f"{next(words)}_{rng.choice(KINDS)}"
        team = team_not(ents[t]["team"])
        ents[name] = dict(entity=name, type="metric", team=team, win=win[i], table=t,
                          related_to=t,
                          fact=(f"Metric computed from the {t} table over a rolling "
                                f"{win[i]}-day window. Owned by the {team} team."),
                          summary=f"Metric ({name.replace('_', ' ')})")
        metrics.append(name)

    # dashboards
    mins = rng.sample(range(1, 60), N_DASH)
    for i, m in enumerate(rng.sample(metrics, N_DASH)):
        name = f"{next(words)}_board"
        tteam = ents[ents[m]["table"]]["team"]
        team = team_not(tteam, ents[m]["team"])
        ents[name] = dict(entity=name, type="dashboard", team=team, metric=m, mins=mins[i],
                          related_to=m,
                          fact=(f"Dashboard that displays the {m} metric and refreshes every "
                                f"{mins[i]} minutes. Owned by the {team} team."),
                          summary=f"Dashboard ({name.replace('_', ' ')})")

    # alerts
    page = rng.sample(range(3, 45), N_ALERTS)
    for i, m in enumerate(rng.sample(metrics, N_ALERTS)):
        name = f"{next(words)}_alarm"
        tteam = ents[ents[m]["table"]]["team"]
        team = team_not(tteam, ents[m]["team"])
        ents[name] = dict(entity=name, type="alert", team=team, metric=m, page=page[i],
                          related_to=m,
                          fact=(f"Alert that watches the {m} metric. It escalates to the on-call "
                                f"engineer after {page[i]} minutes without acknowledgement. "
                                f"Owned by the {team} team."),
                          summary=f"Alert ({name.replace('_', ' ')})")

    # legacy tables (each replaced by a different current table)
    for new in rng.sample(tables, N_LEGACY):
        name = f"legacy_{next(words)}_{rng.choice(NOUNS)}"
        date = f"{rng.choice([2025, 2026])}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
        team = team_not(ents[new]["team"])
        ents[name] = dict(entity=name, type="legacy_table", team=team, new=new, date=date,
                          related_to=new,
                          fact=(f"Legacy table retired on {date}. Its data now lives in the "
                                f"{new} table. Owned by the {team} team."),
                          summary="Retired data table")
    return ents


def make_questions(ents, rng):
    by = lambda t: [e for e in ents.values() if e["type"] == t]
    tables, metrics = by("table"), by("metric")
    dashes, alerts, legacy = by("dashboard"), by("alert"), by("legacy_table")
    cands = []   # (template, kind, question, answer, files)

    def pick(pool, n):
        return rng.sample(pool, min(n, len(pool)))

    # singles
    for e in pick(tables, COUNTS["S_retention"]):
        cands.append(("S_retention", "single",
                      f"How many days of history does the {e['entity']} table keep?",
                      e["ret"], [e["entity"]]))
    for e in pick(tables, COUNTS["S_key"]):
        cands.append(("S_key", "single",
                      f"What is the primary key column of the {e['entity']} table?",
                      e["key"], [e["entity"]]))
    for e in pick(metrics, COUNTS["S_window"]):
        cands.append(("S_window", "single",
                      f"What rolling window, in days, does the {e['entity']} metric use?",
                      e["win"], [e["entity"]]))
    for e in pick(alerts, COUNTS["S_page"]):
        cands.append(("S_page", "single",
                      f"After how many minutes without acknowledgement does alert {e['entity']} escalate?",
                      e["page"], [e["entity"]]))
    for e in pick(dashes, COUNTS["S_refresh"]):
        cands.append(("S_refresh", "single",
                      f"How often, in minutes, does the {e['entity']} dashboard refresh?",
                      e["mins"], [e["entity"]]))
    for e in pick(legacy, COUNTS["S_retired"]):
        cands.append(("S_retired", "single",
                      f"On what date was the legacy table {e['entity']} retired?",
                      e["date"], [e["entity"]]))

    # parallel (needs two files, both named in the question)
    for _ in range(COUNTS["P_retention"]):
        a, b = rng.sample(tables, 2)
        if a["ret"] < b["ret"]:
            a, b = b, a
        cands.append(("P_retention", "parallel",
                      f"How many more days of history does the {a['entity']} table keep than the "
                      f"{b['entity']} table?", a["ret"] - b["ret"], [a["entity"], b["entity"]]))
    for _ in range(COUNTS["P_window"]):
        a, b = rng.sample(metrics, 2)
        cands.append(("P_window", "parallel",
                      f"What is the combined rolling window, in days, of the {a['entity']} and "
                      f"{b['entity']} metrics?", a["win"] + b["win"], [a["entity"], b["entity"]]))
    for _ in range(COUNTS["P_page"]):
        a, b = rng.sample(alerts, 2)
        if a["page"] < b["page"]:
            a, b = b, a
        cands.append(("P_page", "parallel",
                      f"How many minutes longer does alert {a['entity']} wait before escalating "
                      f"than alert {b['entity']}?", a["page"] - b["page"], [a["entity"], b["entity"]]))

    # chains (only the first entity is named; the answer sits in the last file)
    for m in pick(metrics, COUNTS["C_metric_table_owner"]):
        t = ents[m["table"]]
        cands.append(("C_metric_table_owner", "chain",
                      f"Which team owns the table that the {m['entity']} metric is computed from?",
                      t["team"], [m["entity"], t["entity"]]))
    for m in pick(metrics, COUNTS["C_metric_table_retention"]):
        t = ents[m["table"]]
        cands.append(("C_metric_table_retention", "chain",
                      f"How many days of history does the table behind the {m['entity']} metric keep?",
                      t["ret"], [m["entity"], t["entity"]]))
    for d in pick(dashes, COUNTS["C_dash_metric_window"]):
        m = ents[d["metric"]]
        cands.append(("C_dash_metric_window", "chain",
                      f"What rolling window, in days, does the metric shown on the {d['entity']} "
                      f"dashboard use?", m["win"], [d["entity"], m["entity"]]))
    for d in pick(dashes, COUNTS["C_dash_table_owner"]):
        m = ents[d["metric"]]
        t = ents[m["table"]]
        cands.append(("C_dash_table_owner", "chain",
                      f"Which team owns the table behind the metric shown on the {d['entity']} "
                      f"dashboard?", t["team"], [d["entity"], m["entity"], t["entity"]]))
    for a in pick(alerts, COUNTS["C_alert_table_key"]):
        m = ents[a["metric"]]
        t = ents[m["table"]]
        cands.append(("C_alert_table_key", "chain",
                      f"What is the primary key column of the table behind the metric watched by "
                      f"alert {a['entity']}?", t["key"], [a["entity"], m["entity"], t["entity"]]))
    for a in pick(alerts, COUNTS["C_alert_metric_window"]):
        m = ents[a["metric"]]
        cands.append(("C_alert_metric_window", "chain",
                      f"What rolling window, in days, does the metric watched by alert "
                      f"{a['entity']} use?", m["win"], [a["entity"], m["entity"]]))
    for l in pick(legacy, COUNTS["C_legacy_key"]):
        t = ents[l["new"]]
        cands.append(("C_legacy_key", "chain",
                      f"What is the primary key column of the table that replaced the legacy table "
                      f"{l['entity']}?", t["key"], [l["entity"], t["entity"]]))
    for l in pick(legacy, COUNTS["C_legacy_owner"]):
        t = ents[l["new"]]
        cands.append(("C_legacy_owner", "chain",
                      f"Which team owns the table that replaced the legacy table {l['entity']}?",
                      t["team"], [l["entity"], t["entity"]]))
    return cands


def check_questions(cands, ents):
    """Keep only questions that really need the files they claim to need."""
    good, dropped, seen = [], [], set()
    for tpl, kind, q, gold, files in cands:
        if q in seen:                       # never ask the same question twice
            dropped.append((tpl, kind, q, gold, files))
            continue
        seen.add(q)
        texts = [ents[f]["fact"] for f in files]
        ok = True
        if kind in ("single", "chain"):
            ok = has_word(texts[-1], gold)                          # answer is in the last file
            if kind == "chain":                                     # ...and NOT in earlier files
                ok = ok and not any(has_word(t, gold) for t in texts[:-1])
        else:                                                       # parallel: derived number
            ok = not any(has_word(t, gold) for t in texts)
        (good if ok else dropped).append((tpl, kind, q, gold, files))
    return good, dropped


def write_workbook(ents, questions, rng):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "OKF Entities"
    ws.append(["entity", "fact", "related_to", "owner_team", "type", "summary"])
    for e in ents.values():
        ws.append([e["entity"], e["fact"], e["related_to"], e["team"], e["type"], e["summary"]])
    wr = wb.create_sheet("README")
    wr.append(["Important note"])
    wr.append(["Every name, number, date and team in this workbook is invented synthetic data "
               f"generated by make_dataset.py (seed {SEED}). Gold answers are computed from the "
               "generated data."])
    wq = wb.create_sheet("Questions")
    wq.append(["question", "answer", "files_needed", "hops", "type", "template"])
    for tpl, kind, q, gold, files in questions:
        wq.append([q, str(gold), ", ".join(files), len(files), kind, tpl])
    wb.save(OUT_FILE)


if __name__ == "__main__":
    rng = random.Random(SEED)
    ents = build_world(rng)
    cands = make_questions(ents, rng)
    good, dropped = check_questions(cands, ents)
    rng.shuffle(good)

    # sanity checks on the entities
    names = set(ents)
    assert all(e["related_to"] in names for e in ents.values() if e["related_to"])
    assert not any(re.search(r"\d", e["summary"]) for e in ents.values()), "summary has digits"

    write_workbook(ents, good, rng)

    kinds = {}
    for _, kind, *_ in good:
        kinds[kind] = kinds.get(kind, 0) + 1
    print(f"Seed {SEED}: {len(ents)} entities, {len(good)} questions {kinds}")
    print(f"Dropped {len(dropped)} questions that failed the leak/need checks")
    print(f"Saved {OUT_FILE}")

    with open("dataset_review.txt", "w", encoding="utf-8") as f:
        for tpl, kind, q, gold, files in rng.sample(good, 12):
            f.write(f"[{kind}] {q}\n  GOLD: {gold}\n")
            for name in files:
                f.write(f"  - {name}: {ents[name]['fact']}\n")
            f.write("\n")
    print("Wrote dataset_review.txt - read it and check that 12 questions make sense.")