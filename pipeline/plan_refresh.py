"""Monthly partial refresh: which documents to request -> data/refresh_plan.jsonl.

A full fetch is ~9,950 requests and ~5.5 h. Between full fetches (every 6-12
months), a monthly pass requests only what the site's own records say moved,
plus a small random check on how much those records miss. This module decides
what that is. **It is offline and writes only the plan**: the fetching is
rivulet's (`make fetch-text ARGS="--refresh"`), and nothing
here touches `fulltext_cache/`.

Run it after the networked index steps, so it sees the site as of today:

    make fetch-metadata                       # rewrites data/catalogue.jsonl
    make fetch-whatisnew ARGS="--main-only"
    make parse-whatisnew
    make plan-refresh

## The five reasons

One row per document, `{"doc_id", "reason", ...}`:

- `new`      listed (see "Two indexes"), not in the cache. An ordinary
             first fetch.
- `logged`   cached, and the change log names it on or after the cutoff
             (see below). Refetched; the old copy is moved aside first.
- `control`  cached, listed, and NOT named by the log: a random sample.
             Refetched like `logged`, so that comparing the two copies shows
             what the log misses. Changes found here go to the audit as
             "changed without a log entry".
- `dropped`  cached, but in neither index any more. Requested ONCE to see
             whether it still resolves, never re-saved over the cache: a 404
             means removed; still served means unlisted (an audit finding for
             the site admin); either way it leaves the cache for the run, so
             the build stops serving it. A matching `new` row may be the same
             text renamed or moved; the review sorts that out, not this.
- `pending`  the log names it since the cutoff, but it is in neither the
             index nor the cache. Not fetched: the log can run ahead of
             the listings (13 days in August 2026), so it is reported and
             picked up as `new` once a listing links it.

`new` and `dropped` come from the site's own indexes, never the log, because
the log cannot see removals and loses a renamed document's history. The
comparison is against the CACHE, not last month's catalogue, so anything left
over from earlier passes is caught too.

## Two indexes, not one

"Listed" means linked by the catalogue OR by a folder page. The catalogue is
built only from the topic listings that returned 200 in this run, so when a
topic page 404s (10 of 87 did on 2026-12-09), every document listed only there
falls out of it, and would otherwise read as `dropped` and leave the atlas.
The folder pages (`metadata_cache/locations/doc_*.html`, fetched in the same
run) are the site's own index of each real directory, and in August the two
indexes agreed exactly (9781 documents, symmetric difference zero). So a
document counts as dropped only when BOTH indexes have lost it, and one the
folder page still links is planned as usual.

The report prints how many listed documents only the folder pages vouched for:
that is the size of the hole the failed topic pages left in the catalogue.
A folder page older than the catalogue by more than a day was not refreshed
by this run, so it is skipped rather than trusted.

## The cutoff

The log is read from the newest `fetched_at` in `text_fetch_log.jsonl`
(not `__content_version__`, which is the oldest current fetch) minus
`--overlap-days` (default 21). The overlap covers two things: a fetch that ran
over several days or was resumed (the November one started on the 6th), and
the log dating an event before the page was actually replaced. Erring early
costs a few extra requests; erring late misses an edit for a month.

## The control sample

Seeded by the cutoff date, so rerunning the plan on the same data gives the
same sample. Pass `--control 0` to skip it.

Run: python -m pipeline.plan_refresh
"""

import argparse
import datetime
import json
import random
from collections import Counter
from pathlib import Path

from pipeline.config import (CATALOGUE_PATH, DATA_DIR, FULLTEXT_CACHE_DIR,
                             LOCATION_CACHE_DIR, TEXT_LOG_PATH,
                             WHATISNEW_EVENTS_PATH)
from pipeline.parse_index import doc_id_of, docpage_links, strip_nav
from pipeline.parse_snapshot import CASE_SUFFIX_RE
from pipeline.parse_whatisnew import id_resolver

REFRESH_PLAN_PATH = DATA_DIR / "refresh_plan.jsonl"

# The order rows are written in, and the order the report counts them.
REASONS = ("new", "logged", "control", "dropped", "pending")


