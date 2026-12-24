import re
import threading
import time
from dataclasses import replace
from pathlib import Path

import pytest
from logfix import FakeLog
from textual.pilot import Pilot
from textual.widgets import Input, Static, Tree
from textual.widgets._footer import FooterKey
from textual.widgets.tree import TreeNode

from cardak.collectors.machine import MachineSample
from cardak.core.agents import SessionState
from cardak.core.config import ConfigError, Position
from cardak.core.navigate import JumpResult
from cardak.core.pm import Board
from cardak.core.resolver import Kind
from cardak.core.snapshot import (
    WAITING_NAME,
    AgentView,
    DeckSnapshot,
    DockerLine,
    Group,
    MachineView,
    PaneRow,
)
from cardak.core.store import ResourceEvent
from cardak.core.summary import SummaryInfo
from cardak.core.themes import Scheme, SchemeStore
from cardak.ui.app import AddProjectScreen, DeckApp, Node, node_id
from cardak.ui.art_pane import ArtPane
from cardak.ui.detail import DetailScreen, TranscriptScreen
from cardak.ui.theme_picker import ThemePickerScreen
from cardak.ui.widgets import nothing_waiting_label


def row(pane_id: int, cwd: Path | None = None) -> PaneRow:
    return PaneRow(
        pane_id=pane_id,
        label="zsh",
        detail=None,
        cwd=cwd,
        cwd_display=".",
        cpu_pct=1.0,
        rss=2**20,
        is_self=False,
    )


def group(kind: Kind, name: str, key: Path | None, *rows: PaneRow) -> Group:
    return Group(
        kind=kind,
        key=key,
        name=name,
        accent=None,
        path=str(key) if key else None,
        cpu_pct=1.0,
        rss=2**20,
        panes=rows,
    )


SNAP = DeckSnapshot(
    groups=(
        group("config", "webshop", Path("/repos/webshop"), row(1)),
        group("git", "cardak", Path("/repos/cardak"), row(2), row(3)),
        group("other", "Other", None, row(4, cwd=Path("/tmp"))),
    ),
    n_panes=4,
)


class StubSource:
    def __init__(self, *snaps: DeckSnapshot, can_add: bool = True, fail_add: bool = False) -> None:
        self.snaps = list(snaps)
        self.can_add = can_add
        self.fail_add = fail_add
        self.added: list[tuple[str, Path]] = []
        self.issue_template = "/issue-to-pr {number}"
        self.themes: list[tuple[Path, str | None, str | None]] = []
        self.looks: list[tuple[Path, str | None, bool, str | None]] = []
        self.config_file = Path("/cfg/projects.toml")
        self.inherits: tuple[str | None, str] | None = None
        self.backgrounds_off: set[Path] = set()
        self.position: Position = ("right", "bottom")
        self.positions: list[Position | None] = []
        self.regenerated = 0
        self.seen_panes: list[int] = []
        self.sessions: dict[str, SessionState] = {}
        self.info: SummaryInfo | None = None
        self.mutes: list[bool] = []

    def poll(self) -> DeckSnapshot:
        snap = self.snaps.pop(0) if len(self.snaps) > 1 else self.snaps[0]
        return replace(snap, muted=self.mutes[-1]) if self.mutes else snap

    def toggle_muted(self) -> bool:
        self.mutes.append(not (self.mutes and self.mutes[-1]))
        return self.mutes[-1]

    def add_project(self, name: str, path: Path) -> None:
        if self.fail_add:
            raise ConfigError(Path("projects.toml"), f"{path} is already configured")
        self.added.append((name, path))

    def set_look(
        self,
        project_path: Path,
        theme: str | None,
        background: bool,
        name: str | None = None,
        position: Position | None = None,
    ) -> None:
        self.themes.append((project_path, theme, name))
        self.looks.append((project_path, theme, background, name))
        self.positions.append(position)

    def inherited_theme(self, project_path: Path) -> tuple[str | None, str] | None:
        return self.inherits

    def background_on(self, project_path: Path) -> bool:
        return project_path not in self.backgrounds_off

    def background_position(self, project_path: Path) -> Position:
        return self.position

    def issue_command(self) -> str:
        return self.issue_template

    def regenerate(self) -> None:
        self.regenerated += 1

    def mark_seen_pane(self, pane_id: int) -> None:
        self.seen_panes.append(pane_id)

    def session(self, session_id: str) -> SessionState | None:
        return self.sessions.get(session_id)

    def summary_info(self, state: SessionState) -> SummaryInfo | None:
        return self.info


class BrokenSource(StubSource):
    def poll(self) -> DeckSnapshot:
        raise RuntimeError("boom")


async def settle(app: DeckApp, pilot: Pilot[None]) -> None:
    await app.workers.wait_for_complete()
    await pilot.pause()


def labels(app: DeckApp) -> list[str]:
    return [str(node.label) for node in app.deck_tree.root.children]


async def test_renders_groups_and_counts() -> None:
    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        assert [label.split()[0] for label in labels(app)] == ["webshop", "cardak", "Other"]
        assert app.sub_title == "2 projects · 4 panes"
        assert len(app.deck_tree.root.children[1].children) == 2


