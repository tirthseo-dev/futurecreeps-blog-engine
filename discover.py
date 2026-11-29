#!/usr/bin/env python3
"""
Weekly keyword discovery via the Ahrefs API — self-contained (no Google).

For each seed in config.json it pulls question-style keyword ideas, filters on
volume and difficulty, drops anything already in queue.csv, content-log.csv or
suggestions.csv, and appends survivors to suggestions.csv.

Nothing goes into queue.csv automatically. You review suggestions.csv, then
paste the good rows into queue.csv with Status "To write". Raw pulls always
contain off-topic terms — the two-minute review is what keeps the queue clean.

If you don't have the Ahrefs API add-on, skip this entirely; daily drafting
works fine without it. Seed your queue from the included 3-month plan instead.

Environment variables:
  AHREFS_API_KEY   Ahrefs API token (paid API add-on, separate from a seat)
"""
import csv, json, os, sys, urllib.request, urllib.parse, urllib.error, datetime, pathlib

HERE = pathlib.Path(__file__).resolve().parent
with open(HERE / "config.json", encoding="utf-8") as f:
    CFG = json.load(f)

DISC = CFG["discovery"]
SEEDS = DISC["seeds"]
COUNTRY = DISC.get("country", "us")
MIN_VOLUME = DISC.get("min_volume", 80)
MAX_KD = DISC.get("max_kd", 28)
PER_SERVICE = DISC.get("per_service", 4)

AHREFS_URL = "https://api.ahrefs.com/v3/keywords-explorer/matching-terms"
QUEUE_CSV = HERE / "queue.csv"
LOG_CSV = HERE / "content-log.csv"
SUGGEST_CSV = HERE / "suggestions.csv"
HEADERS = ["Found", "Cluster", "Suggested Title", "Primary Keyword",
           "Volume", "KD", "Traffic Potential", "Approve?"]


def ahrefs(seed):
    token = os.environ.get("AHREFS_API_KEY")
    if not token:
        sys.exit("ERROR: AHREFS_API_KEY is not set.")
    params = urllib.parse.urlencode({
        "country": COUNTRY, "keywords": seed,
        "select": "keyword,volume,difficulty,traffic_potential",
        "terms": "questions", "match_mode": "terms",
        "order_by": "volume:desc", "limit": 60})
    req = urllib.request.Request(f"{AHREFS_URL}?{params}", headers={
        "Authorization": f"Bearer {token}", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.load(r).get("keywords", [])
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:200]
        raise RuntimeError(f"Ahrefs {e.code}: {detail}") from None


def title_case(kw):
    t = kw.strip()
    t = t[0].upper() + t[1:]
    if t.lower().startswith(("how ", "what ", "when ", "why ", "should ",
                             "can ", "do ", "does ", "is ", "are ", "which ")):
        t += "?"
    return t


def seen_keywords():
    seen = set()
    for path, col in ((QUEUE_CSV, "Primary Keyword"),
                      (LOG_CSV, "Primary Keyword"),
                      (SUGGEST_CSV, "Primary Keyword")):
        if path.exists():
            with open(path, newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    kw = str(r.get(col, "")).strip().lower()
                    if kw:
                        seen.add(kw)
    return seen


def main():
    print(f"Site: {CFG['company']['name']} | country={COUNTRY} "
          f"| filters: volume>={MIN_VOLUME}, KD<={MAX_KD}")
    seen = seen_keywords()
    print(f"Already covered/suggested: {len(seen)} keyword(s)")

    today = datetime.date.today().isoformat()
    new_rows = []
    for cluster, seed in SEEDS.items():
        try:
            results = ahrefs(seed)
        except Exception as e:
            print(f"{cluster}: FAILED - {e}")
            continue
        picked = 0
        for k in results:
            kw = (k.get("keyword") or "").strip()
            vol = k.get("volume") or 0
            kd = k.get("difficulty")
            tp = k.get("traffic_potential") or 0
            if not kw or kw.lower() in seen:
                continue
            if vol < MIN_VOLUME or kd is None or kd > MAX_KD:
                continue
            seen.add(kw.lower())
            new_rows.append([today, cluster, title_case(kw), kw, vol, kd, tp, ""])
            picked += 1
            if picked >= PER_SERVICE:
                break
        print(f"{cluster}: {picked} new candidate(s)")

    if not new_rows:
        print("\nNo new candidates passed the filters this run.")
        return
    new_file = not SUGGEST_CSV.exists()
    with open(SUGGEST_CSV, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(HEADERS)
        w.writerows(new_rows)
    print(f"\nAdded {len(new_rows)} suggestions to suggestions.csv.")
    print("Review them, then paste good rows into queue.csv with Status 'To write'.")


if __name__ == "__main__":
    main()
