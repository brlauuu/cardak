"""The deck: a live tree of WezTerm panes grouped by project."""

import threading
import time
import webbrowser
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal, Protocol

from rich.console import Console
from rich.text import Text
from textual import events, on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.markup import escape
from textual.screen import ModalScreen
from textual.widgets import Input, Label, Static, Tree
from textual.widgets.tree import TreeNode
from textual.worker import Worker

from cardak.core import checkpoint, cleanup, recap, work
from cardak.core.agents import SessionState
from cardak.core.checkpoint import PROJECT_KINDS
from cardak.core.config import ConfigError, Position, spot_name
from cardak.core.eventlog import sentences
from cardak.core.filter import filter_snapshot, waiting_only, waiting_projects
from cardak.core.navigate import JumpResult
from cardak.core.pm import Band, Card
from cardak.core.snapshot import (
    INACTIVE,
    WAITING_NAME,
    DeckSnapshot,
    DockerLine,
    Group,
    PaneRow,
)
from cardak.core.store import DayPeak, ResourceEvent, StoreError
from cardak.core.summary import ProviderTools, SummaryInfo
from cardak.core.themes import Scheme, SchemeStore
from cardak.shared.meta import version
from cardak.ui.confirm import ConfirmScreen
from cardak.ui.detail import DetailScreen
from cardak.ui.events import EventLogScreen
from cardak.ui.footer import WrappingFooter
from cardak.ui.history import HistoryScreen
from cardak.ui.machine_pane import MachinePane, SidePane
from cardak.ui.pm import NOT_LISTED, NOT_READ, PmScreen, PmView, open_new_issue
from cardak.ui.qr import Link, QrScreen
from cardak.ui.recap import RecapScreen
from cardak.ui.summaries import SummariesScreen, SummaryControl
from cardak.ui.theme_picker import Backgrounds, ThemeChoice, ThemePickerScreen, ThemePreviewer
from cardak.ui.topbar import TopBar
from cardak.ui.widgets import (
    Row,
    docker_row,
    fit_line,
    fmt_usd,
    group_row,
    heading,
    inactive_heading,
    inactive_row,
    internal_label,
    limits_label,
    machine_label,
    mcp_row,
    no_match_label,
    nothing_waiting_label,
    outside_row,
    pane_row,
    reason_label,
    unreachable_label,
    waiting_head,
    waiting_label,
    waiting_reason,
)

LOG_DAYS = 30
SENT_WITH_IT = "Anything already typed in that pane's input is sent with it."
CLEANUP_NOTE = "Claude starts in that tab as if you typed it; the tab stays open after it exits."
SHELL_NOTE = "A plain shell in that folder. Nothing is typed into it."
NO_PM = "The PM view isn't available in this deck."
WIDE_AT = 120  # the deck's width from which "Waiting on you" gets a pane of its own (#122)
SIDE_WIDTH = 42
GUTTER = 2  # each tree keeps room for its scrollbar, so a line's width doesn't jump
GROUP_INDENT, LEAF_INDENT = 2, 4  # cells before a label: the fold arrow; the guides
NOTHING_WAITING = "Nothing waiting on you"
SIDE_LINE = SIDE_WIDTH - 1 - GUTTER  # a pane line: its border, then the scrollbar's room
REASON_LINES = 3
_WRAP = Console(width=SIDE_LINE)  # only to wrap the pane's reasons; never prints


@dataclass(frozen=True)
class Node:
    """What a tree line shows: a group, a pane in it, or a line under one of them."""

    group: Group
    row: PaneRow | None = None
    # "inactive": a configured project with nothing open, a line under the Inactive heading
    role: Literal["group", "pane", "reason", "mcp", "docker", "outside", "inactive"] = "group"
    line: DockerLine | None = None


NodeData = Node


class DeckSource(Protocol):
    @property
    def can_add(self) -> bool: ...

    def poll(self) -> DeckSnapshot: ...

    def add_project(self, name: str, path: Path) -> None: ...

    def toggle_muted(self) -> bool: ...

    def set_look(
        self,
        project_path: Path,
        theme: str | None,
        background: bool,
        name: str | None = None,
        position: Position | None = None,
    ) -> None: ...

    @property
    def config_file(self) -> Path: ...

    def inherited_theme(self, project_path: Path) -> tuple[str | None, str] | None: ...

    def background_on(self, project_path: Path) -> bool: ...

    def background_position(self, project_path: Path) -> Position: ...

    def issue_command(self) -> str: ...

    def regenerate(self) -> None: ...

    def mark_seen_pane(self, pane_id: int) -> None: ...

    def session(self, session_id: str) -> SessionState | None: ...

    def summary_info(self, state: SessionState) -> SummaryInfo | None: ...


class ResourceLog(Protocol):
    """What the deck reads from cardak.db for the event log, the crash banner and history."""

    def resource_events_since(self, ts: float) -> list[ResourceEvent]: ...

    def latest_crash(self, since: float) -> ResourceEvent | None: ...

    def dismiss_report(self, ts: float) -> None: ...

    def history_days(self, since: float) -> list[DayPeak]: ...

    def history_medians(self, since: float) -> dict[str, tuple[float, float]]: ...

    def history_hours(self, subject: str, since: float) -> list[tuple[int, int, float]]: ...

    def alert_counts(self, since: float) -> dict[str, int]: ...


class Jumper(Protocol):
    def jump(self, pane_id: int) -> JumpResult: ...


def node_id(data: NodeData | None) -> str | None:
    if data is None:
        return None
    group = f"{data.group.kind}:{data.group.key}"
    if data.role == "docker" and data.line is not None:
        # the builds line's label counts panes, so it is named by its kind (#107)
        line = "build" if data.line.kind == "build" else data.line.label
        return f"d:{group}:{line}"
    if data.role == "outside":
        return f"o:{group}"
    if data.row is None:
        return f"g:{group}"
    if data.role == "reason":
        return f"r:{data.row.pane_id}"
    if data.role == "mcp":
        return f"m:{data.row.pane_id}"
    # the same pane can be listed twice: under "Waiting on you" and in its project
    return f"{'w' if data.group.kind == 'waiting' else 'p'}:{data.row.pane_id}"