async def test_collapse_survives_refresh() -> None:
    second = replace(SNAP, n_panes=5)
    app = DeckApp(StubSource(SNAP, second), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.root.children[1].collapse()
        await pilot.pause()
        app.action_refresh()
        await settle(app, pilot)
        assert app.snapshot == second
        assert [n.is_expanded for n in app.deck_tree.root.children] == [True, False, True]


async def test_cursor_survives_refresh() -> None:
    second = replace(SNAP, n_panes=5)
    app = DeckApp(StubSource(SNAP, second), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[1].children[1])
        app.action_refresh()
        await settle(app, pilot)
        cursor = app.deck_tree.cursor_node
        assert cursor is not None and cursor.data is not None
        assert cursor.data.row is not None and cursor.data.row.pane_id == 3


async def test_unreachable_message() -> None:
    app = DeckApp(StubSource(DeckSnapshot(error="no WezTerm GUI socket found")), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        assert labels(app) == ["WezTerm not reachable: no WezTerm GUI socket found · retrying"]


async def test_poll_exception_shows_internal_error() -> None:
    app = DeckApp(BrokenSource(SNAP), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        assert labels(app)[0] == "cardak hit an internal error: RuntimeError('boom') · retrying"
        assert "WezTerm" not in labels(app)[0]  # not blamed on WezTerm (#12)
        assert app.is_running


async def test_config_error_banner() -> None:
    broken = replace(SNAP, config_error="projects.toml line 2: Invalid value")
    app = DeckApp(StubSource(broken, SNAP), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        assert app.query_one("#banner", Static).display is True
        app.action_refresh()
        await settle(app, pilot)
        assert app.query_one("#banner", Static).display is False


async def test_add_unconfigured_git_group() -> None:
    source = StubSource(SNAP)
    app = DeckApp(source, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[1])
        await pilot.press("a")
        await pilot.pause()
        assert isinstance(app.screen, AddProjectScreen)
        assert app.screen.query_one(Input).value == "cardak"
        await pilot.press("enter")
        await settle(app, pilot)
        assert source.added == [("cardak", Path("/repos/cardak"))]


async def test_add_pane_in_other_uses_its_cwd_and_escape_cancels() -> None:
    source = StubSource(SNAP)
    app = DeckApp(source, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[2].children[0])
        await pilot.press("a")
        await pilot.pause()
        assert isinstance(app.screen, AddProjectScreen)
        await pilot.press("escape")
        await pilot.pause()
        assert source.added == []
        await pilot.press("a")
        await pilot.pause()
        await pilot.press("enter")
        await settle(app, pilot)
        assert source.added == [("tmp", Path("/tmp"))]


async def test_add_refused_on_configured_group_and_broken_config() -> None:
    for source in (StubSource(SNAP), StubSource(SNAP, can_add=False)):
        app = DeckApp(source, interval=3600)
        async with app.run_test() as pilot:
            await settle(app, pilot)
            target = 0 if source.can_add else 1
            app.deck_tree.move_cursor(app.deck_tree.root.children[target])
            await pilot.press("a")
            await pilot.pause()
            assert not isinstance(app.screen, AddProjectScreen)
            assert source.added == []


async def test_add_failure_is_reported_not_raised() -> None:
    source = StubSource(SNAP, fail_add=True)
    app = DeckApp(source, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[1])
        await pilot.press("a")
        await pilot.pause()
        await pilot.press("enter")
        await settle(app, pilot)
        assert app.is_running
        assert source.added == []


class SlowSource(StubSource):
    def __init__(self, *snaps: DeckSnapshot) -> None:
        super().__init__(*snaps)
        self.release = threading.Event()
        self.calls = 0

    def poll(self) -> DeckSnapshot:
        self.calls += 1
        self.release.wait(5)
        return super().poll()


async def test_refresh_during_a_poll_does_not_start_another() -> None:
    source = SlowSource(SNAP)
    app = DeckApp(source, interval=3600)
    async with app.run_test() as pilot:
        await pilot.pause()
        app.action_refresh()
        app.action_refresh()
        await pilot.pause()
        assert source.calls == 1
        source.release.set()
        await settle(app, pilot)


async def test_markup_in_names_and_paths_is_shown_literally() -> None:
    odd = Path("/repos/odd[bold]")
    snap = replace(SNAP, groups=(group("git", "odd[bold]", odd, row(9)),), n_panes=1)
    source = StubSource(snap)
    app = DeckApp(source, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0])
        await pilot.press("a")
        await pilot.pause()
        assert isinstance(app.screen, AddProjectScreen)
        assert app.screen.query_one(Input).value == "odd[bold]"
        app.screen.query_one(Input).value = "foo[/b]"  # unbalanced closing tag
        await pilot.press("enter")
        await settle(app, pilot)
        assert app.is_running
        assert source.added == [("foo[/b]", odd)]


async def test_config_error_with_markup_is_shown_literally() -> None:
    broken = replace(SNAP, config_error="projects.toml: cannot read: [Errno 13] x [/b] y")
    app = DeckApp(StubSource(broken), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await pilot.pause()
        assert app.is_running
        assert app.query_one("#banner", Static).display is True


RAISED = JumpResult("raised")


class StubNavigator:
    def __init__(self, result: JumpResult = RAISED) -> None:
        self.result = result
        self.jumps: list[int] = []

    def jump(self, pane_id: int) -> JumpResult:
        self.jumps.append(pane_id)
        return self.result


async def test_enter_on_pane_jumps() -> None:
    nav = StubNavigator()
    app = DeckApp(StubSource(SNAP), navigator=nav, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[1].children[1])
        await pilot.press("enter")
        await settle(app, pilot)
        assert nav.jumps == [3]


async def test_enter_on_a_project_jumps_to_its_first_claude_session() -> None:
    claude = replace(row(3), label="claude", is_claude=True)
    snap = replace(SNAP, groups=(SNAP.groups[0], replace(SNAP.groups[1], panes=(row(2), claude))))
    nav = StubNavigator()
    app = DeckApp(StubSource(snap), navigator=nav, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[1])
        await pilot.press("enter")
        await settle(app, pilot)
        assert nav.jumps == [3]  # its Claude pane, not the shell listed first (#123)
        assert app.deck_tree.root.children[1].is_expanded  # Enter no longer toggles


async def test_enter_on_a_project_without_claude_jumps_to_its_first_pane() -> None:
    nav = StubNavigator()
    app = DeckApp(StubSource(SNAP), navigator=nav, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[1])
        await pilot.press("enter")
        await settle(app, pilot)
        assert nav.jumps == [2]


async def test_left_and_right_collapse_and_expand_a_project() -> None:
    nav = StubNavigator()
    app = DeckApp(StubSource(SNAP), navigator=nav, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        tree = app.deck_tree
        project = tree.root.children[1]
        tree.move_cursor(project)
        await pilot.press("left")
        await settle(app, pilot)
        assert not project.is_expanded
        await pilot.press("right")
        await settle(app, pilot)
        assert project.is_expanded
        tree.move_cursor(project.children[1])
        await pilot.press("right")  # on a pane: nothing
        await settle(app, pilot)
        assert project.is_expanded and tree.cursor_node is project.children[1]
        await pilot.press("left")  # on a pane: its project closes, the cursor lands on it
        await settle(app, pilot)
        assert not project.is_expanded and tree.cursor_node is project
        await pilot.press("space")  # space still toggles
        await settle(app, pilot)
        assert project.is_expanded and nav.jumps == []
        app.action_refresh()  # a poll keeps what the keys did
        await settle(app, pilot)
        await pilot.press("left")
        app.action_refresh()
        await settle(app, pilot)
        assert not app.deck_tree.root.children[1].is_expanded


async def test_jump_failure_is_notified() -> None:
    nav = StubNavigator(JumpResult("failed", "Couldn't jump: [/b] gone"))
    app = DeckApp(StubSource(SNAP), navigator=nav, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.jump(1)
        await settle(app, pilot)
        await pilot.pause()
        assert app.is_running
        assert [n.message for n in app._notifications] == [r"Couldn't jump: \[/b] gone"]


async def test_j_and_k_move_the_cursor() -> None:
    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0])
        await pilot.pause()
        await pilot.press("j", "j")
        assert app.deck_tree.cursor_line == 2
        await pilot.press("k")
        assert app.deck_tree.cursor_line == 1


async def open_find(app: DeckApp, pilot: Pilot[None], *keys: str) -> None:
    await pilot.press("slash")
    await pilot.pause()
    await pilot.press(*keys)
    await pilot.pause()


async def test_find_filters_and_enter_jumps_to_best() -> None:
    nav = StubNavigator()
    app = DeckApp(StubSource(SNAP), navigator=nav, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await open_find(app, pilot, "w", "e", "b")
        assert app.find_query == "web"
        assert [label.split()[0] for label in labels(app)] == ["webshop"]
        assert app.sub_title == '1 of 4 panes match "web"'
        await pilot.press("enter")
        await settle(app, pilot)
        assert nav.jumps == [1]


async def test_escape_restores_the_full_tree() -> None:
    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await open_find(app, pilot, "w", "e", "b")
        await pilot.press("escape")
        await pilot.pause()
        assert app.find_query == ""
        assert len(labels(app)) == 3
        assert app.query_one("#find", Input).display is False
        assert app.focused is app.deck_tree
        assert app.sub_title == "2 projects · 4 panes"


async def test_filter_survives_a_refresh() -> None:
    second = replace(SNAP, n_panes=5)
    app = DeckApp(StubSource(SNAP, second), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await open_find(app, pilot, "w", "e", "b")
        app.action_refresh()
        await settle(app, pilot)
        assert app.raw == second
        assert [label.split()[0] for label in labels(app)] == ["webshop"]


async def test_no_match_shows_a_message_and_enter_does_nothing() -> None:
    nav = StubNavigator()
    app = DeckApp(StubSource(SNAP), navigator=nav, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await open_find(app, pilot, "z", "z", "z")
        assert labels(app) == ['No pane matches "zzz"']
        await pilot.press("enter")
        await settle(app, pilot)
        assert nav.jumps == []


async def test_typing_j_k_into_find_does_not_move_cursor() -> None:
    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        line = app.deck_tree.cursor_line
        await open_find(app, pilot, "j", "k", "slash")
        assert app.query_one("#find", Input).value == "jk/"
        assert app.deck_tree.cursor_line == line


async def test_find_query_with_markup_characters() -> None:
    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await open_find(app, pilot, "left_square_bracket", "slash", "b", "right_square_bracket")
        await pilot.pause()
        assert app.is_running
        assert labels(app) == ['No pane matches "[/b]"']


async def test_best_match_in_collapsed_group_selects_group() -> None:
    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.root.children[0].collapse()
        await pilot.pause()
        await open_find(app, pilot, "w", "e", "b")
        cursor = app.deck_tree.cursor_node
        assert cursor is not None and cursor.data is not None
        assert cursor.data.row is None and cursor.data.group.name == "webshop"


async def test_cursor_starts_on_the_first_row() -> None:
    nav = StubNavigator()
    app = DeckApp(StubSource(SNAP), navigator=nav, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await pilot.pause()
        assert app.deck_tree.cursor_line == 0
        await pilot.press("j", "enter")
        await settle(app, pilot)
        assert nav.jumps == [1]


THEMES = {"Nord": Scheme("Nord", "#101010", "#e0e0e0", None, ("#000000",) * 8)}


async def test_t_on_a_git_group_saves_a_theme() -> None:
    source = StubSource(SNAP)
    app = DeckApp(source, interval=3600, schemes=SchemeStore(THEMES))
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[1])
        await pilot.press("t")
        await settle(app, pilot)
        assert isinstance(app.screen, ThemePickerScreen)
        await pilot.press("down", "enter")  # from "none", where a repo without a theme starts
        await settle(app, pilot)
        assert source.themes == [(Path("/repos/cardak"), "Nord", "cardak")]


async def test_arrows_in_the_dialog_save_and_name_the_arts_new_place() -> None:
    # #175, #182
    source = StubSource(SNAP)
    app = DeckApp(source, interval=3600, schemes=SchemeStore(THEMES))
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[1])
        await pilot.press("t")
        await settle(app, pilot)
        assert "bottom right" in str(app.screen.query_one("#art-grid", Static).render())
        await pilot.press("down", "tab", "left", "left", "up", "up", "enter")
        await settle(app, pilot)
        assert source.positions == [("left", "top")]
        assert "cardak: Nord, art top left" in [n.message for n in app._notifications]


async def test_a_position_moved_back_to_where_it_was_writes_nothing() -> None:
    source = StubSource(SNAP)
    source.position = ("center", "bottom")
    app = DeckApp(source, interval=3600, schemes=SchemeStore(THEMES))
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[1])
        await pilot.press("t")
        await settle(app, pilot)
        await pilot.press("down", "tab", "left", "right", "enter")  # there and back
        await settle(app, pilot)
        assert source.positions == [None]
        assert "cardak: Nord" in [n.message for n in app._notifications]


async def test_t_needs_a_project_and_a_valid_config() -> None:
    for source, row in ((StubSource(SNAP), 2), (StubSource(SNAP, can_add=False), 0)):
        app = DeckApp(source, interval=3600, schemes=SchemeStore(THEMES))
        async with app.run_test() as pilot:
            await settle(app, pilot)
            app.deck_tree.move_cursor(app.deck_tree.root.children[row])
            await pilot.press("t")
            await pilot.pause()
            assert not isinstance(app.screen, ThemePickerScreen)


async def test_startup_loads_schemes_and_regenerates() -> None:
    source = StubSource(SNAP)
    store = SchemeStore()
    app = DeckApp(source, interval=3600, schemes=store, load_schemes=lambda: THEMES)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await settle(app, pilot)
        assert store.get() == THEMES
        assert source.regenerated == 1


async def test_warnings_show_in_the_banner() -> None:
    warned = replace(SNAP, config_warnings=('projects.toml: unknown scheme "Nrod" for typo',))
    app = DeckApp(StubSource(warned), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        banner = app.query_one("#banner", Static)
        assert banner.display is True
        assert banner.has_class("warning")


async def test_saving_a_theme_says_how_to_enable_themes() -> None:
    source = StubSource(SNAP)
    app = DeckApp(
        source, interval=3600, schemes=SchemeStore(THEMES), theme_status=lambda: "install it"
    )
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[1])
        await pilot.press("t")
        await settle(app, pilot)
        await pilot.press("down", "enter")
        await settle(app, pilot)
        assert "install it" in [n.message for n in app._notifications]


async def test_none_in_the_dialog_removes_a_theme_and_says_so() -> None:
    # #182
    themed = replace(
        SNAP, groups=(SNAP.groups[0], replace(SNAP.groups[1], theme="Nord"), SNAP.groups[2])
    )
    source = StubSource(themed)
    app = DeckApp(source, interval=3600, schemes=SchemeStore(THEMES))
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[1])
        await pilot.press("t")
        await settle(app, pilot)
        await pilot.press("up", "enter")
        await settle(app, pilot)
        assert source.themes == [(Path("/repos/cardak"), None, "cardak")]
        assert "cardak: no theme" in [n.message for n in app._notifications]


async def test_a_save_that_writes_nothing_still_says_the_module_is_old() -> None:
    # #182: an older cardak.lua ignored the "none" preview; say why nothing was shown
    source = StubSource(SNAP)
    app = DeckApp(
        source, interval=3600, schemes=SchemeStore(THEMES), theme_status=lambda: "install it"
    )
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[1])
        await pilot.press("t")
        await settle(app, pilot)
        await pilot.press("enter")  # "none" on a repo without a theme: nothing to write
        await settle(app, pilot)
        messages = [n.message for n in app._notifications]
        assert source.themes == [] and "cardak: no theme" in messages and "install it" in messages


async def test_the_dialog_opens_the_config_through_the_decks_opener() -> None:
    # #182; review focus 5: a file that is gone is an error notice with its path
    for reason, notice in (
        (None, "Opened /cfg/projects.toml"),
        ("no such file", "Couldn't open /cfg/projects.toml: no such file"),
    ):
        opened: list[Path] = []

        def opener(
            path: Path, reason: str | None = reason, opened: list[Path] = opened
        ) -> str | None:
            opened.append(path)
            return reason

        app = DeckApp(
            StubSource(SNAP), interval=3600, schemes=SchemeStore(THEMES), open_file=opener
        )
        async with app.run_test() as pilot:
            await settle(app, pilot)
            app.deck_tree.move_cursor(app.deck_tree.root.children[1])
            await pilot.press("t")
            await settle(app, pilot)
            await pilot.press("tab", "c")
            await app.workers.wait_for_complete()
            await settle(app, pilot)
            assert opened == [Path("/cfg/projects.toml")]
            assert notice in [n.message for n in app._notifications]
            assert isinstance(app.screen, ThemePickerScreen)  # still open, nothing saved


def agent_row(pane_id: int, status: str, kind: str | None = None, since: float = 0.0) -> PaneRow:
    agent = AgentView(f"s{pane_id}", status, kind, since, "Merge them?", None, "webshop")  # type: ignore[arg-type]
    return replace(row(pane_id), label="claude", is_claude=True, agent=agent)


def waiting_snap(*waiting_rows: PaneRow, others: tuple[PaneRow, ...] = ()) -> DeckSnapshot:
    project = group("config", "webshop", Path("/repos/webshop"), *waiting_rows, *others)
    waiting = Group(
        kind="waiting", key=None, name=WAITING_NAME, accent=None, path=None,
        cpu_pct=0.0, rss=0, panes=waiting_rows,
    )  # fmt: skip
    groups = (waiting, project) if waiting_rows else (project,)
    return DeckSnapshot(
        groups=groups, n_panes=len(waiting_rows) + len(others), n_waiting=len(waiting_rows)
    )


def all_nodes(app: DeckApp) -> list:
    out, todo = [], list(app.deck_tree.root.children)
    while todo:
        node = todo.pop(0)
        out.append(node)
        todo[0:0] = list(node.children)
    return out


async def test_waiting_rows_have_their_own_node_ids() -> None:
    snap = waiting_snap(agent_row(7, "waiting", "question"))
    nav = StubNavigator()
    source = StubSource(snap)
    app = DeckApp(source, navigator=nav, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        ids = [node_id(n.data) for n in all_nodes(app)]
        assert ids == ["g:waiting:None", "w:7", "g:config:/repos/webshop", "p:7", "r:7"]
        for target in (1, 4):  # the waiting row and the reason line
            app.deck_tree.move_cursor(all_nodes(app)[target])
            await pilot.press("enter")
            await settle(app, pilot)
        assert nav.jumps == [7, 7]
        app.deck_tree.root.children[0].collapse()
        await pilot.pause()
        app.action_refresh()
        await settle(app, pilot)
        assert not app.deck_tree.root.children[0].is_expanded


async def test_waiting_row_has_reason_line() -> None:
    snap = waiting_snap(
        agent_row(7, "waiting", "question"), others=(agent_row(8, "working"), agent_row(9, "idle"))
    )
    app = DeckApp(StubSource(snap), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        project = app.deck_tree.root.children[1]
        roles = [
            (n.data.role, n.data.row.pane_id)
            for n in project.children
            if n.data is not None and n.data.row is not None
        ]
        assert roles == [("pane", 7), ("reason", 7), ("pane", 8), ("pane", 9)]
        assert "Your answer: Merge them?" in str(project.children[1].label)
        assert str(app.deck_tree.root.children[0].label).rstrip() == WAITING_NAME


async def test_w_toggles_waiting_only() -> None:
    snap = waiting_snap(agent_row(7, "waiting", "finished"), others=(row(2),))
    app = DeckApp(StubSource(snap), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await pilot.press("w")
        await pilot.pause()
        assert [str(n.label).rstrip() for n in app.deck_tree.root.children] == [WAITING_NAME]
        await pilot.press("w")
        await pilot.pause()
        assert len(app.deck_tree.root.children) == 2


async def test_w_with_nobody_waiting() -> None:
    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await pilot.press("w")
        await pilot.pause()
        assert labels(app) == ["Nobody is waiting on you."]


async def test_header_counts_waiting() -> None:
    snap = waiting_snap(agent_row(7, "waiting", "finished"), agent_row(8, "waiting", "question"))
    app = DeckApp(StubSource(snap), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        assert app.sub_title.endswith("· 2 waiting")


async def test_header_spend() -> None:
    for spent, unpriced, ending in (
        (412.0, (), " · $412 this month"),
        (412.0, ("claude-x",), " · $412+ this month"),
        (0.0, (), " · $0 this month"),
    ):
        snap = replace(SNAP, month_spend=spent, spend_unpriced=unpriced)
        app = DeckApp(StubSource(snap), interval=3600)
        async with app.run_test() as pilot:
            await settle(app, pilot)
            assert app.sub_title.endswith(ending)
    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        assert "this month" not in app.sub_title


async def test_header_spend_while_filtering() -> None:
    app = DeckApp(StubSource(replace(SNAP, month_spend=37.0)), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await open_find(app, pilot, "w", "e", "b")
        assert app.sub_title == '1 of 4 panes match "web" · $37 this month'


async def test_jump_marks_seen() -> None:
    snap = waiting_snap(agent_row(7, "waiting", "finished"))
    for result, expected in ((RAISED, [7]), (JumpResult("failed", "no"), [])):
        source = StubSource(snap)
        app = DeckApp(source, navigator=StubNavigator(result), interval=3600)
        async with app.run_test() as pilot:
            await settle(app, pilot)
            app.jump(7)
            await settle(app, pilot)
            assert source.seen_panes == expected


async def test_hooks_hint_once() -> None:
    calls: list[int] = []

    def hint() -> str:
        calls.append(1)
        return "Run `cardak hooks install` for agent status"

    app = DeckApp(StubSource(SNAP), interval=3600, hooks_status=hint)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.action_refresh()
        await settle(app, pilot)
        assert calls == [1]
        assert any("hooks install" in str(n.message) for n in app._notifications)  # noqa: SLF001


def test_node_id_none() -> None:
    assert node_id(None) is None
    assert node_id(Node(SNAP.groups[0])) == "g:config:/repos/webshop"


def test_the_builds_line_keeps_its_node_id_as_its_count_changes() -> None:
    """ "docker build" → "docker builds, 2 panes" must not move the cursor (#107)."""
    g = SNAP.groups[0]
    labels = ("docker build", "docker builds, 2 panes", "docker builds, 3 panes")
    lines = [DockerLine(label, 1, None, kind="build") for label in labels]
    assert len({node_id(Node(g, role="docker", line=line)) for line in lines}) == 1
    container = DockerLine("docker: build", 1, None)  # a container named "build" is another line
    assert node_id(Node(g, role="docker", line=container)) != node_id(
        Node(g, role="docker", line=lines[0])
    )


async def test_i_opens_detail_on_claude_rows_only() -> None:
    snap = waiting_snap(agent_row(7, "waiting", "finished"), others=(row(2),))
    source = StubSource(snap)
    source.sessions["s7"] = SessionState("s7", pane_id=7, status="waiting", kind="finished")
    nav = StubNavigator()
    app = DeckApp(source, navigator=nav, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        project = app.deck_tree.root.children[1]
        app.deck_tree.move_cursor(project.children[2])  # the shell pane
        await pilot.press("i")
        await pilot.pause()
        assert not isinstance(app.screen, DetailScreen)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0].children[0])
        await pilot.press("i")
        await pilot.pause()
        assert isinstance(app.screen, DetailScreen)
        await pilot.press("enter")
        await settle(app, pilot)
        assert nav.jumps == [7]


async def test_i_without_a_record_says_so() -> None:
    snap = waiting_snap(agent_row(7, "waiting", "finished"))
    app = DeckApp(StubSource(snap), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0].children[0])
        await pilot.press("i")
        await pilot.pause()
        assert any("No status" in str(n.message) for n in app._notifications)  # noqa: SLF001


async def test_deck_keys_do_nothing_on_other_screens() -> None:
    # live check: `t` in the transcript view opened the theme picker behind it
    snap = waiting_snap(agent_row(7, "waiting", "finished"))
    source = StubSource(snap)
    source.sessions["s7"] = SessionState(
        "s7", pane_id=7, status="waiting", kind="finished", transcript_path=Path("/nonexistent")
    )
    app = DeckApp(source, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0].children[0])
        await pilot.press("i", "t")
        await pilot.pause()
        assert isinstance(app.screen, TranscriptScreen)
        await pilot.press("t", "w", "a", "i")
        await pilot.pause()
        assert isinstance(app.screen, TranscriptScreen)
        assert not app.waiting_only


async def test_cap_notice_shows_once() -> None:
    capped = replace(SNAP, summary_capped=True, summary_limit=5.0)
    source = StubSource(capped, replace(capped, n_panes=capped.n_panes + 1))
    app = DeckApp(source, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.action_refresh()
        await settle(app, pilot)
        messages = [str(n.message) for n in app._notifications]  # noqa: SLF001
        notices = [m for m in messages if "Summary limit" in m]
        assert notices == [
            r"Summary limit of $5.00 reached for this month; showing raw reasons. "
            r"Change it in \[summary] in projects.toml."
        ]


async def test_detail_gets_summary_info() -> None:
    snap = waiting_snap(agent_row(7, "waiting", "finished"))
    source = StubSource(snap)
    source.sessions["s7"] = SessionState("s7", pane_id=7, status="waiting", kind="finished")
    source.info = SummaryInfo("Did x; nothing asked", 0.1, 5.0)
    app = DeckApp(source, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0].children[0])
        await pilot.press("i")
        await pilot.pause()
        assert isinstance(app.screen, DetailScreen) and app.screen.info == source.info


GIB = 2**30


def resource_snap(docker_rss: int = 2 * GIB) -> DeckSnapshot:
    claude = replace(row(1), label="claude", mcp_rss=GIB // 4)
    webshop = replace(
        group("config", "webshop", Path("/repos/webshop"), claude),
        docker=(DockerLine("docker: webshop-db-1", docker_rss, 30.0),),
    )
    other = replace(group("other", "Other", None, row(4)), outside_rss=9 * GIB, outside_cpu_pct=1.0)
    return DeckSnapshot(groups=(webshop, other), n_panes=2)


async def test_tree_shows_mcp_docker_and_outside_lines() -> None:
    nav = StubNavigator()
    app = DeckApp(StubSource(resource_snap()), navigator=nav, interval=3600)
    async with app.run_test(size=(110, 24)) as pilot:  # narrow, with room for the labels
        await settle(app, pilot)
        lines = [str(n.label) for n in all_nodes(app)]
        assert any("└ MCP servers" in line for line in lines)
        assert any("docker: webshop-db-1" in line for line in lines)
        assert any("outside WezTerm" in line for line in lines)
        ids = [node_id(n.data) for n in all_nodes(app)]
        assert ids == [
            "g:config:/repos/webshop", "p:1", "m:1", "d:config:/repos/webshop:docker: webshop-db-1",
            "g:other:None", "p:4", "o:other:None",
        ]  # fmt: skip
        for target in (2, 3, 6):  # mcp jumps to its pane; docker and outside do nothing
            app.deck_tree.move_cursor(all_nodes(app)[target])
            await pilot.press("enter")
            await settle(app, pilot)
        assert nav.jumps == [1]


async def test_cursor_on_docker_line_survives_refresh() -> None:
    app = DeckApp(StubSource(resource_snap(), resource_snap(3 * GIB)), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(all_nodes(app)[3])
        await pilot.pause()
        app.action_refresh()
        await settle(app, pilot)
        cursor = app.deck_tree.cursor_node
        assert cursor is not None and " 3.0G " in str(cursor.label)


async def test_machine_header() -> None:
    m = MachineSample(32 * GIB, 10 * GIB, 0, 0, 38.0, 16)
    with_machine = replace(SNAP, machine_view=MachineView(m, None, "▄", "▂"))
    app = DeckApp(StubSource(SNAP, with_machine), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        header = app.query_one("#machine", Static)
        assert not header.display
        app.action_refresh()
        await settle(app, pilot)
        assert header.display and "RAM 22.0 / 32.0G (69%)" in str(header.render())


async def test_rows_show_their_share_of_the_machine() -> None:
    m = MachineSample(32 * GIB, 10 * GIB, 0, 0, 38.0, 16)
    snap = replace(resource_snap(8 * GIB), machine=m)
    app = DeckApp(StubSource(resource_snap(8 * GIB), snap), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        assert not any("%)" in str(n.label) for n in all_nodes(app))  # no machine sample yet
        app.action_refresh()
        await settle(app, pilot)
        labels = [str(n.label) for n in all_nodes(app)]
        # project, pane, MCP, docker, Other, pane, outside WezTerm
        assert [label.count("%)") for label in labels] == [1] * 7
        assert "8.0G (25%)" in labels[3] and "9.0G (28%)" in labels[6]


async def test_waiting_pane_with_mcp_has_unique_ids() -> None:
    waiting = replace(agent_row(7, "waiting", "question"), mcp_rss=GIB // 4)
    app = DeckApp(StubSource(waiting_snap(waiting)), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        ids = [node_id(n.data) for n in all_nodes(app)]
        assert len(ids) == len(set(ids)), ids
        assert ids == ["g:waiting:None", "w:7", "g:config:/repos/webshop", "p:7", "m:7", "r:7"]


async def test_resources_hint_once() -> None:
    calls: list[int] = []

    def hint() -> str:
        calls.append(1)
        return "Run `cardak resources install`"

    app = DeckApp(StubSource(SNAP), interval=3600, resources_status=hint)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.action_refresh()
        await settle(app, pilot)
        assert calls == [1]
        assert any("resources install" in str(n.message) for n in app._notifications)  # noqa: SLF001


CRASH = "WezTerm was closed at 15:28:48 on Oct 21. The machine ran out of memory (32 GB)."


def crash_log() -> FakeLog:

    now = time.time()
    return FakeLog(
        events=[
            ResourceEvent(now - 100, "big", "warning", "pane:3", "pane 3 · zsh · 9.0 GB", True),
            ResourceEvent(now - 50, "crash", "critical", "wezterm:7", CRASH, True),
        ]
    )


async def test_crash_banner_and_dismiss() -> None:
    log = crash_log()
    app = DeckApp(StubSource(SNAP), interval=3600, log=log)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        banner = app.query_one("#crash", Static)
        assert banner.display
        assert str(banner.render()).startswith(
            "WezTerm was closed at 15:28:48 on Oct 21. The machine ran out of memory (32 GB). · d:"
        )
        await pilot.press("d")
        assert not banner.display and log.dismissed == [log.events[1].ts]


async def test_event_log_screen_lists_newest_first() -> None:
    from cardak.ui.events import EventLogScreen

    app = DeckApp(StubSource(SNAP), interval=3600, log=crash_log())
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await pilot.press("e")
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, EventLogScreen)
        first, second = screen.query_one(Tree).root.children
        assert "WezTerm closed" in str(first.label) and "big" in str(second.label)
        assert len(first.children) == 2  # the full report, one sentence per line
        await pilot.press("escape")
        assert not isinstance(app.screen, EventLogScreen)


async def test_event_log_without_log_notifies() -> None:
    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await pilot.press("e")
        await pilot.pause()
        assert [n.message for n in app._notifications] == ["Event log unavailable."]
        assert not app.query_one("#crash", Static).display


async def test_event_log_survives_markup_in_texts() -> None:
    from cardak.ui.events import EventLogScreen

    now = time.time()
    odd = "pane 3 · claude · fix [/bold] [link] · 9.0 GB"
    log = FakeLog(
        events=[
            ResourceEvent(now - 60, "big", "warning", "pane:3", odd, True),
            ResourceEvent(
                now - 50, "crash", "critical", "wezterm:7", f"WezTerm was closed. {odd}.", True
            ),
        ]
    )
    app = DeckApp(StubSource(SNAP), interval=3600, log=log)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await pilot.press("e")
        await pilot.pause()
        assert isinstance(app.screen, EventLogScreen)
        tree = app.screen.query_one(Tree)
        tree.root.children[0].expand()
        await pilot.pause()
        assert "[/bold]" in str(tree.root.children[0].children[1].label)


class Sends:
    def __init__(self, error: Exception | None = None) -> None:
        self.calls: list[tuple[int, str]] = []
        self.error = error

    def __call__(self, pane_id: int, text: str) -> None:
        self.calls.append((pane_id, text))
        if self.error is not None:
            raise self.error


def notices(app: DeckApp) -> list[str]:
    return [str(n.message) for n in app._notifications]  # noqa: SLF001


async def checkpoint_app(
    status: str = "idle",
    kind: str | None = None,
    sends: Sends | None = None,
    skills: str | None = None,
) -> tuple[DeckApp, Sends]:
    sends = sends or Sends()
    snap = waiting_snap(others=(agent_row(7, status, kind), row(2)))
    source = StubSource(snap)
    source.sessions["s7"] = SessionState("s7", pane_id=7, status=status, kind=kind)  # type: ignore[arg-type]
    app = DeckApp(source, interval=3600, send=sends, skills_status=lambda: skills)
    return app, sends


async def test_c_confirm_sends_command() -> None:
    from cardak.ui.confirm import ConfirmScreen

    app, sends = await checkpoint_app()
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0])  # the project: one Claude pane
        await pilot.press("c")
        await pilot.pause()
        assert isinstance(app.screen, ConfirmScreen)
        text = " ".join(str(s.render()) for s in app.screen.query(Static))
        assert "Send /checkpoint to pane 7 · webshop · claude?" in text
        assert "Anything already typed in that pane's input is sent with it." in text
        await pilot.press("enter")
        await settle(app, pilot)
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert sends.calls == [(7, "/checkpoint"), (7, "\r")]  # Enter as its own keystroke
        assert "Sent /checkpoint to pane 7." in notices(app)


async def test_c_escape_sends_nothing() -> None:
    app, sends = await checkpoint_app()
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0].children[0])
        await pilot.press("c")
        await pilot.pause()
        await pilot.press("escape")
        await settle(app, pilot)
        assert sends.calls == []


async def test_c_refused_working_shows_reason() -> None:
    app, sends = await checkpoint_app("working")
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0].children[0])
        await pilot.press("c")
        await pilot.pause()
        assert "Claude is working; checkpoint when it's done." in notices(app)
        assert sends.calls == []


@pytest.mark.parametrize(
    ("hooks", "expected"),
    [
        (None, "No status for this session yet: it shows after the session's next prompt."),
        (
            "Run `cardak hooks install` to see Claude Code sessions' status.",
            "No status for this session (run `cardak hooks install`, then start a new session).",
        ),
    ],
)
async def test_c_without_a_record_names_hooks_only_when_missing(
    hooks: str | None, expected: str
) -> None:
    snap = waiting_snap(others=(replace(agent_row(7, "idle", None), agent=None), row(2)))
    sends = Sends()
    app = DeckApp(StubSource(snap), interval=3600, send=sends, hooks_status=lambda: hooks)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0].children[0])
        await pilot.press("c")
        await pilot.pause()
        assert expected in notices(app)
        assert sends.calls == []


async def test_c_skills_missing_hint_no_send() -> None:
    app, sends = await checkpoint_app(skills="Run `cardak skills install` to add them.")
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0].children[0])
        await pilot.press("c")
        await pilot.pause()
        assert "Run `cardak skills install` to add them." in notices(app)
        assert sends.calls == []


