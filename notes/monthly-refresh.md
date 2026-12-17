# monthly refresh

A full fetch is ~9,950 requests and ~5.5 h. Between full fetches (every 6–12
months), a monthly pass requests only what the site's own indexes and change
log say moved, plus a random check on what the log misses. The commands are in
the README ("monthly refresh"); this note is why it is shaped the way it is.

Two halves, split as everywhere else in this repo:

- **`make plan-refresh`** (`pipeline/plan_refresh.py`, offline) decides what
  to request and writes `data/refresh_plan.jsonl`. It never touches the cache.
- **`make fetch-text ARGS="--refresh"`** (rivulet's `fetch_fulltext`,
  networked) walks that plan under the usual terms: one request per `--delay`,
  the same backoff, the same stop after consecutive 401/403s. Without
  `--refresh` the full walk is unchanged.

`make monthly` runs index, change log, plan, refresh and `rebuild` in a fixed
order. It stops short of the review below.

## The five reasons

One plan row per document, `{doc_id, reason}`:

| reason | what it is | what `--refresh` does |
|---|---|---|
| `new` | listed, not cached | ordinary fetch; skipped if already cached |
| `logged` | cached, named by the log since the cutoff | refetch; on a 200, move the old copy aside, then save |
| `control` | cached, listed, *not* named by the log: a random sample | same as `logged` |
| `dropped` | cached, but in neither index | one request, status journaled, cached copy moved aside, nothing saved |
| `pending` | named by the log, but neither listed nor cached | skipped; becomes `new` once a listing links it |

A failed request on `logged`/`control` leaves the cache as it was. A `dropped`
page is moved aside only on a definite answer, so a block or a dead network
leaves it to be retried.

**"Listed" is the catalogue OR the folder pages.** The catalogue is built only
from topic pages that returned 200, so a topic page that 404s drops every
document listed only there. Taken alone, those would read as `dropped` and
leave the atlas. A folder page more than a day older than the catalogue wasn't
refreshed by this run, so it's skipped rather than trusted.

**`new` and `dropped` come from the indexes, never the log.** The log can't
see removals and loses a renamed document's history. The comparison is
against the *cache*, not last month's catalogue, so leftovers from earlier
passes are caught too, and no old catalogue needs keeping.

## The cutoff

The log is read from the newest `fetched_at` in `text_fetch_log.jsonl` minus
21 days (`--overlap-days`). There is no state file. The overlap covers a fetch
that ran over several days, and the log running ahead of the listings. Erring
early costs a few requests; erring late misses an edit for a month.

Because the cutoff moves with the journal, **`plan-refresh` must run right
before `--refresh`**: any other `fetch-text` in between moves it forward.

## The control sample

~100 documents a month (`--control`, default 100), drawn from cached, listed,
unlogged documents, seeded by the cutoff date so a rerun gives the same
sample. It continues until a few months agree on the log's miss rate.

Changes it finds become the audit finding **"changed without a log entry"**,
worded as a sample ("N of 100 sampled documents") and comparing the
`id="content"` block only. That is distinct from the existing "Documents
missing from the change log", which counts documents with no entry at all.
The site admin doesn't aim to log every change, but readers value knowing a
text changed.

## `fulltext_previous/` is temporary

Before a cached page is replaced or dropped, it moves to
`data/fulltext_previous/<location>/<stem>.<fetched-date>.html`, beside the
cache and never inside it, so nothing that parses the cache reads it. It
exists only for the review that ends each run. **After the review the folder
is deleted.** Unlike e-bharatisampat, there is an open correspondence with
this site's admin, so the strange cases go to the admin rather than into a
permanent archive. (`data/archive/` is a separate, deliberate exception for
arguable loss after a *full* refetch; see `CLAUDE.md`.)

Since every replaced or dropped page is kept there until the review, no
separate pre-refresh backup is taken.

In refresh mode the journal is the resume state, unlike the full walk. Each
row carries `"refetch": <reason>` and a hash of the plan, and a rerun of the
same plan skips rows that already got a definite answer.

## The review

An agent diffs `fulltext_previous/` against the new pages (content block
only), sorts the dropped pages, and lists the strange cases for the site
admin. A dropped page is sorted by what its one request answered:

- **404**: removed.
- **matches a `new` doc_id**: moved or renamed.
- **still served**: unlisted, which is an **audit finding** for the admin.
  Audit items that stay up for a month or two as a to-do for the admin are welcome.

What the review raises: only what makes a published number wrong, or drops
or breaks real texts. The December 2026 refresh had one such case: five
documents dropped because their topic links point into misspelled folders
(see "Watch for"). Everything else goes in `notes/scratch/todo.md` as one
line, without discussion, and does not hold up the PR.

## Watch for

- **The log runs ahead of the listings** (13 days in August 2026). That's why
  the overlap is 21 days, and why `pending` exists.
- **Renames show up as one `dropped` plus one `new`**, and the renamed
  document loses its log history, so its start date can regress in the
  changelog. Check that `log_pulled_back` doesn't drop unexpectedly.
- **Served-HTML changes**, like November 2026's Cloudflare email
  obfuscation. If many unlogged control documents "change", diff one before
  believing it.
- **A link into a folder that doesn't exist looks like a rename.** Topic
  pages sometimes link `doc_devI/<stem>.html` or `doc_upaniShat/<stem>.html`.
  Those folders don't exist on the site, so the links 404, while the pages
  are still served under `doc_devii/` and `doc_upanishhat/`. Read naively,
  that is a `new` that 404s plus a `dropped`, and the refresh would move the
  only good copy out of the cache. `plan_refresh.resolve_phantom_folders`
  maps such a link onto the cached document when the folder holds nothing
  in the cache and the exact stem matches exactly one cached document. A
  real move goes to a real folder and is left alone. The catalogue keeps
  the broken spelling, so the audit still reports it as "listed but not
  served". Still, before deleting `fulltext_previous/`, check any `dropped`
  against the `new` rows that 404'd.
- **Case-collision twins.** `fetch_text` gives the 17 case-folded pairs a
  `~<hash>` suffix on disk. `plan_refresh` strips it, as `parse_snapshot`
  does. Without that, every pair reads as a `dropped` plus a `new`.
