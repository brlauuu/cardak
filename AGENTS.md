# Repo conventions

cardak is a project-centric deck for WezTerm panes and Claude Code sessions: it groups
every pane by project, jumps to a pane on click, sets a color scheme per project, shows
agent status (working / waiting / idle), and attributes CPU/RAM to the pane that caused it.
`PLAN.md` is the spec; read it before starting on a milestone.

## Stack
- **Python 3.13**, managed with **uv** (`uv run`, `uv add`; never pip into the system).
- **Textual** for the TUI, served in a browser via `textual-serve`.
- **Pillow**, **pyfiglet** and **resvg-py** for the project background's art (#9), imported only
  where art is made.
- **Extras (#131):** `background` (Pillow, pyfiglet, resvg-py) and `anthropic` (the SDK) are
  optional dependencies, `all` both; the base install has neither. An extra's library is imported
  only inside the code that needs it, after `cardak.shared.extras.missing(<extra>)` said it is
  there; a missing one is a hint naming `extras.INSTALL`, never an ImportError. Develop with
  `uv sync --all-extras` (uv has no default extras). CI's `test` job has every extra; `base` has
  none and runs the suite (`tests/conftest.py` leaves out `test_ascii_art` and `test_backgrounds`
  there; other tests needing one `importorskip`). Tests count the anthropic extra as installed
  (their summarizers are fakes); `block_extra(<name>)` makes one missing. Measured 2026-11-11:
  `shared.extras` adds ~0.3 ms to the hook's imports and its lookup 0.14 ms to a ping.
- **psutil** for processes, **SQLite** for storage, TOML config at `~/.config/cardak/projects.toml`:
  read with `tomllib`, new projects appended with `tomli-w`, existing keys edited in place with
  **`tomlkit`** (keeps comments and layout).
- **WezTerm** is the only supported terminal (`wezterm cli` plus a generated Lua module).
- Developed and tested on Kubuntu 24.04, KDE Plasma 5.27 on **X11**, WezTerm 20240203.

## Layout
```
pyproject.toml
src/cardak/
  cli.py                  # cardak [tui] | hook | summarize | daemon | hooks … | skills … | resources … | web … | wezterm install | themes …
  core/{config, resolver, snapshot, source, filter, navigate, themes}.py
  core/{agents, store, alerts, focus, hook}.py         # M4: agent status
  core/{summary, summarize}.py                         # #30: waiting summaries
  core/{accounting, resources, recent}.py              # M5: resources
  core/{watch, daemon}.py                              # M5: alerts and the background service
  core/{history, crash, eventlog}.py                   # M5: history, crash reports, the event log
  core/{checkpoint, recap}.py                          # M6: checkpoint & recap
  core/{prices, spend}.py                              # #29: this month at API prices
  core/trends.py                                       # #88: usage per project and day
  core/context.py                                      # #86: each session's context over the window
  core/{limits, statusline, hooklog}.py                # #70: plan limits, `cardak statusline`, hook.log
  core/cleanup.py                                      # #65: where `x` opens /repo-cleanup
  core/work.py                                         # #120: what `w` in the PM view types
  core/{pm, pm_done, pm_service}.py                    # #68: the PM view's board, done column, refreshes
  core/detail.py                                       # how `i` and the web view word a session
  core/{ascii_art, backgrounds}.py                     # #9: each project's art, made once, and its image
  collectors/{wezterm, processes, claude, hooks, transcripts, machine, docker, journal}.py
  collectors/{handoff, git}.py                         # M6: the handoff note, read-only git
  collectors/desktop.py                                # #182: `xdg-open` for a text file
  collectors/{usage, prices}.py                        # #29: per-reply usage, LiteLLM's price list
  collectors/soundpacks.py                             # #91: the user's openpeon sound packs
  collectors/limits.py                                 # #70: plan limits in the status line input
  collectors/github.py                                 # #68: issues and PRs through `gh api graphql`
  collectors/{logos, fonts}.py                         # #9: README images, the monospace font
  ui/{app, widgets, theme_picker, detail, events, history, plot, confirm, recap}.py
  ui/art_pane.py                                       # #182: the Art pane of the theme and art dialog
  ui/machine_pane.py                                   # #185: the machine's section of the wide deck's side pane
  ui/summaries.py                                      # #47–#49: `s`, the summary providers
  ui/pm.py                                             # #68: `p` / `P`, the PM view
  ui/footer.py                                         # #179: the footer every screen shows, wrapped into rows
  ui/qr.py                                             # #189: `m`, the phone page's QR code and link
  ui/context_plot.py                                   # #86: one project's sessions over a day
  web/{view, server, key, lan}.py, page.html          # M7: the read-only page for phones
  web/icon.svg, icon-180.png                          # #106: its favicon and home-screen icon (copies)
  wezterm/{cardak.lua, generate.py, install.py, schemes.py, tint.zsh}
  shared/files.py         # #137: `write_atomic`, the one atomic write; stdlib only
  claude/install.py       # M4: cardak's hooks in ~/.claude/settings.json
  claude/statusline.py    # #70: wraps statusLine.command in ~/.claude/settings.json
  claude/skills.py        # M6: installs claude/skills/{checkpoint,where-were-we}/SKILL.md
  systemd/install.py      # M5: cardak.service, and WezTerm's OOMPolicy check
  llm/anthropic.py        # #30: the Anthropic summarizer (SDK imported lazily)
  llm/{ollama, openai, codex, http}.py  # #47–#49: the other summary providers (stdlib HTTP, `codex exec`)
  sounds/*.wav            # generated by scripts/make_sounds.py
spikes/                   # M0 throwaway scripts (PEP 723 inline deps: `uv run spikes/x.py`)
site/index.html, assets/   # #66: the landing page and the logo (served at brlauuu.dev/cardak)
site/assets/screens/       # #106: the carousel's screens, generated by scripts/make_screens.py
scripts/{build_site, make_brand_pngs}.py  # #66: _site/ with the version filled in; the PNG icons
scripts/make_screens.py    # #106: the deck and the phone page on invented data, as WebP
.github/workflows/pages.yml               # #66: publishes the page to GitHub Pages
tests/                    # mirrors src/cardak; fixtures/ holds sanitized recordings
```

## Code
- Small, single-purpose modules.
- **Layering:** `cli → {ui, web, wezterm, claude, llm, systemd} → core → collectors`. `core` never
  imports `ui`, `cardak.web`, `cardak.wezterm`, `cardak.claude`, `cardak.llm` or `cardak.systemd`, `collectors`
  import nothing from cardak, and `wezterm/` (the Lua module and its installer), `claude/` (the
  hooks installer), `llm/` (model providers for waiting summaries) and `systemd/` (the alert
  service's unit) import nothing from cardak, except `shared/`: stdlib-only helpers every layer
  may import, which import nothing from cardak themselves (#137). Every file cardak writes goes
  through `shared.files.write_atomic` (a temp file beside it, then `os.replace`; through a
  symlink; mode kept, or forced with `mode=` for keys). `tests/test_layers.py` checks these
  rules. `core`
  defines the `Summarizer` protocol; `cli.py` hands it a provider. `core/filter.py` is core's only
  Textual import (`textual.fuzzy`). `cli.py` is the only module at the
  package root besides `__init__.py`; anything else at that level makes `src/cardak`
  and its subpackages import each other (a directory-level cycle enola reports).
- **One interface per external format.** All WezTerm invocation and parsing lives in
  `collectors/wezterm.py`; all Claude Code parsing lives in `collectors/claude.py`
  (session files), `collectors/hooks.py` (hook payloads), `collectors/transcripts.py` and
  `collectors/usage.py` (token usage and prompts, #29), `collectors/limits.py` (the status line
input, #70), `collectors/github.py` (every `gh` call, #68).
  Nothing else touches raw `wezterm cli` output or reads files under `~/.claude/`; the one
  writers there are `claude/install.py` and `claude/statusline.py` (#70). Neither format is a stable API. Sound packs'
  `openpeon.json` is read only in `collectors/soundpacks.py` (#91). `xdg-open` is run only in
  `collectors/desktop.py` (#182).
- Read-only by default: the deck observes and focuses panes; it does not launch or drive agents.
  Three exceptions, each after the user confirms it in a dialog: `c` (M6) types `/checkpoint` into
  an agent pane, and `x` (#65) opens a shell tab in a project (`wezterm cli spawn --cwd`, in the
  window of the project's first or selected pane, else the deck's, else a new window outside
  WezTerm; a row under "Waiting on you" counts as its project's) and types
  `claude /repo-cleanup` into it. Typing into the shell, rather than spawning `claude` directly,
  gives Claude the user's PATH and rc files and leaves the tab open when it exits.
  A third, `w` in the PM view (#120), opens such a tab for a todo issue's project and types
  `claude '<[pm] issue_command with {number} filled in>'` (`core/work`, shell-quoted; default
  `/issue-to-pr {number}`, a skill cardak doesn't ship). It never types into a running session.
  Opening a file from the theme and art dialog (`e`, `c`, #182) hands its path to `xdg-open`:
  nothing is typed anywhere, so it asks nothing.
  A fourth, Enter on an inactive project (#186), opens a plain shell tab in its folder (in the
  deck's window) and jumps to it; nothing is typed into it.
- **Inactive projects (#186):** `LiveSource._with_inactive` puts every configured project with
  no group (no pane, no container) on `DeckSnapshot.inactive`, in config order, as pane-less
  `config` groups. They are deliberately not in `groups`: accounting, history, alerts, crash
  reports, the top bar's counts and the web view read `groups` only and stay as they were. The
  deck lists them under one foldable "Inactive" node below the groups (`snapshot.INACTIVE` is
  that heading's group, never in a snapshot); a line there keeps the node id its project's row
  has when active (`g:config:<path>`), so the cursor stays on it when its first pane opens.
  `x`, `p`, `n`, `t` and `r` act on such a line as on a project's; `/` keeps the ones whose
  name or path matches, never as the best match; the waiting-only views leave them out.
- Never edit `~/.config/wezterm/wezterm.lua`, `~/.claude/settings.json` or anything else
  under `~/.config` or `~/.claude` without asking. Generated files go to a path the user
  `require`s or opts into.

## Tests
- **pytest**, tests in `tests/`, mirroring `src/cardak/`.
- Parsers are tested against **recorded fixtures** in `tests/fixtures/`, never against the
  live machine. When a format surprises you, record it as a new fixture first, then fix.
  `spikes/out/wezterm_cli_list.json` is the first one.
- CI (from M1) runs `ruff check`, `ruff format --check`, `pyright` and
  `pytest --cov --cov-branch --cov-fail-under=80`. Don't lower the floor to get green;
  cover the code or explain the exclusion here.

## WezTerm (measured in M0, see PLAN §4)
- **Always call `wezterm cli --no-auto-start`.** Without it, a `wezterm cli` call with no
  GUI running silently spawns a headless `wezterm-mux-server`, which then shadows the
  real GUI for later calls.
- **Outside a WezTerm pane, `wezterm cli` does not find the GUI.** It only tries the mux
  socket `$XDG_RUNTIME_DIR/wezterm/sock`. Set `WEZTERM_UNIX_SOCKET` to the GUI's
  `gui-sock-<pid>` in the same directory, and re-resolve after a connection failure (the
  pid changes when the GUI restarts). Inside a pane the variable is already set.
- **Jumping** (`core/navigate.py`): `activate-pane` selects the pane but does not raise
  its window, so the deck then writes `OSC 1337 SetUserVar=cardak_focus=base64(<pane_id>:<nonce>)`
  to its **own** `/dev/tty`, and `cardak.lua` (shipped in `src/cardak/wezterm/`) raises the
  target window. It never writes to another pane's tty. KWin allows the raise because the
  request comes from the focused WezTerm window (verified live in M2). From anywhere else
  (the browser front-end, M7), use the EWMH `_NET_ACTIVE_WINDOW` request with source=2
  (`spikes/02_activate_pane.py --fallback`).
- `cardak wezterm install` installs `cardak.lua` (only over a file starting with
  `-- cardak: generated`, else `--force`); users add `require('cardak').apply(config)` to
  `wezterm.lua` themselves. cardak never reads or edits `wezterm.lua`.
- **Textual gotchas (M2):** `AUTO_FOCUS` focuses the first focusable widget in compose
  order even when it is hidden, so the deck focuses its tree explicitly on mount; and
  `Tree.clear()` leaves the cursor on no line, so a rebuild without a target puts it on row 0.
- The X11 window title is the **active pane's title**; `set-window-title` does not change it.
- **Tab titles (#31, module 4):** `cardak.lua` registers `format-tab-title`, and WezTerm runs only
  the **first** handler registered for it, so a user's own handler after `apply` is silently dead;
  `apply(config, { tab_titles = false })` opts out. Returning `nil` keeps WezTerm's title (other
  folders, a title set with `set-tab-title`). Git roots are found in Lua (a `.git` file or dir
  up the tree, cached per directory, "none" for 30 s), not by running git: the handler runs on the
  GUI thread. Known gaps: a hung network mount in a tab's cwd blocks that first lookup, and a cwd
  reached through a symlink is named by its logical path (the deck resolves the real one).
- **Project lookups are bounded** (`resolver.Bounded`, #111): a pane's real path and its git root
  are looked up on a thread, waited for 0.5 s at most, and kept once they come. A hung network
  mount blocks a stat, and git and the wait after killing it, in the kernel, where no timeout of
  their own reaches; until that lookup returns, the pane is Other and nothing is asked again. A
  configured project whose path hung while its resolver was built keeps the unresolved path until
  the next config change.
- **The deck's layout (#122):** each tree row is a `widgets.Row` (left text, fixed-width
  columns), joined by `fit_line` to the line's width, which the deck computes from its width
  (`DeckApp._line_width`: the tree keeps `GUTTER` cells for its scrollbar, a project line starts
  2 cells in for its fold arrow, a pane line 4, measured on Textual 8.2.8). From `WIDE_AT` (120)
  columns "Waiting on you" and the machine line move to `#side` (a second `Tree`, `#waiting`),
  and every action reads its line through `_cursor_node()`. In `on_resize`, `App.size` still
  has the old width: use the event's. A rebuild with eight projects took ~4 ms (2.2 ms before).
  After the side pane shows or hides, new tree nodes can still have no line one refresh later,
  so `_move_cursor` retries (up to 3 refreshes) and drops a move a later rebuild made stale.
- **The machine's section (#185):** under 120 columns the machine is one line above the tree
  (`widgets.machine_label`); in the side pane it is `ui/machine_pane.MachinePane` under the waits:
  a figure line and a 3-row braille plot (`ui/plot.braille`) each for CPU (of 100%) and RAM (of
  `MemTotal`) over `MachineView.{cpu,ram}_series` (`Recent`'s last 120 polls, ~4 min), a swap line
  on a machine with swap, and the three projects using the most RAM, then Other. `SidePane`
  gives it half the pane's height on each resize (its top border included), so the waits keep
  the other half; with less than it needs, `machine_lines` drops the projects (from the last line up: Other, then the smallest),
  swap, the plots' rows (both together) and then the plots. The title, the two figures and a
  full swap always stay, so in a pane under 8 rows it takes more than half.
- `cwd` in `wezterm cli list` comes from OSC 7, so it follows the shell, not the foreground
  process. Fallback when it is missing: `/proc/<pid>/cwd`.

## Themes (M3)
- Files cardak writes (all atomic, through symlinks, mode kept; never over a file whose first
  line lacks cardak's marker, except a CLI command given `--force`; only when content changes):

  | Path | Written by | Content |
  |---|---|---|
  | `~/.config/wezterm/cardak.lua` | `cardak wezterm install` | static module: focus, theming, preview, tab titles |
  | `~/.config/wezterm/cardak_projects.lua` | deck on every config change; `cardak themes apply` | project path → name, scheme and background image, every project, and `background_opacity` (only when cardak.lua is installed there) |
  | `~/.config/cardak/tints` | same | `path<TAB>#rrggbb` for the zsh hook |
  | `~/.config/cardak/logos/<slug>.txt` | the deck's theme writer and `cardak themes apply`, **once** per configured project with its background on, opened with `x` (never over an existing file, never again: the user's from then on) | the project's ASCII art (#9): its logo's, else its name in figlet letters |
  | `~/.local/state/cardak/backgrounds.json` (+ `backgrounds.lock`) | same, atomically and through a symlink, when a project's art was made, under `flock` on the lock file around the read-modify-write (#130) | `{"version": 2, "generated": {<real project path>: "<file>.txt"}}`: so a deleted art file stays deleted, and a project keeps its file when it is renamed or a same-named one is added; unreadable → a warning and no art made |
  | `~/.cache/cardak/backgrounds/<hash>.png` | same, and the picker's previews; each write removes the ones no project uses that nothing drew or showed for an hour (`PRUNE_AFTER_S`; a reused one is touched), so a shown preview stays (#127) | the art drawn in the scheme's foreground, listed in `cardak_projects.lua` with its size in cells |
  | `~/.config/cardak/tint.zsh` | `cardak themes zsh` | the opt-in per-pane tint hook |
  | `~/.config/cardak/web_key` | `cardak web setup` (mode 0600; `--new-key` replaces it) | the web view's key; `cardak daemon` reads it at start and refuses it with group/other bits |
  | `~/.config/cardak/anthropic_key` | the user, or the deck's Summaries screen (`s`, #47–#49: atomic, mode 0600); read by `cardak summarize` and the screen's test, refused with group/other bits | the Anthropic API key for waiting summaries |
  | `~/.config/cardak/{fireworks,openai}_key` | the deck's Summaries screen, or the user (same rules as `anthropic_key`; `openai_key` is optional) | the key of that summary provider (#48) |
  | `~/.cache/cardak/schemes-<wezterm version>.json` | scheme probe | built-in schemes and their colors |
  | `~/.cache/cardak/github/<owner>__<repo>.json` | the deck's PM view, after each GitHub read (#68) | that repository's last fetch (open issues and PRs, the last 7 days' merges and closes), its error, and the done column with the hash of its input |
  | `~/.local/state/cardak/pm.json` | the deck's PM view, atomically, when the board changes (#68) | the board the deck shows; `cardak daemon` reads it for `GET /api/pm` and never reads GitHub |
  | `~/.cache/cardak/prices.json` | the deck and `cardak daemon`, at most daily while one runs (#29) | the Anthropic entries of LiteLLM's price list |
  | `~/.local/state/cardak/cardak.db` | `cardak hook`; the deck (`seen_at`, `dismissed_reports`); `cardak summarize` (`summaries`); the deck's PM view (`pm_summaries`, #68); `cardak daemon` (`resource_events`, `resource_minutes`, `resource_days`); the deck and the daemon (`claude_replies`, `claude_prompts`, `transcript_offsets`, #29) | agent sessions and raw hook events (7 days); waiting summaries with their cost or error (62 days); resource alerts, crash reports and per-minute / per-day usage per project (30 days); one row per Claude Code reply and per typed prompt (62 days; both feed the usage trends, #88) and how far each transcript was read; the keys of the replies that were a subagent's and the one-time passes that filled them in (`claude_sidechain_replies`, `usage_backfills`, #86); the PM view's done summaries with their cost or error (`pm_summaries`, 62 days, schema 7, #68). `user_version` is the schema; `application_id` the oldest schema whose code can still use the file (`MIN_READER`, #54): an older cardak opens a newer file when that allows it, without upgrading it. Only a new table is safe for older code; any change to an existing table, a new column included, must raise `MIN_READER`. Opening a current file writes nothing (no write lock needed) |
  | `~/.local/state/cardak/limits.json` (+ `limits.lock`) | `cardak statusline` (#70), atomically, mode 0600, under `flock` on the lock file | the 5-hour and weekly windows (`used`, `resets_at`) merged across sessions, and `read_at`; the deck and the web-enabled daemon read it when it changes |
  | `~/.local/state/cardak/focus` | `cardak.lua` (module 3), via `focus.tmp.<gui pid>` (`wezterm.procinfo.pid()`, checked on 20240203) | `# cardak-focus: 1`, then the last 64 `<pane_id|none> <unix_ms>`; several GUIs share it, last writer wins (#43) |
  | `~/.local/state/cardak/wezterm_dir` | `cardak wezterm install [--dir]` | the directory `cardak.lua` was installed to; the deck, `themes apply` and `themes zsh` use it while `cardak.lua` is there, else `~/.config/wezterm` (#19) |
  | `~/.local/state/cardak/daemon.lock` | `cardak daemon` | empty; locked while a daemon runs, so a second one exits |
  | `~/.config/systemd/user/cardak.service` | `cardak resources install` / `uninstall`, after asking (or `--yes`) | runs `cardak daemon`; first line `# cardak: generated` |
  | `~/.local/state/cardak/hook.log` | `cardak hook`, `cardak summarize`, `cardak statusline` (#70); the deck's spend counter (#29, a lasting problem once per cause, #114) and PM view (#68) | tracebacks and ignored payloads; restarted past 1 MB |
  | `~/.claude/settings.json` | `cardak hooks install` / `uninstall` only, after asking (or `--yes`) | cardak's entries only; a `.cardak-backup-<time>` copy first |
  | `~/.claude/settings.json` → `statusLine.command` | `cardak statusline install` / `uninstall` only, after asking (or `--yes`) | `<cardak> statusline --then '<the user's command>'`; nothing else in `statusLine` or the file (#70); uninstall removes a `statusLine` cardak added whole, other keys added to it since included, and lists them in what it asks (#118) |
  | `~/.claude/skills/{checkpoint,where-were-we}/SKILL.md` | `cardak skills install` / `uninstall`, after asking (or `--yes`) | the bundled skills; `<!-- cardak: generated -->` after the frontmatter (only those files are replaced or removed; `--force` replaces others) |
  | `<project or worktree>/.cardak/handoff.md` (+ `.cardak/.gitignore` = `*`) | the `/checkpoint` skill (Claude), never cardak; read by the deck's recap and `/where-were-we` | dated entries, newest last |
- The deck's own config writes (`a`, the picker, the Summaries screen) run on the UI thread and
  only re-read the config; the theme files and any new art are written by the next poll, on its
  worker (`LiveSource._themes_due`): making one project's art took 80–150 ms (#129).
- `cardak.lua`'s second line is `-- cardak-module: N`. Bump `MODULE_VERSION`
  (`wezterm/generate.py`) whenever the Lua module gains a feature the Python side relies on,
  or a fix users get only by reinstalling it (#128); the deck and `cardak themes apply` tell users with an older module to re-run
  `cardak wezterm install`.
- The scheme list comes from a headless probe: `wezterm --config-file <probe> ls-fonts`
  evaluates a config that dumps `wezterm.color.get_builtin_schemes()`, without opening a window.
- Preview is keyed by **project path** (`cardak_preview` user var with JSON), lives only in
  WezTerm's Lua state, and is cleared by any config reload, which is also what saving does.
- **Project background (#9, module 5).** Measured on WezTerm 20240203 (`spikes/07_background.py`):
  `set_config_overrides{ background = {…} }` works per window; the layer list needs the scheme's
  background color as its first layer, and the image layer needs **both** `width` and `height` in
  cells (`'32cell'`; one alone stretches it); per-layer `opacity` works; an OSC 11 pane tint is
  no longer visible once layers are set. `sync` sets it next to the scheme and leaves a window
  alone whose `background` override it didn't set. The first layer's color is the scheme's from the
  user's `color_schemes` (read at each sync, so ones set after `apply` count), else the built-in
  list, else the window's effective config, which still has the previous scheme during the sync
  that switches it (#128, module 6). A position (a project's `background_position`, else
  `[background] position`) is `[columns, rows]`, each axis on its own: a number aligns the image
  `Right` with offset `-<cols>cell`, or `Top` with `<rows>cell`; a name (`config.COLUMNS`:
  left / center / right, `ROWS`: top / center / bottom) aligns it `Left` / `Center` / `Right` or
  `Top` / `Middle` / `Bottom` at `1cell`, `0cell` and `-1cell`, so `["right", "bottom"]` is the
  default (#168, module 8). Measured on 20240203 (`spikes/08_background_position.py`,
  `09_background_align.py`): every offset is added to its alignment (a positive horizontal one
  pushes right-aligned art past the edge), and art outside the window is clipped (#132).
  In the theme and art dialog (below) the arrows move the art over `config.SPOTS` (the nine
  named spots, `config.step_spot`; #175, module 9), previewing each: a preview's `position`
  wins over the project's in `position_for`. A save writes `background_position` only when the
  art was moved, and the default (`[background] position`, else bottom right) as no key, so the
  project follows the default again. With the switch off the arrows do nothing, and a move made
  before it was turned off is not saved.
  With `[background] enabled = false` the dialog's Art pane shows that reason in place of its switch and grid, and its previews carry no art; the art line names a file only once its art was made (#126).
- **The theme and art dialog (#182)**, `t` on a project (`ui/theme_picker.py`, its right half
  `ui/art_pane.ArtPane`): Schemes on the left (filter, list, live preview), Art on the right
  (space: the switch; arrows: the spot; `r`: back to the spot it opened with, which is how a
  numbered position survives a stray arrow; `e` / `c`: open the art file / `projects.toml`).
  Typing `none` in the filter finds that row and highlights it (a real list has ~900 schemes; a prefix of it lists the row last, and it is never fuzzy-matched: `one` is One Dark's); PageUp/PageDown page the list. Tab switches panes; Enter is a priority binding and saves both from anywhere; the dialog's
  last line names the keys (it covers the deck's footer) and its top right says what isn't
  saved. Under `SIDE_BY_SIDE_AT` (100) columns the Art pane goes below the list. Enter can arrive
  before the filter's `Input.Changed`: `action_save` refills the list when the text it was
  filled for is stale.
  The first row is **"none"**: no scheme of the project's own, saved as no `theme` key
  (`set_project_theme(…, None)`), labelled with what the windows then get
  (`LiveSource.inherited_theme`, the same order as `cardak.lua`'s `scheme_for`: the nearest
  other themed project around it, else `[defaults] theme`, else WezTerm's own colors). The
  project's own scheme is always a row and the one highlighted at open, even before the list
  loads or when WezTerm doesn't know it, so an art-only save never changes the theme. A git
  repo that is no project yet is saved as one only when there is something to write, and its
  art is not previewed (`Tools` knows configured projects only).
  Previewing "none" is a `cardak_preview` request with `"scheme": false` (**module 10**):
  `scheme_for` skips the project at the preview's path; its `background` and `position` still
  count. A module 9 takes `false` for a clear. Every scheme `sync` puts on a window is noted in
  `wezterm.GLOBAL['cardak_scheme:<name>']`, which survives config reloads: a removed theme is in
  no table after the reload, and the window would otherwise keep it as someone else's (found in
  the live check: "none" saved, the window stayed Dracula). A scheme the
  window already has from an older module is noted on the next sync. The art's preview color for "none" is the default
  theme's, else the fallback, as `backgrounds._color` gives a saved unthemed project.
  Files open through `collectors/desktop.open_file` (`xdg-open`, detached, waited for 3 s on a
  worker: a non-zero exit or a missing `xdg-open` is an error notice with the full path; one
  still running is the app itself). `cli.py` hands it to the deck as `open_file`.
  Logos: README images first, then tracked files named logo / mark / icon (`git ls-files`),
  skipping wordmarks (art under 8 rows) and
  broken files; an opaque tile (an app icon) is read by the mark inside it. Measured on the
  dev machine: `cardak themes apply` making four projects' art took 0.6 s.
- Live checks with a user WezTerm already running: start the test GUI with
  `--always-new-process`, address it through its own `gui-sock-<pid>`, and capture windows
  filtered by `_NET_WM_PID`, so nothing touches the user's windows.

## Claude Code (measured in M0)
- `~/.claude/sessions/<pid>.json` maps a running `claude` pid to `sessionId`, `cwd`,
  `status` and `name`. It is written **after the first prompt**; before that there is only
  a `<pid>.<hash>.key` file.
- A `claude` process's child tree includes its MCP servers (`npm exec @playwright/...`).
  Don't attribute their CPU/RAM to the agent's work.

## Agent status (M4)
- Claude Code runs `cardak hook` (registered by `cardak hooks install`) on every hook event.
  It parses the payload, applies `core/agents.apply` inside a SQLite `BEGIN IMMEDIATE`
  transaction, and on a transition **into** waiting spawns `notify-send` and a sound
  detached. **It always exits 0 and prints nothing**: stdout can reach the conversation
  and exit code 2 on `PreToolUse` blocks the tool. Failures go to `hook.log`, and so do
  payloads it ignores: unparseable stdin (parsed before the store opens, so garbage creates no
  database) and event names outside `HANDLERS` and `IGNORED_EVENTS` (#46). A kind change inside
  one wait is a quiet ping: a new summary for the new `status_since`, no second notification (#56).
- Hook processes and the deck share `cardak.db` (WAL, 2 s busy timeout). The deck decides
  "seen" (jump, or ≥ 1 s of focus from the focus history) and writes `seen_at`; hooks never do.
  `Store.mark_seen` gets the `status_since` the deck saw and does nothing if the session has
  moved into a newer wait since (#37).
- `SessionStart` with `source: compact` (auto-compaction, mid-turn) changes nothing (#36). A
  manual `/compact` (recorded 2026-11-09, Claude Code 2.1.319, `tests/fixtures/hooks/*compact*`)
  sends `PreCompact`, `SubagentStop`, `SessionStart` (`source: compact`) and `PostCompact`, with no
  `UserPromptSubmit` or `Stop`, so the wait it was typed into stays as it was. Live
  rows with no event for 7 days are pruned with the ended ones (#38); a killed `claude` sends
  no `SessionEnd`, and after a restart its pane id goes to another pane. A pruned session that
  still runs has no status until its next prompt; `c` and `i` say so, and name
  `cardak hooks install` only when the hooks aren't installed (#110).
- Tests never touch the real state or config dirs: `tests/conftest.py` points `XDG_STATE_HOME`
  and `XDG_CONFIG_HOME` at temp dirs for every test (`tests/test_isolation.py` checks it). A
  test that builds its own env passes both too: a ping with the real key reachable spawns a
  detached `cardak summarize`. A manual `cardak hook` run must set `XDG_STATE_HOME`,
  `XDG_CONFIG_HOME` and `CARDAK_CONFIG` to scratch paths.

## Notification sounds (#91)
- Three themes, each `[notify] <theme>_sound` = `"random"`, `"off"` or a name: **waiting** (the
  hook's ping), **memory** (`core/daemon.THEME_BY_KIND`: the `memory`, `big` and `growth` alerts,
  and a loud crash report) and **other** (`busy`, `machine_busy`). The old `sound` key stands for
  waiting; a `sound = "off"` with no theme key set silences all three.
- **Mute (#195):** `M` in the deck writes `[notify] muted = true` (`config.set_muted`, through
  `LiveSource.toggle_muted`, which decides from the file and not from a snapshot: a failed
  poll's knows nothing of it) and takes the key out again on the next press; no theme key is
  touched, so unmuting needs nothing remembered. `alerts._play` checks it before anything else
  (no pack is read), which covers the hook and the daemon: both get it with the config they
  already read. `theme_sound` and `alerts.check` don't know about it, so a misnamed sound still
  warns while muted. The top bar's left part ends with "muted"; the footer's label is "Mute"
  in both states (a binding's label is fixed). A `[notify]` written with dotted keys or as an
  inline table is refused before the mute is written (tomlkit took the mute and then couldn't
  take it back); a table the mute itself added goes again with the unmute. The first snapshot
  after `M` may have been built before it, so the deck puts its own state on that one.
- Random's pool (`alerts.theme_pool`): the packs' `input.required` clips plus `sounds_dir` for
  waiting (the five bundled sounds only when no pack has one, which is the pre-#91 pool),
  `resource.limit` clips or `bell` for memory, and `chime` for other. A named sound is a bundled
  stem, a `sounds_dir` file name or `<pack folder>/<stem>`, any category.
- **Packs are the user's, never ours to publish.** They go in `src/cardak/sounds/packs/<folder>/`
  (`alerts.pack_root`), which `.gitignore` lists and `[tool.uv.build-backend]` leaves out of the
  wheel and sdist (`tests/test_packaging.py`). `collectors/soundpacks.py` only reads them: a clip
  outside its pack, missing or of another type is skipped; an unreadable manifest becomes a deck
  warning. They're read once per sound played (the hook only when pinging) and when the deck
  reloads its config. Tests point `pack_root` at an empty folder (`tests/conftest.py`).
- A clip is also named by its file name (`<folder>/A.mp3`); of two with one stem, `<folder>/A` is
  the first by file name (#116). An empty theme key is unset. The deck re-checks the sound
  warnings when `packs_stamp` (the packs' folder and manifest mtimes) or sounds_dir's presence
  changes, not only on a config edit.
- Measured 2026-11-09 (#116), a `Notification` permission prompt that pings, five real packs,
  desktop notifications off and no player on PATH, load 3.4: median 100 ms with `sound = "random"`
  (packs read) against 81 ms with `"off"`, inside the hook's 150 ms budget.
- `pw-play` plays mp3 through libsndfile ≥ 1.1 (1.2.2 here, checked 2026-10-29).

## Claude Code hooks (measured in M4, Claude Code 2.1.306)
- Fixtures: `tests/fixtures/hooks/` (recorded with `spikes/04_record_hooks.py` and
  `claude --setting-sources project --settings <scratch>`, which leaves the user's settings
  and hooks out). Record a new one before handling a payload that surprises you.
- A hook runs as `sh -c` under the `claude` process and inherits its environment, so
  **`WEZTERM_PANE` reaches the hook**; it is the session → pane join.
- Around an approval: `PreToolUse` → `PermissionRequest` → `Notification`
  (`notification_type: permission_prompt`, "Claude needs your permission") → the user
  answers → `PostToolUse`. Nothing fires on the answer itself.
- `AskUserQuestion` goes `PreToolUse` → `PermissionRequest` (same tool) → `PostToolUse`,
  with no `permission_prompt` notification.
- `Stop` carries `last_assistant_message`. A `SubagentStop` (an internal agent) often
  follows it; ignore it. About 60 s after a `Stop`, `Notification` `idle_prompt` ("Claude is
  waiting for your input") fires.
- `/clear` sends `SessionEnd` (`reason: clear`) and a `SessionStart` (`source: clear`) with a
  **new `session_id`** from the same pane.
- **`cardak hook` budget: < 150 ms.** Claude Code runs it synchronously, 2–3 times per tool
  call. Measured median 87 ms (`.venv/bin/cardak hook` with a `Stop` payload, notifications
  off, load 3.2; bare `python -c pass` is 22 ms). `cli.main` dispatches `hook` before
  argparse, every other command imports what it needs inside its function, `config.py`
  imports the TOML writers where it writes, and `core/hook.py` imports `alerts` only to ping.
  `tests/test_cli.py::test_hook_does_not_import_textual` and `::test_hook_imports_only_what_it_needs`
  guard it (`anthropic`, `cardak.llm` and `core.summary(ize)` stay out, ping path included,
  `::test_pinging_hook_imports_no_summarizer`). Check `python -X importtime -c "import cardak.cli"` after adding imports.
- **`cardak summarize <session_id> <wait_since>`** (#30) is spawned detached by the hook on a
  ping, when `[summary]` is on and `~/.config/cardak/anthropic_key` exists. It is not budgeted
  and may import the SDK; like the hook it prints nothing, exits 0 and logs to `hook.log`.
  It reads the key file only (never `ANTHROPIC_API_KEY`), refuses a key with group/other
  bits, and sends only the current turn: M4's `last_message` belongs to the previous turn
  during a mid-turn wait, so that wait reads this turn's assistant text from the transcript.
  The wait is identified by `status_since`, which equals the `ts` of the event that started it.
- `SessionStart` and `SessionEnd` have no `permission_mode`. In `auto` mode, plain `ls` and
  file writes run with no `PermissionRequest`.
- Sessions driven from a pty did not get `~/.claude/sessions/<pid>.json` or a transcript
  file, so don't rely on either existing. `tests/fixtures/transcripts/basic.jsonl` keeps the
  structure of a real transcript, with its content replaced by neutral text. Lines include
  many non-message types (`attachment`, `api-request*`, `mode`, `ai-title`, `last-prompt`,
  `file-history-*`, `queue-operation`, `system`); user lines with `isMeta` are not prompts.

## Checkpoint & recap (M6)
- `/checkpoint` and `/where-were-we` are plain Claude Code skills shipped in the wheel
  (`src/cardak/claude/skills/`) and installed by `cardak skills install`. They don't call cardak.
  Frontmatter keys used (`name`, `description`, `argument-hint`) and `$ARGUMENTS` are from
  code.claude.com/docs/en/skills.md; unknown keys are ignored there. The example entry in
  `/checkpoint` is parsed by a test, so the skill and `collectors/handoff.py` can't drift apart.
- The note lives at the **git top level of the session's directory**, so each worktree keeps its
  own (it goes with the worktree). Recap on a project row gathers the project's and every pane's
  note, newest first. Only `## YYYY-MM-DD HH:MM[ · branch]` headings outside code fences start an
  entry; `-`, `–` or `—` may stand for the `·`, but a heading without the date and time never
  starts one (#112). A fence still open at the end of the note closes nothing (its opening line is
  text), so a forgotten closing fence can't hide every later entry. The skill writes `·`.
- Recap lists at most `recap.COMMITS` (20) commits; git is asked for one more, so the screen says
  "more than 20" when the list was cut. A recap load carries a request number and the screen drops
  an answer older than the latest pick (git for a slow note could otherwise land after a faster one).
- **Sending** (`c`): `wezterm cli send-text --no-paste`, twice: `/checkpoint`, then 150 ms later
  `\r` on its own, so a TUI that treats a multi-character chunk as a paste still sees Enter as a
  keystroke. Measured 2026-10-25 in a headless `wezterm-mux-server` (scratch `XDG_RUNTIME_DIR`;
  Unix socket paths have a length limit, so keep it short): the pane reads exactly the bytes
  sent. Without `--no-paste`, Claude Code's bracketed paste would take it as pasted text.
  Verified end to end the same day against Claude Code 2.1.309 in that mux (scratch git repo, the
  skill as a project skill, `--setting-sources project`): the command submitted, the skill ran
  `date` and git, wrote `.cardak/.gitignore` and an entry the recap parses, and committed nothing.
  A fresh folder first shows Claude Code's trust prompt with "No, exit" highlighted.
- Allowed only at the input box (`core/checkpoint.refusal`): not working, not at a permission
  prompt, and not while any menu or dialog is open. Every wait except a finished turn leaves
  `current_tool` set (the `AskUserQuestion` marker on its `PreToolUse` or `PermissionRequest`, the
  notification type for MCP elicitation dialogs, the tool for a permission), and `Stop`,
  `UserPromptSubmit` and `SessionStart` clear it; `c` refuses whenever it is set, because
  `mark_seen` turns a seen menu idle while it is still on screen. The decision is made again on
  the stored session when the user confirms (`checkpoint.recheck`), since Claude can move on while
  the dialog is open. Hooks can't see a half-typed draft; the dialog says it goes along.
- Recap runs only `git --no-optional-locks` reads (`collectors/git.py`, 3 s timeout) in a worker;
  no `gh`, no network. GitHub is `/where-were-we`'s job, and the PM view's (#68).

## Monthly spend (#29)
- The deck and `cardak daemon` each run a `SpendCounter` thread (`core/spend.background`) with its
  own store connection: every 30 s it reads what `~/.claude/projects/**/*.jsonl` gained since its
  stored offset (files modified this month only; a replaced or shorter file, or one changed since the last pass whose stored offset no longer follows a newline (rewritten in place, #114), is read from 0) and
  stores replies with `INSERT OR IGNORE`, so the two never double the figure. At most 500 replies
  per transaction, for the hooks' 2 s busy timeout. The first pass over a month of transcripts
  took 3.8 s (~480 MB); later ones ~70 ms. Transcripts are read 4 MiB at a time (the biggest is ~80 MB;
  reading them whole took the daemon to 128 MB, chunked it peaks at 50 MB against 38 MB without
  the counter, 0.3% of one core). Nothing in `cardak hook` imports any of it.
- Measured on 2026-10-28 (Claude Code 2.1.3xx): a reply is written once per content block, each
  line repeating `message.id`, `requestId` and `usage` (21k lines, 10k replies); the key is both
  ids, which also dedupes replies copied into a resumed session's file. `usage.iterations` is one
  `message` entry equal to the top-level counts and `advisorModel` carries no tokens of its own,
  so only the top-level counts of `message.model` are priced. `usage.speed` is `standard` or
  absent; `fast` (fast mode) has no price in the list and is reported as unpriced. Half the
  replies send more than 200k tokens, but only `claude-haiku-5-5` has a long-context rate there
  (`*_above_100k_tokens`); the request's whole input (fresh, cache read and written) decides it.
- Not priced: web search and fetch requests (`server_tool_use`). Offsets of deleted transcripts
  are never pruned (a row per file).
- Prices: LiteLLM's `model_prices_and_context_window.json` (Anthropic entries: no `/` in the key,
  `litellm_provider == "anthropic"`), fetched with a 10 s timeout when the cache is a day old,
  retried an hour after a failure, cached atomically; `core/prices.BUILTIN` (the list's values on
  2026-10-28) fills in for models the cache lacks or when there is no cache. A model with no price
  shows as `$412+` and a warning naming it. Tests replace the download and the transcripts root
  (`tests/conftest.py`).
- Cross-checked live on 2026-10-28 against an independent script over the same transcripts and
  price file: $899.30 vs $899.22 (sessions kept running in between); the scratch daemon with the
  web view on showed it on the phone page at 390×844.

### Usage trends (#88)
- The counter builds `core/trends` with the month's figure: per (cwd, local day) over the history
  window (`trends.DAYS` = 30, which `core/history` shares), cost priced per reply as above (so the
  long-context tier and the `+` for unpriced replies match), tokens, replies, prompts and their
  characters, and each day's session ids. It reloads the rows only when `Store.usage_mark()` (the
  newest reply and prompt rowid), the local date or the price table changed: the deck and the
  daemon share the db, so a row the other process stored still counts as a change. Measured on
  2026-10-28: a pass with nothing new takes ~7 ms (#29's took ~70 ms), one with new rows ~160 ms,
  the first over a month of transcripts 5.3 s; the daemon peaked at 54 MB and averaged 1.0% of
  one core over 90 s with sessions running. Re-measured on 2026-11-09 (#115) over 13.5k replies:
  a rebuild took ~0.33 s, of which reading the rows into `Reply` objects 0.18 s (the SQL 0.09 s),
  trends 0.10 s, context 0.015 s. `prices.lookup` checking the exact name before its two regexes
  and slots on `Reply` and `Prompt` brought it to ~0.27 s (and the replies from 9.1 to 8.4 MB).
  The rest is a rebuild from all the window's rows on every change; making it incremental
  (keeping the replies between rebuilds) is the next step if it matters.
- Spend, trends and context name every folder of the month, most with no pane open; resolving
  them took ~0.4 s of git for 99 folders on the dev machine at deck start and after every config
  change. `resolver.Warmer` asks the resolver about them on a thread of its own (one pass at a
  time, 50 ms waited for), and until it's done the poll shows the last grouping, else none (#114).
- `LiveSource` folds cwds into projects (`group_trends`, cached on the trends and the resolver)
  and puts `GroupedTrends` on `DeckSnapshot.usage_trends`, only when it was built today. A
  project's subject is `project:<key>` as in the RAM history, then Other, then All projects
  (every row merged; sessions counted once across cwds and projects).
- The history screen's `c` cycles RAM → CPU → the seven figures (`trends.FIGURES`). Usage bands
  are relative to the busiest day cell of the project and Other rows; All projects is scaled on
  its own. Window figures are the merged window: distinct sessions, weighted averages. Selecting
  a usage cell notifies that day's figures; it opens no plot.
- `GET /api/trends` (Bearer) returns `web/view.trends_json`: names, kinds and per-figure numbers
  only, with `top` as the bar scale. The page fetches it when the Trends sheet opens and every
  30 s while it's open. Checked in headless Chrome at 390×844 and 1180×820 against a scratch
  daemon on 2026-10-28.

### Context usage (#86)
- A reply's context is its request's whole input (fresh, cache read, both cache writes); 0-token
  replies (errors) are dropped. **Subagent replies share their parent's `session_id`** and live in
  `<session>/subagents/agent-*.jsonl` with `isSidechain: true`, at tens of k, so a session's line
  would zigzag through them: `Reply.sidechain` comes from that field, and the store keeps those keys
  in `claude_sidechain_replies` (a new table, schema 6, `MIN_READER` still 1). Spend and the usage
  trends still count subagents: they cost money.
- Replies stored before #86 had no flag. The counter's first pass reads the window's transcripts
  once more and flags what it finds (`spend.SIDECHAINS` in `usage_backfills`); it stores no reply,
  so spend and trends are untouched. An older cardak still running (the daemon right after an
  upgrade) keeps storing subagent replies unflagged, so every counter start also re-reads the
  window's subagent files, the ones below a session's own (~110 MB, ~1 s on the dev machine).
- Compactions and clears are never recorded: a **drop** is a reply under half of the previous one
  when that was over 100k (`context.drop_indices`). Measured on 2026-10-29 over 30 days of the
  developer's main-thread replies, it matched Claude Code's own `compact_boundary` record 29 of 30
  times once 0-token replies were dropped; all 30 were automatic, at 205k–597k, which is why no
  "max" line is drawn. A session **ends** on the day of its last reply once that is an hour old, so
  the counter also rebuilds every 10 minutes (`built_on` has `now // 600`).
- `LiveSource` groups the series per project (`group_context`, cached on the series and the
  resolver) onto `DeckSnapshot.usage_context` and puts each agent's latest context on
  `AgentView.context`. The history screen's `c` ends on **context** (fixed bands 50k/100k/200k/400k),
  the highlighted cell's day goes to the hint line, Enter opens `ContextPlotScreen`.
- `/api/trends?context=1` carries `context` (without the query it is `null`, though the figure is
  listed: it is most of the bytes, and the page asks only while that figure is shown): per project
  the day numbers and indices into one `lines` list, each session's points sent once (at most
  `view.MAX_POINTS`, both sides of every drop kept) as whole seconds from the window's first midnight,
  with `day_starts` for each local midnight: a 30-day window can cross a DST change, and cutting days
  at i × 86,400 s put a 09:00 session at 10:00 (seen live). No session ids or paths go out. The page
  draws it as inline SVG; `test_page_is_self_contained` allows SVG's namespace string, never fetched.
- Checked on 2026-10-29 against a scratch daemon on synthetic transcripts with subagent files, in
  headless Chrome at 390×844 and 1180×820, and the deck headless. A screenshot script that only
  changes the URL's `#k=` fragment does not reload the page: reload explicitly.

### Summary providers (#47–#49)
- `[summary] provider` names the one provider in use (`anthropic`, `ollama`, `fireworks`,
  `openai`, `codex`; absent means `anthropic`); each set up has a `[summary.<name>]` table
  (`url`, `model`). Keys live in `~/.config/cardak/<name>_key`, never in `projects.toml`. A
  problem in a provider's settings is `SummarySettings.error`, not a `ConfigError`: the rest of
  the file loads and summaries are off with a warning, so the hook can't fall back to
  `Config()` and keep sending Anthropic summaries.
- **Readiness** (`config.summary_ready`, the hook's and the deck's gate): enabled, no error, and
  the key file exists for anthropic and fireworks. Config and a `stat` only, nothing imported on
  the hook's path. anthropic counts as set up when its key exists, any other when it has a table.
- Providers are in `llm/` (nothing from cardak); `cli._make_summarizer` builds one per name and
  hands `cardak summarize` and the deck (`ProviderTools`) the factory, so `ui/` never imports
  `cardak.llm`. Ollama gets `"think": false`: measured 2026-10-30, `gemma4:e4b` with thinking
  spent its 80 s on reasoning and answered nothing. `codex exec` runs with `--ephemeral
  --sandbox read-only --skip-git-repo-check --ignore-rules --json -o <file>` in an empty
  temporary directory with the prompt on stdin; it still runs the user's own Codex hooks
  (they wrote files into that directory, which is deleted afterwards). It runs in a session of
  its own (`codex.run_in_group`): `codex` is a Node wrapper around the native binary, so a
  timeout kills the whole group. Its errors come from stderr, else the `--json` events'
  `turn.failed` / `error`. On `api.openai.com` the token limit is `max_completion_tokens`
  (current models refuse `max_tokens`); other compatible servers get `max_tokens`.
- **Cost:** anthropic from `core/prices` per model; fireworks from LiteLLM's
  `fireworks_ai/<model>` entries (no cache rates: input and output only); openai only when the
  URL's host is `api.openai.com`; ollama, codex, other servers and unlisted models $0, which the
  screen says ("the monthly cap doesn't cover it").
- Measured 2026-10-30 on the dev machine (CPU only), the screen's sample wait: `gemma4:e4b`
  ~2 s warm, 27 s on the first call (the model loads; the limit for ollama and codex is 60 s);
  `qwen2.5:3b` ~2 s; Codex ~10 s and ~26k input tokens of the plan per summary. The small
  models' lines were less faithful (one said the folder was "cleaned" while it was still
  asking); Codex's were the best.
- A write to `projects.toml` through tomlkit keeps the blank lines and comments that end a table
  with whatever follows them (`config._take_trivia`): tomlkit stores them in the table above, so a
  provider table added, replaced or removed would carry off or drop the comment introducing the
  next table (#119). The price cache is replaced once when it holds Claude's prices only (0.14's).
- The screen's reads (`summary_settings`, `is_set_up`, `has_key`, `key_path`) take no lock: a poll
  holds `LiveSource._lock` throughout, and they read only the config a reload replaces whole.
  The month's spend is read on a worker (it uses the poll's store connection); saves still take
  the lock on the UI thread, once per key press.
- The Summaries screen's test sends `summary.SAMPLE_INPUT`, a made-up wait, never a session's
  text, from a worker thread; it is not stored and not counted. Textual selects an `Input`'s text
  on focus, so a key typed into a just-focused field replaces it.

### PM view (#68)
- `P` / `p` in the deck (`ui/pm.py`), the Projects sheet on the phone. `n` there and in the deck opens
  `github.com/<repo>/issues/new` for the band's or line's project in the browser (`pm.new_issue_url`,
  from the board's repository, #166); nothing is read from GitHub for it. `core/pm_service.PmService`
  runs on a thread of the deck only, with its own store connection; the daemon only serves the
  board file the deck writes (`BoardFile`, `/api/pm`), so with the deck closed the phone shows the
  last board and its age.
- **GitHub**: `collectors/github.py` runs `gh api graphql` (20 s timeout), one query per repository
  plus one per further page of open issues or PRs (100 a page). Checked 2026-10-31 with gh 2.45:
  `gh pr list --json` has no `closingIssuesReferences`, GraphQL does. Merged PRs and closed issues
  are the 50 most recently updated, kept when within 7 days; `NOT_PLANNED` closes are left out.
  Measured: a fetch of this repository took 0.84 s. `gh` reads its login from `XDG_CONFIG_HOME/gh`,
  so a live check with a scratch `XDG_CONFIG_HOME` needs `GH_CONFIG_DIR` pointed at the real one
  (read-only) or it shows gh's "gh auth login" line, which is that error path.
- **When**: at deck start if the cache is over `REFRESH_EVERY` (1 h) old, then hourly, on `R`
  (the deck's refreshes everything, the one-project screen its project), 15 s after a stored
  `PostToolUse` ran `gh issue|pr|release` or `git push` (or an `mcp__github*` tool) in the
  project, never twice within 60 s per repository; 5 min after a failed fetch. Events are read
  from the `events` table by rowid (`Store.tool_events_after`), so `cardak hook` is unchanged; one
  newer than the repository's last fetch counts after a restart too. Local branches
  (`for-each-ref refs/heads`, shared by worktrees) and the branch of each Claude pane's folder are
  re-read every 10 s.
- **A failed read** (#165) names its cause: a timeout as "can't reach GitHub: gh timed out after
  20 s", a network failure as that prefix and gh's first stderr line (Go's `Post "<url>": ` cut, and
  addresses with their ports, which change on every try),
  anything else as gh's line, at most `github.MAX_LINE` (120) characters. The band carries
  `retry_at` (the repository's `due`), shown as "retry in 4m" / "retrying"; a board file without it
  still reads. `GithubError.detail` (all of gh's stderr) goes to hook.log once per message and
  repository (an outage is one entry per repository), again only after a good read.
- **onit**: an open issue whose number starts a local or open-PR branch (or its last `/` part),
  followed by `-`, `_` or the end, or which an open PR closes; open PRs that claim no open issue
  are PR cards.
- **done**: `pm_done.write_done` sends titles and numbers only, the 30 newest items: measured
  2026-10-31 on CPU at load 13–16, a week of 73 items took both `qwen2.5:3b` and `gemma4:e4b` past
  Ollama's 60 s timeout, 30 items 28–47 s. gemma4's bullets were good; qwen2.5:3b echoed the
  titles. Bullets citing no given number are dropped; none left → the plain list. A summary is
  written only when the input's hash changed, and every call (failures too, at $0) is a
  `pm_summaries` row counted by `Store.spend_since`, so the cap covers it.
- The page's label chips use eight classes by a hash of the name (`.lc0`–`.lc7`): the CSP allows no
  `style=`. The deck uses GitHub's colors. Checked in headless Chrome at 390×844 and 1180×820
  against a scratch daemon, and the deck screen headless, on 2026-10-31.

### Plan limits (#70)
- **A workaround (#97).** Measured 2026-10-30 (Claude Code 2.1.314, docs: statusline.md, "Rate limit
  usage"): the only documented source of the 5-hour and weekly limits is the JSON piped to the
  status line command, `rate_limits.{five_hour,seven_day}.{used_percentage,resets_at}` (Pro/Max,
  after a session's first reply, either window may be missing). `cardak statusline install` makes
  `statusLine.command` `<cardak> statusline --then '<original>'`. The `/usage` endpoint is
  undocumented and is not used. Replace this when Claude Code offers a supported way.
- `cardak statusline` is dispatched before argparse like the hook, and runs the original by
  `os.execvp("sh", …)` with the input on a pipe (inputs over 4 KiB, one pipe page, use a
  subprocess), so its stdout, stderr and exit code are the original's; a subprocess cost ~35 ms more
  per refresh. SIGPIPE and SIGXFSZ go back to default first: Python ignores them and exec would pass
  that on. Claude Code itself runs the command with `/bin/sh -c` (checked 2026-10-30, 2.1.314). Nothing in
  cardak's part (parse, merge, write) can stop the original running; problems go to `hook.log`
  (`core/hooklog.py`). `tests/test_cli.py::test_statusline_imports_only_what_it_needs` keeps
  Textual, SQLite and the store out. Measured 2026-11-10 at load ~1.4 (40 runs each, medians): 66 ms
  for `cardak statusline` without `--then` and 59 ms with `--then true`, against 19 ms for bare
  `python -c pass` and 56 ms for `import cardak.cli` (2026-10-30 at load ~6 gave 65 / 23 / 48, so
  load isn't what costs). The time is imports: `cardak.cli` takes ~32 ms, 18 of them
  `core.config` (which the hook needs too), and `core.statusline` ~12. If sh can't be run, the
  status line stays blank and `hook.log` says why (exit 127, #118); typed in a terminal it prints
  what it is instead of waiting on stdin.
- **Merging.** Each session hands over the figures from its own last reply, so an idle one repeats
  an older, lower use. Per window, a later `resets_at` replaces, the same one keeps the higher use,
  an earlier one is ignored; `read_at` moves only for a reading at least as new as the stored one.
  The file is written when a window changed, else at most once a minute.
- Shown in the deck's top bar (`ui/topbar.TopBar`, #121: version, counts and spend on the left,
  the limits on the right, or on a second line when they don't fit; redrawn every 30 s for the
  countdown) and on the page (`ui/widgets.limits_label`, the page's `limitParts`, kept equal by a
  node test): bars filling with what's used, the time left (`widgets.until` / `limitUntil`, rounded
  down) and the reset's clock time, yellow from 80% used, red from 90%, "—" past `resets_at`,
  "read N min ago" past 15 minutes. The percent left is rounded once, in `core/limits` (Python's
  `round`, so 27.5 → 28 and 26.5 → 26), and both sides get 100 minus that integer as `used`; the bar's cells and the minutes are rounded
  half up on both (`int(x + 0.5)` against `Math.round`, equal for the positive values there). No refresh action: cardak can't ask for
  new numbers. Only `~/.claude/settings.json` is wrapped; a project's or managed `statusLine`
  overrides it and those sessions report nothing.

## Web view (M7)
- `cardak daemon` serves it when `[web] enabled = true` (`cardak web setup`), on `host:port`
  (default `0.0.0.0:8765`): `GET /` is a static page with no data, `/icon.svg` and `/icon-180.png`
  its icons (#106), neither needing the key, `GET /api/snapshot`,
  `GET /api/session/<id>` and `GET /api/trends` (#88) need `Authorization: Bearer <web_key>` (`hmac.compare_digest`). Only
  GET/HEAD; nothing in a request polls or writes. The config and key are read at daemon start;
  `[web] enabled = false`, an open key file or a taken port logs one line and the daemon runs
  without it. A config that doesn't read (any error, `[web]` or not) is waited out instead (#113):
  the daemon keeps agent status on, re-reads the file on each poll after it changes (mtime, size,
  inode), and starts or leaves off the web view once it reads, as it would have at start; a later
  change of `[web]` still needs a restart. A host with no IPv4 address (`getaddrinfo`: `"::"`,
  `"::1"`) binds IPv6, dual-stack (`IPV6_V6ONLY` 0, so `"::"` takes IPv4 clients too); anything
  with one (`""`, `localhost`, a name) binds IPv4 as before. Links put an IPv6 host in brackets.
- With the web on, the daemon's `LiveSource` gets the store, the focus history and the Anthropic
  key path with `write_seen=False`: a wait the focus history saw shows as seen (the same
  `agents.mark_seen` transition, in memory) and nothing is written. Only the deck writes `seen_at`.
- `web/view.py` whitelists what goes out; pids and `is_self` never do. The page keeps the key in
  the URL fragment (`#k=`, never sent to the server), so a bookmark or home-screen icon keeps it,
  and copies it to `localStorage`. Opening a new link in a tab changes only the fragment (no
  reload), so the page takes a `#k=` key on `hashchange` and starts polling again; a 401 answering
  a key it has since replaced (`sentWith`) is ignored (#113). Text goes in through `textContent` only; the page's CSP allows
  just its own inline script and style by hash, so no `style=` attributes or inline handlers.
- **`m` in the deck (#189)** opens `ui/qr.QrScreen` with the page's QR code (segno's matrix as
  half blocks, black on white with a 2-module quiet zone, so it scans on any scheme) and link.
  `ui/qr.py` imports nothing from `cardak.web`: `cli._deck_link` builds its `Link` (the URL or the
  reason there is none, and a probe) from the config and the key on every press, so a new key or a
  changed `[web]` shows without restarting the deck. The dialog only reads; `cardak web setup`
  stays the one place that turns the web view on. The probe (`GET /` on this computer, 1 s, on a
  worker, shared with `cardak web status`) only adds a line when nothing answers. The title and
  "Esc: close" sit on the border, so a 33-module code (37 × 19 cells, the usual IPv4 link) fits
  a 24-row terminal with the "nothing is serving" lines: the dialog has a blank row above each
  part while that fits, is packed (`#qr.tight`) while only that fits, and shows the link without
  the code otherwise. Checked 2026-12-12 in a separate WezTerm 20240203 at 100×34 and 100×24:
  OpenCV's detector read the link from a capture of each window. (Textual's SVG export draws
  hairline seams between cells, which that detector doesn't read through; WezTerm draws none.)
- **Light and dark (#199), on the phone page and the landing page alike:** the light values
  are `:root`'s, the dark ones are written twice, in
  `@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) }` for the device's
  choice and in `:root[data-theme="dark"]` for the button's (CSS can't share them; a test on
  each page keeps the two blocks equal). `#theme` steps device → light → dark, kept in
  `localStorage["cardak-theme"]`; "device" is no attribute at all, so a page whose script
  didn't run still follows the device. Each block sets `color-scheme`, which is also what an
  SVG `<img>` (the phone page's mark) reads for its own `prefers-color-scheme`. On the phone
  page every color is a variable (a test allows only the sheet's shade and the chips' text
  outside the three blocks), and the script sets `<meta name="theme-color">` to the computed
  `--bg`, again when the device changes. On the landing page the wordmark is a `<picture>`
  that follows the device, so the script rewrites its `<source media>` (`all` / `not all`).
  The light status colors were picked for 4.5:1 on the white cards, the plot's lines for 3:1.
  Headless Chrome is a light device: `make_screens` shoots the phone slide with
  `--force-dark-mode`, like the deck's slides. Checked 2026-12-26 in Chromium with the
  device emulated light and dark: each choice on both pages, and a stored "light" on a dark
  device after a reload.
- **The page's layout (#188):** a sticky top bar (the mark, the version, the freshness dot),
  gauge tiles (RAM, CPU, the two plan limits, the month's spend), then waits and projects. The
  tabs (Now, Board for the PM view, Trends) are a bar fixed to the bottom under 720 px and a
  segmented control in the top bar from there; `#tabs` sits inside `#top`, so the top bar must
  not get a `backdrop-filter` or a transform (either makes it the fixed bar's containing block).
  Board and Trends are pages, not sheets: `tab()` puts `page` on `#sheet` and `paged` on the
  body, which hides the list and lets the sheet flow in the document; only a session's detail
  is a sheet over the list. From 720 px the waits sit beside the projects (two columns of them
  from 1100 px) and the board's three columns side by side. Board shows one project at a time,
  picked from a row of pills (`pmPick`, kept by name across refreshes); under 720 px also one
  column at a time (`pmCol`: Todo, On it, Done). The band's first line ends with "New issue"
  (#198, `pmHead`): a plain `target="_blank"` link to the band's `new_issue`
  (`pm.new_issue_url`, the address `n` opens in the deck, whitelisted like every GitHub link),
  with no custom scheme: the phone's own link handling opens GitHub's app when it is installed,
  else a browser tab. Not checked on a device with the app. The limit tiles are cut from
  `limitParts` (`limitTiles`), the function a node test keeps equal to the deck's label, and
  the RAM graphs are bars drawn from the deck's own string (`sparkBars`). Colors set from data
  go through CSSOM. The server reads the page once, at start: restart it after an edit. Looked
  at on 2026-12-24 in Chromium at 390×844, 820×1180 and 1180×820, each view, on the screens
  script's invented data; not on a real iPhone or iPad.
- `cardak web setup` and `off` call `systemctl --user` on the real service: XDG scratch dirs don't
  isolate it. Live checks write `[web]` and the key by hand instead.
- Verified 2026-10-27 against a scratch daemon and a headless `wezterm-mux-server`, in headless
  Chrome at 390×844 and 1180×820: the waiting card, the expanded project kept across polls, the
  detail sheet (an `<img onerror>` prompt shown as text), the stored key on a bare address, both
  key notices, a focus-seen wait leaving the page while its row stays `waiting`, "can't reach
  cardak" after the daemon stopped, and WezTerm's error with the machine numbers kept after the
  mux stopped.

## Processes (measured in M1, reworked in M5)
- **Never use psutil's `Process.terminal()`** in a long-running process: psutil memoizes
  its device → tty map on first use, so panes opened after the deck started have no tty.
- `ProcTable` reads `/proc` itself, one `/proc/<pid>/stat` per process per snapshot, and rebuilds
  the tty map every snapshot. Command lines are cached by (pid, start time, comm) once a process
  is 30 s old (`npm exec` rewrites its argv after starting; an exec changes comm). psutil took
  ~140 ms per snapshot of ~380 processes, too much for the daemon; this takes ~20 ms.

## Resources (measured in M5, Docker 29, cgroup v2 with the systemd driver)
- All Docker access lives in `collectors/docker.py`, read-only: `GET /containers/json` over the
  unix socket (`DOCKER_HOST=unix://…` honoured) for `Id`, `Names`, `Labels`
  (`com.docker.compose.project.working_dir`) and bind `Mounts`; usage from cgroup files.
  Containers: `/sys/fs/cgroup/system.slice/docker-<full id>.scope/`. BuildKit build steps:
  `/sys/fs/cgroup/system.slice/system.slice:docker:<build id>/`, present only while a step
  runs, readable without the API. Both have `memory.current`, `memory.stat` and `cpu.stat`
  (`usage_usec`); RAM is `memory.current − inactive_file`, as `docker stats` counts it.
  No Docker or no access: Docker usage silently falls into Other.
- The API call has a 0.5 s timeout. A missing socket or a refused connection fails at once and
  is retried every poll; a **timeout** (a hung daemon) leaves the API alone for 30 s, doubling to
  5 min, and resets on the next answer (`DockerSampler._listed`, #107). Meanwhile the containers
  it last listed are still read from their cgroups; a stopped one's cgroup is gone.
- A `docker build` runs under Docker, not in the pane; the pane only holds the client. Builds go
  to the one project with a pane running a build client, else to Other; a building pane outside
  any project counts as an owner too, so it and a project building together go to Other (#107).
  `is_docker_build` skips the options before each command that take a value (docker's, compose's,
  buildx's `--builder`) instead of listing commands, and counts `build`, `buildx build|bake`,
  `bake`, `compose build` and `compose up|run|create --build`. A `-H` naming another machine
  doesn't count (its build runs there); a `--context` counts whatever it names, since where a
  context points is in Docker's own config, which cardak doesn't read. A client's `DOCKER_HOST`
  isn't read either (`/proc/<pid>/environ` is not). The builds line is one tree node whatever its
  pane count (`DockerLine.kind`).
- Compose's `working_dir` and bind mount sources are paths as the user gave them: a project is
  matched as written and with symlinks resolved on both sides (`ProjectResolver.real`, #107).
- Machine used = `MemTotal − MemAvailable` (`collectors/machine.py`). Pane RAM is RSS, which
  double-counts shared pages, so Other (machine used − Σ projects) is clamped at 0. The machine's
  first sample has no CPU yet, so Other's CPU is `None` ("–") then, and so is a project's while
  none of its panes has a reading (each process's first sample); the history leaves those out of
  that minute's mean (#108).
- A pane row's number, graph and ▲ are its work only (MCP has its own line); the project's
  total includes MCP. Other's graph is scaled to the machine's RAM, every other to the pane
  threshold.
- "GB" in `[resources]` keys means GiB. Missing keys are derived from the machine
  (`core/resources.derive`): warn below 15% available, critical below 7% or swap full, a pane or
  project over 25% of RAM or half the cores. Other as a whole is never marked.
- **Alerts** (`core/watch.py`, only from `cardak daemon`): memory tight for 10 s, memory critical
  at once, a project or pane-in-no-project over `pane_ram_gb` at once, growing ≥ the per-minute
  rate over `sustain_s`, over `pane_cpu_pct` or the machine over `machine_cpu_pct` for
  `sustain_s`. One notification per (culprit, kind) per `repeat_min`, warning → critical at once,
  nothing on recovery; a condition that persists is logged (not notified) once a minute.
  Times are the wall clock (they go into the event log), so a gap over `MAX_GAP_S` (30 s) between
  polls, or the clock going back, restarts every sustain timer and growth window: after a
  suspend the time asleep never counts as sustained. A culprit that is gone is forgotten once
  `repeat_min` has passed since its last notification (until then a reused pane id stays quiet),
  so the watcher's state doesn't grow with every pane that ever crossed a threshold (#108).
- The daemon polls through `LiveSource` (no store, no theme writer, no summaries) every 2 s:
  0.8% of one core and ~28 MB measured on the dev machine. `daemon.lock` (flock) keeps it single.
  A broken `projects.toml` makes `LiveSource` fall back to the default thresholds; the daemon logs
  that once (and once more when the file reads again). A failed GUI listing is logged and the
  poll goes on with the last list, so alerts aren't lost and no GUI looks closed (#108).
- `cardak resources install` says which config file gets the `[resources]` thresholds before it
  asks, and writes each one as a float (`8.0`, not `8`). The unit's `ExecStart` path has `%` and `$`
  escaped and is quoted when it has a space, quote, backslash or `;` (`systemd-analyze verify`
  rejected the unquoted path, accepted the quoted one, 2026-11-02).
- **History** (`core/history.Rollup`): the daemon writes one row per minute per project and for Other
  (RAM mean/max, CPU mean/max) to `resource_minutes`, and keeps each local day's peak in
  `resource_days` as it writes, so the history view reads ~30 rows per project (500k minutes:
  70 ms). With WezTerm unreachable, Docker containers still go to their projects (the snapshot
  then has those groups and no Other group), and Other is the machine's used RAM minus them
  (#109). The hour plot keeps 24 slots per local day, by clock hour: a DST day's extra 02:00
  takes the higher of the two, its missing hour stays empty.
- **Crash report** (`core/crash.py`): every poll the daemon lists the live `gui-sock-<pid>` GUIs and
  their scope (from `/proc/<pid>/cgroup`). When one disappears it waits 5 s, then reads
  `journalctl -o json` (kernel and `--user`, `collectors/journal.py`) for `oom-kill:` lines in that
  scope and `<scope>: Failed with result 'oom-kill'`. Only those make the report loud (a critical
  notification and the deck's banner until `d`); any other exit is one quiet event-log line. Kernel
  lines need `adm` or `systemd-journal`; without them journalctl prints only a hint, read as
  "unreadable", and a crash is loud only if memory was critical in the 30 s before. The killed pid
  is joined to its pane through `PaneRow.pids` (kept 60 s), its growth from the last 10 minutes.
- **OOMPolicy** (verified 2026-10-23, systemd 255): WezTerm windows run in
  `app-org.wezfurlong.wezterm-<id>.scope` with `OOMPolicy=stop`, so one OOM kill closes the
  window. A prefix drop-in `app-org.wezfurlong.wezterm-.scope.d/oom.conf` with `[Scope]` /
  `OOMPolicy=continue` keeps it open (tested on throwaway scopes with `MemoryMax`). cardak
  prints this advice from `cardak resources install`; it never writes the drop-in.

## Commits and PRs
- Conventional commits with a scope where it helps: `feat(collectors): ...`,
  `fix(ui): ...`, `docs: ...`, `ci: ...`, `chore: ...`, `release: cut X.Y.Z`. End the subject
  with the issue number when there is one: `(#12)`.
- Work on a branch and open a PR; `main` only moves through merged PRs. `main` is
  protected: the `test` and `base` checks (#131) must pass on an up-to-date branch, no force
  pushes or deletion, and the rule binds admins.

## Versioning and releases
- **The version lives in `pyproject.toml` only.** Nothing else quotes it.
- **`CHANGELOG.md` is the release notes.** Every merged PR adds a line under
  `## Unreleased`, grouped Added / Changed / Fixed, ending with the issue or PR number.
  Write for the person using the deck, not the person reading the diff.
- Release: graduate Unreleased into `## X.Y.Z — YYYY-MM-DD`, bump `pyproject.toml`, open
  `release: cut X.Y.Z` as its own PR, and tag `vX.Y.Z` on `main` only after that PR is
  merged and CI is green. **Minor** for a new user-visible capability, **patch** for fixes,
  dependencies, docs and internal work.
- **Nothing is tagged before there is something to run.** M0 (spikes) shipped untagged;
  the first tag is `v0.1.0`, when the M1 read-only deck works. The version stays 0.x until
  the deck covers M0–M5.

## Logo and landing page (#66)
- Three colors, the same shades everywhere: Danube night `#0f2a44`, paprika red `#c8352b`, linen
  `#f6efe2`; graphite `#17181c` only for the one-ink mark. On dark: linen C, paprika háček (tile
  Danube night); on light: Danube night C, paprika háček on a page, linen C and Danube night háček
  on the paprika tile. `tests/test_brand.py` fails on any other color in a logo file.
- The háček is cut out of the C with a `<mask>`, so the gap is transparent. The wordmark's "ardak"
  is drawn with the mark's stroke, not set in a font. The stylized Č appears only in images: text,
  docs, commits and code say "cardak".
- The SVGs in `site/assets/` are hand-written; after changing one, run
  `uv run scripts/make_brand_pngs.py` (headless Chrome) and commit the PNGs. The 180 px icon has a
  square background: iOS rounds it itself and turns transparent corners black.
- `site/index.html` is plain HTML and CSS with relative paths only, and one small inline script
  (#106: the carousel's dots, keys and turning, and the install commands' copy buttons; without it
  the carousel is a strip that scrolls sideways and the buttons are hidden): the page is served at
  `brlauuu.github.io/cardak/` and proxied to `brlauuu.dev/cardak/`, which redirects the bare
  `/cardak` to the trailing slash so `assets/…` resolves. It loads nothing from elsewhere.
  `__VERSION__` is filled from `pyproject.toml` by `scripts/build_site.py` in the Pages workflow,
  which runs on `main` when the site, `pyproject.toml`, `CHANGELOG.md`, the script or the workflow
  changes. `__RELEASED__` is that version's date from its `## X.Y.Z — YYYY-MM-DD` changelog
  heading (empty before the cut); the page's script shows the release banner for 30 days after it,
  by the visitor's clock (#164). The changelog, not the tag: the release PR's merge deploys the
  page before the tag is pushed, so for the minutes until it is the banner's link to
  `releases/tag/vX.Y.Z` is a 404 (accepted). The banner and the footer ("Created by brlauuu", the version and
  the changelog) follow the owner's other project pages.
- The demo video: put it at `site/assets/cardak-demo.mp4` and replace the contents of the `.video`
  div in `#demo` with the `<video>` element written in the comment above it. It sits left of the
  install card (`#install`: Full and Basic as ARIA tabs, both shown without JS) from 1120 px, two
  thirds to one, in a card of its own stretched to the install card's height, the commands wrapping at a space in the card; below that they stack. Each
  tab has a terminal box with every command under a shell comment, and one box below both holds
  the `wezterm.lua` line; their copy icons leave the comment lines out (zsh without
  `interactivecomments` runs `#` as a command). The tabs' sizes are a `uv tool install`
  into a scratch `UV_TOOL_DIR`, measured 2026-11-15 (0.19.0): Basic 14 MB, Full 72 MB.
- **The carousel's screens (#106)** are made by `uv run scripts/make_screens.py` (headless Chrome
  and the background extra's Pillow): the real deck in `run_test` on invented projects, sessions,
  issues and costs under `/home/demo`, driven by key presses, and the real phone page served by
  `web/server` from the same snapshot. Textual's SVG fetches its font from a CDN, so each is drawn
  by Chrome at 1.25× and saved as WebP (75–215 KB). Every XDG dir and `CARDAK_CONFIG` point at a
  scratch dir first; `tests/test_make_screens.py` fails on this machine's home or user name in an
  image. Re-run after a visible change to the deck. A slide whose screen is mostly empty at
  160×40 renders shorter (`DETAIL_SIZE`, `USAGE_SIZE`, …) and sits letterboxed in its frame.
  Since #164 there is a slide per feature (19). The recap slide patches `core.recap`'s readers
  with an invented note and commits; tab titles, sounds and the ASCII logo behind each window
  have no deck screen, so `illustrations` draws them as HTML in the same projects' schemes (the
  logo slide with `ascii_art.name_art`, the art cardak makes for a project with no logo). The dots
  are the mark's háček (a CSS mask), a row above the slides that wraps on a phone; the track keeps
  the longest caption's height so the page below doesn't jump. It turns
  every 6 s while half on screen, the tab shown and no pointer over it (none for reduced motion);
  a click, a key, or a sideways swipe or wheel stops it for good, a page scroll over it doesn't.
- The link preview, `site/assets/cardak-og.png` (1200×630: the wordmark and the tagline), comes from
  `scripts/make_brand_pngs.py` with the icons.
- The project list on brlauuu.dev shows `cardak-mark-mono-512.png`: that list inverts logos for
  dark themes, which only a one-ink mark survives. The owner's site also uses
  `cardak-mark-light.svg`, which nothing in this repository references: keep it (#106).
- The phone page's favicon and home-screen icon are `src/cardak/web/icon.svg` and `icon-180.png`,
  byte copies of `site/assets/cardak-icon.svg` and `cardak-icon-180.png` (`tests/test_brand.py`
  checks it): copy them again after changing the icon.

## Architecture checks (enola)
- `.enola/` is gitignored, so the baseline is per-machine and a re-pin does not travel in a PR.
- Re-pin with `enola baseline pin` after a deliberate structural change. A new language
  appearing (the first `.py` / `.lua` files) also makes the old baseline incomparable.
- **M1 re-pinned the baseline** after the review fixes. At the pin: no cycles and no
  complexity findings (M1 moved the core modules into `core/` to break a
  `src/cardak` ↔ `src/cardak/ui` cycle, and split `summarize`, `build_snapshot`,
  `add_project` and `PsutilTable.snapshot`).
- **Four hotspot findings are accepted as design**, reported but not failed:
  `config.load`, `LiveSource._poll`, `LiveSource._reload_if_changed` and
  `DeckApp._rebuild` (fan-in × fan-out 12–25). M2 adds `DeckApp._render` (5 × 3), which
  applies the filter, sets the header and rebuilds: the same kind of coordinator.
  M3 adds three more of the same kind: `config.add_project`, `generate.write_generated` and
  `ThemePickerScreen._refill` (3–4 × 6–8). `exported-surface` (29 of 29) is advisory: Python
  has no export lists, and internal helpers are already `_`-prefixed. Each one coordinates the steps of a
  single operation; splitting it would only move the fan-out somewhere else.
- **M4** split its outliers once: `agents._transition` (21) became one handler per event
  (`HANDLERS`), `cli._hooks` (14) lost `_write_settings`, `DeckApp._rebuild` (14) lost
  `_leaves` and `_empty_label`, and agent views moved into `snapshot._row`. Accepted after
  that round:
  - complexity 10–11 in `read_transcript`, `agents.apply`, `tool_summary`, `detail_text`;
  - `agents._set_status` (fan-in 8: every event handler uses it);
  - coordinators `LiveSource._poll` (3 × 6), `Store.update` (4 × 4) and
    `DeckApp._empty_label` (3 × 5).
- **#30 (waiting summaries)** split `hook.run` (`_ping`), `summarize._inputs`
  (`_turn_text`, `_pending_tool`), `summary.validate` (`_unquoted`) and `detail_text`
  (`_needs`, back to 11). Accepted after that: `config.load` crossing into god-class
  (fan-in 8: the summarizer is one more reader), `read_transcript` (3 × 5) and
  `config_path` (5 × 3) as hotspots, and `core/summary` in `exported-surface`.
- **M5 part 2 (daemon and alerts)** split `cli.main` (11, the setup commands went to `_setup`).
  Accepted: the coordinators `Watcher._subject_alerts` (3 × 8), `_machine_alerts` (3 × 6) and
  `ProcTable._read` (3 × 6: stat, cmdline, name, CPU for one process), `config._read` (4 × 4: one
  more writer reads the file), and `cli._resources_install` at complexity 10 (each step of the
  install, with the rollback, is one branch).
- **M5 part 3 (history and crash report)** split `CrashWatch.report` (19: `_memory`, `_quiet`),
  `CrashWatch.observe` (14: `_forget`), `history_rows` (13: `_day_cells`) and `crash._biggest`
  (`_users`). Accepted: `CrashWatch.report` at 13 (each sentence of the report is one condition),
  `CrashWatch._forget` at 10 (four time windows trimmed in one place),
  complexity 10–11 in `history._live`, `history_rows`, `plot.braille` and `PlotScreen._draw`,
  `_pane_procs` at 11 (one more field: the pids), `Store._query` (fan-in 8: every history query
  shares its error wrapping), and the coordinators `HistoryScreen._fill` (5 × 11),
  `PlotScreen._draw` (5 × 8) and `eventlog.line_text` (4 × 4).
- **M6 (checkpoint & recap)** split `cli._skills` (22: `_todo`, `_named`, `_ask`, `_skills_apply`).
  Accepted: `cli._skills` at 13 (status, refuse foreign, nothing to do, ask, apply: one guard
  each, like `_resources_install`) and `skills.status` as a hotspot (4 × 5: install, uninstall,
  hint and the CLI all ask it; it reads one file and classifies it).
- **Bug batch 3 (deck glitches)** split `find_socket` (`_newest`) and `_cursor_target`
  (`_where_it_was`). Accepted: the coordinators `cli._lua_dir` (3 × 6: the recorded dir, its
  check, the default) and `DeckApp._empty_label` (3 × 6: one label per empty state).
- **M7 (web view)** split `LiveSource._sessions` (10: `_seen`). Accepted: the fan-in of
  `config.config_path` (9), `systemd.install.run_systemctl` (9) and `daemon.log` (8), one more
  caller each from `cardak web …` and the daemon's web wiring; `config._read` as a hotspot (5 × 4:
  `set_web_enabled` is one more writer); and `LiveSource._seen`'s call-in-loop (the `mark_seen`
  loop that was in `_sessions`, over a handful of live sessions).
- **M5 part 1 (live numbers)** split `docker._container` (14), `accounting._attach_builds` /
  `_attach_containers` and `config._resources`. Accepted after that: `_pane_procs` at
  complexity 10, and the coordinators `LiveSource._resources` (3 × 6) and `widgets.usage`
  (5 × 5 since #73, which added the RAM share: every row kind formats its numbers through it).
- **#29 (monthly spend)** split `usage.read_usage` (12: `_record`) and `DeckApp._render` (10:
  `_spend_part`). Accepted: the coordinators `LiveSource._poll_panes` (3 × 8, the old `_poll`
  under a new name; `_poll` now adds the spend to it) and `SpendCounter._read` (3 × 7: offset,
  read, batches); `Store._query` at fan-in 11 (three more queries share its error wrapping); and
  the call-in-loop reports on `read_usage`, `SpendCounter._read` / `step` and `spend.run`: one
  call per line, per 500-reply batch, per changed transcript and per 30 s pass, each the unit of
  work by design.
- **#88 (usage trends)** split `HistoryScreen._fill_usage` (15: `_usage_line`, the unpriced note
  into `_usage_legend`) and `trends._row` (11: `_mean_peak`). Accepted: `trends.build_trends` and
  `_fill_usage` at complexity 10 (one pass over replies and one over prompts; a guard per empty
  state); the coordinators `HistoryScreen._fill_resources` (3 × 12, the old `_fill` for RAM/CPU)
  and `_fill_usage` (3 × 11), the RAM/CPU and usage halves of one screen; and the nested-loop
  reports on both, a row per project times 30 day cells.
- **#91 (notification sounds)** split `soundpacks._clips` (12: `_files`) and `config._notify`
  (11: `_theme_sounds`). Accepted: the nested-loop reports on `read_packs` and `_clips` (packs →
  categories → clips, a walk from parents to their children over a few dozen files), and
  `LiveSource._reload_if_changed` at fan-out 11 (one more step: the packs' warnings).
- **#86 (context usage)** split `plot_text` (14: `_merged`, `_hours`), `trends_json` (14:
  `_usage_figures`), `context_json` (13: `_context_row`), `HistoryScreen._open_day` (11:
  `_open_context`) and `SpendCounter._backfill` (`_sidechain_keys`). Accepted: `day_context` at 10
  (one pass over each session's points, its drops and its end), `LiveSource._with_spend` at 10 (one
  more step: the context); `history._first_day` at fan-in 8; the coordinators
  `SpendCounter._backfill` (3 × 8), `ContextPlotScreen._draw` (5 × 7) and
  `HistoryScreen._fill_context` (3 × 9); `core/context` in `exported-surface`; and the nested-loop
  and call-in-loop reports on `_backfill` (files → chunks → keys, once per install),
  `day_context` and `context_rows` (sessions → points, projects → days), `plot_text` and
  `_merged` (sessions → rows → characters of one plot), `braille_cells` and `_fill_context`.
- **#70 (plan limits)** split `cli.main` (11: `_run_for_claude`, the hook and `statusline`
  dispatch before argparse) and renamed `limits.load` to `load_limits`: enola matched calls to
  `config.load` by the short name and reported a fan-in of 8 that wasn't there. Nothing accepted.
- **#47–#49 (summary providers)** split `config._provider` (12: `DEFAULT_URLS`, `NEEDS`) and
  `cli._make_summarizer` (10: one builder per provider in `SUMMARIZERS`), and dropped the
  test-only `anthropic_key_path` for `key_file(keys_dir, name)`; after the review,
  `CodexSummarizer.summarize` (12: `_argv`, `_exec`), `SummariesScreen._save` (12: `_missing`)
  and `config._providers` (10: `_provider_problem`). Accepted: `config.config_dir` at fan-in 9,
  `config.key_file` and `summary.month_start` at 8 (every reader of a key file, and the
  screen's spend line); `config._read` as a hotspot (6 × 4: three more writers); and the
  Summaries screen's coordinators `_refresh` (6 × 8), `_show_detail` (6 × 8) and `_save`
  (4 × 9), each one step of the one screen.
- **#68 (PM view)** split `pm.build_band` (11: `_by_number`), `pm_done.write_done` (11: `_key`),
  `PmService._read_local` (12: `_read_project`, `_read_sessions`) and `PmService._read_events` (11:
  `_changed`). Accepted: `write_done` at 10 (nothing done, no provider, no key, the cap, a failure,
  an unusable reply: one guard each); `Column.Move` as dead code (Textual dispatches it through
  `@on(Column.Move)`, which enola doesn't see); `config.state_dir` at fan-in 8, `config_dir` 10,
  `key_file` and `month_start` 9 and `Store._query` 15 (the PM view's board file, keys, cap and
  event query are one more reader each); `hooks.parse` as a hotspot (6 × 4: the PM view reads stored
  payloads through it, as the one Claude Code parser should); `config._read` (6 × 4, unchanged code,
  reported again); and the call-in-loop and nested-loop reports on `PmService.step` /
  `_read_local` / `_take_requests`, `github.fetch`, `parse_done` and `PmScreen._build` (one fetch
  per due repository, one git read per project, pages of one connection, lines of one reply, three
  columns per band: each the unit of work).
- **#9 (project background)** split `logo_art` (11: `_characters`) and `render_projects_lua` (11:
  `_project_lines`), and dropped `pick_logo` once only tests used it. Accepted: `config.real_path`
  at fan-in 11, `config_dir` 12 and `state_dir` 10 (the art, its record and its images are one
  more reader each); `config.load` as a hotspot (15 × 13, one more field); and the call-in-loop
  and nested-loop reports on `ensure_art`, `images`, `_characters` and
  `logo_candidates` (one art and one image per project, a few logo candidates, rows × columns of
  at most 40 × 16, three name ranks over a project's files: each the unit of work).
- **#104 (PM thread teardown)** added `pm_service.Worker`. Accepted: one more dead-code candidate
  (`Worker.stop`: `cli._deck` calls it on the worker `_pm_service` returns in a tuple, which enola
  doesn't follow).
- **#125, #130, #127 (background writer)** moved `ensure_art`'s body into `_ensure_locked`, which
  runs under the record's lock, and split `render` (`_touch`, `_draw`) and `images` (`_prune`).
  Accepted: the call-in-loop report on `_ensure_locked` (the one accepted for `ensure_art` under
  #9, moved), and `config.real_path` at fan-in 12 (the background writer now writes through a
  symlink too).
- **#107 (Docker attribution)** split `accounting._attach_builds` (10: `_sole_builder`).
  Accepted: the nested-loop report on `accounting._deepest` and the compounded one on
  `match_project` (a container's mounts → the projects' paths → the path as given and resolved:
  a few mounts against a few dozen roots, the inner loop at most two long).
- **#113 (web binding and key)** split `cli._web_start` into `_web_from` and `_serve_web` (the
  waiting publisher calls the same start, and `_web_from` was a 3 × 13 hotspot with the server
  inline). Accepted: `daemon.log` at fan-in 11 and `config.load` at 17 (the waiting publisher reads
  the config and logs through them), and one more dead-code candidate (`_DualStack.server_bind`,
  which `socketserver` calls).
- **#108 (alert and daemon edge cases)** split `history._live` (11: `_machine_other`) and
  `cli._resources_install` (11: `_defaults_note`), and computes the config path once there.
  Accepted: `daemon.log` at fan-in 14 with #113's callers (`_list_guis` and `_config_problem` are
  two more lines in the daemon's one log).
- **#137 (one atomic write)** folded twelve copies into `shared.files.write_atomic`. Reported
  as designed: its fan-in (15: every file cardak writes) and `src/cardak/shared` as the most
  depended-upon package (Ca 5, I 0.00): a stable, stdlib-only leaf is what it is for.
- **#186 (inactive projects)** split `filter_snapshot` (11: `_inactive`) and `_start_in_tab`
  (`_open_tab`, which Enter on an inactive project shares). Accepted: `DeckApp._add_groups` as a
  hotspot (3 × 9: the groups' loop that came out of `_rebuild` under #122, with the Inactive
  node as one more step) and `ui/app.node_id` at fan-in 9.
- enola's complexity and hotspot detectors flag **relative** outliers: fixing the
  top one promotes the next. Judge a new one by its absolute size, not by its
  being listed.
- **#132 (art position)** adds `config._position` and one more field to `config.load` (fan-out
  14, the hotspot accepted under #9), and a performance note on the spike's per-case loop (one
  WezTerm window per case). Nothing split.
- **#131 (install extras)** split `SummariesScreen._show_detail` (11: `_append_settings`). Accepted:
  `shared.extras.missing` at fan-in 8 (every place an extra's feature starts asks it: one check,
  by design) and `config.key_file` at 11 (the deck's missing-SDK warning reads the key's path),
  and one more dead-code candidate (`Tools.off_reason`, called through the picker's protocol).
- **#121 (top bar)** adds `ui/topbar.TopBar` and `shared/meta.version`. Accepted: `DeckApp._render`
  as a hotspot at fan-out 6 (one more step: `_show_top`), and three more dead-code candidates
  (`TopBar.on_resize`, `DeckApp._tick_top`, `TopBar._lay_out` through them: Textual calls the
  handler and the interval, which enola doesn't see).
- **#120 (`w` in the PM view)** adds `core/work` and `[pm]`, and folds `x`'s tab opener into
  `DeckApp._start_in_tab`, which both use. `PmScreen._fill` lost its two-column loop
  (`_show_cards`) to a nested-loop report. Accepted: `config.load` at fan-out 15 (one more
  table, the hotspot accepted under #9).
- **#122 (tabular deck)** split `DeckApp._render` (11: `_counts`) and `_rebuild` (`_add_groups`).
  Accepted: `DeckApp._rebuild` as a hotspot (3 × 10, the coordinator accepted since M1);
  `widgets.columns` (5 × 9: every row kind formats its numbers through it, as `usage` did, which
  it replaces); `DeckApp._cursor_node` at fan-in 10 (every key acting on a line reads it there,
  so the side pane's rows work with all of them); and the nested-loop reports on `_add_groups`
  (groups → their lines, the loop that was in `_rebuild`) and `_wait_lines` (each wait, then
  its reason's up to three lines). The review's round split `_fill_waiting` (11: `_wait_lines`).
- **#123 (fold keys)** adds `first_session`. Accepted: two more dead-code candidates
  (`DeckApp.action_collapse` / `action_expand`, which Textual calls through the ←/→ bindings).
- **#106 (landing page)** split `scripts/make_screens.demo_snapshot` (10: `_project`) and `_trends`
  (10: `_day_cost`). Accepted: `resources.derive` and `ui/app.node_id` at fan-in 8 (the screens
  script builds its snapshot and finds its rows through the deck's own code, which is its point).
- **#166 (`n`: a new issue)** split `DeckApp.action_new_issue` (13: `_band_here`). Accepted:
  `cleanup.place` as a hotspot (5 × 5: `x`, `p` and `n` each ask it which project a line means)
  and `DeckApp._cursor_node` at fan-in 11.
- **#175 (art position in the picker)** adds `config.SPOTS` / `spot_name` /
  `set_project_position` and module 9. Accepted: one more dead-code candidate
  (`ThemePickerScreen.action_move_art`, which Textual calls through the `ctrl+l` binding).
- **#182 (theme and art dialog)** split `LiveSource.set_look` (12: `_change_look`). Accepted:
  the coordinators `ArtPane._show` (4 × 8: every change redraws the pane's four lines there) and
  `ThemePickerScreen._refill` (6 × 5, the one accepted under M3 with two more callers), and ten
  more dead-code candidates (the dialog's and the pane's `action_*` and `on_*` methods, which
  Textual calls through bindings and messages).
- **#179 (footer rows)** adds `ui/footer.WrappingFooter`, which every screen yields instead of
  Textual's `Footer`. Accepted: two more dead-code candidates (`WrappingFooter.compose` and
  `on_resize`, which Textual calls), and a performance report on `row_sizes` (a binary search
  over the row width, each step one pass over the screen's dozen or so keys).
- **#185 (machine section)** adds `ui/machine_pane`. Accepted: two more dead-code candidates
  (`SidePane.on_resize`, which Textual calls, and `MachinePane.set_room` through it).
- **#189 (QR dialog)** adds `ui/qr` and `cli._deck_link`. Accepted: the nested-loop report on
  `qr_text` (rows × columns of one code, 37 × 19 cells), `config.load` at fan-in 18 (`m` reads
  the config again on each press, by design), and the dead-code candidates Textual calls
  (`QrScreen`'s `compose`, `on_mount`, `on_resize`, `action_close`, and `DeckApp.action_mobile`).
- **#195 (mute)** adds `config.set_muted` and `LiveSource.toggle_muted`. Accepted: `config._read`
  and `config.load` with one more caller each (the hotspot and fan-in accepted since #30 and
  M7), and one more dead-code candidate (`DeckApp.action_mute`, called through the `M` binding).
