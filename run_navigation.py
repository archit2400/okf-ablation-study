"""run_navigation.py - Mode B: the model opens files itself, like an agent.

Run:  python run_navigation.py
Uses the same .env settings as run_experiment.py (provider, key, model).
Optional env vars for targeted replication / trace runs:
  NAV_TAG=rep1                         -> saves to results_nav3_rep1_<stem>_<model>.csv
  NAV_VARIANTS=v1_plain,v2_frontmatter -> subset of variants (default: all 5)
  NAV_TYPES=chain                      -> subset of question types (default: all)
  NAV_LIMIT=20                         -> cap number of questions
"""
import csv
import json
import os
import re
import time
from pathlib import Path

import run_experiment as base
from run_experiment import DailyLimit, MODEL, PAUSE, PROVIDER, STEM, VARIANTS, client

# Optional filters via environment variables (defaults match original full nav3 run)
_env_types = os.environ.get("NAV_TYPES", "").strip()
TYPES = [t.strip() for t in _env_types.split(",") if t.strip()] if _env_types else None

_env_variants = os.environ.get("NAV_VARIANTS", "").strip()
RUN_VARIANTS = [v.strip() for v in _env_variants.split(",") if v.strip()] if _env_variants else VARIANTS

NAV_TAG = os.environ.get("NAV_TAG", "").strip()
TAG_PART = f"_{NAV_TAG}" if NAV_TAG else ""

MAX_STEPS = 5                   # max files the model may open per question
NAV_LIMIT = int(os.environ["NAV_LIMIT"]) if os.environ.get("NAV_LIMIT") else None
OUT_FILE = f"results_nav3{TAG_PART}_{STEM}_" + "".join(
    c if c.isalnum() or c in "-._" else "_" for c in MODEL) + ".csv"

FIELDS = [
    "variant", "type", "question", "gold",
    "steps", "opened", "answer",
    "llm_calls", "prompt_tokens", "completion_tokens",
    "trace",
]

INSTRUCTIONS = (
    "You answer a question using a small knowledge base of markdown files. "
    "You can open one file at a time.\n"
    "Reply with EXACTLY one line, in one of these two forms:\n"
    "OPEN: <file name without .md>\n"
    "ANSWER: <short answer>\n"
    "RULES: You must open at least one file before you answer. Answer ONLY from "
    "the text of files you have opened - not from the index, and not from general "
    "knowledge. If the opened files do not contain the answer and no other file "
    "looks relevant, reply 'ANSWER: not found'.\n"
)


def build_prompt(question, names, index_text, opened, note=""):
    parts = [INSTRUCTIONS, f"Question: {question}\n", "Files available:"]
    parts += [f"- {n}" for n in names]
    if index_text:
        parts += ["", "Index (index.md):", index_text]
    if opened:
        parts += ["", "Files you have opened so far:"]
        for name, text in opened.items():
            parts += [f"=== {name} ===", text, ""]
    if note:
        parts += ["", "NOTE: " + note]
    parts += ["", "Your next reply (OPEN: ... or ANSWER: ...):"]
    return "\n".join(parts)


def parse_reply(reply):
    """Return ('open', name) or ('answer', text) or (None, reply)."""
    m = re.search(r"(OPEN|ANSWER)\s*:\s*(.+)", reply, re.IGNORECASE | re.DOTALL)
    if not m:
        return None, reply
    kind, rest = m.group(1).lower(), m.group(2).strip()
    if kind == "open":
        name = rest.splitlines()[0].strip().strip("`*'\" ")
        name = re.sub(r"\.md$", "", name)
        return "open", name
    return "answer", rest


