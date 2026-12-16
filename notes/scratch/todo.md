# todo

The spine of the backlog. Every open item lives here, grouped by phase; the
other files in `notes/` are the evidence behind these items, not separate lists.

## Phase 1 — browsable interface over the snapshot

- [ ] **The source's identifiers are not in any transliteration scheme, and
      one claim in the notes said they were.** Raised 2026-08-23. `vishhnu` is
      not ITRANS — proper ITRANS is `viShNu`; the site simply made the spelling
      up. Measured over the 9680 documents with a `title_deva`: real ITRANS
      reproduces the stem **332 times, 3.4%**. The site cannot write
      ñ/ṅ at all (`~n`/`~N` appear in **zero** of 9756
      stems, so `पञ्च` flattens to `pancha`, losing the nasal on 232
      documents), writes `shh` for ṣ (32 stems, 2 tags covering 2064 documents,
      3 of the 20 locations), and `ksh` for kṣ (43 stems, 6 tags, 224
      documents).
      **Checked, and nothing is currently being corrupted**: `ensureSchemeCached`
      in `docs/app.js` converts only `title_deva` and falls back to the raw
      label, and the category filter renders tags as plain strings. But that was
      true by luck of implementation, not because it was written down. It is
      written down now, in `site-structure.md` (which previously claimed
      outright that `Sanscript.t(title_deva, "devanagari", "itrans")` reproduces
      the stem — it does not).
      **The About page no longer carries it** (2026-08-27): the paragraph
      quoting the round-trip was cut in an editing pass, and because a computed
      stat with no tag is a hard error, `itrans_exact`/`itrans_exact_pct` and
      `itrans_roundtrip()` came out of `audit.py` with it. The 3.4% above is
      therefore a measurement in this note, not a published figure — re-derive
      it rather than citing it; the helper is recoverable from git history if
      the figure is ever wanted back.
      **Half closed 2026-09-07.** The downstream half is now settled by
      construction: `tree.json`'s `meta` carries only `doc_id`, `title_deva`,
      `categories`, `downloads`, `updated`, `scans` and `author`, because the
      six unread fields were dropped — `texttype` and `proofread_by` among them.
      So no consumer *can* transliterate them; they are not shipped. The two
      `Sanscript.t` call sites in `app.js` take `title_deva` and node titles
      only, and `translitTextUncached` no-ops on non-Devanāgarī input.
      **Still open**: whether the site's own `Proofread by` / `Texttype` /
      `Indexextra` prose carries the made-up spellings. That is a question about
      the source, answerable offline from `site_inventory.jsonl` (which still
      holds all six fields), and it matters only if those fields are ever
      surfaced.

- [x] The 19 documents in the snapshot but no longer linked live — are they
      unpublished, merged, or just delisted? **Closed 2026-11-16.** It's 20
      against the November catalogue. Each old URL was requested once (20
      requests, 2s); 17 now 404 and 3 are still served with no listing.
      - **Moved to another folder, 7:** `shivastutiHdaksha` (ganesha →
        shiva), the two `devaiHkRRitaM…` (shiva → ganesha), the two
        `sadAshivendra…` (shiva → deities_misc), `kArtavIryakavachakathanam`
        (hanumaana → deities_misc) and `svatmaprakashika` (z_misc_shankara →
        z_misc_major_works). The last two still serve the old copy too.
      - **Renamed, mostly spelling fixes, ~6:** `…bhairavanatra` →
        `…bhairavatantra` (2), `munayaH…` → `munibhiH…`,
        `devAmunayash…` → `devAmunibhish…`, `dhanvantri…` → `dhanvantari…`,
        `manmahAprabhor…` → `mahAprabhor…`.
        `shivasahasranAmastotradevIbhAgavata` → `…mahAbhAgavata` is a third
        kind: renamed, with the old page still served.
      - **Removed outright, ~6:** `kArtavIryakavachamnAradapurANa`,
        `kAmAkhyAkavacha` (`…kavacham2`/`3` exist),
        `chatuHShaShTibhairavanAmAvaliH`, `munayaHkRRitAshivastutiH`,
        `vidyeshvarasaMhitA`, `dhanvantaristotra3`.

      A rename or move loses the document's change-log history (see
      `parse_whatisnew`), and the dating doesn't follow it to the new name.
      That's one more reason the 2020 snapshot and the Feb-2025 inventory stay
      useful.