async def test_c_send_error_notified() -> None:
    from cardak.collectors.wezterm import WeztermUnavailable

    app, sends = await checkpoint_app(
        sends=Sends(WeztermUnavailable("no WezTerm GUI socket found"))
    )
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0].children[0])
        await pilot.press("c")
        await pilot.pause()
        await pilot.press("enter")
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert "Couldn't send: no WezTerm GUI socket found" in notices(app)


async def test_R_refreshes_and_r_opens_recap() -> None:
    from cardak.ui.recap import RecapScreen

    source = StubSource(SNAP)
    polls: list[int] = []
    poll = source.poll
    source.poll = lambda: polls.append(1) or poll()  # type: ignore[method-assign]
    app = DeckApp(source, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        before = len(polls)
        await pilot.press("R")
        await settle(app, pilot)
        assert len(polls) > before
        app.deck_tree.move_cursor(app.deck_tree.root.children[0])
        await pilot.press("r")
        await pilot.pause()
        assert isinstance(app.screen, RecapScreen)


async def test_r_on_other_header_says_select() -> None:
    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[2])
        await pilot.press("r")
        await pilot.pause()
        assert "Select a project or a pane." in notices(app)


async def test_c_rechecks_the_session_on_enter() -> None:
    app, sends = await checkpoint_app()
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0].children[0])
        await pilot.press("c")
        await pilot.pause()
        # while the dialog is open, Claude resumes and stops at a permission prompt
        app.source.sessions["s7"] = SessionState(  # type: ignore[attr-defined]
            "s7", pane_id=7, status="waiting", kind="permission", current_tool="Bash: rm x"
        )
        await pilot.press("enter")
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert sends.calls == []
        assert "Claude is waiting for a permission answer." in notices(app)