def cached_doc_ids(cache: Path) -> set[str]:
    """`<location>/<stem>` for every page in the tier-2 cache.

    Same layout `parse_snapshot --docroot` walks: one folder per location,
    one `.html` per document. `.part` files (an interrupted write) are not
    `.html` and so are not counted as cached.

    The `~<hash>` suffix is stripped: `fetch_text` adds it to the 34 pages
    whose ids collide when case is folded (`gurvaShTakam`/`gurvashtakam`), so
    it belongs to the file, not the document -- the same rule
    `parse_snapshot` applies. Keeping it made all 17 pairs read as 34
    `dropped` plus 34 `new` on 2026-12-16.
    """
    if not cache.is_dir():
        raise SystemExit(f"no cache at {cache}; nothing to refresh against")
    return {f"{loc.name}/{CASE_SUFFIX_RE.sub('', page.stem)}"
            for loc in cache.iterdir() if loc.is_dir()
            for page in loc.glob("*.html")}


def catalogue_doc_ids(path: Path) -> set[str]:
    if not path.exists():
        raise SystemExit(f"missing {path}; run `make fetch-metadata` first")
    with path.open(encoding="utf-8") as handle:
        return {json.loads(line)["doc_id"] for line in handle if line.strip()}


def folder_doc_ids(locations: Path, catalogue: Path) -> tuple[set[str], list[str]]:
    """doc_ids linked by the cached folder pages, and the pages skipped as stale.

    Parsed exactly as rivulet's fetcher and `build_catalogue` parse a listing
    (`strip_nav`, then `docpage_links`), so the two indexes are comparable.
    A page whose mtime is more than a day older than the catalogue's was not
    rewritten by this run (it 404'd, or the run stopped early) and is skipped.
    """
    if not locations.is_dir():
        return set(), []
    cutoff = catalogue.stat().st_mtime - 86400
    found: set[str] = set()
    stale: list[str] = []
    for page in sorted(locations.glob("*.html")):
        if page.stat().st_mtime < cutoff:
            stale.append(page.stem)
            continue
        body = page.read_text(encoding="utf-8", errors="replace")
        found.update(doc_id_of(href) for href in docpage_links(strip_nav(body)))
    return found, stale


def resolve_phantom_folders(listed: set[str], cached: set[str]) -> set[str]:
    """Map a link into a folder that does not exist onto the cached document.

    Topic pages sometimes link a document under a folder name the site has no
    such directory for: `doc_devI/<stem>.html` for a page served at
    `doc_devii/<stem>.html`, `doc_upaniShat/` for `doc_upanishhat/`. The link
    404s while the page is still served. Unresolved, that reads as a `new`
    that 404s plus a `dropped`, and the refresh moves the only good copy out
    of the cache (five documents, 2026-12-16).

    So a listed doc_id whose folder holds nothing in the cache, and whose
    exact stem matches exactly one cached document, is taken to be that
    document. A real move goes to a real folder, so it is not touched and
    still plans as `new` plus `dropped`. The catalogue keeps the site's
    spelling, so the audit still reports the broken link as "listed but not
    served".
    """
    folders = {d.partition("/")[0] for d in cached}
    by_stem: dict[str, list[str]] = {}
    for d in cached:
        by_stem.setdefault(d.partition("/")[2], []).append(d)
    resolved = set()
    for d in listed:
        folder, _, stem = d.partition("/")
        matches = by_stem.get(stem, [])
        if folder not in folders and len(matches) == 1:
            d = matches[0]
        resolved.add(d)
    return resolved


def last_fetch_date(path: Path) -> datetime.date:
    """The newest `fetched_at` in the fetch journal, as a date."""
    newest = ""
    if path.exists():
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                stamp = json.loads(line).get("fetched_at") or ""
                newest = max(newest, stamp)
    if not newest:
        raise SystemExit(f"no fetched_at in {path}; cannot date the last pass")
    return datetime.date.fromisoformat(newest[:10])


