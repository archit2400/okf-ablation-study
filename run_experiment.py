"""run_experiment.py - ask the model every question against every variant.

Run:  python run_experiment.py
Needs: pip install scikit-learn openpyxl python-dotenv groq   (or google-genai for Gemini)
Output: results_<model>.csv  (one row per variant x question)

- The model only sees the TOP_K most relevant files per question.
- Rate-limit safe: waits between calls and retries on 429 errors.
- Resumable: rows already in the results file are kept and skipped, so if you
  hit a daily limit just run it again later and it continues.
- CLOSE the results file in Excel before running (Windows locks open files).
"""
import csv
import os
import time
from pathlib import Path

import openpyxl
from dotenv import load_dotenv
from retrievers import rank

load_dotenv()

# Choose the provider and model in your .env file (no code edits needed):
#   LLM_PROVIDER=groq   (or gemini)
#   GROQ_API_KEY=...    (or GEMINI_API_KEY=...)
#   LLM_MODEL=<exact model id>
PROVIDER = os.environ.get("LLM_PROVIDER", "gemini").lower()
MODEL = os.environ.get("LLM_MODEL") or os.environ.get("GEMINI_MODEL") or (
    "gemini-3.6-flash" if PROVIDER == "gemini" else "")
if not MODEL:
    raise SystemExit("Set LLM_MODEL in your .env file (run list_groq_models.py to see the ids).")

if PROVIDER == "groq":
    from groq import Groq
    client = Groq(api_key=os.environ["GROQ_API_KEY"])

    EFFORT = os.environ.get("REASONING_EFFORT")   # e.g. low / medium / high (gpt-oss models)

    def _generate(prompt):
        extra = {"reasoning_effort": EFFORT} if EFFORT else {}
        r = client.chat.completions.create(
            model=MODEL, temperature=0,
            messages=[{"role": "user", "content": prompt}], **extra)
        return r.choices[0].message.content
else:
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    def _generate(prompt):
        config = types.GenerateContentConfig(temperature=0)
        r = client.models.generate_content(model=MODEL, contents=prompt, config=config)
        return r.text

# Which workbook to use: put OKF_SHEET=okf_synthetic_v1.xlsx in your .env
SHEET = os.environ.get("OKF_SHEET", "okf_work_revised_v4.xlsx")
STEM = Path(SHEET).stem
# Retriever for Mode A (set in .env):  RETRIEVER=bm25   (or tfidf, the default)
#                                       STRIP_LINKS=1    (don't index the 'Related:' line)
RETRIEVER = os.environ.get("RETRIEVER", "tfidf").lower()
STRIP_LINKS = os.environ.get("STRIP_LINKS", "0") == "1"
# One results file per model AND per retriever setting, so results never get mixed.
# (the default tfidf setting keeps the old file name, so earlier results are still found)
TAG = "" if (RETRIEVER == "tfidf" and not STRIP_LINKS) else f"_{RETRIEVER}{'_nolink' if STRIP_LINKS else ''}"
OUT_FILE = (f"results_{STEM}_" + "".join(c if c.isalnum() or c in "-._" else "_" for c in MODEL)
            + TAG + ".csv")
VARIANTS = ["v1_plain", "v2_frontmatter", "v3_links", "v4_index", "v5_full"]
TOP_K = 2        # how many files the model gets to see per question
LIMIT = int(os.environ["LIMIT"]) if os.environ.get("LIMIT") else None  # None = all questions
PAUSE = float(os.environ.get("PAUSE", "13" if PROVIDER == "gemini" else "4"))  # seconds between calls
FIELDS = ["variant", "type", "question", "gold", "retrieved", "answer"]


def load_questions():
    ws = openpyxl.load_workbook(SHEET)["Questions"]
    rows = list(ws.iter_rows(values_only=True))
    header, data = rows[0], rows[1:]
    questions = [dict(zip(header, r)) for r in data if r[0]]
    return questions[:LIMIT] if LIMIT else questions


