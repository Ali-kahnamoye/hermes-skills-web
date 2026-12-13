---
name: blocked-page-recovery
description: "Use when a fetch fails: 403/429, paywall, WAF, bot wall."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Research, Archives, Wayback, Paywall, WAF, Fallback]
    related_skills: [grounded-citations]
---

# Blocked-Page Recovery

When a page won't fetch — 403/429, Cloudflare "Just a moment...", a paywall,
or a bot-detection interstitial — don't give up and don't loop on the same
URL. Third-party services often hold a **copy** of the page. Work down this
ladder, cheapest first.

## The ladder

```
0. Direct fetch     — curl with a desktop UA (the 403 may be the proxy's, not the site's)
1. Wayback Machine  — archive.org "available" API  (snapshot + timestamp)
2. archive.today    — domain rotation: archive.ph → .md → .li → .is
3. Jina Reader      — r.jina.ai anonymous first; key only after a 401
4. Translate proxy  — <host-with-dots-as-dashes>.translate.goog; gets past Cloudflare
5. API-first pivot  — look for /api/, /graphql, .json, or RSS on the same host
6. Real browser     — browser tool as the last, most expensive resort
```

The translate proxy sits above the API pivot because it returns the whole rendered
page for one curl; the API pivot is for when you know which endpoint holds the data.

Run it in one shot with the bundled script:

```bash
python3 scripts/recover_page.py "https://example.com/blocked-article" --json
```