def _where_it_was(nodes: dict[str, TreeNode[NodeData]], selected: str) -> TreeNode[NodeData] | None:
    if selected not in nodes and selected[:2] in ("w:", "r:"):
        selected = "p:" + selected[2:]  # it left "Waiting on you": its row in the project (#39)
    node = nodes.get(selected)
    parent = node.parent if node is not None else None
    if parent is not None and parent.data is not None and not parent.is_expanded:
        return parent  # a line in a folded project has no line of its own: land on the project
    return node


def _cursor_target(
    nodes: dict[str, TreeNode[NodeData]], selected: str | None, focus_pane: int | None
) -> TreeNode[NodeData] | None:
    """Where the cursor goes after a rebuild: the best match while searching, else where it was."""
    if focus_pane is None:
        return _where_it_was(nodes, selected) if selected else None
    leaf = next(
        (n for n in nodes.values() if n.data and n.data.row and n.data.row.pane_id == focus_pane),
        None,
    )
    if leaf is None or leaf.parent is None or leaf.parent.is_expanded:
        return leaf
    return leaf.parent  # a leaf in a collapsed group has no line; land on its group


class AddProjectScreen(ModalScreen[str | None]):
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, path: Path, default_name: str) -> None:
        super().__init__()
        self._path = path
        self._default_name = default_name

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label(f"Add {escape(str(self._path))} as a project. Name:")
            yield Input(value=self._default_name, id="name")

    @on(Input.Submitted)
    def _submit(self, event: Input.Submitted) -> None:
        self.dismiss(event.value.strip() or None)

    def action_cancel(self) -> None:
        self.dismiss(None)


def _leaves(
    group: Group, now: float, total: int | None, reasons: bool = True
) -> list[tuple[Row, Node]]:
    """A group's lines: one per pane, plus a reason line under each waiting pane in a project
    (not when the side pane shows the reasons, #122).

    `total` is the machine's RAM, for each line's share of it (None: no machine sample).
    """
    if group.kind == "waiting":
        return [
            ((waiting_label(row, now), Text()), Node(group, row, "pane")) for row in group.panes
        ]
    lines: list[tuple[Row, Node]] = []
    for row in group.panes:
        lines.append((pane_row(row, now, total), Node(group, row, "pane")))
        if row.mcp_rss > 0:
            lines.append((mcp_row(row, total), Node(group, row, "mcp")))
        if reasons and row.agent and row.agent.status == "waiting":
            lines.append(((reason_label(row), Text()), Node(group, row, "reason")))
    return lines + _resource_lines(group, total)


def first_session(group: Group) -> PaneRow | None:
    """Where Enter on a project goes: its first Claude pane, else its first pane (#123)."""
    return next((r for r in group.panes if r.is_claude), group.panes[0] if group.panes else None)


def _resource_lines(group: Group, total: int | None) -> list[tuple[Row, Node]]:
    """Docker work and, under Other, what runs outside WezTerm."""
    lines = [(docker_row(d, total), Node(group, role="docker", line=d)) for d in group.docker]
    if group.outside_rss is not None:
        lines.append((outside_row(group, total), Node(group, role="outside")))
    return lines


def _wrapped(row: PaneRow) -> list[Text]:
    """A wait's reason under it in the side pane, two cells in, on up to REASON_LINES lines."""
    lines = list(waiting_reason(row).wrap(_WRAP, SIDE_LINE - 2))
    if len(lines) > REASON_LINES:
        last = lines[REASON_LINES - 1]
        last.truncate(SIDE_LINE - 3, overflow="ellipsis")
        lines = [*lines[: REASON_LINES - 1], last.append("…")]
    return [Text("  ").append_text(line) for line in lines]


def _wait_lines(waits: Group, now: float) -> list[tuple[Text, Node]]:
    """The side pane's lines: each wait, then its reason's lines, all carrying that wait."""
    return [
        line
        for row in waits.panes
        for line in [
            (waiting_head(row, now, SIDE_LINE), Node(waits, row, "pane")),
            *((text, Node(waits, row, "reason")) for text in _wrapped(row)),
        ]
    ]


def _with_waits(snap: DeckSnapshot) -> DeckSnapshot:
    """`w` in the wide deck (#122): the waits, and the projects with a wait, before the find
    runs, so it counts and follows only what shows."""
    waits = tuple(g for g in snap.groups if g.kind == "waiting")
    return replace(snap, groups=waits + waiting_projects(snap).groups, inactive=())


def _split(snap: DeckSnapshot) -> tuple[DeckSnapshot, Group | None]:
    """The wide deck's tree and its pane's waits (#122)."""
    waits = next((g for g in snap.groups if g.kind == "waiting"), None)
    return replace(snap, groups=tuple(g for g in snap.groups if g.kind != "waiting")), waits


def _spend_part(snap: DeckSnapshot) -> str:
    """ " · $412 this month" (at API prices); "" until the first count is in (#29, #121)."""
    if snap.month_spend is None:
        return ""
    more = "+" if snap.spend_unpriced else ""
    return f" · {fmt_usd(snap.month_spend)}{more} this month"


def _counts(raw: DeckSnapshot, query: str, matches: int, inactive: int = 0) -> str:
    """The top bar's counts: projects and panes (or the find's matches, and the inactive
    projects among them), waits, spend."""
    if query:
        more = f" and {inactive} inactive" if inactive else ""
        text = f'{matches} of {raw.n_panes} panes{more} match "{query}"'
    else:
        text = f"{raw.n_projects} projects · {raw.n_panes} panes"
    if raw.n_waiting:
        text += f" · {raw.n_waiting} waiting"
    return text + _spend_part(raw)


TOP_EVERY_S = 30.0  # how often the top bar's time to each reset is redrawn