def generate_with_usage(prompt, tries=4):
    """Call LLM with retry and return (text, prompt_tokens, completion_tokens)."""
    if PROVIDER != "groq":
        text = base.generate_with_retry(prompt, tries=tries)
        return text, len(prompt) // 4, len(text) // 4

    for attempt in range(tries):
        try:
            r = client.chat.completions.create(
                model=MODEL,
                temperature=0,
                messages=[{"role": "user", "content": prompt}],
            )
            text = (r.choices[0].message.content or "").strip()
            p_tok = getattr(r.usage, "prompt_tokens", len(prompt) // 4)
            c_tok = getattr(r.usage, "completion_tokens", len(text) // 4)
            return text, int(p_tok), int(c_tok)
        except Exception as err:
            text = str(err)
            if "PerDay" in text or "per day" in text.lower() or "RPD" in text:
                raise DailyLimit(text)
            if "429" in text or "RESOURCE_EXHAUSTED" in text or "rate_limit" in text:
                wait = 20 * (attempt + 1)
                print(f"   rate limit hit, waiting {wait}s ...")
                time.sleep(wait)
            else:
                return f"ERROR: {text[:200]}", len(prompt) // 4, 0
    return "ERROR: rate limit kept failing (maybe the daily limit - run again later)", len(prompt) // 4, 0


def navigate(question, docs):
    """Run one question. Returns (answer, opened_names, llm_calls, p_tokens, c_tokens, trace_json)."""
    names = sorted(n for n in docs if n != "index")
    index_text = docs.get("index", "")
    opened = {}
    note = ""
    llm_calls = 0
    total_p_tok = 0
    total_c_tok = 0
    trace = []

    for step in range(MAX_STEPS + 1):
        prompt = build_prompt(question, names, index_text, opened, note)
        reply, p_tok, c_tok = generate_with_usage(prompt)
        llm_calls += 1
        total_p_tok += p_tok
        total_c_tok += c_tok

        if reply.startswith("ERROR"):
            trace.append({"turn": step + 1, "raw": reply, "status": "error"})
            return reply, list(opened), llm_calls, total_p_tok, total_c_tok, json.dumps(trace, ensure_ascii=False)

        kind, value = parse_reply(reply)
        entry = {"turn": step + 1, "raw": reply, "kind": kind, "val": value}

        if kind == "answer":
            if opened:
                entry["status"] = "answered"
                trace.append(entry)
                return value, list(opened), llm_calls, total_p_tok, total_c_tok, json.dumps(trace, ensure_ascii=False)
            note = "You have not opened any file yet. Open the most relevant file first."
            entry["status"] = "rejected_no_file"
        elif kind == "open":
            if step >= MAX_STEPS:
                note = "File open limit reached. Reply now with ANSWER: <short answer> or ANSWER: not found."
                entry["status"] = "rejected_step_limit"
            elif value == "index":
                note = "index.md is already shown above. Open an entity file from Files available."
                entry["status"] = "rejected_index"
            elif value in opened:
                note = f"You already opened '{value}'. Open a different file or reply with ANSWER: ..."
                entry["status"] = "rejected_duplicate"
            elif value not in docs:
                note = f"'{value}' is not in the file list. Choose an exact name from Files available."
                entry["status"] = "rejected_invalid_name"
            else:
                opened[value] = docs[value]
                note = ""
                entry["status"] = "opened"
        else:
            entry["status"] = "unparsed"
            trace.append(entry)
            return reply, list(opened), llm_calls, total_p_tok, total_c_tok, json.dumps(trace, ensure_ascii=False)

        trace.append(entry)
        time.sleep(PAUSE)

    if not opened:
        return "not found (never opened a file)", [], llm_calls, total_p_tok, total_c_tok, json.dumps(trace, ensure_ascii=False)
    return "not found (step limit)", list(opened), llm_calls, total_p_tok, total_c_tok, json.dumps(trace, ensure_ascii=False)


def load_done():
    done = {}
    if Path(OUT_FILE).exists():
        with open(OUT_FILE, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if not row["answer"].startswith("ERROR"):
                    row.setdefault("trace", "")
                    done[(row["variant"], row["question"])] = row
    return done


def save(rows):
    with open(OUT_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def main():
    questions = [q for q in base.load_questions() if TYPES is None or q["type"] in TYPES]
    if NAV_LIMIT:
        questions = questions[:NAV_LIMIT]
    done = load_done()
    rows = list(done.values())
    total = len(questions) * len(RUN_VARIANTS)
    print(f"Output: {OUT_FILE}")
    print(f"{len(questions)} questions x {len(RUN_VARIANTS)} variants ({', '.join(RUN_VARIANTS)}) = {total} runs "
          f"({len(done)} already done), up to {MAX_STEPS + 1} calls each")

    for variant in RUN_VARIANTS:
        docs = base.load_variant(variant)
        for q in questions:
            if (variant, q["question"]) in done:
                continue
            try:
                answer, opened, llm_calls, p_tok, c_tok, trace_json = navigate(q["question"], docs)
            except DailyLimit:
                save(rows)
                print("\nDaily free-tier quota used up for this model. Progress is saved "
                      f"({len(rows)} rows). Run again after the quota resets, "
                      "or set LLM_MODEL in .env to another model.")
                return
            rows.append({
                "variant": variant,
                "type": q["type"],
                "question": q["question"],
                "gold": q["answer"],
                "steps": len(opened),
                "opened": "; ".join(opened),
                "answer": answer.replace("\n", " "),
                "llm_calls": llm_calls,
                "prompt_tokens": p_tok,
                "completion_tokens": c_tok,
                "trace": trace_json,
            })
            save(rows)
            print(f"{len(rows)}/{total}", variant, "|", q["question"][:40],
                  "| opened:", ", ".join(opened) or "-", "->", answer[:30].replace("\n", " "))
            time.sleep(PAUSE)

    errors = sum(1 for r in rows if r["answer"].startswith("ERROR"))
    print(f"Done. {len(rows)} rows saved to {OUT_FILE} ({errors} errors).")


if __name__ == "__main__":
    main()