async def test_c_session_gone_on_enter() -> None:
    app, sends = await checkpoint_app()
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0].children[0])
        await pilot.press("c")
        await pilot.pause()
        app.source.sessions["s7"] = SessionState("s7", pane_id=7, ended_at=5.0)  # type: ignore[attr-defined]
        await pilot.press("enter")
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert sends.calls == []
        assert "That session has ended or moved; nothing sent." in notices(app)


async def test_i_enter_jumps_for_a_session_matched_by_process() -> None:
    snap = waiting_snap(agent_row(7, "waiting", "finished"))
    source = StubSource(snap)
    # joined to its pane by the claude pid, not WEZTERM_PANE: the session knows no pane
    source.sessions["s7"] = SessionState("s7", pane_id=None, status="waiting", kind="finished")
    nav = StubNavigator()
    app = DeckApp(source, navigator=nav, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0].children[0])
        await pilot.press("i")
        await pilot.pause()
        assert isinstance(app.screen, DetailScreen)
        await pilot.press("enter")
        await settle(app, pilot)
        assert nav.jumps == [7]


async def test_config_error_banner_names_the_file_once() -> None:
    broken = replace(SNAP, config_error="projects.toml line 2: Invalid value")
    app = DeckApp(StubSource(broken), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        banner = str(app.query_one("#banner", Static).render())
        assert banner == "projects.toml line 2: Invalid value"


def test_header_separator_is_a_dot() -> None:
    app = DeckApp(StubSource(SNAP), interval=3600)
    assert (
        app.format_title("cardak", "3 projects · 7 panes").plain == "cardak · 3 projects · 7 panes"
    )
    assert app.format_title("cardak", "").plain == "cardak"


async def test_poll_right_after_a_keystroke_keeps_the_best_match() -> None:
    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0])
        await pilot.pause()
        # a keystroke and a poll in the same frame (#16)
        app.find_query = "cardak"
        app._render(follow_best=True)  # noqa: SLF001
        app.apply_snapshot(replace(SNAP, config_warnings=("new poll",)))
        await pilot.pause()
        await pilot.pause()
        cursor = app.deck_tree.cursor_node
        assert cursor is not None and cursor.data is not None and cursor.data.row is not None
        assert cursor.data.row.pane_id == app._best  # noqa: SLF001


