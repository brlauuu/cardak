# The phone page's look (#188)

## Intent

The issue asked for a PWA and a better design. An installable PWA needs HTTPS, which the
daemon's plain-HTTP page on the home network can't give without a tunnel or a certificate; the
owner chose to keep the home-screen shortcut and asked for the page itself to look much better,
on a phone and on an iPad, leaving the design choices to the builder. No PWA work here.

The page answers three things, in this order: does anything need me, how are the machine and the
plan's limits, and what is each project doing. Today the header wraps into four uneven lines and
cuts the limits off at the edge, and every project is a line of grey facts joined by dots.

## Goals

- A page that reads as an app at 390×844 (phone), 820×1180 and 1180×820 (iPad, both ways).
- Nothing the page shows today is lost, and no figure changes its wording or rounding.
- The same single self-contained file: no fetches from elsewhere, the hash-based CSP, text
  through `textContent` only, no `style=` attributes. No change to the server or to what
  `web/view.py` sends.

## Non-goals

- A manifest, a service worker, HTTPS, or any install flow.
- A light theme. New data on the page. Actions (it stays read-only).

## Approaches

1. **Restyle in place** (new colors and spacing, same structure). Cheapest, but the wrapped
   header and the sheets-from-two-buttons navigation are what make it read as a web page.
2. **Restructure the one file** (chosen): a fixed top bar, gauge tiles, tabs, and the board and
   trends as full pages; the rendering code keeps its data flow, polling and key handling.
3. **Split into several files or a framework.** The page is deliberately one file with a hashed
   inline script and style; nothing here needs more.

## Design (the builder's calls, all of them)

- **Colors** from the brand: Danube night as the ground (a darker shade of it for the page, the
  cards a step lighter), linen for text, amber / green / red for waiting / working / over as
  now. The mark (`/icon.svg`, already served) sits left of the name.
- **Top bar**, sticky: mark, `cardak <version>`, and the freshness line on the right with a dot
  (green: live; amber: stale or unreachable).
- **Gauges**: tiles for RAM, CPU, the 5-hour limit, the weekly limit and the month's spend. Each
  has a small label, a large figure, a thin bar and one line of detail (RAM's used / total, a
  limit's time left and reset clock). Two per row on a phone with the spend as a slim full-width
  tile, five in a row from 720 px. The limits' text still comes from `limitParts`, the function
  the test keeps equal to the deck's label.
- **Tabs**: Now, Board (the PM view, the old "Projects" button) and Trends. A bar fixed to the
  bottom on a phone, with the count of waits on Now; a segmented control in the top bar from
  720 px. Board and Trends open as full pages under the top bar instead of sheets over the
  list; Now closes them. A session's detail stays a sheet: from the bottom on a phone, a
  centered dialog from 720 px.
- **Waiting cards**: the tag, the project, the age, and the summary in the text color (it is
  the content), with the amber edge. With none: one calm "Nothing is waiting on you." card.
- **Project cards**: the project's color as the card's left edge; name, agent dots, RAM and the
  fold arrow on one line; the path on its own muted line; the facts as chips (spend, agents,
  panes, docker, CPU); the RAM graph drawn as bars from the same string the deck shows.
- **Wide** (from 720 px): waits left, projects right; from 1100 px the projects are two
  columns. The board's todo / onit / done sit side by side; trends rows go two across.
- Touch targets at least 44 px; safe-area insets on the top bar and the tab bar.

## Tests

- The existing page tests keep passing; the ones that pin old markup (`<span id="spend">`, the
  machine's one-line text) are rewritten for the tiles.
- Node tests for the new pure functions: the spark string to bar heights, and the limits' tiles
  from `limitParts`.
- A look at the real page in headless Chrome at the three sizes, each view, against invented
  data; then `scripts/make_screens.py` regenerates the two phone slides.