- [ ] **Decide on the third-party PDFs.** 70 survive the liveness check, but
      they are the weak tier: **a third were already dead (65.4% live, 70 of
      107)** against 91.2% for archive.org and 92.0% for the site's own
      `scannedbooks`. Still unverified as *scans* — some may be
      born-digital typeset editions rather than images, and one
      (`australiancouncilofhinduclergy.com/.../asthottara_sangraha.pdf`) serves
      several unrelated documents. They carry `kind: third-party` so dropping
      them is a filter, not a reparse. Doing so would take the headline 873 ->
      803. Figures re-derived 2026-09-09 from `scans.jsonl` + `scan_liveness.jsonl`;
      the earlier 55/67.9%/748 measured an older pass.
- [ ] **Rerun `check-scans` periodically.** Last run 2026-11-16, over all
      1,012 stems: 887 live. Since 2026-08-18, 24 went dead, 6 came back, and
      all 27 new stems are live. 14 timeouts were retried once and 6 of those
      came back, so a single pass undercounts. `check_scans` now retries
      timeouts itself. Links rot: the August pass found 114 dead
      stems of 987 stranding 338 links, and the dead ones are disproportionately
      heavily-cited anthologies. Nothing currently notices when a live link
      dies between runs.
- [x] **`build` degrades silently when the scan files are missing.** Fixed
      2026-11-16. Both files are now a hard error naming the target, like the
      other three. `--no-scans` builds without them on purpose and publishes
      `scans: null` / `pdf_count: null`, which sagara-sangama renders as a
      dash. Found
      2026-08-19 while rebuilding on a machine where `data/` held only the two
      expensive caches. `--inventory`/`--sizes`/`--listings` each hard-error
      naming the missing target; `--scans` and `--liveness` do not, so the run
      succeeds and just **omits the whole `scans` block from `tree.json`** —
      the parent project's `pdf_count` silently disappears. Worse, running
      `parse-scans` without `check-scans` restores the block at the *unfiltered*
      987 instead of the live 873, since liveness is what `build` filters on.
      Make both a hard error like the other three, or emit an explicit
      `scans: null`; a missing count must not read as "no scans".

- [x] **Stream `check_scans` output rather than writing at the end.** Done
      2026-11-16 in rivulet:
      - Rows are appended to `scan_liveness.jsonl.inprogress` as they're
        checked, and a rerun resumes from it (`--fresh` discards it).
      - Timeouts get one retry at double the timeout (`--no-retry` skips it).
      - `scannedbooks` stems, which are on sanskritdocuments.org itself, now
        go at the site's 2s instead of archive.org's 0.5s.

## Phase 2 — independent acquisition

**The Feb-2025-vs-live diff is not being done (decided 2026-09-09).** The
snapshot earns its keep as a dating input for the changelog, not as a
comparison corpus, so the per-document "what changed in 18 months" question is
retired rather than deferred. The `Proofread by` email-stripping item went with
it: that field diffs on nearly every document only because the site stripped
addresses site-wide, and it existed solely to keep that noise out of a diff
nobody runs.

- [x] **Test whether `whatisnew` predicts what changed Aug → Nov 2026.** Done
      2026-11-16: precision 100%, recall 17% of text changes. Most misses are
      batch or small edits. See `whatisnew.md`.
