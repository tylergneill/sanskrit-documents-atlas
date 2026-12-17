"""Parsing the site's index pages -- the offline half of the old fetch_metadata.

**These functions touch no network.** They take a page that is already on disk
and pick the structure out of it, which is why they stayed public when the
fetching moved to `rivulet`: `parse_scans` and `parse_listings` read the cached
index without obtaining anything, and must keep working on a checkout that has
no rivulet installed.

The networked half -- the sitemap walk that writes `metadata_cache/` and
`catalogue.jsonl` -- now lives in
`rivulet/extract/sanskrit_documents/fetch_metadata.py`, which imports the
parsing from here. That is the allowed direction: rivulet may depend on an
Atlas, an Atlas may never require rivulet.

`SITE_BASE` and `USER_AGENT` live here rather than beside the fetcher because
both halves need them -- `subpage_links` builds absolute URLs from the former,
and the latter identifies this project to the site in every request any part of
it makes.
"""

import re

SITE_BASE = "https://sanskritdocuments.org"
# The page that names the topic listings. Still called SITEMAP_URL because
# rivulet's fetch_metadata imports it by that name, but since 2026-12-15 it is
# the Sanskrit category index, not `/sitemap/`: the site's admin renamed five
# topics (gurudev -> gurudeva, subhaashita -> subhashita, ...) and updated
# `/sanskrit/` but not `/sitemap/`, whose old links now 404. He named
# `/sanskrit/` as the list to follow.
SITEMAP_URL = f"{SITE_BASE}/sanskrit/"

USER_AGENT = (
    "sanskrit-documents-atlas/0.1 (+https://github.com/tylergneill/"
    "sanskrit-documents-atlas; tyler.g.neill@gmail.com) "
    "reading the public category index to build a browsable atlas"
)

# Topic pages that are not Sanskrit: `/sanskrit/hindi/` and `/sanskrit/marathi/`
# (on the index since the site's 2026-12 renaming) list only the site's
# `otherlang` documents, which `docpage_links` already leaves out, so they
# reach us as empty pages. They are not topics of this collection, so they
# are neither fetched nor read from an older cache.
OTHER_LANGUAGE_TOPICS = {"hindi", "marathi"}


def is_other_language(path) -> bool:
    """True for a cached topic page (`sanskrit_<topic>.html`) of one of the
    `OTHER_LANGUAGE_TOPICS`, so readers of an older cache can skip it."""
    return path.stem.removeprefix("sanskrit_") in OTHER_LANGUAGE_TOPICS

HREF_RE = re.compile(r'<a[^>]+href="([^"]+)"', re.IGNORECASE)

# `docpage_links` reads whole `<a …>` tags rather than bare hrefs, because it
# needs the `title` attribute to tell an entry's own link from a cross-reference.
A_TAG_RE = re.compile(r"<a\b[^>]*>", re.IGNORECASE)
TAG_HREF_RE = re.compile(r'\bhref="([^"]+)"', re.IGNORECASE)
TAG_TITLE_RE = re.compile(r'\btitle="[^"]*\S[^"]*"', re.IGNORECASE)
# The site's own absolute links; anything after this prefix is a site path.
SITE_PREFIX_RE = re.compile(r"https?://(www\.)?sanskritdocuments\.org/", re.IGNORECASE)

# Every listing repeats the site's dropdown menu inside <nav>, and that menu
# links documents directly (`/doc_z_misc_major_works/brahma_suutra.html` is in
# all 87). Those links are navigation, not membership.
NAV_RE = re.compile(r"<nav\b.*?</nav>", re.IGNORECASE | re.DOTALL)


def strip_nav(page: str) -> str:
    """Drop the repeated site navigation, leaving the listing's own content."""
    return NAV_RE.sub("", page)


# The site went behind Cloudflare between the 2026-08 and 2026-11 fetches, and
# Cloudflare's email obfuscation rewrites every plain address in a served page
# into a placeholder that carries it XOR-encoded:
#
#     <a href="/cdn-cgi/l/email-protection" class="__cf_email__"
#        data-cfemail="<hex>">[email&#160;protected]</a>
#
# (and a `<span>` form, 3 pages). Left alone, it makes ~1100 untouched
# documents look edited, inflates their byte counts, and slips past
# `parse_snapshot.strip_emails`, which looks for `@`. Decoding restores the
# page to what the site's files contain, so the rest of the pipeline sees what
# it always saw, and the existing email stripping applies to credit fields as
# before. The cache stays exactly as served; this runs at read time.
#
# rivulet's `extract/sanskrit_documents/text_extractor.py` restates this
# decoder, because it runs and is tested without this repo on the path. Change
# both together. They were checked equal on all 1,112 obfuscated pages of the
# 2026-11 cache.
CF_EMAIL_RE = re.compile(
    r'<(a|span)\b[^>]*\bdata-cfemail="([0-9a-fA-F]+)"[^>]*>.*?</\1>',
    re.IGNORECASE | re.DOTALL,
)


