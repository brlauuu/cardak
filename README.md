<a href="https://brlauuu.dev/cardak/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="site/assets/cardak-wordmark-dark.svg">
    <img src="site/assets/cardak-wordmark-light.svg" alt="cardak" width="320">
  </picture>
</a>

# cardak

A project-centric deck for WezTerm panes and Claude Code sessions. It groups every pane by
project, jumps to a pane with Enter, gives each project its own color scheme, and shows
which Claude Code session is waiting on you, and why.

Linux and WezTerm only. Developed on Kubuntu 24.04 (KDE Plasma, X11).

## Install

```sh
uv tool install 'cardak[all] @ git+https://github.com/brlauuu/cardak'
cardak
```

`[all]` brings every optional part. Without it (`uv tool install
git+https://github.com/brlauuu/cardak`) you get the deck, agent status, themes, resources, the
phone view and the PM view, and add what you want:

| Extra | Adds | Size |
|---|---|---|
| `background` | the project background's ASCII art (Pillow, pyfiglet, resvg-py) | ~33 MB |
| `anthropic` | waiting summaries by Anthropic's API (the SDK); Ollama, Fireworks, OpenAI and Codex need nothing | ~37 MB |

A feature whose extra is missing says so where it's used, with the command that adds it. To add
one later, install again with it, e.g. `uv tool install --reinstall 'cardak[all] @ git+…'`.
From a clone: `uv tool install --editable '.[all]'`.

The deck lists every WezTerm pane grouped by project. Projects come from
`~/.config/cardak/projects.toml`; repos you haven't configured are grouped by their git root,
and `a` adds one.

Enter on a pane jumps to it; Enter on a project jumps to its first Claude Code session (else its
first pane). ← folds a project away (from any line inside it too), → unfolds it, and space
toggles it.

Configured projects with nothing open are listed under **Inactive**, below Other. The project
keys work on them too: `t` themes one, `p` opens its issues (and `w` there starts work on one),
`n` files a new issue, `x` starts a cleanup. Enter on one asks, then opens a new tab with a
shell in its folder.

```toml
[[project]]
name  = "webshop"
path  = "~/repos/webshop"
theme = "Catppuccin Mocha"   # optional; or press `t` in the deck
```

## Jumping and themes

```sh
cardak wezterm install
```

This installs `~/.config/wezterm/cardak.lua` and prints one line to add to your
`wezterm.lua`: `require('cardak').apply(config)`. cardak never edits `wezterm.lua` itself.
The module raises the window you jump to, applies each project's color scheme, names each
tab after its project (`webshop · ✳ Fix the cart`), and tells the deck which pane you're
looking at. Tabs outside a project, and tabs you've titled yourself, keep WezTerm's title.
WezTerm uses only one tab-title handler; if you have your own, use
`require('cardak').apply(config, { tab_titles = false })`. After upgrading cardak, run the command again when
the deck asks you to.

`cardak themes zsh` adds an optional zsh hook that tints each pane's background by project.

### Project background

Each project's windows show its logo, or else its name, as faint ASCII art in the bottom-right
corner, in the color of its scheme's text. cardak makes the art once, when the project is
added: from the first image in its README or a file named like a logo, mark or icon, skipping
wordmarks that would be unreadable in characters; otherwise the name in large letters. The art
is a text file, `~/.config/cardak/logos/<project>.txt`, and from then on it's yours: paste any
ASCII art into it to replace it, at any size. cardak never makes it again, so a deleted file
means no background for that project.