def load_variant(variant):
    """Return {file name: file text} for one bundle folder."""
    folder = Path("bundles") / variant
    return {p.stem: p.read_text(encoding="utf-8") for p in sorted(folder.glob("*.md"))}


def retrieve(question, docs, k=TOP_K):
    """Return the names of the k files that best match the question (see retrievers.py)."""
    return rank(question, docs, method=RETRIEVER, strip_links=STRIP_LINKS, k=k)


def ask(question, docs, names):
    """Give the model ONLY the retrieved files and ask the question."""
    context = "\n\n=====\n\n".join(docs[n] for n in names)
    prompt = (
        "Answer using only the documents below. If the documents do not "
        "contain the answer, say 'not found'. Answer briefly.\n\n"
        f"{context}\n\nQuestion: {question}"
    )
    return (_generate(prompt) or "").strip()


class DailyLimit(Exception):
    """Raised when the free tier's DAILY quota is used up (waiting a minute won't help)."""


def generate_with_retry(prompt, tries=4):
    """Send a prompt to the model; wait and retry when the free tier says 'slow down'."""
    for attempt in range(tries):
        try:
            return (_generate(prompt) or "").strip()
        except Exception as err:
            text = str(err)
            if "PerDay" in text or "per day" in text.lower() or "RPD" in text:
                raise DailyLimit(text)
            if "429" in text or "RESOURCE_EXHAUSTED" in text or "rate_limit" in text:
                wait = 20 * (attempt + 1)
                print(f"   rate limit hit, waiting {wait}s ...")
                time.sleep(wait)
            else:
                return f"ERROR: {text[:200]}"
    return "ERROR: rate limit kept failing (maybe the daily limit - run again later)"


def ask_with_retry(question, docs, names):
    """Mode A: ask() with retries."""
    context = "\n\n=====\n\n".join(docs[n] for n in names)
    prompt = (
        "Answer using only the documents below. If the documents do not "
        "contain the answer, say 'not found'. Answer briefly.\n\n"
        f"{context}\n\nQuestion: {question}"
    )
    return generate_with_retry(prompt)


def load_done():
    """Rows from an earlier run that have a real answer (no ERROR)."""
    done = {}
    if Path(OUT_FILE).exists():
        with open(OUT_FILE, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if not row["answer"].startswith("ERROR"):
                    done[(row["variant"], row["question"])] = row
    return done


def save(rows):
    with open(OUT_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def main():
    questions = load_questions()
    done = load_done()
    rows = list(done.values())
    total = len(questions) * len(VARIANTS)
    print(f"Retriever: {RETRIEVER}{' (link line not indexed)' if STRIP_LINKS else ''}, "
          f"top {TOP_K} files -> {OUT_FILE}")
    print(f"{len(questions)} questions x {len(VARIANTS)} variants = {total} runs "
          f"({len(done)} already done)")

    for variant in VARIANTS:
        docs = load_variant(variant)
        for q in questions:
            if (variant, q["question"]) in done:
                continue
            names = retrieve(q["question"], docs)
            try:
                answer = ask_with_retry(q["question"], docs, names)
            except DailyLimit as err:
                save(rows)
                print("\nProvider message:", str(err)[:500])
                print("\nDaily free-tier quota used up for this model. Progress is saved "
                      f"({len(rows)} rows). Run the script again after the quota resets "
                      "(check your provider's limits page), or set LLM_MODEL in .env to another model.")
                return
            rows.append({"variant": variant, "type": q["type"], "question": q["question"],
                         "gold": q["answer"], "retrieved": "; ".join(names),
                         "answer": answer})
            save(rows)
            print(f"{len(rows)}/{total}", variant, "|", q["question"][:45], "->", answer[:35])
            time.sleep(PAUSE)

    errors = sum(1 for r in rows if r["answer"].startswith("ERROR"))
    print(f"Done. {len(rows)} rows saved to {OUT_FILE} ({errors} errors).")


if __name__ == "__main__":
    main()