def _cf_decode(hexstr: str) -> str:
    """The first byte is the XOR key for the rest."""
    data = bytes.fromhex(hexstr)
    return bytes(b ^ data[0] for b in data[1:]).decode("utf-8", "replace")


def decode_cf_emails(page: str) -> str:
    """Undo Cloudflare's email obfuscation in a served page; no-op without it."""
    if "data-cfemail" not in page:
        return page
    return CF_EMAIL_RE.sub(lambda m: _cf_decode(m.group(2)), page)


def subpage_links(page: str) -> dict[str, str]:
    """Topic index -> {slug: url} for every `sanskrit/<topic>/` listing.

    Takes relative links (as `/sitemap/` wrote them) and the site's own
    absolute ones (as every page has written them since 2026-12-15). Skips the
    bare `sanskrit/` index itself, its `sanskrit/doc_*/` aliases, which
    duplicate the folder pages rather than name topics, and the
    `OTHER_LANGUAGE_TOPICS`.

    The `<nav>` menu is cut first, as for listings. On `/sanskrit/` it still
    links topics the site has since renamed or dropped (`adhyatmaramayana`,
    `pancharatna`, both 404 on 2026-12-16), so reading it would put dead pages
    on the scrape list. `/sitemap/` had no topic links in its menu, which is
    why this did not matter until the index moved.
    """
    links = {}
    for href in HREF_RE.findall(strip_nav(page)):
        site = SITE_PREFIX_RE.match(href)
        clean = (href[site.end():] if site else href).lstrip("/")
        clean = clean.split("?")[0].split("#")[0]
        if not clean.startswith("sanskrit/"):
            continue
        topic = clean[len("sanskrit/"):].strip("/")
        if not topic or topic.startswith("doc_") or topic in OTHER_LANGUAGE_TOPICS:
            continue
        slug = clean.replace("/", "_").strip("_")
        links[slug] = f"{SITE_BASE}/{clean}"
    return links


def docpage_links(page: str) -> list[str]:
    """A listing -> the `/doc_*/*.html` documents it points at.

    Returned in relative form (`/doc_shiva/foo.html`) whichever way the page
    wrote them, so `doc_id_of` and every caller see one shape.

    The `Z`->`z` replacement and the `otherlang` exclusion are carried over
    verbatim from the original scrape; without them the live set and the
    snapshot's would differ for reasons that are ours, not the site's.
    """
    found = []
    for tag in A_TAG_RE.findall(page):
        href_match = TAG_HREF_RE.search(tag)
        if not href_match:
            continue
        href = href_match.group(1)
        # Two link shapes count as membership:
        #
        # - **Relative** (`/doc_shiva/foo.html`): how every entry was written
        #   up to the 2026-11 fetch. Accepted as before, so older cached pages
        #   parse exactly as they did.
        # - **Absolute with a `title`**: from 2026-12-15 the site writes every
        #   link absolute (a Shiva listing had 0 relative, 6398 absolute). An
        #   entry's own link still carries `title="<name>"`; a cross-reference
        #   inside another entry's parentheses -- a nAmAvalI's
        #   `(Scan, <a href=…>stotra</a>)` pointer to its companion -- does not.
        #
        # Absolute links WITHOUT a title stay out. Accepting every absolute link
        # was tried 2026-11-16: 567 documents gained topics they are not on, and
        # 42 cross-reference targets that no listing includes (many
        # wrong-folder or typo links) entered the catalogue.
        if href.startswith("/doc_"):
            pass
        else:
            site = SITE_PREFIX_RE.match(href)
            if not site or not TAG_TITLE_RE.search(tag):
                continue
            href = "/" + href[site.end():]
            if not href.startswith("/doc_"):
                continue
        if not href.split("?")[0].endswith(".html"):
            continue
        if "otherlang" in href:
            continue
        found.append(href.replace("Z", "z"))
    return found


def doc_id_of(href: str) -> str:
    """`/doc_shiva/foo.html` -> `doc_shiva/foo`."""
    return href.lstrip("/").removesuffix(".html")