`t` on a project opens its theme and art: color schemes on the left, the art on the right. Tab
switches sides. On the art side, space turns the project's background off or on and the arrows
move the art between nine spots (top left to bottom right), all previewed live; Enter saves the
scheme, the switch and the spot (as the project's `background_position`) from either side, and
Esc drops them. The first row, "none", takes a project's scheme away again. The art's text file
and `projects.toml` are named there too: click one, or press `e` or `c`, to open it in your
desktop's editor. In `projects.toml`, `[background]` takes `enabled = false`
(every project) and `opacity` (default `0.06`). The art sits in the bottom-right corner;
`position = [columns, rows]` under `[background]` places it elsewhere, and a project's own
`background_position` wins over that. Columns are `"left"`, `"center"` or `"right"`, rows
`"top"`, `"center"` or `"bottom"`, and either can be a number instead: cells left of the
window's right edge, or down from its top. A name keeps its place, centered or at its edge,
when the window is resized; a number always counts from the top-right corner.

```toml
[background]
position = ["center", "bottom"]

[[project]]
name = "webshop"
background_position = ["left", 2]   # the left edge, two rows down
```

Art that doesn't fit a small window is cut off. A background set in your `wezterm.lua`
before `require('cardak').apply(config)` wins; `apply(config, { background = false })` turns
cardak's off. The background covers the zsh tint. After upgrading, run `cardak wezterm install` again
(the deck reminds you).

## Claude Code status

```sh
cardak hooks install
```

This adds cardak's hooks to `~/.claude/settings.json`. It shows what it will add, backs the
file up next to itself, and asks before writing. Your own hooks are left as they are, and so is
the rest of the file's content and its indent; only hand formatting such as an array kept on one
line is spread over several.
`cardak hooks status` checks it, and `cardak hooks uninstall` removes only cardak's entries.
Sessions started before the install report nothing. Claude Code also holds hooks back in a
folder until you accept its "trust this folder" prompt.

In the deck:

- Each Claude pane has a dot: **orange** waiting on you, **green** working, **grey** idle.
- **Waiting on you** lists waiting sessions oldest first, with the reason:
  *Approve a tool* (and which), *Your answer* (it asked something), or *Turn finished*.
  In a window at least 120 columns wide it has a pane of its own on the right, with the
  machine's CPU and RAM under it; Tab moves between the projects and that pane, and every key
  works on a session there as it does in the tree. In a narrower window it sits at the top of
  the tree instead. Enter jumps there. Jumping to a session, or looking at its pane for a
  second, marks it seen.
- `w` shows only the waiting sessions (with the pane: the projects they're in). `i` on a
  session shows what it needs, your last prompt and what this turn changed. `t` there opens
  the full transcript.

When a session starts waiting, you get one desktop notification and one sound, even with the
deck closed. You get none if you're already looking at that pane. Configure it in
`projects.toml`:

```toml
[notify]
desktop = true                 # notify-send
waiting_sound = "random"       # a session waiting on you
memory_sound = "random"        # memory alerts, and WezTerm closed for lack of memory
other_sound = "random"         # every other alert: a chime
sounds_dir = "~/sounds/cardak" # optional: your own .wav/.oga/.ogg/.mp3 files join the waiting pool
```

Each sound is `"random"`, `"off"` (the notification still shows) or a name: a built-in one
(chime, pluck, bell, blip, drop), a file in `sounds_dir`, or a pack clip as `<pack folder>/<file
name without extension>`, or with it (`<pack folder>/A.mp3`) when two clips share a name. An
empty `""` is the same as leaving the key out. The older `sound` key still works and stands for
`waiting_sound`; `sound = "off"` with none of the three set silences them all, as it did before
there were three.

**Mute.** `M` in the deck turns every sound off and on again. It writes `muted = true` to
`[notify]` and removes it on the next press, so the sounds you chose come back as they were;
the session hook and the alert service follow at once, and the top bar says `muted` meanwhile.
Notifications still show.

**Sound packs.** Copy packs in the openpeon format (a folder with `openpeon.json` and its clips)
into `src/cardak/sounds/packs/` of an editable install. That folder is git-ignored and left out
of builds. Random then plays the packs' "input required" clips when a session waits, their
"resource limit" clips on memory alerts (else `bell`), and `chime` for the rest.

### Plan limits

On a Pro or Max plan, the deck's top bar and the phone page show how much of your 5-hour and
weekly limits you've used, how long until each resets and when:

```
cardak 0.18.0 · 4 projects · 12 panes · $412 this month   5h ██░░░░░░ 27% · 4h40m (16:40)   week █████░░░ 61% · 2d21h (Mon 09:00)
```

The limits sit on the right of the bar, or on a line of their own under it when the window is too
narrow. A bar turns yellow from 80% used and red from 90%. Once a reading is more than 15 minutes old
it says so ("read 25 min ago"); a limit whose reset time has passed shows "—" until the next reply.

```sh
cardak statusline install
```

Claude Code hands these numbers only to your status line command, so this puts cardak in front of
it: `statusLine.command` in `~/.claude/settings.json` becomes `cardak statusline --then '<your
command>'`, which saves the limits and runs your command with the same input, so your status line
looks as before. It shows the change, backs the file up and asks first; `cardak statusline status`
checks it and `uninstall` puts your command back. This is a workaround until Claude Code offers
another way to read the limits ([#97](https://github.com/brlauuu/cardak/issues/97)). Only that user
file is changed: a project's own `.claude/settings.json` that sets a status line overrides it, and
those sessions report no limits. A session reports its limits after its first reply.

cardak keeps its state in `~/.local/state/cardak/`.

## Waiting summaries

With an Anthropic API key, each line in "Waiting on you" says what the session did and what
it needs from you, written by Claude Haiku, after a tag for the kind of ask:

```
● api-gw · claude  4m  approve  Fixed the retry bug; wants to run the full test suite
● webshop · claude  2m  decide  Migrated checkout; keep or delete the old /checkout route?
● notes · claude  30s  review  Split parser.py into 3 modules; tests pass, nothing asked
```

The tag comes from cardak itself, not the model. Until a summary arrives (a second or two),
or when there is none, the line shows the raw reason as before; `i` always shows the raw
reason next to the summary.

Put your key in a file only you can read:

```sh
mkdir -p ~/.config/cardak
(umask 077; printf '%s\n' 'sk-ant-…' > ~/.config/cardak/anthropic_key)
```

Use a key scoped to a workspace (Anthropic Console → Workspaces); a key without one is
refused by the API. If summaries stop appearing, the deck says why in its warning line.

cardak uses this file only; `ANTHROPIC_API_KEY` is ignored. With the key in place, each
time a session starts waiting (and you aren't already looking at it), cardak sends
Anthropic: the project name, your last prompt, what Claude said in the current turn, the
tool call waiting for approval, and the turn's counts and edited file names. Never the
whole transcript.

One summary costs about $0.0002, so a busy month comes to a dollar or so. A monthly cap
stops summaries when it's reached:

```toml
[summary]
monthly_limit_usd = 5    # 0 turns summaries off
```

### Other providers

Claude doesn't have to write them. Press `s` in the deck for the Summaries screen: it lists
five providers, marks the one in use (●) and the ones set up (○), and lets you set one up
(`n`), edit it (`e`), test it on a made-up wait (`t`), switch to it (Enter) or remove it
(`del`).

| Provider | What it is | Cost |
|---|---|---|
| `anthropic` | Anthropic's API, the default | priced per model |
| `ollama` | a local [Ollama](https://ollama.com) server you already run | $0 |
| `fireworks` | Fireworks' API, with a key | priced from LiteLLM's list |
| `openai` | anything OpenAI-compatible: OpenAI itself, llama.cpp, vLLM | priced on api.openai.com only |
| `codex` | `codex exec`, on your Codex or ChatGPT plan; no key | $0 to cardak |

Several can be set up; exactly one is in use. The screen writes `projects.toml` for you,
keeping your comments:

```toml
[summary]
provider = "ollama"

[summary.ollama]
url = "http://127.0.0.1:11434"
model = "gemma4:e4b"
```

A key typed into the screen goes to `~/.config/cardak/<provider>_key`, readable by you
only, never into `projects.toml`. A `provider` naming something that isn't set up turns
summaries off with a warning; the rest of the config still works. The monthly cap counts
what cardak can price: a local model, a custom server or Codex costs it nothing.

Measured on a CPU-only machine: a 4B model answers in about 2 s once loaded (the first
call loads it, ~30 s), Codex in about 10 s. Small local models sometimes misread the
wait; compare a few lines with the raw reason (`i`) before you rely on them.

## Resources

Every project and pane shows its numbers in columns on the right: a Claude session's state,
RAM with its share of the machine and a small graph of the last few minutes, CPU (100% is one
core), a session's context and a project's spend this month. The machine's CPU and RAM sit at
the top of the deck, or under "Waiting on you" in a wide window:

```
                                     state          RAM               CPU   ctx   month
▾ webshop  ~/repos/webshop                    3.1G (10%) ▂▂▃▃▃         45%           $41
  ● claude  checkout  .               work    1.2G (4%)  ▃▃▃▃▃         12%   140k
    └ MCP servers                              412M (1%)                1%
    docker: webshop-db-1                      1.5G (5%)                30%
▾ Other                                       9.8G (31%) ▅▅▅▆▅         61%
    outside WezTerm                           9.5G (30%)               58%
```

- A project counts its panes, the MCP servers under its Claude sessions, its Docker containers
  (by their Compose folder, or a project folder they mount) and a `docker build` started from
  one of its panes. Docker needs your user in the `docker` group; without it, Docker work lands
  in Other.
- **Other** is everything else the machine is using, so the numbers add up to the total.
- A pane or project over a threshold turns red, with a ▲. The thresholds come from your
  machine; set them yourself in `projects.toml` if you like (sizes in GiB):

```toml
[resources]
ram_warn_available_gb = 4.8      # warn below this much available RAM (default 15%)
ram_critical_available_gb = 2.2  # critical below this (default 7%), or when swap is full
pane_ram_gb = 8.0                # a pane or project above this (default 25% of RAM)
pane_cpu_pct = 800               # a pane or project above this (default half the cores)
```

### Alerts with the deck closed

```sh
cardak resources install
```

This installs and starts `cardak.service`, a systemd user service that keeps watching with
the deck (or all of WezTerm) closed. It asks before writing `~/.config/systemd/user/cardak.service`
and fills in `[resources]` from your machine, each value with a comment saying where it came from.
Values you set yourself are kept; `--refresh-defaults` recomputes them all.
`cardak resources uninstall` stops and removes the service.

You get a desktop notification when memory runs low, or when a project or a pane gets too big,
grows fast or stays busy for two minutes, naming what's responsible:

```
cardak · webshop is big
webshop · pytest in pane 12 · 13.9 GB of the project's 15.1 GB · RAM 88% used
```

At most one per project and kind every 10 minutes (`repeat_min`); running out of memory
notifies at once and stays on screen. cardak only tells you; it never stops anything.

When memory runs out, the kernel kills one process, but systemd then closes the whole WezTerm
window that process ran in. `cardak resources install` checks for this and prints the fix:

```sh
mkdir -p ~/.config/systemd/user/app-org.wezfurlong.wezterm-.scope.d
printf '[Scope]\nOOMPolicy=continue\n' > ~/.config/systemd/user/app-org.wezfurlong.wezterm-.scope.d/oom.conf
systemctl --user daemon-reload
```

WezTerm windows opened after that lose only the process that was killed.

### History, the event log and crash reports

With the service running, cardak keeps 30 days of each project's usage:

- `h` shows every project's RAM now, its median and peak, how many alerts it raised, and one cell
  per day coloured by that day's peak (full red: it would have alerted). `c` switches to CPU, `s`
  changes the order. Enter or a click on a day opens that project's 30-day plot with the alert
  threshold drawn in and the day's alerts below it; ←/→ move the day.
- Pressing `c` again steps through your Claude Code use per day (cost at API prices, tokens,
  prompts, sessions, prompt and reply length, tokens per session) and then **context**: each
  day's highest context for the project, with the day's sessions, compactions and the sessions
  that ended without one under the table. Enter opens that day's plot, one coloured line per
  session on a log scale from 10k to 1M: a compaction is a sharp drop, a cleared session a line
  that stops. Subagents are left out. Each Claude row also shows its session's context now
  (`ctx 312k`). On the phone, Trends → context shows the same per day, a 30-day plot of every
  session, and a day's plot when you tap it.
- `e` lists every alert, newest first; a repeat that didn't notify you is folded into its line.
- When a WezTerm window closes because memory ran out, you get a notification and the deck shows
  what happened at the top next time you open it (`d` dismisses it). For example:

  > WezTerm was closed at 15:28:48 on Oct 21. The machine ran out of memory (32 GB; swap full).
  > The kernel killed `pytest` (pid 41872) in api-gw, pane 12, which grew from 2.1 GB to 13.9 GB
  > in 6 minutes. systemd then stopped the whole WezTerm window, …

  The details come from the system journal, which you can read if you're in the `adm` or
  `systemd-journal` group. Any other way a window closes is one quiet line in the event log.

## Phone view

```sh
cardak web setup
```

turns on a read-only page for phones on your home network, served by the background service
(`cardak resources install`), and prints its link and QR code. In the deck, `m` shows that code
and link again whenever you want to open the page on a phone: scan it, then bookmark the page or
add it to the home screen. If the web view is off or has no key yet, `m` says what to run.

The page is light or dark as the device is. The button in its top right corner picks one
instead (device, light, dark), and that browser remembers it.

## Checkpoint and recap

```sh
cardak skills install
```

This adds two Claude Code commands to `~/.claude/skills/` (it asks first, and never replaces a
skill of that name you wrote yourself; `cardak skills status` and `uninstall` too):

- `/checkpoint` has Claude write down where the work stands: the goal, what got done, decisions,
  what's waiting on you, the next step, and branch / issue / PR links. It appends a dated entry
  to `.cardak/handoff.md` at the top of the repo (each git worktree keeps its own), and keeps that
  folder out of git with its own `.gitignore`. It never commits. `/checkpoint before the
  refactor` adds your note.
- `/where-were-we` reads the latest entry, what changed in git since, and your open issues and
  pull requests (with `gh`), and gives a short briefing.

Both work without the deck. In the deck:

- `c` on a Claude pane (or a project with one) sends `/checkpoint` to it, after asking. Only
  while Claude is at its prompt: not while it's working, waiting for a permission, or showing a
  question. Anything you've half-typed in that pane goes along with it.
- `r` shows the latest checkpoint for a project or pane and what changed since: commits, the
  branch, and uncommitted files. With several worktrees, the others are listed below it. It
  reads only local files and git. (Refresh moved to `R`.)

`x` on a project (or one of its panes) opens a new WezTerm tab in the project's folder, next to
that project's panes, types `claude /repo-cleanup` into it and takes you there, after asking.
`/repo-cleanup` isn't one of cardak's skills: it runs whatever skill of that name you have in
`~/.claude/skills/`. The tab is an ordinary shell and stays open when Claude exits.

## PM view

Press `P` in the deck for an overview of every project in cardak, to pick what to work on next,
or `p` on a project (or one of its panes) for just that one. Each project is a band with three
columns, each scrolling on its own:

- **todo**: every open GitHub issue, most recently updated first, with its labels.
- **onit**: issues being worked on (a local branch starts with the issue number, like
  `68-pm-view` or `feat/68-pm-view`, or an open pull request closes it) and open pull requests
  that close no issue. A Claude session on that branch shows its state.
- **done · 7 days**: what was merged and closed in the last week, in a few bullets written by
  the summary provider you chose under `s`, each with its PR numbers. These calls count toward
  your monthly summary limit. With summaries off, it lists the merged pull requests instead.

↑/↓ move within a column and on to the next project, ←/→ between columns, Enter opens the
card on GitHub, `R` reads GitHub again, and `n` opens GitHub's page for a new issue in the
project the cursor is in. `n` in the deck does the same for the highlighted project or pane.

`w` on an issue in **todo** opens a new WezTerm tab in that project, next to its panes, types
`claude '/issue-to-pr 120'` into it and takes you there, after asking. It never types into a
session that's already running, and it refuses issues already in **onit**. `/issue-to-pr` isn't
one of cardak's skills: set the prompt in `projects.toml`, with `{number}` for the issue's:

```toml
[pm]
issue_command = "/issue-to-pr {number}"
```

It reads GitHub with `gh`, so run `gh auth login` once; cardak handles no token. The repository
is the project's `origin` remote, or `github = "owner/repo"` in its `[[project]]` entry. GitHub
is read only while the deck runs: when it starts (if the last read is an hour old), every hour,
on `R`, and shortly after a Claude session runs `gh issue …`, `gh pr …`, `gh release …` or
`git push`. Local branches are re-read every few seconds without asking GitHub.

On the phone page, **Board** shows the same, as the deck last saw it. **New issue** beside a
project's counts opens GitHub's new-issue form for it: in GitHub's app on a phone or tablet
that has it, else in a new browser tab.

## Development

See `AGENTS.md` for conventions and `PLAN.md` for the roadmap.

```sh
uv run pytest
uv run ruff check && uv run pyright
```
