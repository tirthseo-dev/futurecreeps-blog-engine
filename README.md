# FutureCreeps Blog Engine

Automated, SEO + **AEO/GEO**-tuned blog drafts that publish straight to
WordPress as drafts — built to rank in Google **and** get cited by AI answer
engines (ChatGPT, Perplexity, Gemini, Google AI Overviews). Runs free on GitHub
Actions, 4 posts a week.

This is the FutureCreeps evolution of the Indian Foods engine, with four upgrades:

1. **WordPress auto-publish** — creates a draft post via the WP REST API (title,
   slug, meta description/excerpt, schema embedded). No more copy-paste from a
   Google Doc.
2. **Self-contained queue** — the content queue is `queue.csv` in this repo, so
   there's **no Google Sheets / service-account setup**. The Action commits
   status changes back automatically.
3. **Richer structured data for LLM citation** — every post ships
   `BlogPosting` + `BreadcrumbList` + `FAQPage` JSON-LD, with `dateModified`,
   organisation author and `sameAs`.
4. **AEO/GEO-tuned prompts** — answer-first sections, a one-sentence quotable
   definition, self-contained passages, a comparison table and primary-source
   citations — the exact structures that correlate with AI citations.

Plus a ready-to-run **3-month content plan** (48 posts) already loaded into
`queue.csv`.

---

## Files

| File | Edit per site? | What it does |
|---|---|---|
| `config.json` | **YES — only this** | Brand, services, audience, CTA, internal links, image colours, publishing mode, seeds |
| `generate.py` | No | Draft → humanise → expand → internal links → image → schema → WordPress/files |
| `featured_image.py` | No | Generates the on-brand title-card featured image |
| `assets/fonts/` | No | Bundled fonts for the image (so it never breaks on a runner) |
| `discover.py` | No | Optional weekly Ahrefs keyword pull → `suggestions.csv` |
| `queue.csv` | Your plan | The content queue (48 posts preloaded) |
| `content-log.csv` | Auto | One row per published draft |
| `requirements.txt` | No | Python packages |
| `.github/workflows/blogs.yml` | No | 4×/week scheduler (Mon/Tue/Thu/Fri) |
| `.github/workflows/weekly-keywords.yml` | No | Optional Monday keyword pull |
| `llms.txt` | Optional | Starter file listing your key pages for LLMs |

---

## What each draft contains

**The article** (1,600–2,200 words)
- Eyebrow label, H1, byline, **QUICK ANSWER** box (the block AI Overviews lift)
- A one-sentence **definition** of the core concept (quotable by LLMs)
- **KEY TAKEAWAYS** box
- 8–10 question-phrased H2s, answer-first, self-contained
- One comparison **table**, one H3-subdivided section, one "common mistakes" list
- Mid-article **CTA**, 6-question **FAQ**, **Sources** with links, author box

**A featured image** — matching your live site: a topic-relevant stock photo
with a dark category chip and your wordmark, generated automatically, uploaded
to the WordPress media library, and set as the post's featured image. Uses a
free Pexels API key. (Set `"image_style": "card"` in `config.json` for the
no-key on-brand gradient card instead.)

**Internal links** — the engine inserts 3–5 contextual links to your own money
pages into the body automatically (not just suggestions), spread naturally and
never self-linking.

**The structured data** — `BlogPosting` + `BreadcrumbList` + `FAQPage` JSON-LD,
embedded in the post body on publish.

**The publishing pack** (saved as `output/<slug>.pack.md`) — slug, meta title +
description with character counts, feature-image alt text, internal-link
suggestions from your own money pages, and a per-article LLM-citation checklist.

---

## Setup (about 15 minutes)

### 1. Put the files in a GitHub repo
Create a private repo and upload everything. Create the workflow files through
*Add file → Create new file* so the `.github/workflows/` folders are made.

### 2. Get a WordPress Application Password
On futurecreeps.com (WordPress): **Users → Profile → Application Passwords**,
add one named `blog-engine`, copy the generated password (spaces and all).
Make sure the user can create posts (Author/Editor/Admin).