def logged_since(path: Path, cutoff: datetime.date,
                 known: set[str]) -> tuple[dict[str, str], dict[str, str]]:
    """Log events on or after `cutoff`, split into known and unknown doc_ids.

    Returns (resolved, unresolved), each `doc_id -> newest event date`.
    Matching is `parse_whatisnew.id_resolver`, the same exact-then-unique-
    case-insensitive rule `build_changelog` and `build_deltas` use.
    """
    if not path.exists():
        raise SystemExit(f"missing {path}; run `make parse-whatisnew` first")
    resolve = id_resolver(known)
    resolved: dict[str, str] = {}
    unresolved: dict[str, str] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            event = json.loads(line)
            if event["date"] < cutoff.isoformat():
                continue
            doc_id = resolve(event["doc_id"])
            bucket = resolved if doc_id else unresolved
            key = doc_id or event["doc_id"]
            bucket[key] = max(bucket.get(key, ""), event["date"])
    return resolved, unresolved


def plan(cached: set[str], listed: set[str], resolved: dict[str, str],
         unresolved: dict[str, str], control: int, seed: str) -> list[dict]:
    """The plan rows. Pure function of its inputs; see the module docstring."""
    rows = [{"doc_id": d, "reason": "new"} for d in sorted(listed - cached)]

    logged = {d for d in resolved if d in cached}
    rows += [{"doc_id": d, "reason": "logged", "log_date": resolved[d]}
             for d in sorted(logged)]

    # Draw from listed, cached, unlogged documents only: a dropped page is
    # checked anyway, and a logged one is already being refetched.
    pool = sorted((cached & listed) - logged)
    sample = random.Random(seed).sample(pool, min(control, len(pool)))
    rows += [{"doc_id": d, "reason": "control"} for d in sorted(sample)]

    rows += [{"doc_id": d, "reason": "dropped"} for d in sorted(cached - listed)]

    # A log id that resolved to a known document but is neither cached nor
    # listed cannot happen (known = cached | listed), so pending is exactly
    # the unresolved ids.
    rows += [{"doc_id": d, "reason": "pending", "log_date": date}
             for d, date in sorted(unresolved.items())]
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--catalogue", type=Path, default=CATALOGUE_PATH)
    parser.add_argument("--cache", type=Path, default=FULLTEXT_CACHE_DIR)
    parser.add_argument("--locations", type=Path, default=LOCATION_CACHE_DIR)
    parser.add_argument("--events", type=Path, default=WHATISNEW_EVENTS_PATH)
    parser.add_argument("--fetch-log", type=Path, default=TEXT_LOG_PATH)
    parser.add_argument("--overlap-days", type=int, default=21)
    parser.add_argument("--control", type=int, default=100,
                        help="size of the random unlogged sample (0 to skip)")
    parser.add_argument("--out", type=Path, default=REFRESH_PLAN_PATH)
    args = parser.parse_args()

    cached = cached_doc_ids(args.cache)
    catalogued = catalogue_doc_ids(args.catalogue)
    in_folders, stale = folder_doc_ids(args.locations, args.catalogue)
    listed = resolve_phantom_folders(catalogued | in_folders, cached)
    last = last_fetch_date(args.fetch_log)
    cutoff = last - datetime.timedelta(days=args.overlap_days)
    resolved, unresolved = logged_since(args.events, cutoff, cached | listed)

    rows = plan(cached, listed, resolved, unresolved,
                args.control, seed=cutoff.isoformat())

    # `.part` rename, as elsewhere: a half-written plan must not read as whole.
    part = args.out.with_suffix(args.out.suffix + ".part")
    with part.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    part.replace(args.out)

    counts = Counter(r["reason"] for r in rows)
    requests = sum(counts[r] for r in ("new", "logged", "control", "dropped"))
    print(f"cached {len(cached)}, listed {len(listed)} "
          f"(catalogue {len(catalogued)}, folder pages {len(in_folders)}; "
          f"{len(in_folders - catalogued)} only on folder pages)")
    if stale:
        print(f"  skipped {len(stale)} folder pages older than the catalogue: "
              f"{', '.join(stale)}")
    print(f"last fetch {last}, log read from {cutoff} "
          f"({args.overlap_days}-day overlap)")
    for reason in REASONS:
        print(f"  {reason:<8} {counts[reason]}")
    print(f"{requests} requests planned -> {args.out}")


if __name__ == "__main__":
    main()
