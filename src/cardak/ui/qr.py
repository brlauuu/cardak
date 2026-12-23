"""`m` in the deck (#189): the phone page's QR code and link, or why there is none.

The screen knows nothing about the web view: `cli.py` hands it a `Link`.
"""

import sys
import textwrap
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.geometry import Size
from textual.screen import ModalScreen
from textual.widgets import Static

QUIET = 2  # light modules around the code; enough for phone cameras, and half the rows of 4
TOO_SMALL = "The window is too small for the code."
NOT_SERVING = (
    "Nothing is serving it: run `cardak resources install`, "
    "or restart the service after a change to [web]."
)
_WIDTH = 80  # the box, in a window that wide
_FRAME = 6  # its border and padding, left and right
_BLOCKS = {(True, True): "█", (True, False): "▀", (False, True): "▄", (False, False): " "}


@dataclass(frozen=True)
class Link:
    """What `m` shows: the link to scan, or with no `url` the `note` saying why not."""

    url: str | None
    note: str | None = None
    serving: Callable[[], bool] | None = None  # is the page answering? Asked once, on a worker


def qr_text(url: str) -> Text:
    """The link's QR code: two module rows per line of half blocks, black on white."""
    import segno  # only once the dialog opens

    matrix = [[bool(module) for module in row] for row in segno.make(url, error="l").matrix]
    width = len(matrix) + 2 * QUIET
    light = [False] * width
    rows = [light] * QUIET
    rows += [[False] * QUIET + row + [False] * QUIET for row in matrix]
    rows += [light] * (QUIET + len(matrix) % 2)  # an even count: the last line has a bottom half
    lines = (
        "".join(_BLOCKS[pair] for pair in zip(top, bottom, strict=True))
        for top, bottom in zip(rows[::2], rows[1::2], strict=True)
    )
    return Text("\n".join(lines), style="black on white", no_wrap=True)


class QrScreen(ModalScreen[None]):
    BINDINGS = [
        Binding("escape", "close", "Close"),
        Binding("m", "close", "Close", show=False),
    ]
    CSS = """
    QrScreen { align: center middle; }
    #qr {
        width: 80; max-width: 100%; height: auto;
        border: round $accent; padding: 0 2 1 2; background: $surface;
        border-title-style: bold; border-subtitle-color: $text-muted;
    }
    #qr Static { margin-top: 1; }
    #qr.tight { padding: 0 2; }
    #qr.tight Static { margin-top: 0; }
    #qr-code { width: auto; }
    #qr-small { color: $text-muted; }
    #qr-serving { color: $warning; }
    """

    def __init__(self, link: Link) -> None:
        super().__init__()
        self._link = link
        self._code = qr_text(link.url) if link.url else None
        self._unserved = False

    def compose(self) -> ComposeResult:
        with Vertical(id="qr") as box:  # Text: a link and a config error are free text, not markup
            box.border_title = "Phone page"
            box.border_subtitle = "Esc: close"
            yield Static(self._code or "", id="qr-code")
            yield Static(Text(TOO_SMALL), id="qr-small")
            yield Static(Text(self._link.url or ""), id="qr-link")
            yield Static(Text(self._link.note or ""), id="qr-note")
            yield Static(Text(NOT_SERVING), id="qr-serving")

    def on_mount(self) -> None:
        self._lay_out(self.app.size)
        if self._link.url and self._link.serving:
            self.run_worker(self._probe, thread=True, exit_on_error=False)

    def on_resize(self, event: events.Resize) -> None:
        self._lay_out(event.size)  # App.size still has the old one here

    def action_close(self) -> None:
        self.dismiss(None)

    def _probe(self) -> None:
        serving = self._link.serving
        try:
            served = serving is None or serving()
        except Exception:
            return  # can't tell: say nothing rather than something wrong
        if not served:
            with suppress(RuntimeError):  # the deck quit while the probe waited
                self.app.call_from_thread(self._not_served)

    def _not_served(self) -> None:
        if self.is_attached:  # closed while the probe waited: nothing to say it on
            self._unserved = True
            self._lay_out(self.app.size)

    def _lay_out(self, size: Size) -> None:
        """Show what there is to say, and the code when it all fits: with air around each
        line, else packed (a 24-row terminal holds a 33-module code only that way)."""
        has_link = self._code is not None
        roomy, tight = self._rows(size.width)
        fits = has_link and tight <= size.height
        self.query_one("#qr").set_class(fits and roomy > size.height, "tight")
        for widget, on in (
            ("#qr-code", fits),
            ("#qr-small", has_link and not fits),
            ("#qr-link", has_link),
            ("#qr-note", bool(self._link.note)),
            ("#qr-serving", self._unserved),
        ):
            self.query_one(widget, Static).display = on

    def _rows(self, width: int) -> tuple[int, int]:
        """The rows the dialog takes with the code in it: padded, and packed. A code wider
        than the window fits in no number of rows."""
        if self._code is None:
            return 0, 0
        code = self._code.plain.split("\n")
        room = min(width, _WIDTH) - _FRAME
        if room < len(code[0]):
            return sys.maxsize, sys.maxsize
        texts = [self._link.url or "", self._link.note or ""]
        if self._unserved:
            texts.append(NOT_SERVING)
        lines = [len(code)] + [
            len(textwrap.wrap(text, room, break_on_hyphens=False)) for text in texts if text
        ]
        # the border, then each part: under a blank row and over the bottom padding, or packed
        return 2 + 1 + sum(1 + n for n in lines), 2 + sum(lines)
