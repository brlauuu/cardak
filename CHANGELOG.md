# Changelog

Every merged pull request adds a line under **Unreleased**. A release moves
those lines under a version heading and tags that commit. Versions follow
[Semantic Versioning](https://semver.org/) and stay below 1.0 while the deck
is being built: a minor bump for a new user-visible capability, a patch bump
for fixes, dependencies and internal work. See "Versioning and releases" in
`AGENTS.md`.

## Unreleased

## 0.26.0 — 2026-12-26

### Added

- The phone page and the landing page have a light and a dark look, both in the logo's colors:
  linen with Danube-night text, and the night with linen text. Each follows the device until
  you press the theme button in its top right corner, which steps through device, light and
  dark and is remembered in that browser. The phone page was dark only (#199).

## 0.25.0 — 2026-12-24

### Added

- The phone page's Board has a **New issue** button for the picked project: it opens GitHub's
  new-issue form, in GitHub's app on a phone or tablet that has it, else in a new browser tab
  (#198).

## 0.24.0 — 2026-12-24

### Added

- `m` in the deck shows the phone page's QR code and link, to scan from the phone. With the web
  view off, no key or no network it says what to run instead, and it tells you when nothing is
  serving the page (#189).
- `M` in the deck mutes every sound and brings them back: the waiting ping and the alerts go
  quiet at once, your sound settings stay as they were, and the top bar says `muted`.
  Notifications still show (#195).

### Changed

- The phone page has a new look, made for a phone and an iPad: tiles for RAM, CPU, the plan's
  two limits and the month's spend, tabs for Now, Board (the PM view) and Trends, each project's
  facts as chips with its color on the card's edge, and Board and Trends as full pages. On an
  iPad the waits sit beside the projects and the board's columns side by side. Board shows one
  project at a time, picked from a row of pills, and on a phone one column at a time. (#188)

## 0.23.0 — 2026-11-22

### Added

- Projects from `projects.toml` with no pane open are listed under "Inactive", below Other.
  `t`, `p`, `n`, `x` and `r` work on them as on any project, and Enter asks, then opens a new
  tab with a shell in the project's folder. `/` finds them by name or path (#186).

### Changed

- In the wide deck (120 columns and up) the machine has a section of its own under "Waiting
  on you" instead of one line that wrapped: CPU and RAM each with a plot of the last four
  minutes, swap, and the three projects using the most RAM. It takes at most half the pane
  and drops detail when the window is short, so the waits always keep their half (#185).

## 0.22.0 — 2026-11-20

### Added

- The theme dialog's first row, "none", takes a project's color scheme away again, and
  says what its windows get instead: the project around it, the default theme, or
  WezTerm's own colors. Type `none` in the filter to jump to it (#182).
- The theme dialog names the two text files behind a project's look, its art and
  `projects.toml`. Click one, or press `e` or `c` on the Art side, to open it in your
  desktop's default editor (#182).

### Changed

- `t` now opens "Theme and art" with two sides: the color schemes on the left, the art on
  the right. Tab switches sides. On the Art side, space turns the art off or on and the
  arrow keys move it over a grid of the nine spots; `r` puts it back where it was.
  `ctrl+b` and `ctrl+l` are gone. Re-run `cardak wezterm install` to get the preview of
  "none" (#182).

### Fixed

- It was not clear how to save the art's new place: Enter saved it, but nothing said so.
  The dialog now names its keys on its last line and says what is not saved yet, and
  Enter saves from either side. The art can also be moved or turned off on a project that
  has no color scheme, without choosing one (#182).

## 0.21.1 — 2026-11-18

### Fixed

- The footer's keys wrap onto a second row (or more) when the window is too narrow for
  them, instead of the last ones being cut off. The deck at 160 columns showed `q Quit`
  as `q Q` (#179).

## 0.21.0 — 2026-11-18

### Added
- The theme picker (`t`) shows where a project's art sits, and `ctrl+l` moves it through the nine spots from top left to bottom right, previewed on the project's windows; Enter saves it with the scheme. Run `cardak wezterm install` again for the preview (#175).

### Fixed
- The deck's footer lists `n` (New issue) next to `p`, so the key is there to find without reading the docs (#174).

## 0.20.0 — 2026-11-17

### Added
- The project background's position takes names: `"left"`, `"center"` or `"right"` for columns and `"top"`, `"center"` or `"bottom"` for rows, mixed with numbers if you like (`["left", 2]`). Centered or at an edge, it keeps its place when the window is resized. Run `cardak wezterm install` again to use it (#168).
- The phone page has cardak's icon, in the browser tab and on your home screen when you add it there (#106).
- `n` opens GitHub's page for a new issue in a project: in the PM view for the project the cursor is in, in the deck for the highlighted project or pane (#166).

### Changed
- The deck reads like a table: every project's and pane's numbers (a session's state, RAM with its graph, CPU, context and this month's spend) line up in columns on the right under a heading. In a window at least 120 columns wide, "Waiting on you" and the machine's CPU and RAM move to a pane of their own on the right: Tab moves there and every key works on a session in it, and `w` shows just the projects with a waiting session. Narrower windows keep one list (#122).
- The landing page at brlauuu.dev/cardak is new: what cardak is for in one line, the demo video beside the install (Full or Basic, with their sizes, the commands to run and the line for wezterm.lua, each a click to copy), and a screen for every feature, nineteen in all, turning by itself. A banner announces a release for 30 days after it, the footer links the changelog, link previews show a proper image, and it reads well on a phone (#106, #164).

### Fixed
- When the PM view can't read a project from GitHub, it says why (gh timed out, the host couldn't be found, gh's own message) and when it tries again, in the deck and on the phone page; gh's full output goes to `~/.local/state/cardak/hook.log`, once per cause (#165).

## 0.19.0 — 2026-11-11

### Added
- In the PM view, `w` on a todo issue opens a new tab in its project and starts Claude on it with `/issue-to-pr <number>`, after asking; `[pm] issue_command` in `projects.toml` sets a different prompt (#120).

### Changed
- The deck's top bar names the cardak version you're running, and the 5-hour and weekly plan limits moved into it, filling up with what you've used and showing how long until each resets as well as when; in a narrow window they take a second line. The phone page shows the same (#121).
- In the deck, ← and → fold and unfold a project (← works from any line inside it), and Enter on a project jumps to its first Claude Code session, or its first pane, instead of folding it; space still folds (#123).

## 0.18.0 — 2026-11-11

### Changed
- **Install with `[all]` to keep everything.** The project background's art and Anthropic summaries are now optional extras, so a plain install is about 70 MB lighter. If you use either, reinstall with `uv tool install --reinstall 'cardak[all] @ git+https://github.com/brlauuu/cardak'` (or `[background]` / `[anthropic]` alone); until then the picker, `cardak themes apply` and the Summaries screen say what's missing and how to add it (#131).

### Added
- You can place a project's background art yourself: `position = [columns, rows]` under `[background]`, counted from the window's top-right corner, or `background_position` on one project. Without either it stays in the bottom-right corner; run `cardak wezterm install` again to use it (#132).

### Fixed
- The deck no longer stops responding for a moment when you add a project or change its look: the project's background art is made in the background, and its theme follows a moment later (#129).
- The PM view's board, the price list, plan limits, summary and web keys and the scheme cache are now written through a symlink, as the theme files and `projects.toml` already were, instead of replacing the link with a plain file; a failed write of the scheme cache no longer leaves a temporary file behind (#137).

## 0.17.2 — 2026-11-10

### Fixed
- A crash report for a window of a second WezTerm no longer says cardak "didn't see" the killed process without saying why: cardak lists the panes of the newest WezTerm only, and the report now says so (#109).
- When the kernel kills WezTerm itself, the crash report says so, and no longer suggests the `OOMPolicy` drop-in, which can't keep a killed WezTerm open (#109).
- The history's hour plot no longer shifts by an hour after a daylight-saving change: each day's hours line up with its own clock (#109).
- Docker containers a project leaves running while WezTerm is closed now count as that project's in the history and on the phone page, instead of inflating Other's median; the alert service watches them too (#109).
- The alert service no longer keeps every pane it has ever seen in memory for as long as it runs (#109).
- For a Claude session with no status yet (one left idle for over a week, for instance), `c` and `i` now say its status shows after its next prompt, and suggest `cardak hooks install` only when the hooks really aren't installed (#110).
- The waiting summary for an MCP dialog that opens over a permission prompt now describes the dialog, instead of mixing it up with the command waiting for permission (#110).
- A pane whose folder is on a network mount that stopped answering no longer freezes the deck and the alert service: that pane shows under Other until the mount answers, then moves to its project (#111).
- Reinstalling `cardak.lua` to another folder with `cardak wezterm install --dir` while the deck runs now counts at once: the deck writes its theme files there and stops asking you to install it (#111).
- The theme picker no longer says it couldn't list the schemes when the list loaded and only the refresh after it went wrong (#111).
- The deck no longer pauses for a moment when it starts or after a config change while it sorts the month's spend, trends and context into projects; until that's done it shows the figures it had (#114).
- A month that has cost less than a cent shows `<$0.01` instead of `$0.00`, in the deck and on the phone page (#114).
- A transcript written over in place, rather than replaced, is counted again from the top, so its replies aren't missed (#114).
- A problem that keeps the monthly spend from counting is written to `hook.log` once, not every 30 seconds (#114).
- Counts in the usage history and on the phone page round into the next unit at their edges, "1.0M" rather than "1000k", and the deck and the page round halves the same way (#115).
- In the history's usage figures, the dates above the grid are the grid's own, so a screen opened just after midnight no longer labels each day with the next one's date (#115).
- The history's usage legend says that All projects is shaded relative to its own busiest day (#115).
- On the phone page, the Trends and Projects sheets say "can't reach cardak" instead of "loading…" forever, opening one without a key no longer swaps the "open the link" notice for "no longer valid", the figure picker no longer closes under you when the sheet refreshes, and picking "context" no longer sticks on "loading…" (#115).
- Of two clips in a sound pack with the same name (`A.wav` and `A.mp3`), either can now be chosen by its file name (`pack/A.mp3`), and `pack/A` always means the same one (#116).
- A sound pack fixed, broken or added while the deck runs updates its warning at once, without editing the config (#116).
- An empty sound setting (`memory_sound = ""`) means the same as leaving it out, instead of a sound called "" (#116).
- On the phone, a session with more than 99 compactions in the window no longer loses the end of its context line (#117).
- The deck's context day plot spreads a 23- or 25-hour day (a daylight-saving change) over its width, with each hour under its own label, and fits a terminal 44 columns wide instead of needing 55 (#117).
- On the phone, a session's context line holds until its next reply and then jumps, as in the deck, instead of sloping between replies; a picked day stays picked when the window moves on at midnight (#117).
- If marking older subagent replies (a one-time pass after upgrading) fails halfway, the retry no longer reads every transcript of the last 30 days again (#117).
- If the status line command cardak wraps can't be started (no `sh` on the PATH), `hook.log` now says why, instead of the status line staying blank with no trace (#118).
- `cardak statusline` typed in a terminal now says it is run by Claude Code and how to set it up, instead of waiting silently for input (#118).
- `cardak statusline uninstall` now lists the settings added since to a status line cardak created (such as `padding`), which go with it, before asking (#118).
- Setting up, changing or removing a summary provider from the Summaries screen no longer moves or drops a comment you wrote above the next section of `projects.toml` (#119).
- Fireworks and OpenAI summaries are priced from the first run after upgrading from 0.14, instead of counting as $0 until the cached price list was a day old (#119).
- The Summaries screen names the key file where it really is when `XDG_CONFIG_HOME` is set, lists a new Ollama server's models when you edit its URL, and opens without waiting for the deck's refresh (#119).

## 0.17.1 — 2026-11-09

### Fixed
- Quitting the deck no longer crashes now and then: it waits a moment for the PM view to finish what it was reading before closing its database (#104).
- Recap (`r`) no longer loses every checkpoint after a code block that was never closed in `.cardak/handoff.md`, and reads a heading written with `-` before the branch (`## 2026-10-25 14:00 - main`) as a checkpoint too (#112).
- Recap says "more than 20 commits" when there were more than it lists, instead of "20 commits", and picking another note quickly no longer leaves the recap of the one picked before on screen (#112).
- One project's background art that can't be drawn no longer stops every project's theme and background being updated: that project goes without one and a warning names it (#125).
- `backgrounds.json` stays a symlink when yours is one, and the deck and `cardak themes apply` making art at the same moment no longer lose each other's record, which could bring back art you deleted (#130).
- The theme picker's art preview no longer disappears when the theme files are written meanwhile, and `cardak themes zsh` draws the art in the scheme's own text color from the start instead of gray (#127).
- A Docker daemon that stops answering no longer slows every refresh of the deck and the alert service: cardak leaves it alone for 30 seconds, then longer, and keeps showing the containers it last saw meanwhile (#107).
- Docker builds started with `docker compose up --build`, `docker buildx bake`, or with options such as `--context` before the command now count as the pane's build instead of falling into Other; a build sent to another machine with `-H` no longer claims this machine's builds (#107).
- A Docker build no longer goes to a project when a pane outside any project is building too: it stays under Other, since either could be the one (#107).
- The cursor no longer jumps when a "docker builds" line changes its pane count (#107).
- Containers of a project you configured through a symlink, or started from one, now show under that project instead of Other (#107).
- `docker compose -p build ps` and other commands whose arguments happen to say "build" are no longer taken for a build (#107).
- The web view can listen on an IPv6 address: `[web] host = "::1"`, or `"::"` for every address, IPv4 included (#113).
- On a phone whose page said the link's key is no longer valid, opening the new link from `cardak web setup` now works at once, without reloading the page (#113).
- A mistake in `projects.toml` no longer keeps the web view off until the background service restarts: it comes on by itself once the file is fixed (#113).
- Other's and each project's CPU show "–" for the first moment after the deck or the alert service starts, instead of a misleading 0% (#108).
- Waking the machine from sleep no longer sets off "busy" or "growing fast" alerts at once: the time asleep doesn't count towards how long something has been going on (#108).
- The alert service keeps alerting when it briefly can't list WezTerm's windows, and no longer remembers every pane that ever crossed a threshold for as long as it runs (#108).
- A broken `projects.toml` is now logged by the alert service, which says it alerts with the default thresholds until the file is fixed (#108).
- `cardak resources install` says before asking that it adds the `[resources]` thresholds to your config, writes them as decimals (`8.0`), and works when cardak is installed in a folder whose path has a space (#108).
- With backgrounds turned off for every project (`[background] enabled = false`), the theme picker says so and previews no art, and `ctrl+b` no longer pretends to switch it; for a project whose art hasn't been made yet, the picker says it will be made when the background is turned on instead of naming a file that doesn't exist (#126).
- A project's background no longer shows the previous scheme's color for a moment when its scheme is one you defined yourself in `wezterm.lua`. Run `cardak wezterm install` again to get the fix (#128).

## 0.17.0 — 2026-11-01

### Added
- cardak has a logo and a page of its own at [brlauuu.dev/cardak](https://brlauuu.dev/cardak/), with what it does and how to install it (#66).
- Each project's windows show its logo, or its name, as faint ASCII art in the bottom-right corner, so you always see which project you're in. The art is a text file you can replace; turn it off per project with `ctrl+b` in the theme picker. Run `cardak wezterm install` again to get it (#9).

## 0.16.0 — 2026-10-31

### Added
- A PM view: press `P` for every project's open GitHub issues, the work in progress and what
  got done in the last 7 days, or `p` for one project; also on the phone page's Projects sheet.
  It reads GitHub through `gh` while the deck runs. The last 7 days are summed up in a few lines
  by the summary provider you set up under `s`, and that counts toward the monthly cap (#68)

## 0.15.0 — 2026-10-30

### Added
- See how much of your Claude plan's 5-hour and weekly limits is left, and when each resets, as two bars on one row in the deck and on the phone page; a bar turns yellow below 20% left and red below 10%. Run `cardak statusline install` once: Claude Code hands these numbers only to your status line, so cardak sits in front of your status line command and passes everything on unchanged. That's a workaround until Claude Code offers another way (#97). (#70)
- Pick who writes the waiting summaries: Anthropic, a local Ollama model, Fireworks, any OpenAI-compatible API, or Codex on your own plan. Press `s` in the deck to set one up, test it on a made-up wait and switch between them; several can be set up and exactly one is in use. Local models and Codex cost nothing against the monthly cap. (#47, #48, #49)

## 0.14.0 — 2026-10-30

### Added
- Waiting sessions, memory alerts and everything else can each have their own sound: random, off (the notification still shows) or one you name. Copy sound packs in the openpeon format into `src/cardak/sounds/packs/` and random plays their voice lines: "input required" clips when a session waits, "resource limit" clips on memory alerts, a chime for the rest. Packs stay on your machine; mp3 clips play too. (#91)
- See how full your sessions' context gets and how often they compact: each Claude row shows its context now, the history screen's `c` reaches a **context** figure with each day's peak, and Enter opens a day's plot with one line per session on a log scale, where a compaction is a sharp drop and a cleared session a line that ends. On the phone, Trends → context adds a 30-day plot of every session. Subagents' replies are left out; cardak flags the ones it already stored, once, when this version first runs. (#86)

## 0.13.0 — 2026-10-29

### Added
- See how your Claude Code use changes day by day over the last 30 days, per project and for all projects together: cost at API prices, tokens, prompts, sessions, average prompt length, average reply length and tokens per session. In the deck, press `h` and then `c` to step from RAM and CPU through these figures, and select a day to see all of its numbers. On the phone page, tap Trends. It counts from 0.12.0 on, since that's when cardak started recording. (#88)

## 0.12.0 — 2026-10-28

### Added
- `x` on a project in the deck opens a new WezTerm tab in that project's folder and starts `claude /repo-cleanup` there, after asking, then takes you to it. It runs your own `/repo-cleanup` skill; cardak doesn't ship one. (#65)
- The deck's header and the phone page show what this month's Claude Code use would cost at API prices, e.g. `$412 this month at API prices`, and each project shows its share. It counts every session on this machine since the 1st, including ones in closed projects and subagents; prices are downloaded once a day while cardak runs. A `+` after the figure means some replies used a model with no known price; the warning line names it. (#29)

## 0.11.0 — 2026-10-28

### Added
- WezTerm tabs now lead with their project's name, `webshop · ✳ Fix the cart`, so you can tell at a glance which tab belongs to which project. A git repository that isn't in your config is named after its folder, as in the deck; other tabs and titles you set yourself stay as they were. Run `cardak wezterm install` to get it (the deck reminds you), then restart the deck so it rewrites the project list with names. If your `wezterm.lua` has its own tab-title handler, keep it with `require('cardak').apply(config, { tab_titles = false })`. (#31)
- Every RAM figure now shows its share of the machine's RAM in brackets, in the deck and on the phone view: `RAM 13.9G (32%)` for a project or pane, `RAM 20.8 / 42.9G (48%)` for the whole machine. (#73)

## 0.10.0 — 2026-10-27

### Added
- See the deck on your phone or iPad over your Wi-Fi: what's waiting on you and why, each project's panes and RAM, and what a session needs, refreshed every few seconds and clear about when the computer can't be reached. It only shows; nothing on it can act on your agents or mark a wait seen. Run `cardak web setup` once: it creates a private link and a QR code to open on each device. The background service serves it, so run `cardak resources install` if you haven't. (#80)

### Fixed
- `cardak hooks install`, `resources install`, `skills install` and `web setup` no longer crash when there's no keyboard to answer their question (a `!` command, a pipe): they write nothing and tell you to run them in a terminal or pass `--yes`. (#80)

## 0.9.2 — 2026-10-26

### Fixed
- A project configured through a symlink is recognised whichever way the pane got there, for grouping, WezTerm themes and the zsh tint. (#14)
- Saving a scheme in the theme picker no longer flashes the old colors first. (#22)
- Two projects with the same path get the same scheme in WezTerm as in the deck (the first one listed), and the deck says which one is ignored. (#23)
- An empty scheme cache is checked again instead of leaving the picker empty. (#24)
- Opening the theme picker while the deck is still listing schemes no longer runs the listing twice, and tints get their colors right after the picker's listing. (#25)
- `cardak themes zsh` prints the files it couldn't write, as `cardak themes apply` does. (#27)
- A project whose path has a tab or newline is left out of the tints file instead of breaking it, with a warning. (#28)
- A bug in cardak shows as "cardak hit an internal error", not as WezTerm being unreachable. (#12)
- The config error banner names `projects.toml` once. (#13)
- A WezTerm window closing at the wrong moment no longer shows one poll as an internal error. (#15)
- Typing in find while the deck refreshes keeps the cursor on the best match. (#16)
- With `cardak.lua` installed via `--dir`, jumps raise windows without the install hint, and theme files are written next to it. If you installed it that way before, run `cardak wezterm install --dir <that dir>` once more so cardak remembers where it is. (#19)
- The header uses `·` like the rest of the deck. (#21)
- After jumping from "Waiting on you", the cursor lands on that pane in its project, not at the top. (#39)
- In waiting-only mode (`w`), find counts its matches correctly. (#40)
- Without an Anthropic key, the `i` panel no longer shows a summary spend line. (#52)
- A summaries database problem says so, instead of "agent status unavailable". (#53)
- A deck left running into a new month tells you again when the summary limit is reached. (#55)

## 0.9.1 — 2026-10-25

### Fixed
- A Claude session compacting its context no longer shows as idle while it's still working, or drops out of "Waiting on you". (#36)
- Looking at a waiting session no longer marks a newer wait from the same session as seen. (#37)
- Sessions that crashed without ending are cleared after 7 days, so a reused pane no longer picks up an old session's status. (#38)
- Enter in the `i` panel jumps to the pane for every session, not only those started in a WezTerm pane cardak could see. (#41)
- `cardak hook` notes in `hook.log` when Claude Code sends something it can't read or doesn't know. (#46)
- When a waiting session switches to a different kind of ask, its summary is rewritten for the new ask. (#56)
- Notifications show text like `cat <in >out && x` as written; KDE used to read it as HTML and garble or drop it. (#42)
- `cardak hooks install` keeps `settings.json`'s indent; a file Claude Code wrote comes back byte for byte apart from cardak's entries. (#44)
- Two WezTerm windows from separate processes no longer write the focus history through the same temporary file. Re-run `cardak wezterm install` to get it. (#43)
- From this version on, going back to an older cardak keeps agent status working as long as the database's newer parts don't matter to it, instead of refusing the whole file. Versions up to 0.9.0 still refuse a newer file. (#54)

## 0.9.0 — 2026-10-25

### Added
- `/checkpoint` and `/where-were-we` for Claude Code: one writes down where the work stands (goal, what got done, decisions, what's waiting on you, the next step) in the repo's `.cardak/handoff.md`, kept out of git; the other briefs you from it, git and your open issues and PRs when you come back. Run `cardak skills install` once. (#64)
- `c` in the deck sends `/checkpoint` to the selected Claude session after asking, only while it's at its prompt. (#64)
- `r` shows a project's or pane's latest checkpoint and what changed in git since, across its worktrees. (#64)

### Changed
- Refresh moved from `r` to `R`. (#64)

## 0.8.0 — 2026-10-24

### Added
- `h` opens 30 days of history per project: RAM (or CPU with `c`) now, median and peak, the number of alerts, and a calendar strip of daily peaks. A day opens that project's 30-day plot with the alert threshold and that day's alerts. The background service records it; run `cardak resources install` if you haven't. (#57)
- `e` opens the event log: every resource alert, crash report and service start, newest first, with quiet repeats folded into one line. (#57)
- When a WezTerm window closes because memory ran out, a notification says what happened: which process the kernel killed, in which project and pane, how fast it grew, the biggest users at that moment, and how to keep the window open next time. The deck shows it at the top until you press `d`. (#57)

## 0.7.0 — 2026-10-23

### Added
- A desktop notification when memory runs low or a project or pane gets too big, grows too fast or stays too busy, naming the project, pane and command; at most one every 10 minutes per project, and it keeps watching with the deck closed. Run `cardak resources install` once. (#57)
- `cardak resources install` writes the thresholds it uses into `[resources]` in projects.toml, worked out from your machine, and tells you how to keep a WezTerm window open when the kernel kills one of its processes for lack of memory. (#57)

### Changed
- The deck reads process numbers straight from `/proc`, which takes about a seventh of the CPU it did. (#57)

## 0.6.0 — 2026-10-22

### Added
- Every project and pane shows its RAM with a short graph of the last few minutes, and the machine's CPU and RAM sit at the top, with a warning when memory runs low. A pane or project over a threshold turns red; the thresholds come from your machine, or from `[resources]` in projects.toml. (#33, #57)
- Docker containers count toward the project they belong to (by their Compose folder or a mounted project folder), and a `docker build` toward the project that started it. MCP servers under Claude show as their own line. Everything else is "Other", so the numbers add up to the machine. (#57)

## 0.5.0 — 2026-10-21

### Added
- Each session in "Waiting on you" can say what it did and what it needs from you, in one line written by Claude Haiku, after a tag: approve, decide or review. Put a workspace-scoped Anthropic API key in `~/.config/cardak/anthropic_key` (readable only by you) to turn it on; the deck says when summaries are failing; `[summary] monthly_limit_usd` caps the cost (default $5). (#30)

## 0.4.0 — 2026-10-21

### Added
- The deck shows which Claude Code session is waiting on you, and why. Each Claude pane gets a dot (orange: waiting, green: working, grey: idle), and a "Waiting on you" group at the top lists waiting sessions oldest first, with the reason: a tool to approve, a question for you, or a finished turn. Run `cardak hooks install` once; it backs up `~/.claude/settings.json` and asks before writing. (#32)
- One desktop notification and one sound when a session starts waiting, even with the deck closed, and none if you're already looking at that pane. Pick a sound, `random` or `off`, or add your own in `[notify]` in projects.toml. (#32)
- `i` on a Claude session shows what it needs, your last prompt and what the turn changed; `t` there opens the full transcript. `w` shows only the sessions waiting on you. (#32)
- Focusing or jumping to a waiting session marks it seen. Re-run `cardak wezterm install` once so the deck knows which pane you're looking at. (#32)

## 0.3.0 — 2026-10-20

### Added
- Per-project color schemes: each WezTerm window takes its project's scheme and switches within a second when you change directory. Set `theme = "…"` in projects.toml, or press `t` on a project in the deck to pick from all built-in schemes with a live preview. Re-run `cardak wezterm install` once to enable it. (#8)
- Project groups in the deck use a color from the project's scheme when no `accent` is set. (#8)
- `cardak themes zsh` installs an optional zsh hook that tints each pane's background by project, so split panes of different projects stay distinguishable. (#8)

## 0.2.0 — 2026-10-20

### Added
- Press Enter on a pane (or click it) to jump there: cardak selects its tab and brings its window to the front. Run `cardak wezterm install` once and add the line it prints to your `wezterm.lua` to enable the window raise. (#5)
- Press `/` to fuzzy-find a pane by project, program, title or folder; Enter jumps to the best match and Esc shows everything again. `j`/`k` move up and down. (#5)

## 0.1.0 — 2026-10-20

### Added
- `cardak` opens a live view of every WezTerm pane grouped by project, with the CPU and memory of everything running in each pane, including builds an agent started. Repos you haven't configured are grouped by their git root, and `a` adds one to your projects. (#2)