async def test_jump_from_waiting_lands_on_the_project_row() -> None:
    before = waiting_snap(agent_row(7, "waiting", "finished"), others=(row(2),))
    # seen: it left the waiting group; pane 2 now comes first, so no line number lines up
    after = waiting_snap(others=(row(2), row(3), agent_row(7, "idle")))
    nav = StubNavigator()
    app = DeckApp(StubSource(before, after), navigator=nav, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0].children[0])  # w:7
        await pilot.press("enter")
        await settle(app, pilot)
        await pilot.pause()
        assert nav.jumps == [7]
        cursor = app.deck_tree.cursor_node
        assert cursor is not None and cursor.data is not None
        assert node_id(cursor.data) == "p:7"  # not row 0 (#39)


async def test_cap_notice_rearms() -> None:
    capped = replace(SNAP, summary_capped=True, summary_limit=5.0)
    source = StubSource(capped, SNAP, capped)
    app = DeckApp(source, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        for _ in range(2):
            app.action_refresh()
            await settle(app, pilot)
        notices = [str(n.message) for n in app._notifications if "Summary limit" in str(n.message)]  # noqa: SLF001
        assert len(notices) == 2  # a new month that hits the cap again says so again (#55)


class PreviewRecorder:
    in_wezterm = True

    def __init__(self) -> None:
        self.calls: list[tuple[Path, str | None]] = []

    def preview(
        self,
        project_path: Path,
        scheme: str | None,
        background: object = None,
        position: object = None,
    ) -> bool:
        self.calls.append((project_path, scheme))
        return True


class FailingThemeSource(StubSource):
    def set_look(
        self,
        project_path: Path,
        theme: str | None,
        background: bool,
        name: str | None = None,
        position: Position | None = None,
    ) -> None:
        raise ConfigError(Path("projects.toml"), "is read-only")


async def choose_nord(app: DeckApp, pilot: Pilot[None], row: int) -> None:
    await settle(app, pilot)
    app.deck_tree.move_cursor(app.deck_tree.root.children[row])
    await pilot.press("t")
    await settle(app, pilot)
    await pilot.press(*"nord", "enter")  # by name: with or without a theme it starts elsewhere
    await settle(app, pilot)


async def test_failed_save_clears_the_preview() -> None:
    rec = PreviewRecorder()
    app = DeckApp(
        FailingThemeSource(SNAP), interval=3600, schemes=SchemeStore(THEMES), previewer=rec
    )
    async with app.run_test() as pilot:
        await choose_nord(app, pilot, 1)
        assert rec.calls[-1] == (Path("/repos/cardak"), "")  # no reload is coming to clear it


async def test_saving_the_current_scheme_clears_the_preview() -> None:
    themed = replace(
        SNAP, groups=(SNAP.groups[0], replace(SNAP.groups[1], theme="Nord"), SNAP.groups[2])
    )
    rec = PreviewRecorder()
    source = StubSource(themed)
    app = DeckApp(source, interval=3600, schemes=SchemeStore(THEMES), previewer=rec)
    async with app.run_test() as pilot:
        await choose_nord(app, pilot, 1)
        assert rec.calls[-1] == (Path("/repos/cardak"), "")  # unchanged config: no reload


async def test_deck_saves_background_off() -> None:
    themed = replace(
        SNAP, groups=(SNAP.groups[0], replace(SNAP.groups[1], theme="Nord"), SNAP.groups[2])
    )
    source = StubSource(themed)
    app = DeckApp(source, interval=3600, schemes=SchemeStore(THEMES))
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[1])
        await pilot.press("t")
        await settle(app, pilot)
        await pilot.press("tab", "space", "enter")
        await settle(app, pilot)
        assert source.looks == [(Path("/repos/cardak"), "Nord", False, "cardak")]
        assert any("background off" in str(n.message) for n in app._notifications)  # noqa: SLF001


class FakeArt:
    def __init__(self, off: str | None = None) -> None:
        self._off = off

    def off_reason(self) -> str | None:
        return self._off

    def art_file(self, project_path: Path) -> Path | None:
        return Path("/art/cardak.txt")

    def preview_image(self, project_path: Path, scheme: str | None) -> None:
        return None


async def test_picker_opens_with_the_saved_switch_and_art_path() -> None:
    source = StubSource(SNAP)
    source.backgrounds_off.add(Path("/repos/cardak"))

    app = DeckApp(source, interval=3600, schemes=SchemeStore(THEMES), backgrounds=FakeArt())
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[1])
        await pilot.press("t")
        await settle(app, pilot)
        screen = app.screen
        assert isinstance(screen, ThemePickerScreen)
        assert screen.query_one(ArtPane).on is False
        assert str(screen.query_one("#art-switch", Static).render()).startswith("[ ] show art")
        assert "/art/cardak.txt" in str(screen.query_one("#art-file", Static).render())
        assert "/cfg/projects.toml" in str(screen.query_one("#config-file", Static).render())


async def test_picker_knows_backgrounds_are_off() -> None:
    app = DeckApp(
        StubSource(SNAP),
        interval=3600,
        schemes=SchemeStore(THEMES),
        backgrounds=FakeArt("no extra"),
    )
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[1])
        await pilot.press("t")
        await settle(app, pilot)
        screen = app.screen
        assert isinstance(screen, ThemePickerScreen)
        assert not screen.query("#art-switch")
        assert str(screen.query_one("#art-off", Static).render()) == "no extra"


async def test_picker_load_regenerates() -> None:
    source = StubSource(SNAP)
    store = SchemeStore()
    app = DeckApp(source, interval=3600, schemes=store, load_schemes=lambda: THEMES)
    app.call_from_thread = lambda *a, **k: None  # type: ignore[method-assign]  # no running app
    app._schemes_for_picker()  # noqa: SLF001  # the picker's worker, before startup's load
    assert store.get() == THEMES and source.regenerated == 1  # tints get derived colors (#25)


def test_one_probe_for_startup_and_picker() -> None:
    import threading

    calls: list[int] = []

    def slow_probe() -> dict:
        calls.append(1)
        time.sleep(0.1)
        return THEMES

    app = DeckApp(StubSource(SNAP), interval=3600, schemes=SchemeStore(), load_schemes=slow_probe)
    app.call_from_thread = lambda *a, **k: None  # type: ignore[method-assign]  # no running app
    startup = threading.Thread(target=app._load_schemes)  # noqa: SLF001
    startup.start()
    time.sleep(0.02)  # the picker opens while the startup probe runs
    assert app._schemes_for_picker() == THEMES  # noqa: SLF001
    startup.join()
    assert len(calls) == 1


class Tabs:
    def __init__(self, error: Exception | None = None) -> None:
        self.calls: list[tuple[Path, int | None]] = []
        self.error = error

    def __call__(self, cwd: Path, near: int | None) -> int:
        self.calls.append((cwd, near))
        if self.error is not None:
            raise self.error
        return 50


def cleanup_app(tabs: Tabs | None = None) -> tuple[DeckApp, Tabs, Sends, StubNavigator]:
    tabs, sends, jumps = tabs or Tabs(), Sends(), StubNavigator()
    app = DeckApp(StubSource(SNAP), navigator=jumps, interval=3600, send=sends, open_tab=tabs)
    return app, tabs, sends, jumps


async def test_x_opens_a_tab_and_starts_repo_cleanup() -> None:
    from cardak.ui.confirm import ConfirmScreen

    app, tabs, sends, jumps = cleanup_app()
    async with app.run_test() as pilot:
        await settle(app, pilot)
        project = app.deck_tree.root.children[0]
        app.deck_tree.move_cursor(project)
        await pilot.press("x")
        await pilot.pause()
        assert isinstance(app.screen, ConfirmScreen)
        text = " ".join(str(s.render()) for s in app.screen.query(Static))
        group = SNAP.groups[0]
        assert (
            f"Open a new tab in {group.path or group.key} and run `claude /repo-cleanup`?" in text
        )
        assert "Enter: open" in text
        await pilot.press("enter")
        await app.workers.wait_for_complete()
        await settle(app, pilot)
        await app.workers.wait_for_complete()
        assert tabs.calls == [(group.key, group.panes[0].pane_id)]
        assert sends.calls == [(50, "claude /repo-cleanup"), (50, "\r")]
        assert jumps.jumps == [50]
        assert "Started /repo-cleanup in pane 50." in notices(app)


async def test_x_escape_opens_nothing() -> None:
    app, tabs, sends, _ = cleanup_app()
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0])
        await pilot.press("x")
        await pilot.pause()
        await pilot.press("escape")
        await settle(app, pilot)
        assert tabs.calls == [] and sends.calls == []


async def test_x_on_other_says_select() -> None:
    app, tabs, _, _ = cleanup_app()
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[2])
        await pilot.press("x")
        await pilot.pause()
        assert "Select a project or one of its panes." in notices(app)
        assert tabs.calls == []


async def test_x_spawn_error_notified() -> None:
    from cardak.collectors.wezterm import WeztermUnavailable

    app, _, sends, jumps = cleanup_app(Tabs(WeztermUnavailable("wezterm cli timed out")))
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0])
        await pilot.press("x")
        await pilot.pause()
        await pilot.press("enter")
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert "Couldn't open a tab: wezterm cli timed out" in notices(app)
        assert sends.calls == [] and jumps.jumps == []


async def test_x_on_a_pane_opens_next_to_it() -> None:
    app, tabs, _, _ = cleanup_app()
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[1].children[1])  # cardak, pane 3
        await pilot.press("x")
        await pilot.pause()
        await pilot.press("enter")
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert tabs.calls == [(Path("/repos/cardak"), 3)]


