"""Stage 1c: the snapshot's listing pages -> data/snapshot_listings.jsonl.

The site files each text in exactly one `Location`, but *browsing* happens
through topic pages at `/sanskrit/<slug>/` (87 until the site's 2026-12
renaming, about 300 since), and those overlap freely: a text sits on many of
them. That makes listings a third axis, distinct
from both the canonical location and the free-text `Category` facet -- and the
honest one, since the pages are the site's own curated navigation rather
than an uncontrolled metadata field.

This reads the 87 pages already in the snapshot (`subpage_html_dls/`), so it
costs no requests. `fetch_metadata.py` fetches the same pages live; the two
share their parsing helpers, and this stage is the offline half.

One record per listing page:

    {"slug": "ashtaka", "title": "aShTaka", "doc_ids": [...], "count": 964}

Run: python -m pipeline.parse_listings
"""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from pipeline.config import LISTINGS_PATH, SUBPAGE_DIRNAME, snapshot_root
from pipeline.parse_index import (
    docpage_links, doc_id_of, is_other_language, strip_nav,
)

# The listing pages carry no <title>; the visible name is this heading. Read
# only to detect the site serving one page at two URLs -- NOT used as the node's
# title, see parse_listing.
HEADING_RE = re.compile(
    r'<h1[^>]*class="[^"]*index-header[^"]*"[^>]*>([^<]+)', re.IGNORECASE)

# The nav cut itself lives in fetch_metadata beside the other link parsing,
# so the offline and networked halves read a listing page identically.


def parse_listing(path: Path) -> dict:
    """One cached listing page -> its slug, display title, and membership."""
    page = path.read_text(encoding="utf-8", errors="replace")

    # Snapshot files are named `sanskrit_<slug>.html`, mirroring the site's
    # `/sanskrit/<slug>/`. The bare slug is what the Category field would use.
    slug = path.stem.removeprefix("sanskrit_")

    # **The slug is the title.** These nodes name the site's own
    # `/sanskrit/<slug>/` pages, and the sidebar has to reproduce them exactly:
    # a reader matching a `Category` tag against the tree needs the string the
    # site uses, not a heading that may disagree with it.
    #
    # It does disagree. `/sanskrit/vishnu/` serves the `vishhnu` page byte for
    # byte, so trusting the heading rendered TWO sidebar rows both labelled
    # `vishhnu`. The slugs were always distinct; only the displayed name
    # collapsed them. (That duplicate is now dropped outright -- see `collect`.)
    heading = HEADING_RE.search(page)
    title = slug
    heading_text = heading.group(1).strip() if heading else ""

    body = strip_nav(page)

    # dict.fromkeys, not set(): a document linked twice from one listing (the
    # heading entry plus its download row) is one membership, but the site's own
    # ordering is worth preserving.
    doc_ids = list(dict.fromkeys(doc_id_of(h) for h in docpage_links(body)))

    return {
        "slug": slug,
        "title": title,
        # What the page called itself, kept so `--report` can flag a mismatch.
        # Not displayed anywhere.
        "heading": heading_text,
        "url": f"https://sanskritdocuments.org/sanskrit/{slug}/",
        "doc_ids": doc_ids,
        "count": len(doc_ids),
    }


# **Which name survives is a human annotation, deliberately.** Detection below
# is automatic; WHICH slug of a duplicated pair stays is a judgement call this
# set records, because "the better name" is not something the data can decide.
#
#   puranam  over purana   -- `/sanskrit/purana/` and `/sanskrit/puranam/` are
#                             one page (heading `purANam`, the same 65
#                             documents) since the site's 2026-12 renaming;
#                             `puranam` matches its new `<x>puranam` names.
#   vishnu   over vishhnu  -- the snapshot track only: byte-identical pages in
#                             Feb 2025. `shh` for retroflex s is the site's own
#                             invention; ITRANS would be `viShNu`.
#   gita     over giitaa   -- the snapshot track only, and no longer as a
#                             hidden page (different headings): kept because
#                             `parse_snapshot.canonical_spellings` reads this
#                             set to pick the category spelling for the pair.
#
# A duplicate not named here survives under whichever slug sorts first --
# stable, but arbitrary. Add it here to choose on purpose.
ALIAS_SURVIVORS = {"puranam", "vishnu", "gita"}

# How close two pages must be before `close_pairs` REPORTS them. It hides
# nothing: it only decides what is worth printing for a human to look at.
REPORT_CLOSE_COVERAGE = 0.9


