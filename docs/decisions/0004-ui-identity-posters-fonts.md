# ADR 0004: UI identity, posters and fonts

Status: **Proposed** (drafted by the UI session for 00's review, 2026-12-22). Owner decisions confirmed in the
proof-slice session the same day (recorded in `PROJECT_STATUS.md` on `p1-proof-slice`).

## Context

The owner asked for a premium, cinematic, investigative UI for the static site (ADR 0002) and chose a visual direction
in a design round. Three earlier recommendations stood in the way: no TMDB images in V1 (licensing.md §3), system fonts
only (frontend.md §5), and no third-party requests (deployment.md).

## Decisions

1. **Visual identity: "The Lined Script, evolved".** Evidence is drawn like a script supervisor's lined script: a numbered
   gold rule beside the exact words two texts share. Palette (owner-pinned): charcoal, ivory, antique gold, slate teal.
   The script grammar is reserved for evidence; the homepage reads as a cinema publication. Tokens live in
   `web/styles/tokens.css`; product truth in `PRODUCT.md`.
2. **Posters: hot-linked from `image.tmdb.org`, never rehosted** (owner). The CSP adds `img-src https://image.tmdb.org`.
   Each poster sits over a typographic title card, which shows when there is no poster or the image fails.
3. **Fonts: self-hosted SIL OFL** (owner): Bodoni Moda (display), Schibsted Grotesk (interface), Courier Prime
   (sluglines and evidence numbers). Latin subsets preloaded, about 130 KB; licence files in `web/fonts/`.
4. **Presentation layer split from the engine.** Views in `web/ui/`, styles in `web/styles/`. The engine
   (`web/js/engine/*`, `web/js/worker.js`) is unchanged and called through its worker messages.

## Consequences

- Privacy: TMDB sees the IP address of every visitor who loads a poster. The About page says so. 10 updates
  `licensing.md` and `deployment.md` before posters ship.
- Data: 07 added `p` (optional films key, films format 2) in export `2026-12-15-fbdc9429-s5000`: 4,589 of 5,000 films.
  The UI reads `p` from the film record (`web/ui/data.js` `posterUrl`). Cards do not carry `p` yet, so lists look it up
  per film; 07's planned browse lists (`id,t,y,l,p`) remove that cost. The dev-only sidecar
  (`web/tools/ui_preview_sidecar.py`) is now only a fallback for older builds and for the 10 pilot Story DNA files; it
  must never be deployed.
- Network: `image.tmdb.org` is blocked by Zscaler on the owner's network (403), so posters were not seen rendered there.
  The layout was checked with a stand-in image. **Unverified**: real poster rendering.
- Shell weight (Measured, `gzip -9` per file): UI HTML + JS + CSS 50.7 KB; preloaded fonts 93.0 KB (woff2); all font
  files 243.4 KB, loaded only when a glyph range is used. Engine JS is counted by 08/09 separately.

## Open

- 06 reviews every string in `web/ui/copy.js`.
- 09 adds the UI tests (`web/ui/test/ui.test.mjs`) to the suite and measures shell size.

## Amendment 1 (2026-12-23, owner decision, recorded by 00): wsrv.nl poster fallback
Changes decision 2. `image.tmdb.org` stays the primary poster source. When a TMDB image fails to load, the page
retries the same image through `https://wsrv.nl/?url=image.tmdb.org/t/p/<size><path>` (URL-encoded), a free
open-source image cache, and uses wsrv.nl for the rest of the session. If both fail, the title card stays.
- Why (owner): some networks block `image.tmdb.org` (Zscaler here returns 403); the owner's other project uses the
  same fallback (precedent). Static site, free services only; no self-hosted posters or proxy.
- CSP `img-src 'self' https://image.tmdb.org https://wsrv.nl data:`; `check_site.py` allows no other image host.
- Privacy: on fallback, wsrv.nl also receives the visitor's IP, user agent and the poster URLs; no referrer.
- Open: TMDB image terms vs a third-party cache (Unverified; `licensing.md`); wsrv.nl has no SLA.
- Implementation: 08 (`web/`), 10 (CSP, checker, privacy and licensing notes).

## Amendment 2 (2026-12-23, owner decision, recorded by 00): wsrv.nl fallback disabled by default
Supersedes the activation in Amendment 1. The fallback code stays, isolated behind a build-time flag that is off in
every environment. When off, no wsrv.nl URL is built or requested and the CSP is `img-src 'self'
https://image.tmdb.org`. Activation needs, in order: the TMDB licensing assessment (`licensing.md` §8.3 item 9), the
owner's explicit approval, the config flag (`config/site.toml`), the CSP change and the source flag; `check_site.py`
rejects a site that has any of these without the config flag. This decision is not a licensing approval. The poster
timer works without the fallback: on timeout the title card stays until TMDB loads or fails.
