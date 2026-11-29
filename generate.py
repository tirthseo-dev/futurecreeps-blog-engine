#!/usr/bin/env python3
"""
FutureCreeps blog engine — config-driven drafts tuned to rank in Google
AND get cited by AI answer engines (ChatGPT, Perplexity, Gemini, AI Overviews).

Per run it takes the next N rows marked "To write" in queue.csv and:
  1. Claude writes a structured, answer-first long-form draft (AEO/GEO-tuned)
  2. Claude rewrites it in a human voice without shortening it
  3. A word-count floor is enforced; a short draft gets an expansion pass
  4. Claude produces a publishing pack (meta, internal links, LLM checklist)
  5. Article + FAQPage + BreadcrumbList JSON-LD is built in Python
  6. Clean semantic HTML is assembled (callouts, tables, schema)
  7. Output goes where config says: a WordPress DRAFT via REST, and/or local
     files in output/ (.md, .html, .jsonld)
  8. queue.csv is marked done and content-log.csv gets a row

All site-specific settings live in config.json. This file never changes
between websites.

Environment variables:
  ANTHROPIC_API_KEY   key from console.anthropic.com         (always)
  WP_URL              e.g. https://futurecreeps.com          (wordpress mode)
  WP_USER             a WordPress username                   (wordpress mode)
  WP_APP_PASSWORD     an Application Password for that user  (wordpress mode)
"""
import argparse, csv, datetime, html, json, os, re, sys, pathlib
import urllib.request, urllib.error

import markdown as md_lib

HERE = pathlib.Path(__file__).resolve().parent
with open(HERE / "config.json", encoding="utf-8") as f:
    CFG = json.load(f)

CO   = CFG["company"]
ART  = CFG["article"]
PUB  = CFG.get("publishing", {})
BRAND = CFG.get("brand", {})
LINKS = CFG.get("internal_links", {})
BANNED = ", ".join(f'"{p}"' for p in CFG["banned_phrases"])

FEATURE_IMAGE  = PUB.get("feature_image", False)
IMAGE_STYLE    = PUB.get("image_style", "photo")
IMAGE_PROVIDER = PUB.get("image_provider", "auto")
AUTO_LINKS     = PUB.get("auto_internal_links", False)

MODEL      = ART.get("model", "claude-sonnet-5")
MIN_WORDS  = ART.get("min_words", 1600)
MAX_WORDS  = ART.get("max_words", 2200)
SITE       = CO["site"].rstrip("/")
BLOG_BASE  = PUB.get("blog_base", "/blog").rstrip("/")
OUT_MODE   = PUB.get("output_mode", "both")      # wordpress | files | both
WP_STATUS  = PUB.get("wp_status", "draft")

QUEUE_CSV   = HERE / "queue.csv"
LOG_CSV     = HERE / "content-log.csv"
OUT_DIR     = HERE / "output"
API_URL     = "https://api.anthropic.com/v1/messages"
DONE        = "Draft ready - needs human edit"

LOG_HEADERS = ["Date", "Cluster", "Blog Title", "Primary Keyword",
               "Slug", "Words", "WP Link / File", "Status"]

LINKS_BLOCK = "\n".join(f"- {name}: {url}" for name, url in LINKS.items())


# ------------------------------------------------------------------ Claude

