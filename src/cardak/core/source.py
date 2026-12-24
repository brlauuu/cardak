"""Wire config, resolver and collectors into snapshots for the UI."""

import os
import threading
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Protocol

from cardak.collectors import claude, wezterm
from cardak.collectors.docker import DockerSampler, DockerWork
from cardak.collectors.machine import MachineSample, MachineSampler
from cardak.collectors.processes import PaneProcs, ProcessSampler
from cardak.collectors.soundpacks import packs_stamp, read_packs
from cardak.core import alerts
from cardak.core import config as config_mod
from cardak.core.accounting import account
from cardak.core.agents import FocusChange, SessionState, focus_seen_at, mark_seen
from cardak.core.alerts import SOUND_EXTS, bundled_sounds, check
from cardak.core.config import (
    Config,
    ConfigError,
    SummarySettings,
    is_set_up,
    key_file,
    summary_ready,
)
from cardak.core.context import ContextSeries, GroupedContext, group_context
from cardak.core.limits import Stored, limits_view, load_limits
from cardak.core.recent import Recent, decorate
from cardak.core.resolver import GitLookup, ProjectResolver, Resolved, Warmer, run_git
from cardak.core.resources import derive
from cardak.core.snapshot import (
    ClaudeLookup,
    DeckSnapshot,
    Group,
    PaneRow,
    build_snapshot,
    group_for,
)
from cardak.core.spend import MonthSpend
from cardak.core.store import StoreError
from cardak.core.summary import SummaryInfo, key_warning, month_start, write_key
from cardak.core.themes import Scheme, project_accent
from cardak.core.trends import GroupedTrends, UsageTrends, group_trends
from cardak.shared import extras

ListPanes = Callable[[Mapping[str, str]], list[wezterm.Pane]]
Sample = Callable[[Iterable[str]], dict[str, PaneProcs]]
Stamp = tuple[int, int, int, int] | None
GroupKey = tuple[str, Path | None]  # (kind, key): what a cwd's spend is attached by


class AgentStore(Protocol):
    def live_sessions(self) -> list[SessionState]: ...

    def get(self, session_id: str) -> SessionState | None: ...

    def mark_seen(self, session_id: str, now: float, wait_since: float | None = None) -> None: ...

    def summaries_for(self, waits: Iterable[tuple[str, float]]) -> dict[str, str]: ...

    def spend_since(self, ts: float) -> float: ...

    def latest_error_since(self, ts: float) -> str | None: ...