The script tries each route in order, validates every body (see "Fake
successes" below), and prints the first genuine hit with its provenance.

## Provenance discipline (non-negotiable)

Every recovered copy carries a provenance you MUST preserve when citing:

| Route | Provenance | How to cite |
|-------|-----------|-------------|
| Wayback / archive.today | `snapshot` | Cite WITH the snapshot date: "as archived 2026-08-06". Never present a snapshot as the live page — it may be stale. |
| Jina Reader | `live` | Server-side re-render of the live page; cite normally. |
| Translate proxy | `live` | Server-side fetch of the live page via Google; cite normally, but unwrap rewritten links first. |
| Live fetch / browser | `live` | Cite normally. |

If the user needs *current* data (prices, availability, breaking news), a
snapshot is context, not an answer — say so explicitly and note its age.

## Manual routes

### 0. Check who actually blocked you

A 403 out of `web_extract` or a search backend is frequently the extraction
service refusing the job, not the origin refusing you. Before spending an
archive round-trip, curl the origin yourself with a desktop UA:

```bash
curl -sL --max-time 30 -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36" "$URL" -o page.html -w "%{http_code} %{size_download}\n"
```

A 200 with a real body ends the recovery. Cloudflare-fronted docs and pricing
pages still 403 here — that is a genuine WAF block, so continue down the
ladder. `451 Unavailable For Legal Reasons` is a deliberate legal block: do
not retry it on the same route and do not route around it silently.

Strip markup without dependencies: `scripts/fetchtext.py` (stdlib only) saves
the full text and prints keyword-filtered lines, so you can grep a pricing page
for `free|credit|trial` instead of reading HTML.

### 0b. Whole-domain and country-level blocks

A 403 on one article is a WAF; a 403 on **every** URL of a domain — plus `000`
connection drops on its CDN and API — is a network- or jurisdiction-level block,
and neither retrying nor climbing the ladder fixes it. Confirm the scope before
spending calls:

```bash
for u in https://host/ https://host/some/path https://cdn.host/project/; do
  curl -s -o /dev/null -w "$u %{http_code}\n" --max-time 12 -A 'Mozilla/5.0' "$u"
done
```

`000` with a resolvable name means the connection is dropped (check vendor
update servers too — `nslookup <host>` showing an address while curl returns
`000` is a dropped connection, not a dead host); a 403 on the root is usually
geo/sanctions filtering. Reader proxies inherit the same block: `r.jina.ai`
answering `451` for that origin is the tell. The fix is a different **host**, not
a different route — find a mirror carrying the same artifact (GitHub releases,
the vendor's own CDN, an upstream project's copy), or ask the user for a VPN.
Never build a deliverable that depends on the blocked host.

Before concluding anything, also curl the origin yourself: a fetcher refusal
(`URL targets a private or internal network address`) or a browser bot-check is
fetcher-side, and the page may be perfectly reachable by plain curl.

### 1. Wayback Machine (best provenance, try first)

```bash
# Discovery: returns closest snapshot URL + timestamp as JSON
curl -sL "https://archive.org/wayback/available?url={URL}"
# Then fetch archived_snapshots.closest.url
```

For enumerating many snapshots (or recovering deleted pages), the CDX index:

```bash
curl -sL "https://web.archive.org/cdx/search/cdx?url={URL}&output=json&limit=10"
```

CDX intermittently returns 503 under load — if it does, fall back to the
`available` API; don't retry-hammer it.

Works for: any publicly crawled URL. Fails for: robots-blocked sites,
never-crawled URLs, JS-only SPAs (snapshots don't render).

### 2. archive.today (paywalls, deleted content)

User-submitted archives — often has paywalled news articles Wayback lacks.
Rate-limits aggressively (429) and rotates domains, so iterate:

```bash
for d in archive.ph archive.md archive.li archive.is; do
  curl -sL --max-time 20 "https://$d/newest/{URL}" -o ~/.hermes/cache/scratch/page.html \
    -w "%{http_code}" && break
done
```

**Validate the body, not the status code** — a 429 still ships several KB of
rate-limit HTML that looks like a success to a size check alone.

### 3. Jina Reader (try anonymous first)

`r.jina.ai` re-renders the live page server-side and returns markdown. Try it
keyless before paying for it — it still serves many pages anonymously:

```bash
curl -sL --max-time 40 "https://r.jina.ai/$URL" -o page.md -w "%{http_code}\n"
```

If the body comes back empty, tiny, or a 401/Turnstile interstitial, retry once
with `-H "Authorization: Bearer $JINA_API_KEY"` when the env var is set. This
route handles JS SPAs that archives cannot render, and often gets through
Cloudflare on documentation and pricing pages. A `451` here means the origin is
legally blocked — pick another source instead of looping.

### 4. Translate proxy (the bypass that most often works)

Google's translate proxy re-fetches the page server-side and serves it from
`translate.goog`, so the origin sees Google's crawler, not you. Build the host by
replacing **every** `.` in the origin host with `-`, keep the path and query:

```bash
# https://medium.com/@user/slug  ->  https://medium-com.translate.goog/@user/slug
curl -sL --max-time 45 -A "$UA" \
  "https://medium-com.translate.goog/@user/slug?_x_tr_sl=auto&_x_tr_tl=en&_x_tr_hl=en" \
  -o page.html -w "%{http_code} %{size_download}\n"
```

- Use the **dashed** host (`medium-com.translate.goog`). The literal-dots form
  (`medium.com.translate.goog`) returned no response at all, which looks like a
  network failure and sends you chasing the wrong problem.
- `_x_tr_sl=auto&_x_tr_tl=en` returns the page in its source language when the
  source is already English — you get the original text, not a translation.
- Links come back rewritten as `https://translate.google.com/website?…&u=<real-url>`
  and long URLs are truncated in the anchor text. Pull the `u=` parameter (and
  check the raw HTML for the full href) before citing or following them.
- `scripts/recover_page.py` does not try this route — run the curl by hand.

The cost of trying it is one curl; the cost of skipping it is a dead end when the
archives, Jina and the real browser all fail (Cloudflare-fronted Medium posts,
newsletters, vendor blogs).

### 5. API-first pivot

WAFs protect the HTML surface far more aggressively than the data endpoints
behind it. After 2-3 blocked attempts on a site, stop fighting the HTML and
look for:

- `/api/...`, `/graphql`, or `.json` variants of the page URL
- An RSS/Atom feed (`/feed`, `/rss`, `<link rel="alternate">` in any copy
  you did recover)
- A sitemap (`/sitemap.xml`) revealing canonical URLs that may not be gated

A `.json` / `?format=json` variant of the page URL is **not** a WAF bypass: a
Cloudflare-fronted origin serves the same challenge on that path, so treat a
403 there as the same block, not as a wrong URL.

## Fake successes — routes that LIE

These return HTTP 200 with a plausible body that is NOT the page. The script
rejects them automatically; reject them manually too:

- **Google Cache is dead** (since mid-2024). `webcache.googleusercontent.com`
  returns 200 + tens of KB, but it's a Google Search interstitial with a JS
  redirect, not a cache. Never use it.
- **AMP caches** (`*.cdn.ampproject.org`) mostly return a ~300-byte
  `<title>Redirecting</title>` meta-refresh stub pointing back at the
  original (blocked) URL. Treating that as success creates a fetch loop.
- **Rate-limit bodies**: archive.today 429 pages are multi-KB HTML. Check for
  the target's actual content (title words, expected strings), not just size.
- **Parked / for-sale domains**: short-lived mirrors (Medium unlockers, reader
  frontends) get parked; the 200 is a domain-for-sale landing page, often
  loading an `abovedomains.com` for-sale script. No article text in the body
  means the mirror is dead — move on instead of parsing it.

Detection heuristics the script applies: body under a per-route byte floor;
meta-refresh/JS-redirect stubs whose target is the original host; interstitial
titles ("Just a moment", "Redirecting", "Google Search", "Attention Required").

## When the search backend is what failed

If `web_search` answers 403 or times out, the pages are not gone — the query
backend is. Query DuckDuckGo's no-JS endpoint and decode the `uddg=` parameter,
which carries the real target URL:

```bash
curl -sL -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36" \
  "https://html.duckduckgo.com/html/?q=free+api+key+generator" -o ddg.html
```

It serves a handful of queries and then returns `202` (soft rate limit). Run a
few tight queries rather than a sweep, pause between them, and fall back to
fetching candidate URLs you already have.

## Proxy relays: don't

Generic "web proxy" relays are man-in-the-middle by construction. Never send
cookies or Authorization headers through one, and don't use them for anything
the user will rely on — provenance is unverifiable. Prefer archives, which at
least timestamp their copies.