async def test_x_send_error_still_takes_you_to_the_tab() -> None:
    from cardak.collectors.wezterm import WeztermUnavailable

    sends = Sends(WeztermUnavailable("wezterm cli timed out"))
    jumps = StubNavigator()
    app = DeckApp(StubSource(SNAP), navigator=jumps, interval=3600, send=sends, open_tab=Tabs())
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[0])
        await pilot.press("x")
        await pilot.pause()
        await pilot.press("enter")
        await app.workers.wait_for_complete()
        await settle(app, pilot)
        await app.workers.wait_for_complete()
        assert "Opened pane 50 but couldn't type into it: wezterm cli timed out" in notices(app)
        assert jumps.jumps == [50]


def _top(app: DeckApp) -> str:
    return str(app.query_one("#top", Static).render())


async def test_top_bar_names_the_version_and_the_counts() -> None:
    from importlib.metadata import version

    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test(size=(120, 30)) as pilot:
        await settle(app, pilot)
        assert _top(app) == f"cardak {version('cardak')} · 2 projects · 4 panes"  # #121
        assert not app.query("Header")  # the bar replaces Textual's header on the deck


async def test_top_bar_puts_the_limits_on_the_right_and_wraps_when_narrow() -> None:
    from cardak.core.limits import LimitsView, LimitView

    view = LimitsView(LimitView(27, 2e9, "ok"), LimitView(61, 2.1e9, "ok"), 0.0)
    app = DeckApp(StubSource(SNAP, replace(SNAP, plan_limits=view)), interval=3600)
    async with app.run_test(size=(200, 30)) as pilot:
        await settle(app, pilot)
        assert "5h" not in _top(app)  # no reading yet: no limits
        app.action_refresh()
        await settle(app, pilot)
        wide = _top(app)
        assert "\n" not in wide and wide.startswith("cardak ") and wide.rstrip().endswith(")")
        assert "5h ██" in wide and "27% ·" in wide and "61% ·" in wide
        assert len(wide) == 200 - 2  # the limits pushed to the right edge, inside the padding
        await pilot.resize_terminal(90, 30)
        await settle(app, pilot)
        narrow = _top(app).split("\n")
        assert len(narrow) == 2 and narrow[0].endswith("4 panes") and narrow[1].startswith("5h ")


async def test_s_without_tools_notifies() -> None:
    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await pilot.press("s")
        await pilot.pause()
        assert any("summaries aren't available" in str(n.message) for n in app._notifications)


async def test_s_opens_summaries(tmp_path: Path) -> None:
    from cardak.core.prices import BUILTIN
    from cardak.core.source import LiveSource
    from cardak.core.summary import ProviderTools
    from cardak.ui.summaries import SummariesScreen

    source = LiveSource(tmp_path / "p.toml", env={}, keys_dir=tmp_path)
    tools = ProviderTools(
        make=lambda *_a: pytest.fail("no test was asked for"),
        list_models=lambda url: [],
        codex_version=lambda: None,
        prices=lambda: BUILTIN,
        read_key=lambda name: None,
    )
    app = DeckApp(StubSource(SNAP), interval=3600, summaries=source, providers=tools)
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(app, pilot)
        await pilot.press("s")
        await pilot.pause()
        assert isinstance(app.screen, SummariesScreen)


class PmStub:
    def __init__(self) -> None:
        self.refreshed: list[Path | None] = []
        self.observed: list[list[tuple[Path, Path | None, str]]] = []

    def board(self) -> None:
        return None

    def refresh(self, project: Path | None = None) -> None:
        self.refreshed.append(project)

    def observe(self, sessions) -> None:  # noqa: ANN001
        self.observed.append(list(sessions))


async def test_p_on_pane_row_opens_its_project() -> None:
    from cardak.ui.pm import PmScreen

    pm = PmStub()
    app = DeckApp(StubSource(SNAP), interval=3600, pm=pm)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        project = app.deck_tree.root.children[1]
        project.expand()
        await pilot.pause()
        app.deck_tree.move_cursor(project.children[0])
        await pilot.press("p")
        await pilot.pause()
        assert isinstance(app.screen, PmScreen)
        assert app.screen._project == Path("/repos/cardak")  # noqa: SLF001


async def test_P_opens_all_projects_and_p_on_other_refuses() -> None:
    from cardak.ui.pm import PmScreen

    app = DeckApp(StubSource(SNAP), interval=3600, pm=PmStub())
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[2])
        await pilot.press("p")
        await pilot.pause()
        assert "Select a project or one of its panes." in notices(app)
        await pilot.press("P")
        await pilot.pause()
        assert isinstance(app.screen, PmScreen) and app.screen._project is None  # noqa: SLF001


async def test_R_in_deck_polls_and_refreshes_pm() -> None:
    pm = PmStub()
    source = StubSource(SNAP)
    app = DeckApp(source, interval=3600, pm=pm)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await pilot.press("R")
        await settle(app, pilot)
        assert pm.refreshed == [None]


async def test_no_pm_notifies() -> None:
    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await pilot.press("P")
        await pilot.pause()
        assert "The PM view isn't available in this deck." in notices(app)


async def test_snapshot_feeds_pm_the_claude_sessions() -> None:
    claude = replace(agent_row(7, "working"), cwd=Path("/repos/webshop/wt"))
    snap = DeckSnapshot(
        groups=(group("config", "webshop", Path("/repos/webshop"), claude, row(8)),)
    )
    pm = PmStub()
    app = DeckApp(StubSource(snap), interval=3600, pm=pm)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        assert pm.observed[-1] == [(Path("/repos/webshop"), Path("/repos/webshop/wt"), "working")]


async def test_picker_lists_schemes_when_the_refresh_after_the_probe_fails() -> None:
    # #111: the probe worked, so a theme-file or refresh failure after it isn't "couldn't list"
    class Broken(StubSource):
        def regenerate(self) -> None:
            raise RuntimeError("theme files")

    store = SchemeStore()
    app = DeckApp(Broken(SNAP), interval=3600, schemes=store, load_schemes=lambda: THEMES)
    app.call_from_thread = lambda *a, **k: None  # type: ignore[method-assign]  # no running app
    assert app._schemes_for_picker() == THEMES  # noqa: SLF001
    assert store.get() == THEMES


def work_board(path: str) -> Board:
    from cardak.core.pm import Band, Card, Done

    todo = (Card("issue", 120, "Issue to PR", (), 0.0, "https://github.com/o/r/issues/120"),)
    return Board((Band("cardak", path, "o/r", todo, (), Done((), None), None, None),), 0.0)


class BoardPm(PmStub):
    def __init__(self, board: Board) -> None:
        super().__init__()
        self.current: Board | None = board

    def board(self) -> Board | None:  # type: ignore[override]
        return self.current


async def test_w_in_the_pm_view_opens_a_tab_and_starts_issue_to_pr() -> None:
    from cardak.ui.confirm import ConfirmScreen
    from cardak.ui.pm import PmScreen

    tabs, sends, jumps = Tabs(), Sends(), StubNavigator()
    source = StubSource(SNAP)
    source.issue_template = "/work-on {number}"
    pm = BoardPm(work_board("/repos/cardak"))
    app = DeckApp(source, navigator=jumps, interval=3600, send=sends, open_tab=tabs, pm=pm)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await pilot.press("P")
        await pilot.pause(0.3)
        assert isinstance(app.screen, PmScreen)
        await pilot.press("w")
        await pilot.pause()
        assert isinstance(app.screen, ConfirmScreen)
        text = " ".join(str(s.render()) for s in app.screen.query(Static))
        assert "Open a new tab in /repos/cardak and run `claude '/work-on 120'`?" in text
        await pilot.press("enter")
        await app.workers.wait_for_complete()
        await settle(app, pilot)
        await app.workers.wait_for_complete()
        assert tabs.calls == [(Path("/repos/cardak"), 2)]
        assert sends.calls == [(50, "claude '/work-on 120'"), (50, "\r")]
        assert jumps.jumps == [50]
        assert "Started work on #120 in pane 50." in notices(app)
        assert isinstance(app.screen, PmScreen)  # back where you pressed it


async def test_w_for_a_project_without_panes_opens_in_the_decks_window() -> None:
    tabs = Tabs()
    pm = BoardPm(work_board("/repos/elsewhere"))
    app = DeckApp(StubSource(SNAP), interval=3600, send=Sends(), open_tab=tabs, pm=pm)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await pilot.press("P")
        await pilot.pause(0.3)
        await pilot.press("w")
        await pilot.pause()
        await pilot.press("enter")
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert tabs.calls == [(Path("/repos/elsewhere"), None)]


WIDE = (180, 30)


def wide_snap() -> DeckSnapshot:
    m = MachineSample(32 * GIB, 10 * GIB, 0, 0, 38.0, 16)
    snap = waiting_snap(agent_row(7, "waiting", "finished"), others=(row(2),))
    return replace(snap, machine_view=MachineView(m, None, "▄", "▂"), machine=m)


def side_ids(app: DeckApp) -> list[str | None]:
    return [node_id(n.data) for n in app.waiting_tree.root.children]


async def test_wide_moves_waiting_to_the_side_pane() -> None:
    app = DeckApp(StubSource(wide_snap()), interval=3600)
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        assert app.query_one("#side").display
        kinds = [n.data.group.kind for n in app.deck_tree.root.children if n.data]
        assert "waiting" not in kinds
        assert not any(n.data and n.data.role == "reason" for n in all_nodes(app))
        assert side_ids(app) == ["w:7", "r:7"]
        side_lines = [str(n.label) for n in app.waiting_tree.root.children]
        assert side_lines[0].startswith("● webshop · claude")
        assert side_lines[1].strip() == "Turn finished: Merge them?"
        assert not app.query_one("#machine").display
        machine = str(app.query_one("#side-machine", Static).render()).splitlines()
        assert machine[0] == "Machine" and "RAM 22.0 / 32.0G (69%)" in machine
        assert sum(set(line) == {"⠀"} for line in machine) == 6  # two plots, nothing recorded yet
        assert any(line.startswith("webshop") for line in machine)  # its biggest projects
        assert all(len(line) <= 39 for line in machine)  # nothing wraps in the pane (#185)


async def test_machine_section_takes_at_most_half_the_side_pane() -> None:
    waits = [agent_row(7 + i, "waiting", "finished") for i in range(8)]
    snap = replace(waiting_snap(*waits, others=(row(2),)), machine_view=wide_snap().machine_view)
    app = DeckApp(StubSource(snap), interval=3600)
    async with app.run_test(size=(180, 20)) as pilot:
        await settle(app, pilot)
        side, machine = app.query_one("#side"), app.query_one("#side-machine")
        assert machine.size.height and machine.outer_size.height <= side.size.height // 2
        assert app.waiting_tree.size.height >= side.size.height // 2 - 1  # under the title
        tall = machine.outer_size.height
        await pilot.resize_terminal(180, 44)
        await settle(app, pilot)
        assert machine.outer_size.height > tall  # the plots and the projects are back
        await pilot.resize_terminal(100, 44)
        await settle(app, pilot)
        assert not machine.display
        assert "RAM 22.0 / 32.0G" in str(app.query_one("#machine", Static).render())