class LiveSource:
    """Polled from a worker thread while add_project runs on the UI thread; one lock covers both."""

    def __init__(
        self,
        config_file: Path,
        env: Mapping[str, str] | None = None,
        list_panes: ListPanes = wezterm.list_panes,
        sample: Sample | None = None,
        claude_lookup: ClaudeLookup = claude.session_meta,
        git: GitLookup = run_git,
        home: Path | None = None,
        on_config: Callable[[Config], Sequence[str]] | None = None,
        schemes: Callable[[], Mapping[str, Scheme]] | None = None,
        store: AgentStore | None = None,
        focus_history: Callable[[], Sequence[FocusChange]] = lambda: [],
        clock: Callable[[], float] = time.time,
        keys_dir: Path | None = None,
        machine: Callable[[], MachineSample | None] | None = None,
        docker: Callable[[], Sequence[DockerWork]] | None = None,
        write_seen: bool = True,
        spend: Callable[[], MonthSpend | None] = lambda: None,
        limits_file: Path | None = None,
        art_stamp: Callable[[], object] | None = None,
    ) -> None:
        self.config_file = config_file
        self._env = os.environ if env is None else env
        self._list_panes = list_panes
        self._sample = sample or ProcessSampler().sample
        self._claude_lookup = claude_lookup
        self._git = git
        self._home = home or Path.home()
        pane = self._env.get("WEZTERM_PANE", "")
        self._self_pane = int(pane) if pane.isdigit() else None
        self._lock = threading.Lock()
        self._on_config = on_config
        self._themes_due = False  # on_config is owed a run: the config or art changed
        self._schemes: Callable[[], Mapping[str, Scheme]] = schemes or (lambda: {})
        self._store = store
        self._focus_history = focus_history
        self._write_seen = write_seen  # False: show focus-seen waits as seen, write nothing (M7)
        self._clock = clock
        self._keys_dir = keys_dir  # None: no waiting summaries in this deck
        self._machine = machine or MachineSampler().sample
        self._docker = docker or DockerSampler().sample
        self._spend = spend  # the counter's latest figure (core/spend.py), read every poll
        self._spend_seen: tuple[MonthSpend, ProjectResolver, dict[GroupKey, float]] | None = None
        self._trends_seen: tuple[UsageTrends, ProjectResolver, GroupedTrends] | None = None
        self._context_seen: tuple[ContextSeries, ProjectResolver, GroupedContext] | None = None
        self._warmer = Warmer()  # resolves the month's folders off the poll thread (#114)
        self._limits_file = limits_file  # None: no plan limits row (#70)
        self._limits_seen: tuple[tuple[int, int], Stored | None] | None = None
        self._recent = Recent()
        self._summary_warning: str | None = None
        self._notify_warnings: tuple[str, ...] = ()
        self._store_warning: str | None = None
        self._config = Config()
        self._warnings: tuple[str, ...] = ()
        self._config_error: str | None = None
        self._resolver = ProjectResolver(Config(), git)
        self._art_stamp = art_stamp  # the projects' art files: an edit redraws their images (#9)
        self._art_seen: object = None
        self._sounds_seen: tuple[object, ...] | None = None
        self._stamp: Stamp | bool = False  # never equal to a real stamp, so the first check loads
        self._reload_if_changed()

    @property
    def config(self) -> Config:
        with self._lock:
            return self._config

    @property
    def can_add(self) -> bool:
        return self._config_error is None

    def _current_stamp(self) -> Stamp:
        try:
            st = self.config_file.stat()
        except FileNotFoundError:
            return None
        # ctime too: a chmod that makes the file readable again changes ctime, not mtime.
        return (st.st_ctime_ns, st.st_mtime_ns, st.st_size, st.st_ino)

    def _check_sounds(self, cfg: Config) -> None:
        """The sound settings' warnings, again whenever the packs or sounds_dir change (#116)."""
        root = alerts.pack_root()  # looked up late: tests replace it
        sounds_dir = cfg.notify.sounds_dir
        seen = (packs_stamp(root), sounds_dir.is_dir() if sounds_dir is not None else None)
        if seen == self._sounds_seen:
            return
        self._sounds_seen = seen
        packs = read_packs(root, SOUND_EXTS)
        self._notify_warnings = tuple(check(cfg.notify, bundled_sounds(), packs))

    def _reload_if_changed(self, themes_now: bool = True) -> None:
        """Re-read a changed config and run on_config. With themes_now off (the deck's UI
        thread: `a`, the picker, the Summaries screen) on_config waits for the next poll, which
        runs on a worker: a new project's art takes 80–150 ms to make (#129)."""
        self._reload_config()
        if themes_now and self._themes_due:
            self._themes_due = False
            if self._config_error is None:
                self._run_on_config()

    def _reload_config(self) -> None:
        stamp = self._current_stamp()
        art = self._art_stamp() if self._art_stamp else None
        if stamp == self._stamp:
            self._check_sounds(self._config)
            if art != self._art_seen:
                self._art_seen = art
                self._themes_due = True
            return
        self._art_seen = art
        self._stamp = stamp
        try:
            cfg = config_mod.load(self.config_file)
            self._config_error = None
        except ConfigError as e:
            cfg = Config()
            self._config_error = str(e)
            self._warnings = ()
        self._config = cfg
        self._sounds_seen = None  # a new config: its sound names are checked again
        self._check_sounds(cfg)
        self._resolver = ProjectResolver(cfg, self._git)
        self._themes_due = True

    def _run_on_config(self) -> None:
        if self._on_config is None:
            return
        try:
            self._warnings = tuple(self._on_config(self._config))
        except Exception as e:  # theme files are a side effect; never break the deck over them
            self._warnings = (f"couldn't update theme files: {e!r}",)

    def regenerate(self) -> None:
        """Re-run on_config (e.g. once the scheme list has loaded)."""
        with self._lock:
            if self._config_error is None:
                self._run_on_config()

    def _accent_for(self, resolved: Resolved) -> str | None:
        project = next((p for p in self._config.projects if p.path == resolved.key), None)
        return project_accent(project, self._schemes()) if project else None

    def issue_command(self) -> str:
        """`[pm] issue_command`: the prompt `w` in the PM view starts Claude with (#120)."""
        return self.config.pm.issue_command

    def background_on(self, project_path: Path) -> bool:
        """Whether the project shows its art (#9); a project not yet configured would."""
        with self._lock:
            project = next((p for p in self._config.projects if p.path == project_path), None)
            return project.background if project else True

    def background_position(self, project_path: Path) -> config_mod.Position:
        """Where the project's art sits: its own position, else [background]'s, else the
        bottom-right corner (#175)."""
        with self._lock:
            project = next((p for p in self._config.projects if p.path == project_path), None)
            own = project.background_position if project else None
            return own or self._default_position()

    def _default_position(self) -> config_mod.Position:
        return self._config.background.position or config_mod.DEFAULT_POSITION

    def inherited_theme(self, project_path: Path) -> tuple[str | None, str] | None:
        """What a folder gets with no scheme of its own, as cardak.lua decides it (#182): the
        nearest other themed project around it (its name and scheme), else the default theme
        (no name), else None: WezTerm's own colors."""
        with self._lock:
            around = [
                p
                for p in self._config.projects
                if p.theme and p.path != project_path and project_path.is_relative_to(p.path)
            ]
            if around:
                nearest = max(around, key=lambda p: len(p.path.parts))
                return nearest.name, str(nearest.theme)
            default = self._config.defaults.get("theme")
            return (None, default) if isinstance(default, str) else None

    def set_look(
        self,
        project_path: Path,
        theme: str | None,
        background: bool,
        name: str | None = None,
        position: config_mod.Position | None = None,
    ) -> None:
        """Save the picker's scheme (None: no scheme of its own, #182), background switch and
        art position (None: unchanged), writing only what changed. The default position is
        written as no key, so the project follows [background] position again. A folder that
        is no project yet becomes one only when there is something to write."""
        with self._lock:
            project = next((p for p in self._config.projects if p.path == project_path), None)
            own = None if position in (None, self._default_position()) else position
            if project is None:
                if theme is None and background and own is None:
                    return
                config_mod.add_project(
                    self.config_file,
                    name or project_path.name,
                    project_path,
                    theme=theme,
                    background=background,
                    position=own,
                )
            else:
                self._change_look(project, theme, background, position is not None, own)
            self._reload_if_changed(themes_now=False)

    def _change_look(
        self,
        project: config_mod.Project,
        theme: str | None,
        background: bool,
        placed: bool,
        own: config_mod.Position | None,
    ) -> None:
        """A configured project's keys, each written only when it differs. placed: the art was
        given a position (own is None for the default one, which is no key)."""
        if project.theme != theme:
            config_mod.set_project_theme(self.config_file, project.path, theme)
        if project.background != background:
            config_mod.set_project_background(self.config_file, project.path, background)
        if placed and project.background_position != own:
            config_mod.set_project_position(self.config_file, project.path, own)

    # The Summaries screen calls these on the UI thread, and a poll holds the lock throughout
    # (WezTerm, /proc, Docker's timeout): they read only the config, which a reload replaces
    # whole, and the keys dir, which never changes, so they take no lock (#119).

    def summary_settings(self) -> SummarySettings:
        return self._config.summary

    def is_set_up(self, name: str) -> bool:
        keys = self._keys_dir
        return keys is not None and is_set_up(self._config.summary, name, keys)

    def has_key(self, name: str) -> bool:
        return self._keys_dir is not None and key_file(self._keys_dir, name).exists()

    def key_path(self, name: str) -> Path | None:
        return None if self._keys_dir is None else key_file(self._keys_dir, name)

    def summary_spend(self) -> float | None:
        """This month's spend on summaries; None without a store."""
        with self._lock:
            if self._store is None:
                return None
            try:
                return self._store.spend_since(month_start(self._clock()))
            except StoreError:
                return None

    def _write_summary(self, write: Callable[[Path], None]) -> str | None:
        """Run one config or key write; the error to show, or None."""
        with self._lock:
            if self._keys_dir is None:
                return "summaries aren't available in this deck"
            try:
                write(self._keys_dir)
            except ConfigError as e:
                return e.message
            except OSError as e:
                return f"cannot write: {e}"
            self._reload_if_changed(themes_now=False)
            return None

    def use_provider(self, name: str) -> str | None:
        return self._write_summary(
            lambda keys: config_mod.set_summary_provider(self.config_file, name, keys)
        )

    def save_provider(
        self, name: str, url: str | None, model: str | None, key: str | None
    ) -> str | None:
        """Write [summary.<name>], and the key file when a key was typed."""

        def write(keys: Path) -> None:
            config_mod.set_provider(self.config_file, name, url, model)
            if key and key.strip():
                write_key(key_file(keys, name), key)

        return self._write_summary(write)

    def remove_provider(self, name: str) -> str | None:
        return self._write_summary(lambda _keys: config_mod.remove_provider(self.config_file, name))

    def poll(self) -> DeckSnapshot:
        with self._lock:
            return self._poll()

    def _sessions(self) -> list[SessionState]:
        """Live sessions, after marking the ones the user has looked at as seen."""
        if self._store is None:
            return []
        try:
            live = self._seen(self._store, self._store.live_sessions())
        except StoreError as e:
            self._store_warning = f"agent status unavailable: {e}"
            return []
        self._store_warning = None
        return live

    def _seen(self, store: AgentStore, live: list[SessionState]) -> list[SessionState]:
        """Mark focus-seen waits in the store, or with write_seen off only in what is returned."""
        history, now = self._focus_history(), self._clock()
        seen = {s.session_id: at for s in live if (at := focus_seen_at(s, history, now))}
        if not seen:
            return live
        if not self._write_seen:  # as seen when it was seen, so its age doesn't restart each poll
            return [mark_seen(s, seen[s.session_id]) if s.session_id in seen else s for s in live]
        for s in live:
            if s.session_id in seen:
                store.mark_seen(s.session_id, now, s.status_since)
        return store.live_sessions()

    def _summary_store(self) -> AgentStore | None:
        """The store to read summaries from, or None when this deck shows none."""
        if self._keys_dir is None or not summary_ready(self._config.summary, self._keys_dir):
            return None  # e.g. no key, no summaries: no spend line either (#52)
        return self._store

    def _summaries(self, live: Sequence[SessionState]) -> tuple[dict[str, str], bool]:
        """Summaries of the current waits, and whether this month's spend reached the cap."""
        self._summary_warning = None
        store = self._summary_store()
        if store is None:
            return {}, False
        waits = [(s.session_id, s.status_since) for s in live if s.status == "waiting"]
        start = month_start(self._clock())
        try:
            found = store.summaries_for(waits)
            spend = store.spend_since(start)
            error = store.latest_error_since(start)
        except StoreError as e:
            self._summary_warning = f"waiting summaries unavailable: {e}"
            return {}, False
        if error:
            self._summary_warning = (
                f"waiting summaries failing: {error}; see ~/.local/state/cardak/hook.log"
            )
        return found, spend >= self._config.summary.monthly_limit_usd

    def summary_info(self, state: SessionState) -> SummaryInfo | None:
        """The detail panel's summary lines for a session; None when summaries are off."""
        with self._lock:
            store = self._summary_store()
            if store is None:
                return None
            try:
                found = store.summaries_for([(state.session_id, state.status_since)])
                spend = store.spend_since(month_start(self._clock()))
            except StoreError:
                return None
            limit = self._config.summary.monthly_limit_usd
            return SummaryInfo(found.get(state.session_id), spend, limit)

    def mark_seen_pane(self, pane_id: int) -> None:
        """The user jumped to this pane: its waiting session has been seen."""
        with self._lock:
            if self._store is None:
                return
            now = self._clock()
            try:
                for s in self._store.live_sessions():
                    if s.pane_id == pane_id and s.status == "waiting":
                        self._store.mark_seen(s.session_id, now, s.status_since)
            except StoreError as e:
                self._store_warning = f"agent status unavailable: {e}"

    def session(self, session_id: str) -> SessionState | None:
        with self._lock:
            if self._store is None:
                return None
            try:
                return self._store.get(session_id)
            except StoreError:
                return None

    def _missing_sdk(self) -> str | None:
        """Anthropic summaries set up (its key is there) but its SDK not installed (#131)."""
        summary = self._config.summary
        if not summary.enabled or summary.provider != "anthropic" or self._keys_dir is None:
            return None
        if not key_file(self._keys_dir, "anthropic").exists() or not extras.missing("anthropic"):
            return None
        return extras.needs("anthropic", "waiting summaries with Anthropic")

    def _warnings_now(self, spend: MonthSpend | None = None) -> tuple[str, ...]:
        extra = (self._store_warning,) if self._store_warning else ()
        key = None
        broken = self._config.summary.error
        if self._keys_dir is not None:
            key = key_warning(key_file(self._keys_dir, self._config.summary.provider))
        summary = (self._summary_warning,) if self._summary_warning else ()
        if self._keys_dir is not None and broken:
            summary = (f"waiting summaries off: {broken}", *summary)
        if missing := self._missing_sdk():
            summary = (missing, *summary)
        unpriced = (
            (f"no API price for {', '.join(spend.unpriced)}; left out of this month's figure",)
            if spend is not None and spend.unpriced
            else ()
        )
        return (
            *self._warnings,
            *self._notify_warnings,
            *extra,
            *((key,) if key else ()),
            *summary,
            *unpriced,
        )

    def _spend_by_group(self, spend: MonthSpend, ready: bool) -> dict[GroupKey, float] | None:
        """Each cwd's spend under the project it resolves to; resolved again only when the
        figure or the config changed, not every poll. Until the warmer has asked the resolver
        about every folder (`ready`), the last grouping, else None."""
        seen = self._spend_seen
        if seen is not None and (not ready or (seen[0] is spend and seen[1] is self._resolver)):
            return seen[2]
        if not ready:
            return None
        found: dict[GroupKey, float] = {}
        for cwd, usd in spend.by_cwd.items():
            r = self._resolver.resolve(Path(cwd) if cwd else None)
            found[(r.kind, r.key)] = found.get((r.kind, r.key), 0.0) + usd
        self._spend_seen = (spend, self._resolver, found)
        return found

    def _trends_by_group(self, trends: UsageTrends, ready: bool) -> GroupedTrends | None:
        """The trends under each cwd's project, cached like `_spend_by_group`."""
        seen = self._trends_seen
        if seen is not None and (not ready or (seen[0] is trends and seen[1] is self._resolver)):
            return seen[2]
        if not ready:
            return None
        resolver = self._resolver
        grouped = group_trends(trends, lambda cwd: resolver.resolve(Path(cwd) if cwd else None))
        self._trends_seen = (trends, resolver, grouped)
        return grouped

    def _context_by_group(self, series: ContextSeries, ready: bool) -> GroupedContext | None:
        """Each session under its project, cached like `_trends_by_group`."""
        seen = self._context_seen
        if seen is not None and (not ready or (seen[0] is series and seen[1] is self._resolver)):
            return seen[2]
        if not ready:
            return None
        resolver = self._resolver
        grouped = group_context(series, lambda cwd: resolver.resolve(Path(cwd) if cwd else None))
        self._context_seen = (series, resolver, grouped)
        return grouped

    def _with_context(self, snap: DeckSnapshot, series: ContextSeries, ready: bool) -> DeckSnapshot:
        """The grouped context (today's only), and each agent row's current context."""
        if series.today == date.fromtimestamp(self._clock()):
            snap = replace(snap, usage_context=self._context_by_group(series, ready))

        def row(p: PaneRow) -> PaneRow:
            if p.agent is None:
                return p
            return replace(p, agent=replace(p.agent, context=series.latest.get(p.agent.session_id)))

        groups = tuple(replace(g, panes=tuple(map(row, g.panes))) for g in snap.groups)
        return replace(snap, groups=groups)

    def _with_spend(self, snap: DeckSnapshot) -> DeckSnapshot:
        spend = self._spend()
        if spend is None:
            return snap  # not counted yet
        ready = self._warmer.ready(self._resolver, spend, lambda: _folders(spend))
        trends = spend.trends
        if trends is not None and trends.today == date.fromtimestamp(self._clock()):
            grouped = self._trends_by_group(trends, ready)  # not a stalled day's
            snap = replace(snap, usage_trends=grouped) if grouped is not None else snap
        if spend.context is not None:
            snap = self._with_context(snap, spend.context, ready)
        if spend.since != month_start(self._clock()):
            return snap  # a stalled counter's figure from last month
        by_group = self._spend_by_group(spend, ready) or {}
        groups = tuple(
            g if g.kind == "waiting" else replace(g, spend_usd=by_group.get((g.kind, g.key)))
            for g in snap.groups
        )
        return replace(
            snap,
            groups=groups,
            month_spend=spend.total,
            spend_unpriced=spend.unpriced,
            config_warnings=self._warnings_now(spend),
        )

    def _sample_machine(self) -> MachineSample | None:
        try:
            return self._machine()
        except Exception:  # a sampler bug costs the header, never the deck
            return None

    def _sample_docker(self) -> Sequence[DockerWork]:
        try:
            return self._docker()
        except Exception:
            return []

    def _make_group(self, root: Path) -> Group:
        return group_for(self._resolver.resolve(root), self._home, self._accent_for)

    def _resources(self, snap: DeckSnapshot) -> DeckSnapshot:
        """Docker attributed, Other as the remainder, sparklines and threshold marks."""
        machine = self._sample_machine()
        roots = [p.path for p in self._config.projects]
        roots += [g.key for g in snap.groups if g.kind == "git" and g.key]
        docker = self._sample_docker()
        if snap.error is None:
            snap = account(snap, docker, machine, roots, self._make_group, self._resolver.real)
        else:  # no panes, but a project's containers still run; the rest stays the remainder
            held = account(snap, docker, None, roots, self._make_group, self._resolver.real)
            projects = tuple(g for g in held.groups if g.kind != "other")
            snap = replace(snap, groups=projects, machine=machine)
        self._recent.record(snap)
        if machine is None:
            return snap
        t = derive(self._config.resources, machine.mem_total, machine.n_cpus)
        return replace(decorate(snap, self._recent, t), thresholds=t)

    def _poll(self) -> DeckSnapshot:
        return self._with_limits(self._with_spend(self._with_inactive(self._poll_panes())))

    def _with_inactive(self, snap: DeckSnapshot) -> DeckSnapshot:
        """The configured projects that have no group: no pane open, no container running."""
        seen = {g.key for g in snap.groups}
        inactive: list[Group] = []
        for p in self._config.projects:
            group = self._make_group(p.path)
            if group.kind == "config" and group.key not in seen:
                seen.add(group.key)
                inactive.append(group)
        return replace(snap, inactive=tuple(inactive))

    def _with_limits(self, snap: DeckSnapshot) -> DeckSnapshot:
        """The plan limits `cardak statusline` saved, re-read only when the file changed."""
        if self._limits_file is None:
            return snap
        try:
            st = self._limits_file.stat()
            mtime = (st.st_ino, st.st_mtime_ns)  # each write is a new file (os.replace)
        except OSError:
            self._limits_seen = None
            return snap
        if self._limits_seen is None or self._limits_seen[0] != mtime:
            self._limits_seen = (mtime, load_limits(self._limits_file))
        stored = self._limits_seen[1]
        if stored is None:
            return snap
        return replace(snap, plan_limits=limits_view(stored, self._clock()))

    def _poll_panes(self) -> DeckSnapshot:
        self._reload_if_changed()
        try:
            panes = self._list_panes(self._env)
        except wezterm.WeztermUnavailable as e:
            return self._resources(
                DeckSnapshot(
                    error=str(e),
                    config_error=self._config_error,
                    config_warnings=self._warnings_now(),
                    muted=self._config.notify.muted,
                )
            )
        procs = self._sample([p.tty for p in panes if p.tty])
        sessions = self._sessions()
        summaries, capped = self._summaries(sessions)
        snap = build_snapshot(
            panes,
            procs,
            self._resolver,
            self._claude_lookup,
            self._self_pane,
            self._home,
            accent_for=self._accent_for,
            sessions=sessions,
            summaries=summaries,
        )
        return replace(
            self._resources(snap),
            config_error=self._config_error,
            config_warnings=self._warnings_now(),
            summary_capped=capped,
            summary_limit=self._config.summary.monthly_limit_usd,
            muted=self._config.notify.muted,
        )

    def add_project(self, name: str, path: Path) -> None:
        with self._lock:
            config_mod.add_project(self.config_file, name, path)
            self._reload_if_changed(themes_now=False)

    def toggle_muted(self) -> bool:
        """The deck's `M` (#195): flips [notify] muted, which the hook and the daemon read
        too, and says what it is now. Decided from the file as it is, not from a snapshot."""
        with self._lock:
            self._reload_if_changed(themes_now=False)
            muted = not self._config.notify.muted
            config_mod.set_muted(self.config_file, muted)
            self._reload_if_changed(themes_now=False)
            return muted


def _folders(spend: MonthSpend) -> list[str | None]:
    """Every folder the month's spend, trends and context name, once each."""
    found: dict[str | None, None] = dict.fromkeys(spend.by_cwd)
    if spend.trends is not None:
        found.update(dict.fromkeys(cwd for cwd, _ in spend.trends.cells))
    if spend.context is not None:
        found.update(dict.fromkeys(ln.cwd for ln in spend.context.lines))
    return list(found)