class DeckApp(App[None]):
    TITLE = "cardak"
    CSS = """
    AddProjectScreen { align: center middle; }
    #dialog { width: 70; height: auto; border: round $accent; padding: 1 2; background: $surface; }
    #find { display: none; }
    #banner.warning { background: $warning; }
    #banner { display: none; background: $error; color: $text; padding: 0 1; }
    #crash { display: none; background: $error-darken-1; color: $text; padding: 0 1; }
    #machine { display: none; padding: 0 1; }
    #main { height: 1fr; }
    #heading { height: 1; }
    #tree, #waiting { scrollbar-gutter: stable; }
    #tree { height: 1fr; }
    #side { display: none; width: 42; border-left: solid $panel-lighten-1; }
    #side-title { color: #ff8700; text-style: bold; }  /* WAITING (dark_orange) */
    #waiting { height: 1fr; }
    """
    BINDINGS = [
        Binding("a", "add_project", "Add as project"),
        Binding("t", "theme", "Theme"),
        Binding("w", "waiting_only", "Waiting"),
        Binding("i", "detail", "Details"),
        Binding("h", "history", "History"),
        Binding("e", "event_log", "Events"),
        Binding("d", "dismiss_crash", "Dismiss", show=False),
        Binding("slash", "find", "Find"),
        Binding("escape", "clear_find", "Clear find", show=False),
        Binding("left", "collapse", "Collapse", show=False),
        Binding("right", "expand", "Expand", show=False),
        Binding("j", "cursor_down", "Down", show=False),
        Binding("k", "cursor_up", "Up", show=False),
        Binding("c", "checkpoint", "Checkpoint"),
        Binding("r", "recap", "Recap"),
        Binding("x", "cleanup", "Cleanup"),
        Binding("s", "summaries", "Summaries"),
        Binding("m", "mobile", "Mobile"),
        Binding("M", "mute", "Mute"),
        Binding("p", "pm_project", "PM"),
        Binding("n", "new_issue", "New issue"),
        Binding("P", "pm_all", "All projects", show=False),
        Binding("R", "refresh_all", "Refresh", show=False),
        Binding("q", "quit", "Quit"),
    ]

    # Keys that act on the tree: off (and out of the footer) while another screen is on top.
    DECK_ACTIONS = frozenset(
        {"add_project", "theme", "waiting_only", "detail", "find", "refresh", "cursor_down",
         "cursor_up", "clear_find", "event_log", "dismiss_crash", "history", "checkpoint",
         "recap", "cleanup", "new_issue", "mute"}
    )  # fmt: skip

    def format_title(self, title: str, sub_title: str) -> Content:
        """The header, with the `·` the rest of the deck uses (Textual's default is `—`)."""
        if not sub_title:
            return Content(title)
        return Content.assemble(Content(title), (" · ", "dim"), Content(sub_title).stylize("dim"))

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        return not (action in self.DECK_ACTIONS and len(self.screen_stack) > 1)

    def __init__(
        self,
        source: DeckSource,
        navigator: Jumper | None = None,
        interval: float = 2.0,
        previewer: ThemePreviewer | None = None,
        schemes: SchemeStore | None = None,
        load_schemes: Callable[[], Mapping[str, Scheme]] | None = None,
        theme_status: Callable[[], str | None] | None = None,
        hooks_status: Callable[[], str | None] | None = None,
        resources_status: Callable[[], str | None] | None = None,
        log: ResourceLog | None = None,
        send: Callable[[int, str], None] | None = None,
        skills_status: Callable[[], str | None] | None = None,
        open_tab: Callable[[Path, int | None], int] | None = None,
        summaries: SummaryControl | None = None,
        providers: ProviderTools | None = None,
        pm: PmView | None = None,
        backgrounds: Backgrounds | None = None,
        browse: Callable[[str], object] = webbrowser.open,
        open_file: Callable[[Path], str | None] | None = None,
        web_link: Callable[[], Link] | None = None,
    ) -> None:
        super().__init__()
        self.title = f"cardak {version()}"  # the top bar, and every screen's header (#121)
        self.backgrounds = backgrounds  # each project's art: its file, and previews of it (#9)
        self.source = source
        self.navigator = navigator
        self.previewer = previewer
        self.schemes = schemes
        self.load_schemes = load_schemes
        self.theme_status = theme_status  # how to enable themes, when they aren't yet
        self.hooks_status = hooks_status  # how to enable agent status, when it isn't yet
        self.resources_status = resources_status  # how to enable alerts, when they aren't yet
        self.send = send  # types into a pane: only /checkpoint, only after asking
        self.skills_status = skills_status  # how to install /checkpoint, when it isn't
        self.open_tab = open_tab  # a shell tab in a project, for `x`; returns its pane id
        self.summaries = summaries  # the provider settings `s` shows and writes (#47)
        self.providers = providers
        self.pm = pm  # the PM view's board, and what reads GitHub for it (#68)
        self.browse = browse  # a GitHub page in the browser: the PM view's cards, `n` (#166)
        self.open_file = open_file  # a text file in the desktop's app: the theme dialog (#182)
        self.web_link = web_link  # the phone page's link, read anew for each `m` (#189)
        self.resource_log = log  # its own cardak.db connection: events, crash banner, history
        self._crash: ResourceEvent | None = None
        self._cap_noticed = False  # the summary-limit notice shows once per run
        self._muted: bool | None = None  # what `M` just set, for one snapshot (#195)
        self.waiting_only = False
        self.interval = interval
        self.raw: DeckSnapshot | None = None
        self.snapshot: DeckSnapshot | None = None
        self.find_query = ""
        self._best: int | None = None
        self._follow_pending = False  # a move to the best match is queued for after refresh
        self._collapsed: set[str] = set()
        self._poll_worker: Worker[None] | None = None
        self._was_wide: bool | None = None
        self._resized_to: int | None = None
        self._rebuilds = 0  # each rebuild's cursor move is dropped once a later one cleared it
        self._scheme_lock = threading.Lock()  # one probe at a time

    def compose(self) -> ComposeResult:
        yield TopBar(id="top")
        yield Static("", id="machine")
        yield Static("", id="banner")
        yield Static("", id="crash")
        yield Input(placeholder="find: project, process, title or path", id="find")
        with Horizontal(id="main"):
            with Vertical(id="left"):
                yield Static("", id="heading")
                yield Tree[NodeData]("projects", id="tree")
            with SidePane(id="side"):
                yield Static(WAITING_NAME, id="side-title")
                yield Tree[NodeData]("waiting", id="waiting")
                yield MachinePane(SIDE_LINE, id="side-machine")
        yield WrappingFooter()

    @property
    def deck_tree(self) -> Tree[NodeData]:
        return self.query_one("#tree", Tree)

    @property
    def waiting_tree(self) -> Tree[NodeData]:
        return self.query_one("#waiting", Tree)

    @property
    def wide(self) -> bool:
        """Wide enough for "Waiting on you" to have a pane of its own (#122)."""
        return self._width() >= WIDE_AT

    def _width(self) -> int:
        """The deck's width: the last resize's, which `size` doesn't have yet in its handler."""
        return self._resized_to or self.size.width

    def _cursor_node(self) -> TreeNode[NodeData] | None:
        """The line the keys act on: the pane's when it has focus, else the tree's."""
        side = self.waiting_tree
        return side.cursor_node if side.has_focus else self.deck_tree.cursor_node

    def on_resize(self, event: events.Resize) -> None:
        self._resized_to = event.size.width
        if self.raw is not None:
            self._render(follow_best=False)

    def on_mount(self) -> None:
        self.deck_tree.show_root = False
        self.waiting_tree.show_root = False
        self.waiting_tree.auto_expand = False
        self.deck_tree.auto_expand = False  # Enter on a project jumps; ←/→ and space fold (#123)
        # AUTO_FOCUS would pick the hidden #find input, which then swallows every key.
        self.deck_tree.focus()
        self.action_refresh()
        self.set_interval(self.interval, self.action_refresh)
        self.set_interval(TOP_EVERY_S, self._tick_top)  # the limits' time left counts down
        for status in (self.hooks_status, self.resources_status):
            if status is not None and (hint := status()):
                self.notify(escape(hint), severity="warning")
        self._show_crash()
        if self.schemes is not None and not self.schemes.get() and self.load_schemes is not None:
            self.run_worker(self._load_schemes, thread=True, group="schemes", exit_on_error=False)

    def _show_crash(self) -> None:
        """The last loud crash report, until dismissed: the deck may be the first thing reopened."""
        if self.resource_log is None:
            return
        try:
            self._crash = self.resource_log.latest_crash(time.time() - LOG_DAYS * 86_400)
        except StoreError:
            return
        if self._crash is None:
            return
        banner = self.query_one("#crash", Static)
        what = " ".join(sentences(self._crash.text)[:2])  # when, and why: out of memory
        banner.update(escape(f"{what} · d: dismiss · e: event log"))
        banner.display = True

    def action_dismiss_crash(self) -> None:
        if self._crash is None or self.resource_log is None:
            return
        try:
            self.resource_log.dismiss_report(self._crash.ts)
        except StoreError as e:
            self.notify(escape(str(e)), severity="error")
            return
        self._crash = None
        self.query_one("#crash", Static).display = False

    def action_history(self) -> None:
        if self.resource_log is None:
            self.notify("History unavailable.", severity="warning")
            return
        self.push_screen(HistoryScreen(self.resource_log, self.raw, time.time()))

    def action_event_log(self) -> None:
        if self.resource_log is None:
            self.notify("Event log unavailable.", severity="warning")
            return
        try:
            events = self.resource_log.resource_events_since(time.time() - LOG_DAYS * 86_400)
        except StoreError as e:
            self.notify(escape(f"Event log unavailable: {e}"), severity="error")
            return
        self.push_screen(EventLogScreen(events))

    def action_refresh(self) -> None:
        # Thread workers cannot be cancelled, so never start a poll while one is running:
        # two concurrent samples would skew cpu_percent and could apply snapshots out of order.
        if self._poll_worker is not None and not self._poll_worker.is_finished:
            return
        self._poll_worker = self.run_worker(
            self._poll, thread=True, group="poll", exit_on_error=False
        )

    def _poll(self) -> None:
        try:
            snap = self.source.poll()
        except Exception as e:  # a collector bug must not take the deck down
            snap = DeckSnapshot(error=repr(e), internal=True)
        self.call_from_thread(self.apply_snapshot, snap)

    def apply_snapshot(self, snap: DeckSnapshot) -> None:
        if self._muted is not None:
            # the first snapshot after `M` may have been built before it (#195)
            snap, self._muted = replace(snap, muted=self._muted), None
        if snap == self.raw:
            return
        self.raw = snap
        self._observe(snap)
        banner = self.query_one("#banner", Static)
        if snap.config_error:
            banner.update(escape(snap.config_error))  # ConfigError names the file itself
        else:
            banner.update(escape("\n".join(snap.config_warnings)))
        banner.display = bool(snap.config_error or snap.config_warnings)
        banner.set_class(snap.config_error is None and bool(snap.config_warnings), "warning")
        if not snap.summary_capped:
            self._cap_noticed = False  # a new month: the next cap is news again (#55)
        elif not self._cap_noticed:
            self._cap_noticed = True
            self.notify(
                escape(
                    f"Summary limit of ${snap.summary_limit:.2f} reached for this month; showing "
                    "raw reasons. Change it in [summary] in projects.toml."
                ),
                severity="warning",
            )
        self._render(follow_best=False)

    def _tick_top(self) -> None:
        if self.raw is not None:
            self._show_top(self.raw)

    def _show_top(self, raw: DeckSnapshot) -> None:
        """The top bar: what the header said, then the plan limits (#121)."""
        left = Text.assemble((self.title, "bold"))  # bold the name only, not a base style
        if self.sub_title:
            left.append(" · ", style="dim").append(self.sub_title)
        if raw.muted:
            left.append(" · ", style="dim").append("muted", style="yellow")
        limits = None if raw.plan_limits is None else limits_label(raw.plan_limits, time.time())
        self.query_one("#top", TopBar).show(left, limits)

    def _render(self, follow_best: bool) -> None:
        raw = self.raw
        if raw is None:
            return
        # a poll in the same frame as a keystroke must not undo the move to the best match
        follow_best = follow_best or self._follow_pending
        self._follow_pending = follow_best
        wide = self.wide
        carry = self._switch_mode(wide)
        self._show_machine(raw, wide)
        shown = raw
        if self.waiting_only:
            shown = _with_waits(raw) if wide else waiting_only(raw)
        result = filter_snapshot(shown, self.find_query)
        self.snapshot = result.snapshot
        self._best = result.best_pane_id
        query = self.find_query.strip()
        self.sub_title = _counts(raw, query, result.n_matches, len(result.snapshot.inactive))
        self._show_top(raw)
        tree_snap, waits = _split(result.snapshot) if wide else (result.snapshot, None)
        if wide:
            self._fill_waiting(waits, known=raw.error is None)
        self._rebuild(
            tree_snap,
            focus_pane=result.best_pane_id if follow_best else None,
            empty_query=query or None,
            selected=carry,
        )

    def _switch_mode(self, wide: bool) -> str | None:
        """Show or hide the side pane when the deck crosses WIDE_AT. Leaving the wide mode from
        the pane takes its wait along to the tree's "Waiting on you"; the id to land on."""
        was, self._was_wide = self._was_wide, wide
        if was == wide:
            return None
        carry = None
        side = self.waiting_tree
        if not wide and side.has_focus and (node := side.cursor_node) is not None:
            if (carry := node_id(node.data)) is not None and carry.startswith("r:"):
                carry = "w:" + carry[2:]  # the pane's reason line: its wait in the tree
            self.deck_tree.focus()
        self.query_one("#side").display = wide
        return carry

    def _show_machine(self, raw: DeckSnapshot, wide: bool) -> None:
        """The machine: one line above the tree, or its section under the pane's waits when
        wide (#185)."""
        top, side = self.query_one("#machine", Static), self.query_one("#side-machine", MachinePane)
        view = raw.machine_view
        top.update(machine_label(view) if view is not None and not wide else "")
        side.show(view if wide else None, raw.groups)
        top.display = view is not None and not wide
        side.display = view is not None and wide

    def _line_width(self, indent: int) -> int:
        tree = self._width() - (SIDE_WIDTH if self.wide else 0)
        return max(tree - GUTTER - indent, 0)

    def _fill_waiting(self, waits: Group | None, known: bool = True) -> None:
        """The side pane's waits, oldest first: each a line and its reason (wrapped, up to
        REASON_LINES), all acting on it. Empty while WezTerm can't be read."""
        side = self.waiting_tree
        selected = node_id(side.cursor_node.data) if side.cursor_node else None
        side.clear()
        rows = waits.panes if waits is not None else ()
        if not rows or waits is None:
            if known:
                side.root.add_leaf(Text(NOTHING_WAITING, style="dim"))
            return
        nodes: dict[str, TreeNode[NodeData]] = {}
        for label, data in _wait_lines(waits, time.time()):
            leaf = side.root.add_leaf(fit_line((label, Text()), SIDE_LINE), data=data)
            nodes.setdefault(node_id(data) or "", leaf)
        if selected in nodes:
            self.call_after_refresh(side.move_cursor, nodes[selected])
        else:
            self.call_after_refresh(lambda: setattr(side, "cursor_line", 0))

    def _rebuild(
        self,
        snap: DeckSnapshot,
        focus_pane: int | None = None,
        empty_query: str | None = None,
        selected: str | None = None,
    ) -> None:
        tree = self.deck_tree
        cursor = tree.cursor_node
        if selected is None:
            selected = node_id(cursor.data) if cursor else None
        tree.clear()
        self._rebuilds += 1
        message = self._empty_label(snap, empty_query)
        line = fit_line((Text(), heading()), self._line_width(0)) if message is None else ""
        self.query_one("#heading", Static).update(line)  # no columns above a message
        if message is not None:
            tree.root.add_leaf(message)
            return
        nodes = self._add_groups(snap)
        target = _cursor_target(nodes, selected, focus_pane)
        if target is not None:
            # New nodes get their line numbers on the next refresh; moving now lands on line 0.
            self.call_after_refresh(self._move_cursor, target, self._rebuilds)
        else:
            # clear() leaves the cursor on no line, so the first key would only "find" row 0.
            self.call_after_refresh(self._cursor_to_first_row)

    def _add_groups(self, snap: DeckSnapshot) -> dict[str, TreeNode[NodeData]]:
        """Each group and its lines, fitted to the tree's width; the nodes by their ids."""
        tree = self.deck_tree
        now = time.time()
        total = snap.machine.mem_total if snap.machine else None
        group_width, leaf_width = self._line_width(GROUP_INDENT), self._line_width(LEAF_INDENT)
        reasons = not self.wide  # the side pane shows them (#122)
        nodes: dict[str, TreeNode[NodeData]] = {}
        for group in snap.groups:
            data = Node(group)
            gid = node_id(data) or ""
            label = fit_line(group_row(group, total), group_width)
            node = tree.root.add(label, data=data, expand=gid not in self._collapsed)
            nodes[gid] = node
            for row, leaf_data in _leaves(group, now, total, reasons):
                line = fit_line(row, leaf_width)
                nodes[node_id(leaf_data) or ""] = node.add_leaf(line, data=leaf_data)
        if snap.inactive:
            self._add_inactive(snap.inactive, nodes)
        return nodes

    def _add_inactive(
        self, projects: tuple[Group, ...], nodes: dict[str, TreeNode[NodeData]]
    ) -> None:
        """The configured projects with nothing open, under one heading below the groups (#186)."""
        data = Node(INACTIVE)
        gid = node_id(data) or ""
        label = fit_line(inactive_heading(len(projects)), self._line_width(GROUP_INDENT))
        node = self.deck_tree.root.add(label, data=data, expand=gid not in self._collapsed)
        nodes[gid] = node
        width = self._line_width(LEAF_INDENT)
        for project in projects:
            leaf = Node(project, role="inactive")
            line = fit_line(inactive_row(project), width)
            nodes[node_id(leaf) or ""] = node.add_leaf(line, data=leaf)

    def _move_cursor(self, target: TreeNode[NodeData], rebuild: int, tries: int = 3) -> None:
        if rebuild != self._rebuilds:
            return  # a later rebuild replaced the tree, and its own move is queued
        if target.line < 0 and tries > 1:
            # no line yet: a layout change (the side pane showing) can take another refresh
            self.call_after_refresh(self._move_cursor, target, rebuild, tries - 1)
            return
        self._follow_pending = False
        self.deck_tree.move_cursor(target)

    def _empty_label(self, snap: DeckSnapshot, empty_query: str | None) -> Text | None:
        """What the tree shows instead of groups, if anything."""
        if snap.error:
            return internal_label(snap.error) if snap.internal else unreachable_label(snap.error)
        if not snap.groups and not snap.inactive and empty_query:
            return no_match_label(empty_query)
        if not snap.groups and not snap.inactive and self.waiting_only:
            return nothing_waiting_label()
        return None

    def action_detail(self) -> None:
        node = self._cursor_node()
        row = node.data.row if node is not None and node.data is not None else None
        if row is None or not row.is_claude:
            self.notify("Select a Claude session.", severity="warning")
            return
        state = self.source.session(row.agent.session_id) if row.agent else None
        if state is None:
            message = checkpoint.NO_STATUS if self._hooks_installed() else checkpoint.NO_HOOKS
            self.notify(escape(message), severity="warning")
            return
        project = row.agent.project if row.agent else ""

        def done(pane_id: int | None) -> None:
            if pane_id is not None:
                self.jump(pane_id)

        info = self.source.summary_info(state)
        self.push_screen(DetailScreen(state, project, info, row.pane_id), done)

    def _hooks_installed(self) -> bool:
        return self.hooks_status is None or self.hooks_status() is None

    def action_checkpoint(self) -> None:
        node = self._cursor_node()
        send = self.send
        if send is None or node is None or node.data is None:
            return
        if self.skills_status is not None and (hint := self.skills_status()):
            self.notify(escape(hint), severity="warning")
            return
        found = checkpoint.target(node.data.group, node.data.row, self._hooks_installed())
        if isinstance(found, str):
            self.notify(escape(found), severity="warning")
            return
        row = found
        project = row.agent.project if row.agent else node.data.group.name
        session_id = row.agent.session_id if row.agent else ""

        def done(yes: bool | None) -> None:
            if not yes:
                return
            # the dialog can stay open while Claude moves on: decide again on what's stored now
            if reason := checkpoint.recheck(self.source.session(session_id), row.pane_id):
                self.notify(escape(reason), severity="warning")
                return
            self.run_worker(
                lambda: self._send(send, row.pane_id), thread=True, group="send",
                exit_on_error=False,
            )  # fmt: skip

        question = f"Send /checkpoint to pane {row.pane_id} · {project} · {row.label}?"
        self.push_screen(ConfirmScreen(question, SENT_WITH_IT), done)

    def _send(self, send: Callable[[int, str], None], pane_id: int) -> None:
        if self._type(send, pane_id, checkpoint.TEXT):
            self.call_from_thread(self.notify, f"Sent /checkpoint to pane {pane_id}.")
            self.call_from_thread(self.action_refresh)

    def _type(
        self,
        send: Callable[[int, str], None],
        pane_id: int,
        text: str,
        failed: str = "Couldn't send",
    ) -> bool:
        """Type text, then Enter as its own keystroke; a failure is a notice, not a crash."""
        try:
            send(pane_id, text)
            time.sleep(checkpoint.ENTER_DELAY_S)
            send(pane_id, checkpoint.ENTER)
        except Exception as e:  # a WezTerm failure (or any bug)
            self.call_from_thread(self.notify, escape(f"{failed}: {e}"), severity="error")
            return False
        return True

    def action_cleanup(self) -> None:
        node = self._cursor_node()
        send, open_tab = self.send, self.open_tab
        if send is None or open_tab is None or node is None or node.data is None:
            return
        groups = self.raw.groups if self.raw else ()
        found = cleanup.place(node.data.group, node.data.row, groups)
        if isinstance(found, str):
            self.notify(escape(found), severity="warning")
            return
        where = found

        def done(yes: bool | None) -> None:
            if yes:
                self.run_worker(
                    lambda: self._start_in_tab(open_tab, send, where, cleanup.COMMAND, started),
                    thread=True,
                    group="send", exit_on_error=False,
                )  # fmt: skip

        started = "Started /repo-cleanup in pane {}."
        shown = node.data.group.path or str(where.cwd)
        question = f"Open a new tab in {shown} and run `{cleanup.COMMAND}`?"
        self.push_screen(ConfirmScreen(question, CLEANUP_NOTE, ok="open"), done)

    def _work_on(self, project: Path, card: Card) -> None:
        """`w` in the PM view (#120): a new tab in the project, starting Claude on the issue."""
        send, open_tab = self.send, self.open_tab
        if send is None or open_tab is None:
            self.notify("This deck can't open tabs.", severity="warning")
            return
        group = next(
            (g for g in (self.raw.groups if self.raw else ())
             if g.kind in PROJECT_KINDS and g.key == project),
            None,
        )  # fmt: skip
        found = cleanup.place(group, None) if group is not None else None
        where = found if isinstance(found, cleanup.Place) else cleanup.Place(project, None)
        line = work.command(self.source.issue_command(), card.number)
        started = f"Started work on #{card.number} in pane {{}}."

        def done(yes: bool | None) -> None:
            if yes:
                self.run_worker(
                    lambda: self._start_in_tab(open_tab, send, where, line, started),
                    thread=True, group="send", exit_on_error=False,
                )  # fmt: skip

        shown = (group.path if group else None) or str(project)
        question = f"Open a new tab in {shown} and run `{line}`?"
        self.push_screen(ConfirmScreen(question, CLEANUP_NOTE, ok="open"), done)

    def _open_shell(self, group: Group) -> None:
        """Enter on an inactive project (#186): a plain shell tab in its folder, after asking."""
        open_tab, cwd = self.open_tab, group.key
        if cwd is None:
            return
        if open_tab is None:
            self.notify("This deck can't open tabs.", severity="warning")
            return

        def opened() -> None:
            pane_id = self._open_tab(open_tab, cleanup.Place(cwd, None))
            if pane_id is not None:
                self.call_from_thread(self.jump, pane_id)

        def done(yes: bool | None) -> None:
            if yes:
                self.run_worker(opened, thread=True, group="send", exit_on_error=False)

        question = f"Open a new tab in {group.path or cwd}?"
        self.push_screen(ConfirmScreen(question, SHELL_NOTE, ok="open"), done)

    def _open_tab(
        self, open_tab: Callable[[Path, int | None], int], where: cleanup.Place
    ) -> int | None:
        """A shell tab at `where`: its pane id, or None after saying why there is none."""
        try:
            return open_tab(where.cwd, where.near)
        except Exception as e:  # a WezTerm failure (or any bug) is a notice, not a crash
            self.call_from_thread(
                self.notify, escape(f"Couldn't open a tab: {e}"), severity="error"
            )
            return None

    def _start_in_tab(
        self,
        open_tab: Callable[[Path, int | None], int],
        send: Callable[[int, str], None],
        where: cleanup.Place,
        line: str,
        started: str,
    ) -> None:
        """Open a shell tab at `where`, type `line` into it, and jump there (`x`, `w`)."""
        pane_id = self._open_tab(open_tab, where)
        if pane_id is None:
            return
        failed = f"Opened pane {pane_id} but couldn't type into it"
        if self._type(send, pane_id, line, failed):
            self.call_from_thread(self.notify, started.format(pane_id))
        self.call_from_thread(self.jump, pane_id)  # the tab is open either way

    def action_summaries(self) -> None:
        if self.summaries is None or self.providers is None:
            self.notify("summaries aren't available in this deck", severity="warning")
            return
        self.push_screen(SummariesScreen(self.summaries, self.providers))

    def action_mobile(self) -> None:
        if self.web_link is not None:
            self.push_screen(QrScreen(self.web_link()))

    def action_mute(self) -> None:
        """`M`: every sound off, or back to what [notify] says (#195)."""
        if self.raw is None:
            return
        if not self.source.can_add:
            self.notify("Fix projects.toml before muting.", severity="error")
            return
        try:
            muted = self.source.toggle_muted()
        except ConfigError as e:
            self.notify(escape(str(e)), severity="error")
            return
        self._muted = muted
        self.raw = replace(self.raw, muted=muted)  # shown now; the next poll reads it back
        self._show_top(self.raw)
        self.notify("Sounds muted" if muted else "Sounds on")

    def action_pm_project(self) -> None:
        node = self._cursor_node()
        if node is None or node.data is None:
            return
        place = cleanup.place(node.data.group, node.data.row, self.raw.groups if self.raw else ())
        if isinstance(place, str):
            self.notify(place, severity="warning")
            return
        self._open_pm(place.cwd)

    def action_new_issue(self) -> None:
        """`n`: GitHub's new-issue page for the highlighted line's project (#166)."""
        found = self._band_here()
        reason = found if isinstance(found, str) else open_new_issue(found, self.browse)
        if reason is not None:
            self.notify(reason, severity="warning")

    def _band_here(self) -> Band | str:
        """The PM board's band for the highlighted line's project, or why there is none."""
        node = self._cursor_node()
        if node is None or node.data is None:
            return cleanup.NOT_A_PROJECT
        place = cleanup.place(node.data.group, node.data.row, self.raw.groups if self.raw else ())
        if isinstance(place, str):
            return place
        board = self.pm.board() if self.pm is not None else None
        if board is None:
            return NO_PM if self.pm is None else NOT_READ
        band = next((b for b in board.bands if Path(b.path) == place.cwd), None)
        return NOT_LISTED.format(place.cwd) if band is None else band

    def action_pm_all(self) -> None:
        self._open_pm(None)

    def _open_pm(self, project: Path | None) -> None:
        if self.pm is None:
            self.notify(NO_PM, severity="warning")
            return
        self.push_screen(PmScreen(self.pm, project, open_url=self.browse, work=self._work_on))

    def action_refresh_all(self) -> None:
        self.action_refresh()
        if self.pm is not None:
            self.pm.refresh()

    def _observe(self, snap: DeckSnapshot) -> None:
        """The PM view's onit cards show the Claude sessions on their branches."""
        if self.pm is None:
            return
        self.pm.observe(
            [
                (g.key, r.cwd, r.agent.status)
                for g in snap.groups
                if g.kind in PROJECT_KINDS and g.key is not None
                for r in g.panes
                if r.agent is not None
            ]
        )

    def action_recap(self) -> None:
        node = self._cursor_node()
        if node is None or node.data is None:
            return
        dirs = recap.dirs_for(node.data.group, node.data.row)
        if isinstance(dirs, str):
            self.notify(dirs, severity="warning")
            return
        self.push_screen(RecapScreen(node.data.group.name, dirs, time.time()))

    def action_waiting_only(self) -> None:
        self.waiting_only = not self.waiting_only
        self._render(follow_best=False)

    def _cursor_to_first_row(self) -> None:
        self._follow_pending = False
        tree = self.deck_tree
        if tree.cursor_line < 0 and tree.root.children:
            tree.cursor_line = 0

    def action_find(self) -> None:
        find = self.query_one("#find", Input)
        find.display = True
        find.focus()

    def action_clear_find(self) -> None:
        find = self.query_one("#find", Input)
        if not find.display:
            return
        find.value = ""
        find.display = False
        self.find_query = ""
        self._render(follow_best=False)
        self.deck_tree.focus()

    @on(Input.Changed, "#find")
    def _find_changed(self, event: Input.Changed) -> None:
        if event.value == self.find_query:
            return
        self.find_query = event.value
        self._render(follow_best=True)

    @on(Input.Submitted, "#find")
    def _find_submitted(self, event: Input.Submitted) -> None:
        if self._best is not None:
            self.jump(self._best)

    @on(Tree.NodeCollapsed)
    def _remember_collapsed(self, event: Tree.NodeCollapsed[NodeData]) -> None:
        if (nid := node_id(event.node.data)) is not None:
            self._collapsed.add(nid)

    @on(Tree.NodeExpanded)
    def _remember_expanded(self, event: Tree.NodeExpanded[NodeData]) -> None:
        if (nid := node_id(event.node.data)) is not None:
            self._collapsed.discard(nid)

    def _add_target(self) -> Path | None:
        node = self._cursor_node()
        if node is None or node.data is None:
            return None
        group, row = node.data.group, node.data.row
        if group.kind == "git":
            return group.key
        if group.kind == "other" and row is not None:
            return row.cwd
        return None

    def action_add_project(self) -> None:
        path = self._add_target()
        if path is None:
            self.notify(
                "Select a repo marked 'not in config', or a pane in Other.", severity="warning"
            )
            return
        if not self.source.can_add:
            self.notify("Fix projects.toml before adding projects.", severity="error")
            return

        def done(name: str | None) -> None:
            if not name:
                return
            try:
                self.source.add_project(name, path)
            except ConfigError as e:
                self.notify(escape(str(e)), severity="error")
                return
            self.notify(f"Added {escape(name)}")
            self.action_refresh()

        self.push_screen(AddProjectScreen(path, path.name), done)

    def _focused_tree(self) -> Tree[NodeData]:
        return self.waiting_tree if self.waiting_tree.has_focus else self.deck_tree

    def action_cursor_down(self) -> None:
        self._focused_tree().action_cursor_down()

    def action_cursor_up(self) -> None:
        self._focused_tree().action_cursor_up()

    def action_collapse(self) -> None:
        """←: close the project; on a line inside it, close it and land on it (#123)."""
        if self.waiting_tree.has_focus:
            return  # the pane's waits don't fold
        tree = self.deck_tree
        node = tree.cursor_node
        if node is None or node.data is None:
            return
        project = node if node.data.role == "group" else node.parent
        if project is None or project is tree.root:
            return
        project.collapse()
        tree.move_cursor(project)

    def action_expand(self) -> None:
        """→: open the project under the cursor; nothing on a line inside one."""
        node = self._cursor_node()
        if node is not None and node.data is not None and node.data.role == "group":
            node.expand()

    @on(Tree.NodeSelected)
    def _selected(self, event: Tree.NodeSelected[NodeData]) -> None:
        data = event.node.data
        if data is None:
            return
        if data.row is not None:
            self.jump(data.row.pane_id)
        elif data.role == "inactive":
            self._open_shell(data.group)
        elif data.role == "group" and (target := first_session(data.group)) is not None:
            self.jump(target.pane_id)

    def jump(self, pane_id: int) -> None:
        navigator = self.navigator
        if navigator is None:
            return

        def work() -> None:
            try:
                result = navigator.jump(pane_id)
                if result.kind != "failed":
                    self.source.mark_seen_pane(pane_id)
            except Exception as e:  # a navigator bug must not take the deck down
                result = JumpResult("failed", f"Couldn't jump: {e!r}")
            self.call_from_thread(self._report_jump, result)
            if result.kind != "failed":
                self.call_from_thread(self.action_refresh)

        self.run_worker(work, thread=True, group="jump", exit_on_error=False)

    def _report_jump(self, result: JumpResult) -> None:
        if result.message:
            severity = "error" if result.kind == "failed" else "information"
            self.notify(escape(result.message), severity=severity)

    def _load_schemes(self) -> None:
        if self.load_schemes is None or self.schemes is None:
            return
        try:
            self._ensure_schemes()
        except Exception:  # the picker retries and shows the reason; accents just stay unset
            return

    def _schemes_for_picker(self) -> Mapping[str, Scheme]:
        if self.load_schemes is None and not (self.schemes is not None and self.schemes.get()):
            raise RuntimeError("scheme list not available")
        return self._ensure_schemes()

    def _ensure_schemes(self) -> Mapping[str, Scheme]:
        """The scheme list, probing once (startup and the picker share it, #25). After a probe,
        the theme files are regenerated so their tints get the derived colors."""
        with self._scheme_lock:
            if self.schemes is not None and (known := self.schemes.get()):
                return known
            assert self.load_schemes is not None
            schemes = self.load_schemes()
            if self.schemes is not None:
                self.schemes.set(schemes)
        try:  # the list loaded: what follows mustn't make the picker say it couldn't (#111)
            self.source.regenerate()
            self.call_from_thread(self.action_refresh)
        except Exception:  # the next poll refreshes; the theme writer reports its own trouble
            pass
        return schemes

    def _clear_preview(self, path: Path) -> None:
        if self.previewer is not None:
            self.previewer.preview(path, "")

    def _theme_hint(self) -> None:
        """How to enable themes, or that cardak.lua is older than this deck."""
        if self.theme_status is not None and (hint := self.theme_status()):
            self.notify(escape(hint), severity="warning")

    def action_theme(self) -> None:
        node = self._cursor_node()
        group = node.data.group if node is not None and node.data is not None else None
        if group is None or group.kind == "other" or group.key is None:
            self.notify("Select a project or a repo to theme.", severity="warning")
            return
        if not self.source.can_add:
            self.notify("Fix projects.toml before changing themes.", severity="error")
            return
        name, path, current = group.name, group.key, group.theme
        background = self.source.background_on(path)
        position = self.source.background_position(path)

        def done(choice: ThemeChoice | None) -> None:
            if choice is None:
                return
            moved = choice.position if choice.position not in (None, position) else None
            said = f"{name}: {choice.scheme or 'no theme'}"
            said += "" if choice.background else ", background off"
            said += f", art {spot_name(moved)}" if moved else ""
            if (choice.scheme, choice.background, moved) == (current, background, None):
                self._clear_preview(path)  # nothing to write, so no reload replaces the preview
                self.notify(escape(said))
                self._theme_hint()  # an older cardak.lua ignored a "none" preview (#182)
                return
            try:
                self.source.set_look(path, choice.scheme, choice.background, name, position=moved)
            except ConfigError as e:
                self._clear_preview(path)
                self.notify(escape(str(e)), severity="error")
                return
            self.notify(escape(said))
            self._theme_hint()
            self.action_refresh()

        tools = self.backgrounds
        picker = ThemePickerScreen(
            name,
            path,
            group.theme,
            self._schemes_for_picker,
            self.previewer,
            background=background,
            art_file=tools.art_file(path) if tools else None,
            preview_image=(lambda scheme: tools.preview_image(path, scheme)) if tools else None,
            backgrounds_off=tools.off_reason() if tools else None,
            position=position,
            inherits=self.source.inherited_theme(path),
            configured=group.kind == "config",
            config_file=self.source.config_file,
            open_file=self.open_file,
        )
        self.push_screen(picker, done)
