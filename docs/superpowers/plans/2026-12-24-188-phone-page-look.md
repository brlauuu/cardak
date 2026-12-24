# The phone page's look Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `src/cardak/web/page.html` reads as an app on a phone and an iPad, showing what it shows today.

**Architecture:** One file stays one file. Its markup and style are rewritten; the script keeps its polling, key handling and sheet loaders, and gains small pure functions for the tiles and the RAM graph that node tests exercise.

**Tech Stack:** plain HTML, CSS and JS; pytest with node for the script's functions; headless Chrome for the look.

**Spec:** `docs/superpowers/specs/2026-12-24-188-phone-page-look-design.md`

## Global Constraints

- No `style=` attribute, inline handler, `innerHTML` or URL other than the two the tests allow; colors set from data go through CSSOM (`e.style.x = …`).
- Exactly one `<script>` and one `<style>`; `server.csp()` hashes them at import, nothing to update.
- `web/view.py` and `web/server.py` are not changed.
- Breakpoints: 720 px (tablet), 1100 px (two project columns).

## Review Focus

- A long project name, path or summary on a 390 px screen: it ellipsizes or wraps inside its card, never widens the page.
- No machine, no limits, no spend in the snapshot: their tiles are absent, the rest lays out.
- A snapshot error or a refused key while Board or Trends is open: the notice is visible, not under a page.
- A poll every 3 s rebuilds the lists: the open project stays open and nothing jumps or animates again.
- The tab bar on a phone with a home indicator: nothing sits under it, and the last card clears the bar.

---

### Task 1: Pure functions and their tests

**Files:** Modify `src/cardak/web/page.html`, `tests/test_web_page.py`

**Interfaces — Produces:**
- `sparkBars(s: string) -> number[]`: one entry per character; `▁`…`█` map to 1/8…8/8, anything else to 0.
- `limitTiles(l, now) -> {tiles: [{name, value, cls, used, sub}], note}`: from `limitParts(l, now)`, split at the `lim-sep` piece; `name` is `"5h"` / `"week"`, `value` `"27%"` or `"—"`, `used` the number or `null`, `sub` the reset text without its leading ` · `, `note` the "read N min ago" text or `""`.

- [ ] Write `test_spark_bars` (`"▁▄█ x"` → `[0.125, 0.5, 1, 0, 0]`) and `test_limit_tiles` (the fixture of `test_limits_text_matches_the_deck`: tiles `5h / 27% / 4h40m (16:40)` and `week / — / null`, note `read 25 min ago`).
- [ ] Run them: FAIL, the functions are missing.
- [ ] Add both functions. Run: PASS.
- [ ] Commit.

### Task 2: Markup, style and rendering

**Files:** Modify `src/cardak/web/page.html`, `tests/test_web_page.py`

- [ ] Rewrite the tests that pin old markup: the spend and limits containers, the machine's RAM line (`test_every_ram_figure_carries_its_share` keeps its rule: `gb(` only in `gb`, `ram` and the machine's total), and add `test_page_has_tabs` (`id="now"`, `id="pm"`, `id="trends"`, `id="gauges"`). Run: FAIL.
- [ ] Rewrite the markup and the style per the spec; change `renderMachine`, `renderLimits`, `renderSpend`, `renderFresh`, `waitCard`, `projectCard`, `pmBand`, `renderTrends`, and the open/close functions (Board and Trends add `page` to `#sheet` and mark their tab; `closeSheet` marks Now).
- [ ] Run `uv run pytest tests/test_web_page.py tests/test_web_server.py tests/test_web_view.py -q`: PASS.
- [ ] Commit.

### Task 3: The look, the slides, the docs

**Files:** `site/assets/screens/phone*.webp`, `CHANGELOG.md`, `AGENTS.md`

- [ ] Serve the page from the screens script's invented snapshot and capture it in headless Chrome at 390×844, 820×1180 and 1180×820: Now (a project open), Board, Trends, a session's sheet. Read every capture; fix what is off; repeat.
- [ ] `uv run scripts/make_screens.py`; `uv run pytest tests/test_make_screens.py tests/test_site.py -q`: PASS.
- [ ] CHANGELOG line under Changed; AGENTS.md's Web view section gains the page's layout rules.
- [ ] `ruff check`, `ruff format --check`, `pyright`, the full suite, `enola check`.
- [ ] Commit.