def claude(prompt, max_tokens=8000):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        sys.exit("ERROR: ANTHROPIC_API_KEY is not set.")
    body = json.dumps({"model": MODEL, "max_tokens": max_tokens,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(API_URL, data=body, method="POST", headers={
        "x-api-key": key, "anthropic-version": "2023-06-01",
        "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:400]
        raise RuntimeError(f"Anthropic {e.code}: {detail}") from None
    return "".join(b["text"] for b in data["content"] if b["type"] == "text").strip()


# ------------------------------------------------------------------ prompts

def draft_prompt(row):
    loc = (CO["location"] + "-based ") if CO["location"] else ""
    return f"""Write a blog post for {CO['name']}, {loc}{CO['what_we_are']}.
Audience: {CO['audience']}.

TOPIC BRIEF
- Title: {row['Blog Title']}
- Cluster: {row.get('Service', '')}
- Primary keyword: {row['Primary Keyword']}
- Secondary keywords: {row.get('Secondary Keywords', '')}
- Search intent: {row.get('Search Intent', 'Informational')}
- AEO angle (the extractable answer this post must own): {row.get('AEO Angle', '')}

GOAL: this post must do two jobs at once — rank in Google AND get quoted by AI
answer engines (ChatGPT, Perplexity, Gemini, Google AI Overviews). Everything
below serves that.

LENGTH: {MIN_WORDS}-{MAX_WORDS} words of body copy. A firm floor, not a target
to approach. Reach it by covering the topic exhaustively, never by padding.

WHAT MAKES AI ENGINES CITE A PAGE (follow all of these)
- Answer the EXACT question phrasing a user would ask, in the first sentence of
  each section — then explain. Never bury the answer.
- Write self-contained passages: each H2 must make sense lifted out on its own,
  with the key term restated (don't rely on "it" or "this" referring back).
- Give a crisp one-sentence DEFINITION of the core concept early — the kind of
  sentence an LLM can quote verbatim.
- Use concrete specifics: steps, sequences, timeframes, thresholds, examples.
- Prefer structured formats LLMs extract cleanly: one comparison/criteria TABLE,
  short lists, clear H2/H3 hierarchy.
- Cite named primary sources inline where you make a factual claim.

Output EXACTLY this structure in markdown. Use the ::: block syntax verbatim
where shown — those become callout boxes.

EYEBROW: <2-3 word ALL-CAPS category>

# {row['Blog Title']}

*By {CO['author_name']}  ·  Updated {datetime.date.today().strftime('%B %Y')}  ·  <N> min read*

:::quick-answer
QUICK ANSWER
<A direct 45-70 word answer to the core question. Self-contained, factual,
liftable by AI Overviews. Lead with the answer, no preamble. Include the primary
keyword naturally.>
:::

:::key-takeaways
KEY TAKEAWAYS
- <{ART['takeaway_count']} bold one-line takeaways, each a complete, useful statement>
:::

<One short intro paragraph, 60-90 words, that includes a one-sentence definition
of the core concept. No throat-clearing.>

## <Question-phrased H2, mirroring People Also Ask / how a user would ask an AI>

<Lead with a direct, extractable answer in sentence one, primary or secondary
keyword in bold. Then develop it to {ART['words_per_section']} words.>

<Repeat for {ART['sections']} H2 sections. Across the article you MUST include:>
- ONE markdown table that organises something genuinely tabular (a comparison,
  criteria, a timeline, or "option A vs B"). GFM pipe syntax.
- At least one H2 split into 2-4 H3 sub-sections for a topic with real parts.
- One H2 that is a "common mistakes" list, each bullet with a sentence of why.
- A practical "how to actually start / step by step" angle.
- Where you state a statistic or trend, attribute it to a named source from:
  {CO['trusted_sources']}. If you cannot attribute it, make the point
  qualitatively instead — never invent a number.

:::cta
**<Short question or hook relevant to THIS topic>**
<2 sentences on how {CO['name']} helps with this specific topic. Warm, not salesy.>
**→ {CO['cta_label']} at {CO['cta_url']}**
:::

## <One more substantive H2 after the CTA>

## Frequently asked questions

### <Question 1 — phrased exactly as someone would ask ChatGPT>

<1-3 sentence direct answer, self-contained.>

<{ART['faq_count']} FAQs total, each a real search/AI query.>

## Sources

- [<Descriptive link text>](<real, authoritative URL>)
- <2-3 sources total from: {CO['trusted_sources']}. Only cite pages you are
  confident exist. Prefer an organisation's main page over a deep link.>

:::author
ABOUT THE AUTHOR
{CO['author_bio']}
:::

RULES
- Every H2 is a question a real person would type or ask an AI, except "Sources".
- Each section leads with the answer, then explains. Never bury it.
- NEVER invent statistics, studies, percentages, or research. Attribute or go
  qualitative.
- {CO['facts_to_respect']}
- Write for {CO['reading_level']}. Second person. Contractions. UK/US spelling
  consistent with the brand.
- Return ONLY the markdown. No preamble, no explanation, no code fences."""


def humanise_prompt(article, row):
    return f"""Rewrite the blog draft below so it reads like an experienced {CO['name']}
strategist wrote it, not an AI. Keep the EXACT same structure: same headings,
same ::: blocks, same table, same FAQ questions, same sources, and the keyword
"{row['Primary Keyword']}".

LENGTH IS CRITICAL: the rewrite must be the SAME LENGTH OR LONGER —
{MIN_WORDS}-{MAX_WORDS} words minimum. Do not condense or trim. If a section
feels thin, deepen it with a concrete example rather than letting it shrink.

Keep it citable: do not remove the quick-answer box, the one-sentence
definition, the table, or the self-contained first sentence of each section.
Those are what AI engines quote — protect them.

Fix these AI tells:
- DELETE entirely: {BANNED}.
- Kill the rule-of-three habit ("clear, concise, and compelling").
- Vary sentence length hard. Follow a 30-word sentence with a 4-word one.
  Fragments are fine. Start a sentence with "But" or "And" where it lands.
- Replace vague claims with concrete ones. Never fabricate statistics.
- Cut hedging. Get to the point in the first six words of each section.
- Allow mild bluntness and a little opinion.
- Not everything should be a bullet; some sections are plain prose.

Do NOT change: the EYEBROW line, the byline line, the ::: markers, the table
syntax, the source URLs, or the heading hierarchy.

Return ONLY the rewritten markdown. No preamble, no code fences.

DRAFT:
{article}"""


def expand_prompt(article, row, current):
    return f"""The article below is {current} words. It needs to be {MIN_WORDS}-{MAX_WORDS}.

Expand it WITHOUT changing structure. Keep every heading, ::: block, the table,
the FAQ questions and the sources exactly as they are, in the same order.

Add real substance only: deepen thin H2s toward {ART['words_per_section']} words
each with concrete examples, edge cases, sequences and timeframes; answer the
follow-up question a reader has after each section.

Do NOT add new headings, pad with filler, repeat points, or add throat-clearing.
Do NOT invent statistics. Avoid: {BANNED}.

Return ONLY the expanded markdown. No preamble, no code fences.

ARTICLE:
{article}"""


def linkify_prompt(article, row):
    self_url = (SITE + row.get("Internal Link", "")).rstrip("/")
    targets = "\n".join(f"- {name}: {url}" for name, url in LINKS.items()
                        if url.rstrip("/") != self_url)
    return f"""Add internal links to the blog post below. Return the SAME markdown with
3-5 contextual internal links inserted, and nothing else changed.

Link to these FutureCreeps pages ONLY, choosing the 3-5 most relevant to this
article and using natural existing anchor text already in the body:
{targets}

STRICT RULES
- Wrap existing words as the anchor: [existing phrase](url). Do NOT rewrite
  sentences, add new sentences, or change any wording.
- 3-5 links total, each to a DIFFERENT page, spread through the body.
- Link on a relevant phrase the first time it naturally appears. Never link the
  same phrase twice.
- Do NOT touch the EYEBROW line, the byline, the ::: CTA block (it already has a
  link), the FAQ answers, the Sources list, or the author box.
- Do NOT link to a page if nothing in the article genuinely relates to it.
- Keep every heading, table, box and source exactly as-is.

Return ONLY the full markdown. No preamble, no code fences.

ARTICLE:
{article}"""


def pack_prompt(article, row):
    return f"""Below is a finished blog post for {CO['name']}. Produce a publishing pack.
Return ONLY markdown in exactly this shape:

### Page setup

**URL slug:** {BLOG_BASE}/<kebab-case-slug-from-the-primary-keyword>

**Primary keyword:** {row['Primary Keyword']}

**Secondary keywords:** <4-5 comma-separated>

**Meta title:** <=60 characters, includes the primary keyword>  (<N> chars)

**Meta description:** <=155 characters, includes the primary keyword, ends with
a reason to click>  (<N> chars)

**Feature image alt text:** <descriptive, includes the topic and {CO['name']}>

### Internal links to add

Pick the 3-4 MOST relevant from this list and give a natural anchor phrase for
each (only ones that genuinely fit this article's topic):
{LINKS_BLOCK}

### AI Overview / LLM citation checklist

- <6-8 bullets naming what THIS draft does that helps it get cited by AI
  Overviews, ChatGPT and Perplexity — reference its actual quick answer,
  definition, table, and self-contained sections.>

Count characters in the meta title and description accurately.

ARTICLE:
{article[:6000]}"""


# --------------------------------------------------------- markdown helpers

BOX_LABELS = {"quick-answer": "QUICK ANSWER", "key-takeaways": "KEY TAKEAWAYS",
              "cta": "", "author": "ABOUT THE AUTHOR"}
BOX_RE = re.compile(r"^:::([a-z-]+)\s*\n(.*?)\n:::\s*$", re.S | re.M)


def word_count(md_text):
    t = re.sub(r"^EYEBROW:.*$", "", md_text, flags=re.M)
    t = re.sub(r"^:::[a-z-]*$", "", t, flags=re.M)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
    t = re.sub(r"[|#*_>`-]", " ", t)
    return len(t.split())


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:70]


def _md(text):
    return md_lib.markdown(text, extensions=["tables", "sane_lists"])


def extract_meta(pack_md, fallback_title):
    """Pull slug + meta title/description out of the publishing pack."""
    def grab(label):
        m = re.search(rf"\*\*{label}:\*\*\s*(.+)", pack_md)
        return m.group(1).strip() if m else ""
    slug = grab("URL slug").replace(BLOG_BASE, "").strip("/ ")
    title = re.sub(r"\s*\(\d+\s*chars?\)", "", grab("Meta title")).strip()
    desc = re.sub(r"\s*\(\d+\s*chars?\)", "", grab("Meta description")).strip()
    return slug, title, desc


def build_html(md_text, title, meta_desc):
    """Clean, semantic HTML suitable for WordPress (classed callouts)."""
    eyebrow = ""
    m = re.search(r"^EYEBROW:\s*(.+)$", md_text, re.M)
    if m:
        eyebrow = m.group(1).strip()
        md_text = md_text[:m.start()] + md_text[m.end():]

    boxes = []

    def stash(match):
        kind, inner = match.group(1), match.group(2).strip()
        lines = inner.split("\n")
        label = BOX_LABELS.get(kind, "")
        if lines and lines[0].isupper() and len(lines[0]) < 40:
            lines = lines[1:]
        body = _md("\n".join(lines).strip())
        head = f'<p class="callout-label">{label}</p>' if label else ""
        boxes.append(f'<div class="fc-callout fc-{kind}">{head}{body}</div>')
        return f"\n\nBOXPLACEHOLDER{len(boxes) - 1}\n\n"

    md_text = BOX_RE.sub(stash, md_text)
    # strip the H1 (WordPress renders the title itself) but keep byline
    md_text = re.sub(r"^#\s+.*$", "", md_text, count=1, flags=re.M)
    body_html = _md(md_text)
    for i, box in enumerate(boxes):
        body_html = body_html.replace(f"<p>BOXPLACEHOLDER{i}</p>", box)
        body_html = body_html.replace(f"BOXPLACEHOLDER{i}", box)

    eyebrow_html = f'<p class="fc-eyebrow">{html.escape(eyebrow)}</p>' if eyebrow else ""
    return eyebrow_html + "\n" + body_html


STYLE = """<style>
.fc-eyebrow{font:600 12px/1 ui-monospace,monospace;letter-spacing:2px;color:#3A5BFF;text-transform:uppercase}
.fc-callout{border:1px solid #e6e8f0;border-radius:12px;padding:16px 18px;margin:20px 0;background:#f8f9fe}
.fc-callout .callout-label{margin:0 0 6px;font:700 11px/1 ui-monospace,monospace;letter-spacing:1.5px;color:#5b6072}
.fc-quick-answer{background:#eef2ff;border-color:#c9d4ff}
.fc-cta{background:linear-gradient(135deg,#eef2ff,#f3eeff);border-color:#d7ccff}
.fc-key-takeaways{background:#f1fbf6;border-color:#bfe9d4}
.fc-author{background:#f6f7fb}
article.fc-post table{border-collapse:collapse;width:100%;margin:16px 0}
article.fc-post th,article.fc-post td{border:1px solid #e0e3ee;padding:8px 10px;text-align:left;vertical-align:top}
article.fc-post th{background:#f1f3f9}
</style>"""


# ----------------------------------------------------------------- schema

def build_schema(md_text, title, slug, meta_desc):
    url = f"{SITE}{BLOG_BASE}/{slug}"
    today = datetime.date.today().isoformat()

    faqs = []
    m = re.search(r"^##\s*Frequently asked questions\s*$(.*?)(?=^##\s|\Z)",
                  md_text, re.S | re.M | re.I)
    if m:
        for q, a in re.findall(r"^###\s*(.+?)\s*$\n+(.*?)(?=^###\s|\Z)",
                               m.group(1), re.S | re.M):
            ans = " ".join(a.strip().split())
            ans = re.sub(r"[*_`\[\]]|\(https?://[^)]+\)", "", ans).strip()
            if ans:
                faqs.append({"@type": "Question", "name": q.strip().strip("*"),
                             "acceptedAnswer": {"@type": "Answer", "text": ans[:900]}})

    article = {
        "@context": "https://schema.org", "@type": "BlogPosting",
        "headline": title[:110], "description": meta_desc[:160],
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "datePublished": today, "dateModified": today,
        "author": {"@type": "Organization", "name": CO["author_name"],
                   "url": CO.get("author_url", SITE)},
        "publisher": {"@type": "Organization", "name": CO["name"], "url": SITE,
                      "sameAs": [CO["author_same_as"]] if CO.get("author_same_as") else []},
    }
    crumbs = {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "Blog", "item": f"{SITE}{BLOG_BASE}/"},
            {"@type": "ListItem", "position": 3, "name": title[:80], "item": url},
        ],
    }
    blocks = [article, crumbs]
    if faqs:
        blocks.append({"@context": "https://schema.org", "@type": "FAQPage",
                       "mainEntity": faqs})
    return blocks


def schema_script(blocks):
    return "\n".join(
        '<script type="application/ld+json">\n' + json.dumps(b, indent=2) +
        '\n</script>' for b in blocks)


# ------------------------------------------------------------- WordPress

def _wp_creds():
    import base64
    base = os.environ.get("WP_URL", "").rstrip("/")
    user = os.environ.get("WP_USER", "")
    app = os.environ.get("WP_APP_PASSWORD", "")
    if not (base and user and app):
        raise RuntimeError("WP_URL, WP_USER and WP_APP_PASSWORD must be set for wordpress mode.")
    token = base64.b64encode(f"{user}:{app}".encode()).decode()
    return base, token


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_WP_OPENER = urllib.request.build_opener(_NoRedirect)


def _wp_send(url, data, headers, label):
    """POST to a WP REST endpoint and return parsed JSON, with clear errors."""
    # Send a browser-like User-Agent — many host firewalls (GoDaddy, etc.)
    # block the default "Python-urllib" agent with an HTML page.
    headers.setdefault("User-Agent",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36")
    headers.setdefault("Accept", "application/json")
    req = urllib.request.Request(url, data=data, method="POST", headers=headers)
    try:
        with _WP_OPENER.open(req, timeout=120) as r:
            body = r.read().decode("utf-8", "replace")
            final = r.geturl()
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        loc = e.headers.get("Location")
        if e.code in (301, 302, 307, 308) and loc:
            host = loc.split("/wp-json")[0]
            raise RuntimeError(
                f"{label}: WordPress redirected ({e.code}) to {host} . "
                f"Set the WP_URL secret to exactly {host} (match www / non-www "
                f"and https) and re-run.") from None
        raise RuntimeError(f"{label}: WordPress {e.code}: {body[:200]}") from None
    try:
        return json.loads(body)
    except ValueError:
        snippet = body.strip()[:140].replace("\n", " ")
        raise RuntimeError(
            f"{label}: WordPress returned a non-JSON page from {final} "
            f"(not the REST API). First characters: {snippet!r}. This is almost "
            f"always a redirect or a security/firewall plugin blocking the REST "
            f"API. Check {final} opens as JSON in a browser.") from None


def wp_upload_media(img_path, slug, alt_text):
    """Upload a PNG to the WP media library; return (id, url)."""
    base, token = _wp_creds()
    data = pathlib.Path(img_path).read_bytes()
    media = _wp_send(f"{base}/wp-json/wp/v2/media", data, {
        "Authorization": f"Basic {token}", "Content-Type": "image/png",
        "Content-Disposition": f'attachment; filename="{slug}.png"'}, "media upload")
    mid = media.get("id")
    try:
        _wp_send(f"{base}/wp-json/wp/v2/media/{mid}",
                 json.dumps({"alt_text": alt_text}).encode(),
                 {"Authorization": f"Basic {token}",
                  "Content-Type": "application/json"}, "media alt-text")
    except Exception:
        pass
    return mid, media.get("source_url", "")


def wp_publish(title, content_html, slug, excerpt, status, featured_media=None):
    base, token = _wp_creds()
    payload = {"title": title, "slug": slug, "status": status,
               "content": content_html, "excerpt": excerpt}
    if featured_media:
        payload["featured_media"] = featured_media
    data = _wp_send(f"{base}/wp-json/wp/v2/posts", json.dumps(payload).encode(),
                    {"Authorization": f"Basic {token}",
                     "Content-Type": "application/json"}, "post create")
    return data.get("link") or f"{base}/?p={data.get('id','')}"


# --------------------------------------------------------- queue (CSV)

def read_queue():
    if not QUEUE_CSV.exists():
        sys.exit("ERROR: queue.csv not found.")
    with open(QUEUE_CSV, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return rows


def write_queue(rows, fieldnames):
    with open(QUEUE_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def log_row(values):
    new = not LOG_CSV.exists()
    with open(LOG_CSV, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(LOG_HEADERS)
        w.writerow(values)


# --------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=1)
    args = ap.parse_args()

    print(f"Site: {CO['name']} ({SITE}) | mode: {OUT_MODE}")
    OUT_DIR.mkdir(exist_ok=True)

    rows = read_queue()
    if not rows:
        print("queue.csv is empty."); return
    fieldnames = list(rows[0].keys())
    if "Status" not in fieldnames:
        sys.exit("ERROR: queue.csv needs a 'Status' column.")

    def _retryable(s):
        s = str(s).strip().lower()
        return s in ("", "to write") or s.startswith("error")
    todo = [r for r in rows if _retryable(r.get("Status", ""))]
    if not todo:
        print("Nothing to write. Mark rows 'To write' in queue.csv."); return

    today = datetime.date.today().isoformat()
    made = 0

    for row in todo[: args.count]:
        title = str(row.get("Blog Title", "")).strip()
        if not title:
            continue
        print(f"\nDrafting: {title}")
        try:
            draft = claude(draft_prompt(row))
            print(f"  draft: {word_count(draft)} words")
            print("  humanising...")
            final = claude(humanise_prompt(draft, row))
            wc = word_count(final)
            print(f"  humanised: {wc} words")
            if wc < MIN_WORDS:
                print(f"  short of {MIN_WORDS} - expanding...")
                final = claude(expand_prompt(final, row, wc))
                wc = word_count(final)
                print(f"  expanded: {wc} words")

            if AUTO_LINKS and LINKS:
                print("  inserting internal links...")
                linked = claude(linkify_prompt(final, row))
                # safety: only accept if it still looks like the same article
                if linked.count("\n#") >= final.count("\n#") - 1 and len(linked) > len(final) * 0.8:
                    final = linked
                else:
                    print("  (link pass skipped - output looked altered)")

            print("  building publishing pack...")
            pack = claude(pack_prompt(final, row), max_tokens=2000)

            slug_pack, meta_title, meta_desc = extract_meta(pack, title)
            slug = slug_pack or slugify(row.get("Primary Keyword") or title)
            meta_title = meta_title or title
            meta_desc = meta_desc or ""

            content_html = build_html(final, title, meta_desc)
            schema = build_schema(final, title, slug, meta_desc)
            wp_html = (f'{STYLE}\n<article class="fc-post">\n{content_html}\n'
                       f'</article>\n{schema_script(schema)}')

            # featured image (photo + category chip, matching the live site)
            img_path, alt = None, ""
            if FEATURE_IMAGE:
                try:
                    import featured_image as fi
                    category = (row.get("Category") or row.get("Service")
                                or "Insights")
                    keyword = (row.get("Image Keyword")
                               or row.get("Primary Keyword") or title)
                    alt = f"{title} — {CO['name']}"
                    img_path = str(OUT_DIR / f"{slug}.png")
                    _, kind = fi.make_image(img_path, title, category, keyword,
                                            BRAND, IMAGE_STYLE, IMAGE_PROVIDER)
                    print(f"  image ({kind}): output/{slug}.png")
                except Exception as e:
                    print(f"  image skipped: {e}")
                    img_path = None

            target = ""
            if OUT_MODE in ("files", "both"):
                (OUT_DIR / f"{slug}.md").write_text(final, encoding="utf-8")
                (OUT_DIR / f"{slug}.html").write_text(wp_html, encoding="utf-8")
                (OUT_DIR / f"{slug}.jsonld").write_text(
                    schema_script(schema), encoding="utf-8")
                (OUT_DIR / f"{slug}.pack.md").write_text(pack, encoding="utf-8")
                target = f"output/{slug}.html"
                print(f"  saved: {target}")
            if OUT_MODE in ("wordpress", "both"):
                featured_media = None
                if img_path:
                    try:
                        featured_media, _ = wp_upload_media(img_path, slug, alt)
                        print(f"  featured image uploaded (id {featured_media})")
                    except Exception as e:
                        print(f"  image upload skipped: {e}")
                link = wp_publish(meta_title or title, wp_html, slug,
                                  meta_desc, WP_STATUS, featured_media)
                target = link
                print(f"  WordPress {WP_STATUS}: {link}")

            row["Status"] = DONE
            log_row([today, row.get("Service", ""), title,
                     row.get("Primary Keyword", ""), slug, wc, target, DONE])
            made += 1
        except Exception as e:
            row["Status"] = f"ERROR: {e}"[:200]
            print(f"  FAILED: {e}")
            continue

    write_queue(rows, fieldnames)
    print(f"\nFinished. {made} draft(s) produced.")


if __name__ == "__main__":
    main()