def dedupe_aliases(records: list[dict]) -> tuple[list[dict], list[dict]]:
    """Drop topic pages the site serves twice, keeping one of each.

    **The rule is "the same page", and nothing weaker:** two topic pages are
    one when they carry the same heading AND list the same documents.
    `/sanskrit/purana/` and `/sanskrit/puranam/` do -- heading `purANam`, the
    same 65 documents -- and rendering both put a row in the tree that told a
    reader nothing and counted its documents twice.

    Overlap alone is NOT duplication, and hiding on it corrected the site
    rather than describing it. An author's page and his one collection
    (`raghunathadasagosvamin` and `stavavali`, 28 documents each) are two real
    topics that happen to coincide; until 2026-12 a 95%-coverage rule hid one
    of each such pair. Those are now reported by `close_pairs`, never hidden.

    Returns `(kept, dropped)` -- dropped is not waste, it is what the audit
    publishes as a finding about the source.
    """
    groups: dict[tuple, list[dict]] = {}
    for record in records:
        if not record["doc_ids"]:
            continue
        key = (record["heading"], frozenset(record["doc_ids"]))
        groups.setdefault(key, []).append(record)

    dropped = []
    for group in groups.values():
        if len(group) < 2:
            continue
        slugs = sorted(r["slug"] for r in group)
        winner = next((s for s in slugs if s in ALIAS_SURVIVORS), slugs[0])
        for record in group:
            if record["slug"] == winner:
                # Name the URLs this row also stands for, so the tree can say so.
                record["aliases"] = [s for s in slugs if s != winner]
                record["alias_notes"] = {
                    s: "same page (same heading and documents) as"
                    for s in record["aliases"]}
            else:
                dropped.append(record)

    dropped_ids = {id(r) for r in dropped}
    kept = [r for r in records if id(r) not in dropped_ids]
    return kept, dropped


def close_pairs(records: list[dict]) -> list[tuple[str, str, int, int]]:
    """Pages whose documents all sit on another page of nearly the same size.

    `(smaller, larger, n_smaller, n_larger)`, for a human to look at. Nothing
    here is hidden: an author and his collection, or a narrower page nested in
    a broad one, are the site's choices to make. Size-ordered so a page equal
    to another is listed once.
    """
    pages = sorted((r for r in records if r["doc_ids"]),
                   key=lambda r: (len(r["doc_ids"]), r["slug"]))
    sets = [(r["slug"], set(r["doc_ids"])) for r in pages]
    found = []
    for i, (small_slug, small) in enumerate(sets):
        for big_slug, big in sets[i + 1:]:
            if small <= big and len(small) / len(big) >= REPORT_CLOSE_COVERAGE:
                found.append((small_slug, big_slug, len(small), len(big)))
    return found


def collect(subroot: Path) -> list[dict]:
    """Parse every cached `sanskrit_<slug>.html` under `subroot`.

    Takes the directory directly, because the topic pages exist twice: the
    snapshot's 87 in `subpage_html_dls/`, and today's in
    `data/metadata_cache/topics/` from our own tier-1 fetch (305 linked
    since the site's 2026-12 renaming, of which those that answered are
    cached). Filenames and markup match, so one parser serves both.

    Aliased pages are dropped here rather than downstream, so every consumer --
    the tree, the report, the audit -- sees the same set.
    """
    if not subroot.is_dir():
        raise SystemExit(f"not a directory: {subroot}")
    # `OTHER_LANGUAGE_TOPICS` are no longer fetched, but an older cache may
    # still hold them.
    records = [parse_listing(p) for p in sorted(subroot.glob("sanskrit_*.html"))
               if not is_other_language(p)]
    kept, _ = dedupe_aliases(records)
    return kept


def report(records: list[dict], inventory_path: Path) -> None:
    total = sum(r["count"] for r in records)
    print(f"topic pages:    {len(records)}")
    print(f"memberships:    {total}")

    per_doc = Counter()
    for record in records:
        for doc_id in record["doc_ids"]:
            per_doc[doc_id] += 1
    print(f"documents:      {len(per_doc)} distinct, "
          f"{total / len(per_doc):.2f} pages each on average")

    spread = Counter(per_doc.values())
    buckets = ", ".join(f"{n}:{spread[n]}" for n in sorted(spread))
    print(f"pages per doc:  {buckets}")

    # Close but distinct pages: reported, never hidden.
    for small, big, n_small, n_big in close_pairs(records):
        print(f"close:          /{small}/ ({n_small}) is all on /{big}/ "
              f"({n_big}); both kept")

    # Pages the site serves at more than one URL, already dropped by `collect`.
    # Printed rather than swallowed: it is the site's own doing, not a parse
    # artifact, and the audit publishes it as a finding.
    for record in records:
        for alias in record.get("aliases") or []:
            note = record.get("alias_notes", {}).get(alias, "duplicate of")
            print(f"suppressed:     /{alias}/ is a {note} /{record['slug']}/; "
                  f"kept /{record['slug']}/")

    # The listings enumerate the live site; the inventory is what we hold. The
    # gap in either direction is the interesting part, so report both rather
    # than silently intersecting.
    if inventory_path.exists():
        held = {json.loads(line)["doc_id"]
                for line in inventory_path.open(encoding="utf-8")}
        listed = set(per_doc)
        print(f"held, unlisted: {len(held - listed)}")
        print(f"listed, unheld: {len(listed - held)}")
    else:
        print(f"(no {inventory_path.name}; run `make parse` to compare)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot")
    parser.add_argument("--listing-dir", type=Path,
                        help="parse this listing directory instead of the "
                             "snapshot's (e.g. data/metadata_cache/topics)")
    parser.add_argument("--out", type=Path, default=LISTINGS_PATH)
    parser.add_argument("--inventory", type=Path, default=None)
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()

    subroot = args.listing_dir or (snapshot_root(args.snapshot) / SUBPAGE_DIRNAME)
    records = collect(subroot)
    print(f"read:           {subroot}")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    if args.report:
        from pipeline.config import INVENTORY_PATH
        report(records, args.inventory or INVENTORY_PATH)
    print(f"wrote:          {args.out}")


if __name__ == "__main__":
    main()