- [ ] **Monthly partial refresh (stage 2 of `whatisnew`). Due ~2026-12-16,** a
      month after the 2026-11-16 full fetch. Instead of refetching all ~9,950
      pages, refetch the ones the catalogue and the change log say are new or
      changed, plus a small random check: ~110 index requests plus a few
      hundred documents. Keep a full fetch every 6–12 months; the next one is
      due by 2027-05. The first run is saved as the December 2026 update.
      Evidence and figures are in `whatisnew.md` ("Refresh strategy").

      **Decided (Tyler, 2026-12-09):**
      - *Refetch semantics.* Before a cached page is overwritten, its old copy
        moves to `data/fulltext_previous/<location>/<stem>.<fetched-date>.html`.
        **Very temporary, it exists only for the update:** the run ends with an
        agent reviewing the strange cases worth confirming with the site
        admin, with whom there is an open correspondence, and then
        `fulltext_previous/` is deleted. (This is unlike e-bharatisampat,
        where there is no such relationship and an archive is kept.)
      - *Removals.* "Dropped" = cached but not in the new catalogue. The
        comparison is against the cache, not last month's catalogue, so
        leftovers are caught too and no old catalogue needs keeping. The log
        can't be used: it can't see removals and loses a renamed document's
        history. Each dropped page is requested once and moved out of the
        cache (into `fulltext_previous/`), so `build` stops serving it. Then:
        404 = removed; matches a `new` doc_id = moved or renamed; still served
        but unlisted = an **audit finding** for the site admin. Adding items
        to the audit for a month or two as a to-do for him is welcome
        feedback.
      - *Control sample.* Yes, ~100 random unlogged documents a month, until a
        few months agree on the log's miss rate. Unlogged changes it finds go
        to a **new audit finding, "changed without a log entry"**: worded as a
        sample ("N of 100 sampled documents"), comparing the `id="content"`
        block only. The admin doesn't aim to log every change, but readers
        appreciate the signal that a text changed. (Distinct from the
        existing "Documents missing from the change log", which is documents
        with no entry at all.)

      **Build:**
      1. [x] Atlas, offline: `pipeline/plan_refresh.py` (`make plan-refresh`)
         → `data/refresh_plan.jsonl`. Rows `{doc_id, reason}`, reason one of
         `new`, `logged`, `control`, `dropped`, `pending`. "Listed" is the
         catalogue OR the folder pages, because a topic page that 404s drops
         its documents from the catalogue (rivulet builds it from 200s only). No state file: the
         log cutoff is the newest `fetched_at` in `text_fetch_log.jsonl`
         minus 21 days. Control sample seeded by the cutoff date.
      2. [x] rivulet: `fetch_fulltext --refresh` (reads `data/refresh_plan.jsonl`). Same
         terms and same block-stop rule; journals with `"refetch": reason`.
         `logged`/`control`: move the old copy aside, then save the new one.
         `dropped`: one request, record the status, move the cached copy
         aside, save nothing. `new`: ordinary fetch. Skip `pending`. Keep
         `--refresh` out of the default walk so `make fetch-text` behaves
         exactly as now.
      3. [ ] Atlas: a small data file of the dropped pages' statuses for the
         audit to read (it is offline), and three audit findings:
         served-but-unlisted; changed without a log entry; and **topic pages
         the sitemap links that 404**, read from `metadata_fetch_log.jsonl`
         (rivulet logs `slug` + `status` per page). On 2026-12-09, 10 of 87
         topic pages 404'd, `adhyatmaramayana` among them, a page that existed
         in November. Find out whether they were renamed or retired before
         writing the finding.
      4. [ ] The review step: an agent diffs `fulltext_previous/` against the
         new pages (content block only), sorts dropped pages, and lists the
         strange cases for the site admin. Then delete `fulltext_previous/`.

      **Run (December):** `fetch-metadata`, `fetch-whatisnew --main-only`,
      `parse-whatisnew`, `plan-refresh`; read the plan; fetch; review. Then
      the usual rebuild: `parse-site parse-listings-site count-sizes
      extract-text build changelog deltas audit-update-about`, then
      `make data` in sagara-sangama. Before the first run, copy
      `data/fulltext_cache/` to PARABOX, as the pre-refresh baseline.

      **Watch for:** the log running ahead of the listings (13 days in
      August), which is why the overlap is 21 days. Renames show up as one
      `dropped` plus one `new`, and the renamed document loses its log
      history, so its start date can regress. Check `log_pulled_back`
      doesn't drop unexpectedly. Also served-HTML changes like November's
      Cloudflare front: if many unlogged control documents "change", diff
      one before believing it.