### 3. Add GitHub secrets
**Settings → Secrets and variables → Actions:**

| Secret | Value |
|---|---|
| `ANTHROPIC_API_KEY` | from console.anthropic.com (billing enabled) |
| `WP_URL` | `https://futurecreeps.com` |
| `WP_USER` | your WordPress username |
| `WP_APP_PASSWORD` | the Application Password from step 2 |
| `PIXABAY_API_KEY` | free, issued instantly at pixabay.com/api/docs — for photo images |
| `AHREFS_API_KEY` | only if you use keyword discovery |

**Featured-image photos — pick one (in order of ease):**
- **Openverse (no key):** do nothing. With no image key set, the engine pulls
  Creative-Commons photos from Openverse automatically.
- **Pixabay (recommended):** get a free key instantly at pixabay.com (API docs),
  add it as `PIXABAY_API_KEY`. Better quality and relevance.
- **Unsplash:** register an app at unsplash.com/developers, add
  `UNSPLASH_ACCESS_KEY`.
- **Pexels:** add `PEXELS_API_KEY` if you have one (new keys are currently paused).

The engine uses whichever key is present (`image_provider: "auto"`), falling back
to Openverse. No photos at all? Set `"image_style": "card"` for the gradient card.

### 4. Test it
**Actions → Blog Drafts (4x per week) → Run workflow.** In ~1–2 minutes you'll
get a new **draft** post in WordPress and files committed under `output/`.
The queue row flips to *Draft ready - needs human edit*.

> Want to try it without touching WordPress first? Set
> `"output_mode": "files"` in `config.json` — it saves `.html`/`.md`/`.jsonld`
> to `output/` only.

### 5. Let it run
The schedule posts Mon/Tue/Thu/Fri. It works top-to-bottom through `queue.csv`,
which already holds 3 months of posts.

---

## The queue

`queue.csv` columns: `Date, Service, Blog Title, Primary Keyword,
Secondary Keywords, Search Intent, Funnel, AEO Angle, Internal Link, Pillar,
Status`. The engine writes the next row whose **Status** is empty or
`To write`. Add rows any time; reorder freely.

See **FutureCreeps-content-plan.xlsx** (delivered alongside this repo) for the
human-readable version with weeks, clusters and the strategy notes.

---

## The part that isn't automated (don't skip it)

Drafts land as WordPress **drafts** on purpose. Before you hit Publish:

1. **Click every source link.** Models occasionally produce URLs that 404. This
   is the highest-value check.
2. **Verify specifics** — numbers, dates, tool pricing, API details.
3. **Add one insight only FutureCreeps could write** — a pattern you see in
   client work. This is what makes the page non-replaceable and genuinely
   citable.
4. **Glance at the auto-generated featured image and internal links** — both are
   added for you; just confirm the image title reads well and the links point
   somewhere sensible. Swap the image if a post deserves a custom one.

Google's scaled-content-abuse policy targets pages made primarily to manipulate
rankings with little added value — volume alone isn't the trigger, lack of
editorial value is. AI inside a real editorial process is fine. Unreviewed bulk
is not. The ten-minute review is the whole difference.

---

## Costs

- **Anthropic API** — a few cents to ~$0.15 per post depending on model.
- **GitHub Actions** — free for this volume on a private repo.
- **Ahrefs API** — optional, paid add-on. Skip it; the 3-month plan already
  fills the queue, and you can add keywords by hand.

---

## Common failures

| Error | Fix |
|---|---|
| `credit balance is too low` | Add funds at console.anthropic.com |
| `WordPress 401` | Wrong `WP_USER`/`WP_APP_PASSWORD`, or app passwords disabled |
| `WordPress 403` | The user can't create posts, or a security plugin blocks REST |
| `rest_cannot_create` | Give the user Author+ role |
| Green check, no draft | A per-topic error was caught — read the Status in `queue.csv` |
