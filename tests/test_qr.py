import threading

import segno
from rich.text import Text
from textual.app import App
from textual.pilot import Pilot
from textual.widgets import Static

from cardak.ui.qr import NOT_SERVING, QUIET, TOO_SMALL, Link, QrScreen, qr_text

URL = "http://192.168.1.23:8765/#k=" + "a" * 43
LONG = "http://[fd12:3456:789a:1::1234]:8765/#k=" + "a" * 43 + "b" * 60
HALVES = {"▀": (True, False), "▄": (False, True), "█": (True, True), " ": (False, False)}


def _modules(text: Text) -> list[list[bool]]:
    """The module matrix back from the half blocks: the top and bottom of each cell."""
    rows: list[list[bool]] = []
    for line in text.plain.split("\n"):
        rows.append([HALVES[c][0] for c in line])
        rows.append([HALVES[c][1] for c in line])
    return rows


def test_qr_text_is_segnos_matrix_with_a_quiet_zone() -> None:
    matrix = [[bool(m) for m in row] for row in segno.make(URL, error="l").matrix]
    n = len(matrix)
    got = _modules(qr_text(URL))
    assert all(len(row) == n + 2 * QUIET for row in got)
    assert [row[QUIET : QUIET + n] for row in got[QUIET : QUIET + n]] == matrix
    assert not any(any(row) for row in got[:QUIET])
    assert len(got) >= n + 2 * QUIET  # an odd count gets one more light row
    assert not any(any(row) for row in got[QUIET + n :])
    assert not any(any(row[:QUIET]) or any(row[-QUIET:]) for row in got)


def test_qr_text_is_black_on_white_everywhere() -> None:
    text = qr_text(URL)
    assert str(text.style) == "black on white"  # one base style, no spans
    assert not text.spans


class Host(App[None]):
    def __init__(self, link: Link) -> None:
        super().__init__()
        self.link = link

    def on_mount(self) -> None:
        self.push_screen(QrScreen(self.link))


async def settle(pilot: Pilot[None]) -> None:
    await pilot.app.workers.wait_for_complete()
    await pilot.pause()


def shown(app: App[None], widget: str) -> str | None:
    """A line of the dialog, or None while it is hidden."""
    static = app.screen.query_one(widget, Static)
    return str(static.render()) if static.display else None


async def test_shows_code_link_and_note() -> None:
    app = Host(Link(URL, "only this computer can open it."))
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(pilot)
        assert shown(app, "#qr-code") == qr_text(URL).plain
        assert shown(app, "#qr-link") == URL
        assert shown(app, "#qr-note") == "only this computer can open it."
        assert shown(app, "#qr-small") is None
        assert shown(app, "#qr-serving") is None


async def test_no_url_shows_the_note_and_no_code() -> None:
    app = Host(Link(None, "The web view is off."))
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(pilot)
        assert shown(app, "#qr-code") is None
        assert shown(app, "#qr-link") is None
        assert shown(app, "#qr-small") is None
        assert shown(app, "#qr-note") == "The web view is off."


async def test_escape_and_m_close() -> None:
    for key in ("escape", "m"):
        app = Host(Link(URL))
        async with app.run_test(size=(120, 40)) as pilot:
            await settle(pilot)
            assert isinstance(app.screen, QrScreen)
            await pilot.press(key)
            await pilot.pause()
            assert not isinstance(app.screen, QrScreen)


async def test_small_window_shows_link_without_code() -> None:
    app = Host(Link(URL))
    async with app.run_test(size=(60, 16)) as pilot:
        await settle(pilot)
        assert shown(app, "#qr-code") is None
        assert shown(app, "#qr-small") == TOO_SMALL
        assert (shown(app, "#qr-link") or "").replace("\n", "") == URL


async def test_fit_follows_the_codes_size() -> None:
    for url, fits in ((URL, True), (LONG, False)):
        app = Host(Link(url))
        async with app.run_test(size=(100, 26)) as pilot:
            await settle(pilot)
            assert (shown(app, "#qr-code") is not None) is fits
            assert (shown(app, "#qr-small") is None) is fits


