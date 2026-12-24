# P2B-00: faster similar-films list (2026-12-24)

Owner request: "fix the film page similar-films list speed". Reader only: no data file, format or build changed.
Committed locally on 2026-12-24, not pushed.

## Cause
On a cold film page no data was requested until all ~25 code files had arrived (3.9 s on the phone profile). Then the
manifest, indexes, film shard, neighbours shard and title shards followed one another.

## Change
- `web/ui/early.js` (new, no imports, first script): for a `#/film/<id>` address it runs that chain beside the page code
  and hands the answers to the Store. If anything fails, the page reads the file itself, with its usual retries. The
  neighbours request is stopped for a film outside the pool.
- `web/index.html`: requests the manifest directly; code preloads are low priority, so data does not queue behind them.
- The film view's own two code files are requested early too.

## Results (Measured, emulated, headless Chrome, build 2026-12-22-215ee1bb-s50000, median ms)
Before = f786e31. Jaws 578; non-pool film 2856. Phone n = 3, laptop n = 5, 4 browsers at a time.

| Profile | Jaws title | 10th similar film | Target, 10th | Non-pool title |
|---|---|---|---|---|
| Phone, HTTP/1.1 | 6,283 → 5,554 | 8,592 → 6,933 | 2,000: missed | 6,238 → 5,450 |
| Phone, HTTP/2 | 5,032 → 4,333 | 6,822 → 5,916 | 2,000: missed | 4,978 → 4,044 |
| Laptop, HTTP/1.1 | 992 → 835 | 1,328 → 1,107 | 1,000: missed | not recorded |
| Laptop, HTTP/2 | 800 → 630 | 1,058 → **898** | 1,000: **met** | not recorded |

HTTP/2 is a local Node server; that GitHub Pages behaves the same is Unverified.

Other pages, phone, HTTP/1.1: home usable 4,240 → 4,267, first search list 1,442 → 1,441 (n = 8), Explore first tile
5,912 → 5,893. **Cost:** the home page's first paint is later, 1,756 → 2,058 (n = 4); on HTTP/2 2,620 → 2,660.

Tried and rejected: the loader without low-priority preloads (8,266 ms on HTTP/1.1, still queued), and low priority
without the film view's files (title 356 ms slower on HTTP/1.1).

## What is left
- **2 s on a cold phone visit is not reachable**: 09 measured 3.45 s of pure download for the shell, record and list.
- The last step reads 8 title shards for 10 rows (0.6-1.5 s on the phone). A new file with each film's top 10, titles
  included, would remove it (Estimate). It needs a data-format change and about 512 more files at full size, which
  passes the 10,000-file guard (≈ 9,900 now). Owner decision; not started.

## Tests (Measured)
Web 1,254 and 1,108 (50K build), UI 22, robust 21, new `early.test.mjs` 9, infra 101, publish 89/89; check_site 0 errors.
Export: 13 run, 14 skipped (build id follows the commit; export code unchanged since all 27 passed on 22ebafe).
Built-in browser: film, non-pool film, unknown film, home then film; no file requested twice on the film page, console empty.

Not checked: real phones, Safari, Firefox, GitHub Pages. No independent agent reviewed the change.