- [x] **Two whatisnew audit findings for the site admin.** Done 2026-11-18:
      "Documents missing from the change log" and "Change-log entries for
      documents no longer listed" (split into moves and removals), in
      `audit.py`. The ~440-request check of whether the unlisted entries'
      links are actually dead was not run; the finding says "no longer
      listed", not "dead".
- [ ] **42 documents are linked from listings only as cross-references**, as
      absolute `https://sanskritdocuments.org/doc_…` links inside another
      entry's "(stotram, nAmAvalI)" parenthetical, so they're in no catalogue.
      Most look like broken links upstream (wrong folder, typos, `_indexed`
      and `trial/` paths). A few appear in the log or the 2020 snapshot
      (`paaravatisahasra`, `sItAsahasranAmastotramadbhutarAmAyaNa`,
      `tripurasundarIshatanAmastotram`). Worth ~42 requests to see which
      resolve, then maybe a report to the site. Taking them as membership was
      tried and reverted; see `parse_index.docpage_links`.
- [x] **`whatisnew` as a dating source.** Done 2026-11-16 (v0.2.0):
      `fetch-whatisnew` / `parse-whatisnew`, `build_changelog
      --attest-events`. The About page publishes the figures. The chart
      pulls back 1520 documents, up from 820.
- [ ] **About page credits** for Sunder Hattangadi and Nandu Abhyankar. On
      hold until Nandu confirms.
- [ ] Retire `snapshot_root()` and delete the snapshot track — `parse` /
      `parse-listings` / `recount` / `snapshot-tree`. **Investigated
      2026-11-16; nothing deleted yet.** What still reads it:
      - **Dating, the one real use.** The Makefile's `ATTEST` and
        `audit.intro_stats` read `data/snapshot_inventory.jsonl`. With the
        2020 snapshot and the change log in play, dropping it moves 9
        documents' months. Some of those are large moves, from the scrape's
        own older stamps (`gurvaShTakam` 2019-02 → 2001-07,
        `mantrarAjAtmakaHrAmastavaH` 2022-10 → 2005-04). 36 documents are
        attested by it alone. So the inventory is worth keeping as a frozen
        file even if the code that makes it goes.
      - **Defaults, not dependencies.** `parse_snapshot`, `parse_listings` and
        `recount_sizes` default to the snapshot's paths (`INVENTORY_PATH`,
        `SIZES_PATH`, `LISTINGS_PATH`, `snapshot_root()`). The real track
        works only because the Makefile passes `--docroot`/`--out`
        explicitly. Retiring means flipping those defaults to the site paths.
        That's the part with real risk; the rest is deletion.
      - **Already dead here.** `snapshot-tree` and `snapshot-changelog` can't
        run on this machine: `snapshot_listings.jsonl` and
        `snapshot_sizes.jsonl` aren't in `data/`. Neither output exists in
        `docs/data/`. `serve-snapshot` (`serve_docs.py --snapshot`) serves a
        file that isn't there.
      - **Nothing outside this repo** refers to any of it (sagara-sangama
        and rivulet checked).
      - The About page names the Feb-2025 scrape as a dating source. That
        prose stays as long as the inventory does.

      Suggested shape when it's done: keep `snapshot_inventory.jsonl` as a
      frozen dating input, flip the three parsers' defaults, then delete
      `build_snapshot_tree`, `build_snapshot_changelog`, the `snapshot-*`
      and `serve-snapshot` targets, and `serve_docs.py --snapshot`.

## Known gaps

- [x] 61 documents failed to download in the original scrape. **Closed
      2026-11-16, as far as it can be.** `dl_errors.txt` did not survive the
      consolidation, and it's on neither this machine nor Gaston. 30 of the
      61 can be rebuilt from the scrape's own 87 listing pages (listed but no
      page saved). Of those 30, 6 are in the November corpus, 18 still 404
      and are among the 22 dead links the audit reports, and 6 are on no
      listing any more. So the old failures were nearly all dead links
      upstream, not scrape errors. The other 31 are unrecoverable.
