# `m`: the phone page's QR code in the deck (#189)

## Why

The phone page's link and QR code are shown only by `cardak web setup` in a terminal. To open the
page on a phone, the user wants to press one key in the deck and scan.

## Goals

- `m` ("Mobile") in the deck opens a dialog with the QR code of the phone page's link, the link as
  text below it, and Esc (or `m` again) to close.
- The code scans on any color scheme: black modules on white, with the quiet zone, whatever the
  deck's theme.
- When there is nothing to scan, the dialog says why and what to run, in place of the code.

## Non-goals

- No code in the side pane's machine section. The issue offers it "if there's room"; the code is
  about 41 × 21 cells, and that section has half the pane's height. Decided with the user.
- The dialog turns nothing on: it never writes `[web]`, never makes a key, never touches the
  service. `cardak web setup` stays the one place for that.
- No new carousel slide on the landing page (my call; it can be added with the next screens run).

## Approaches

1. **A dialog on a key (picked).** Room for the whole code, nothing permanent on screen, and the
   key shows in the footer.
2. A permanent code in the machine section: no room without dropping the plots and projects.
3. Opening the link in the desktop browser: doesn't put it on the phone.

## Design

**The link.** `cli.py` gains `_web_link_for_deck()`, handed to `DeckApp` as `web_link` (as
`open_file` is, so `ui/` imports nothing from `cardak.web`). Each call reads the config and the key
again and returns `(url, note)`:

| State | `url` | `note` |
|---|---|---|
| config doesn't read | `None` | the config error |
| `[web] enabled = false` | `None` | "The web view is off. Run `cardak web setup` to turn it on." |
| no key file, or one that is refused | `None` | "No usable key: … Run `cardak web setup`." |
| every-interface host, no LAN address | `None` | "No network address found; connect to your Wi-Fi and press `m` again." |
| host is `127.*` or `::1` | the link | "[web] host is …: only this computer can open it." |
| otherwise | the link | `None` |

It reuses `_web_url`; the wording of the notes `_web_link` already prints is shared with it, not
copied.

**The screen.** `ui/qr.py`: `QrScreen(ModalScreen[None])`, bindings `escape` and `m` to close. It
shows a title ("Phone page"), then the code, the link, the note if any, and the keys line.
`qr_text(url) -> rich.text.Text` builds the code from `segno.make(url, error="l")`'s matrix with a
2-module quiet zone, two module rows per text row in half blocks (`▀`, `▄`, `█`, space), styled
black on white. `segno` is imported inside it. With no `url` the note stands where the code would.
If the screen is too short or narrow for the code, the link and "the window is too small for the
code" are shown instead (rechecked on resize).

**Is it being served?** After the dialog opens with a code, a worker asks `GET /` on the local
port (1 s timeout, the check `cardak web status` makes, shared with it). If nothing answers, a
line is added: "Nothing is serving it: run `cardak resources install`, or restart the service
after a change to [web]." The code stays: the check can be wrong for an unusual host.

**The deck.** `Binding("m", "mobile", "Mobile")`; `action_mobile` pushes the screen with the
callable's answer. With no `web_link` (tests building a bare deck) the key does nothing.

## Tests

- `qr_text`: decodes back to the link (module matrix rebuilt from the half blocks and compared to
  segno's), has the quiet zone, and is black on white.
- `_web_link_for_deck`: each row of the table, on scratch config and key files.
- The screen in `run_test`: `m` opens it with the code and link; a `None` link shows the note and
  no code; Esc and `m` close it; a small terminal shows the link without the code; the
  "nothing is serving" line appears when the probe fails and not when it succeeds.
- `tests/test_layers.py` still passes (`ui/qr.py` imports no `cardak.web`).

## Docs

CHANGELOG (Added), the README's key list and web view section, AGENTS.md (layout line for
`ui/qr.py`, a note under "Web view").