def on_screen(app: App[None]) -> bool:
    box, screen = app.screen.query_one("#qr").region, app.size
    last = [w for w in app.screen.query("#qr Static") if w.display][-1].region
    inside = box.x >= 0 and box.y >= 0 and box.right <= screen.width
    return inside and box.bottom <= screen.height and last.bottom < box.bottom + 1


async def test_roomy_when_there_are_rows_to_spare() -> None:
    app = Host(Link(URL, "a note", serving=lambda: False))
    async with app.run_test(size=(80, 30)) as pilot:  # exactly the rows the padded box needs
        await settle(pilot)
        assert shown(app, "#qr-code") is not None and shown(app, "#qr-serving") is not None
        assert not app.screen.query_one("#qr").has_class("tight")
        assert on_screen(app)


async def test_a_24_row_terminal_shows_the_code_without_padding() -> None:
    app = Host(Link(URL, serving=lambda: False))
    async with app.run_test(size=(100, 24)) as pilot:
        await settle(pilot)
        assert shown(app, "#qr-code") == qr_text(URL).plain
        assert shown(app, "#qr-serving") == NOT_SERVING
        assert app.screen.query_one("#qr").has_class("tight")
        assert on_screen(app)


async def test_one_row_short_shows_the_link_alone() -> None:
    app = Host(Link(URL, serving=lambda: False))
    async with app.run_test(size=(100, 23)) as pilot:
        await settle(pilot)
        assert shown(app, "#qr-code") is None and shown(app, "#qr-small") == TOO_SMALL
        assert on_screen(app)


async def test_title_and_keys_are_on_the_border() -> None:
    app = Host(Link(URL))
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(pilot)
        box = app.screen.query_one("#qr")
        assert box.border_title == "Phone page" and box.border_subtitle == "Esc: close"


async def test_resize_swaps_code_and_link() -> None:
    app = Host(Link(URL))
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(pilot)
        assert shown(app, "#qr-code") is not None
        await pilot.resize_terminal(60, 16)
        await pilot.pause()
        assert shown(app, "#qr-code") is None
        assert shown(app, "#qr-small") == TOO_SMALL
        await pilot.resize_terminal(120, 40)
        await pilot.pause()
        assert shown(app, "#qr-code") is not None
        assert shown(app, "#qr-small") is None


async def test_not_serving_adds_the_line() -> None:
    app = Host(Link(URL, serving=lambda: False))
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(pilot)
        assert shown(app, "#qr-serving") == NOT_SERVING
        assert shown(app, "#qr-code") is not None


async def test_serving_adds_nothing() -> None:
    app = Host(Link(URL, serving=lambda: True))
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(pilot)
        assert shown(app, "#qr-serving") is None


async def test_a_probe_that_raises_adds_nothing() -> None:
    def broken() -> bool:
        raise OSError("no route")

    app = Host(Link(URL, serving=broken))
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(pilot)
        assert shown(app, "#qr-serving") is None


async def test_serving_not_asked_without_a_url() -> None:
    asked: list[bool] = []
    app = Host(Link(None, "off", serving=lambda: bool(asked.append(True))))
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(pilot)
        assert not asked


async def test_probe_after_close_is_dropped() -> None:
    release = threading.Event()
    done = threading.Event()

    def slow() -> bool:
        release.wait(5)
        done.set()
        return False

    app = Host(Link(URL, serving=slow))
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, QrScreen)
        await pilot.press("escape")
        await pilot.pause()
        laid_out: list[object] = []
        screen._lay_out = laid_out.append  # type: ignore[method-assign]
        release.set()
        assert done.wait(5)
        await pilot.pause(0.2)
        assert not isinstance(app.screen, QrScreen)
        assert not laid_out and not screen._unserved  # nothing reaches a closed dialog
        assert not screen._unserved