async def test_narrow_keeps_one_tree() -> None:
    app = DeckApp(StubSource(wide_snap()), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        assert not app.query_one("#side").display
        assert str(app.deck_tree.root.children[0].label).rstrip() == WAITING_NAME
        assert any(n.data and n.data.role == "reason" for n in all_nodes(app))
        assert app.query_one("#machine").display


async def test_columns_line_up() -> None:
    app = DeckApp(StubSource(wide_snap()), interval=3600)
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        tree = app.deck_tree
        for width in (180, 130, 100):  # a resize refits every line (100: the narrow mode)
            await pilot.resize_terminal(width, 30)
            await settle(app, pilot)
            heading = str(app.query_one("#heading", Static).render())
            cpu_end = heading.rindex("CPU") + 3  # every row's CPU value ends under it
            ram_end = heading.rindex("RAM") + 3  # and its RAM size (and share) under RAM
            texts = [tree.render_line(y).text for y in range(len(all_nodes(app)))]
            rows = [t for t in texts if "%" in t]
            assert len(rows) >= 2, (width, texts)
            for text in rows:
                assert text[cpu_end - 1] == "%" and text[cpu_end] == " ", (width, text)
                assert text[ram_end - 1] in "M%)" and text[ram_end] == " ", (width, text)


async def test_tab_moves_to_the_pane_and_keys_act_there() -> None:
    nav = StubNavigator()
    snap = wide_snap()
    source = StubSource(snap)
    source.sessions["s7"] = SessionState("s7", pane_id=7, status="waiting", kind="finished")  # type: ignore[arg-type]
    app = DeckApp(source, navigator=nav, interval=3600)
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        await pilot.press("tab")
        await pilot.pause()
        assert app.waiting_tree.has_focus
        await pilot.press("enter")
        await settle(app, pilot)
        assert nav.jumps == [7]
        await pilot.press("down", "i")  # on the reason line: still that wait
        await settle(app, pilot)
        assert isinstance(app.screen, DetailScreen)
        await pilot.press("escape")
        await pilot.press("shift+tab")
        await pilot.pause()
        assert app.deck_tree.has_focus


async def test_c_from_the_pane_checkpoints_the_wait() -> None:
    from cardak.ui.confirm import ConfirmScreen

    source = StubSource(wide_snap())
    source.sessions["s7"] = SessionState("s7", pane_id=7, status="waiting", kind="finished")  # type: ignore[arg-type]
    app = DeckApp(source, interval=3600, send=Sends(), skills_status=lambda: None)
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        app.waiting_tree.focus()
        await pilot.pause()
        await pilot.press("c")
        await pilot.pause()
        assert isinstance(app.screen, ConfirmScreen)
        assert "pane 7" in " ".join(str(s.render()) for s in app.screen.query(Static))


async def test_w_wide_shows_waiting_projects() -> None:
    app = DeckApp(StubSource(wide_snap()), interval=3600)
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        await pilot.press("w")
        await settle(app, pilot)
        assert [node_id(n.data) for n in all_nodes(app)] == ["g:config:/repos/webshop", "p:7"]
        assert side_ids(app) == ["w:7", "r:7"]


async def test_wide_with_nothing_waiting() -> None:
    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        assert [str(n.label).strip() for n in app.waiting_tree.root.children] == [
            "Nothing waiting on you"
        ]
        await pilot.press("w")
        await settle(app, pilot)
        assert [str(n.label) for n in app.deck_tree.root.children] == [str(nothing_waiting_label())]


async def test_wide_error_snapshot() -> None:
    app = DeckApp(StubSource(DeckSnapshot(error="no WezTerm GUI socket found")), interval=3600)
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        assert "WezTerm not reachable" in str(app.deck_tree.root.children[0].label)
        assert len(app.waiting_tree.root.children) == 0  # it can't know what waits
        assert str(app.query_one("#heading", Static).render()).strip() == ""


async def test_resize_moves_between_modes_keeping_the_wait() -> None:
    app = DeckApp(StubSource(wide_snap()), interval=3600)
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        app.waiting_tree.focus()
        app.waiting_tree.move_cursor(app.waiting_tree.root.children[1])  # the reason line
        await pilot.pause()
        await pilot.resize_terminal(90, 30)
        await settle(app, pilot)
        assert app.deck_tree.has_focus and not app.query_one("#side").display
        cursor = app.deck_tree.cursor_node
        assert cursor is not None and node_id(cursor.data) == "w:7"
        await pilot.resize_terminal(*WIDE)
        await settle(app, pilot)
        cursor = app.deck_tree.cursor_node
        assert app.deck_tree.has_focus and cursor is not None and node_id(cursor.data) == "p:7"


async def test_find_with_w_in_the_wide_mode_counts_only_what_shows() -> None:
    nav = StubNavigator()
    app = DeckApp(StubSource(wide_snap()), navigator=nav, interval=3600)
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        await pilot.press("w", "slash", "z", "s", "h")
        await settle(app, pilot)
        assert 'match "zsh"' in app.sub_title and app.sub_title.startswith("0 of")
        await pilot.press("enter")
        await settle(app, pilot)
        assert nav.jumps == []  # pane 2 isn't shown with `w` on


async def test_to_wide_with_the_waits_project_folded_lands_on_the_project() -> None:
    snap = wide_snap()
    first = group("config", "aaa", Path("/repos/aaa"), row(5))
    snap = replace(snap, groups=(snap.groups[0], first, *snap.groups[1:]))
    app = DeckApp(StubSource(snap), interval=3600)
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(app, pilot)
        webshop = next(n for n in app.deck_tree.root.children if "webshop" in str(n.label))
        webshop.collapse()
        app.deck_tree.move_cursor(app.deck_tree.root.children[0].children[0])  # w:7
        await pilot.pause()
        await pilot.resize_terminal(*WIDE)
        await settle(app, pilot)
        cursor = app.deck_tree.cursor_node
        assert cursor is not None and node_id(cursor.data) == "g:config:/repos/webshop"


async def test_the_pane_wraps_a_long_reason_and_keeps_the_age() -> None:
    long = replace(
        agent_row(7, "waiting", "finished"),
        agent=replace(
            agent_row(7, "waiting", "finished").agent,  # type: ignore[arg-type]
            reason="word " * 40,
            project="a-really-long-project-name-for-the-pane",
        ),
    )
    snap = waiting_snap(long, others=(row(2),))
    app = DeckApp(StubSource(snap), interval=3600)
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        lines = [str(n.label).rstrip() for n in app.waiting_tree.root.children]
        assert re.fullmatch(r"<1m|\d+[mhd]", lines[0].split()[-1])  # the age stays
        assert "…" in lines[0]  # the project name gives way, not the age
        reasons = [n for n in app.waiting_tree.root.children if n.data and n.data.role == "reason"]
        assert len(reasons) == 3  # wrapped, at most three lines
        assert all(node_id(n.data) == "r:7" for n in reasons)


async def test_footer_lists_n_on_the_deck_only() -> None:
    def shown(app: DeckApp) -> dict[str, str]:
        return {
            key: active.binding.description
            for key, active in app.screen.active_bindings.items()
            if active.binding.show and active.enabled
        }

    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        assert shown(app)["n"] == "New issue"
        app.push_screen(AddProjectScreen(Path("/repos/x"), "x"))
        await pilot.pause()
        assert "n" not in shown(app)


async def test_n_on_a_pane_row_opens_a_new_issue_for_its_project() -> None:
    opened: list[str] = []
    pm = BoardPm(work_board("/repos/cardak"))
    app = DeckApp(StubSource(SNAP), interval=3600, pm=pm, browse=opened.append)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        project = app.deck_tree.root.children[1]
        project.expand()
        await pilot.pause()
        app.deck_tree.move_cursor(project.children[0])
        await pilot.press("n")
        await pilot.pause()
        assert opened == ["https://github.com/o/r/issues/new"]


async def test_n_refuses_other_unlisted_projects_and_a_missing_pm() -> None:
    opened: list[str] = []
    pm = BoardPm(work_board("/repos/cardak"))
    app = DeckApp(StubSource(SNAP), interval=3600, pm=pm, browse=opened.append)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(app.deck_tree.root.children[2])  # Other
        await pilot.press("n")
        app.deck_tree.move_cursor(app.deck_tree.root.children[0])  # webshop: not on the board
        await pilot.press("n")
        pm.current = None  # the PM view hasn't built its board yet
        await pilot.press("n")
        await pilot.pause()
        assert opened == []
        assert notices(app) == [
            "Select a project or one of its panes.",
            "/repos/webshop isn't in projects.toml: press a on it in the deck to add it, "
            "then it shows here.",
            "The PM view hasn't read its projects yet: try again in a moment.",
        ]
    plain = DeckApp(StubSource(SNAP), interval=3600, browse=opened.append)
    async with plain.run_test() as pilot:
        await settle(plain, pilot)
        await pilot.press("n")
        await pilot.pause()
        assert notices(plain) == ["The PM view isn't available in this deck."]


BLOG = group("config", "blog", Path("/repos/blog"))
API = group("config", "api", Path("/repos/api"))
WITH_INACTIVE = replace(SNAP, inactive=(BLOG, API))
NO_TABS = object()


def inactive_app(
    *snaps: DeckSnapshot, open_tab: object = None
) -> tuple[DeckApp, Tabs, Sends, StubNavigator]:
    tabs, sends, jumps = Tabs(), Sends(), StubNavigator()
    opener = None if open_tab is NO_TABS else open_tab or tabs
    source = StubSource(*(snaps or (WITH_INACTIVE,)))
    app = DeckApp(
        source,
        navigator=jumps,
        interval=3600,
        send=sends,
        open_tab=opener,  # type: ignore[arg-type]
    )
    return app, tabs, sends, jumps


def inactive_node(app: DeckApp, index: int | None = None) -> TreeNode[Node]:
    heading = app.deck_tree.root.children[3]
    return heading if index is None else heading.children[index]


async def test_inactive_projects_are_listed_below_other() -> None:
    app, *_ = inactive_app()
    async with app.run_test() as pilot:
        await settle(app, pilot)
        assert [label.split()[0] for label in labels(app)] == [
            "webshop", "cardak", "Other", "Inactive",
        ]  # fmt: skip
        heading = inactive_node(app)
        assert str(heading.label).split() == ["Inactive", "2"]
        assert [str(n.label).split() for n in heading.children] == [
            ["blog", "/repos/blog"],
            ["api", "/repos/api"],
        ]
        assert app.sub_title == "2 projects · 4 panes"  # the counts are of what runs


async def test_no_inactive_heading_without_inactive_projects() -> None:
    app, *_ = inactive_app(SNAP)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        assert len(labels(app)) == 3


async def test_the_inactive_heading_stays_folded_and_left_lands_on_it() -> None:
    app, tabs, _, _ = inactive_app(WITH_INACTIVE, WITH_INACTIVE)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        heading = inactive_node(app)
        app.deck_tree.move_cursor(heading.children[1])
        await pilot.press("left")
        await pilot.pause()
        assert app.deck_tree.cursor_node is heading and not heading.is_expanded
        await pilot.press("enter")  # the heading is no project: Enter opens nothing
        await pilot.pause()
        assert len(app.screen_stack) == 1 and tabs.calls == []
        app.action_refresh()
        await settle(app, pilot)
        assert not inactive_node(app).is_expanded
        cursor = app.deck_tree.cursor_node
        assert cursor is not None and node_id(cursor.data) == "g:inactive:None"


async def test_enter_on_an_inactive_project_asks_then_opens_a_shell_tab() -> None:
    from cardak.ui.confirm import ConfirmScreen

    app, tabs, sends, jumps = inactive_app()
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(inactive_node(app, 0))
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, ConfirmScreen)
        text = " ".join(str(s.render()) for s in app.screen.query(Static))
        assert "Open a new tab in /repos/blog?" in text and "Nothing is typed" in text
        await pilot.press("enter")
        await app.workers.wait_for_complete()
        await settle(app, pilot)
        assert tabs.calls == [(Path("/repos/blog"), None)]
        assert sends.calls == []
        assert jumps.jumps == [50]


async def test_enter_on_an_inactive_project_and_escape_opens_nothing() -> None:
    app, tabs, _, jumps = inactive_app()
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(inactive_node(app, 0))
        await pilot.press("enter")
        await pilot.pause()
        await pilot.press("escape")
        await settle(app, pilot)
        assert tabs.calls == [] and jumps.jumps == []


async def test_a_tab_that_cannot_open_for_an_inactive_project_is_a_notice() -> None:
    from cardak.collectors.wezterm import WeztermUnavailable

    app, _, _, jumps = inactive_app(open_tab=Tabs(WeztermUnavailable("wezterm cli timed out")))
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(inactive_node(app, 0))
        await pilot.press("enter")
        await pilot.pause()
        await pilot.press("enter")
        await app.workers.wait_for_complete()
        await settle(app, pilot)
        assert "Couldn't open a tab: wezterm cli timed out" in notices(app)
        assert jumps.jumps == []


async def test_enter_on_an_inactive_project_in_a_deck_without_tabs_says_so() -> None:
    app, *_ = inactive_app(open_tab=NO_TABS)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(inactive_node(app, 0))
        await pilot.press("enter")
        await pilot.pause()
        assert len(app.screen_stack) == 1
        assert "This deck can't open tabs." in notices(app)


async def test_x_on_an_inactive_project_opens_its_tab_in_the_decks_window() -> None:
    app, tabs, sends, _ = inactive_app()
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(inactive_node(app, 1))
        await pilot.press("x")
        await pilot.pause()
        await pilot.press("enter")
        await app.workers.wait_for_complete()
        await settle(app, pilot)
        await app.workers.wait_for_complete()
        assert tabs.calls == [(Path("/repos/api"), None)]
        assert sends.calls == [(50, "claude /repo-cleanup"), (50, "\r")]


async def test_t_on_an_inactive_project_opens_the_theme_dialog() -> None:
    app, *_ = inactive_app()
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(inactive_node(app, 0))
        await pilot.press("t")
        await pilot.pause()
        assert isinstance(app.screen, ThemePickerScreen)


async def test_project_keys_refuse_the_inactive_heading() -> None:
    app, tabs, _, _ = inactive_app()
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(inactive_node(app))
        await pilot.press("x")
        await pilot.press("t")
        await pilot.pause()
        assert len(app.screen_stack) == 1 and tabs.calls == []
        assert "Select a project or one of its panes." in notices(app)
        assert "Select a project or a repo to theme." in notices(app)


async def test_find_keeps_a_matching_inactive_project() -> None:
    app, *_ = inactive_app()
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await open_find(app, pilot, "b", "l", "o", "g")
        await pilot.pause()
        assert [label.split()[0] for label in labels(app)] == ["Inactive"]
        found = app.deck_tree.root.children[0].children
        assert [str(n.label).split()[0] for n in found] == ["blog"]
        assert app.sub_title == '0 of 4 panes and 1 inactive match "blog"'


async def test_the_cursor_stays_on_a_project_as_it_turns_active_and_back() -> None:
    active = replace(SNAP, groups=(*SNAP.groups, replace(BLOG, panes=(row(9),))), inactive=(API,))
    app, *_ = inactive_app(WITH_INACTIVE, active, WITH_INACTIVE)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        app.deck_tree.move_cursor(inactive_node(app, 0))
        for role in ("group", "inactive"):
            app.action_refresh()
            await settle(app, pilot)
            # the project's line number changes here, and the move to it is queued behind the
            # rebuild's refresh (`_move_cursor`): a refresh later than the tree itself
            await pilot.pause()
            await pilot.pause()
            cursor = app.deck_tree.cursor_node
            assert cursor is not None and cursor.data is not None
            assert node_id(cursor.data) == "g:config:/repos/blog" and cursor.data.role == role


async def test_inactive_projects_in_the_wide_deck() -> None:
    app, tabs, _, _ = inactive_app()
    async with app.run_test(size=(140, 40)) as pilot:
        await settle(app, pilot)
        assert app.wide
        assert [str(n.label).split()[0] for n in inactive_node(app).children] == ["blog", "api"]
        app.deck_tree.move_cursor(inactive_node(app, 1))
        await pilot.press("enter")
        await pilot.pause()
        await pilot.press("enter")
        await app.workers.wait_for_complete()
        await settle(app, pilot)
        assert tabs.calls == [(Path("/repos/api"), None)]


async def test_w_hides_the_inactive_projects() -> None:
    app, *_ = inactive_app()
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await pilot.press("w")
        await pilot.pause()
        assert labels(app) == [str(nothing_waiting_label())]


QR_URL = "http://192.168.1.20:8765/#k=" + "k" * 43


async def test_m_opens_the_qr_dialog() -> None:
    from cardak.ui.qr import Link, QrScreen

    app = DeckApp(StubSource(SNAP), interval=3600, web_link=lambda: Link(QR_URL))
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(app, pilot)
        await pilot.press("m")
        await settle(app, pilot)
        assert isinstance(app.screen, QrScreen)
        assert str(app.screen.query_one("#qr-link", Static).render()) == QR_URL


async def test_m_asks_for_the_link_each_time() -> None:
    from cardak.ui.qr import Link

    asked: list[int] = []

    def link() -> Link:
        asked.append(1)
        return Link(QR_URL + str(len(asked)))

    app = DeckApp(StubSource(SNAP), interval=3600, web_link=link)
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(app, pilot)
        await pilot.press("m", "escape", "m")
        await settle(app, pilot)
        assert len(asked) == 2
        assert str(app.screen.query_one("#qr-link", Static).render()) == QR_URL + "2"


async def test_m_twice_closes() -> None:
    from cardak.ui.qr import Link, QrScreen

    app = DeckApp(StubSource(SNAP), interval=3600, web_link=lambda: Link(QR_URL))
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(app, pilot)
        depth = len(app.screen_stack)
        await pilot.press("m", "m")
        await settle(app, pilot)
        assert not isinstance(app.screen, QrScreen)
        assert len(app.screen_stack) == depth


async def test_m_without_a_link_source_does_nothing() -> None:
    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(app, pilot)
        depth = len(app.screen_stack)
        await pilot.press("m")
        await settle(app, pilot)
        assert len(app.screen_stack) == depth


async def test_m_is_in_the_footer() -> None:
    app = DeckApp(StubSource(SNAP), interval=3600)
    async with app.run_test(size=(200, 40)) as pilot:
        await settle(app, pilot)
        assert ("m", "Mobile") in [
            (key.key, key.description) for key in app.screen.query(FooterKey) if key.display
        ]


async def test_shift_m_mutes_and_unmutes() -> None:
    from importlib.metadata import version

    source = StubSource(SNAP)
    app = DeckApp(source, interval=3600)
    async with app.run_test(size=(120, 30)) as pilot:
        await settle(app, pilot)
        await pilot.press("M")
        await app.workers.wait_for_complete()
        await settle(app, pilot)
        assert source.mutes == [True]
        assert "Sounds muted" in notices(app)
        assert _top(app) == f"cardak {version('cardak')} · 2 projects · 4 panes · muted"
        await pilot.press("M")
        await app.workers.wait_for_complete()
        await settle(app, pilot)
        assert source.mutes == [True, False]
        assert "Sounds on" in notices(app)
        assert "muted" not in _top(app)


async def test_mute_follows_the_config_not_the_last_snapshot() -> None:
    # #195: a snapshot from a failed poll knows nothing of the mute; the source decides
    source = StubSource(SNAP)
    source.mutes.append(True)
    app = DeckApp(source, interval=3600)
    async with app.run_test(size=(120, 30)) as pilot:
        await settle(app, pilot)
        app.raw = replace(SNAP, error="poll failed")
        await pilot.press("M")
        await pilot.pause()
        assert source.mutes == [True, False]
        assert "Sounds on" in notices(app)


async def test_mute_needs_a_readable_config() -> None:
    source = StubSource(SNAP, can_add=False)
    app = DeckApp(source, interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await pilot.press("M")
        await pilot.pause()
        assert source.mutes == []
        assert "Fix projects.toml before muting." in notices(app)


async def test_a_poll_from_before_the_mute_does_not_undo_its_label() -> None:
    # #195 review: a snapshot built before M landed after it and took "muted" off the top bar
    source = StubSource(SNAP)
    app = DeckApp(source, interval=3600)
    async with app.run_test(size=(120, 30)) as pilot:
        await settle(app, pilot)
        await pilot.press("M")
        await pilot.pause()
        app.apply_snapshot(replace(SNAP, n_panes=5))  # built before the toggle: not muted
        await pilot.pause()
        assert _top(app).endswith("5 panes · muted")


async def test_mute_reports_a_config_that_broke_since_the_last_poll() -> None:
    class Failing(StubSource):
        def toggle_muted(self) -> bool:
            raise ConfigError(Path("projects.toml"), "[notify] is written with dotted keys")

    app = DeckApp(Failing(SNAP), interval=3600)
    async with app.run_test() as pilot:
        await settle(app, pilot)
        await pilot.press("M")
        await pilot.pause()
        assert any("dotted keys" in n for n in notices(app))
        assert "muted" not in _top(app)
