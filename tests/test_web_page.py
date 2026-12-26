import base64
import hashlib
import json
import re
import shutil
import subprocess
from importlib.resources import files
from pathlib import Path

import pytest

from cardak.web.server import csp

PAGE = files("cardak.web").joinpath("page.html").read_text(encoding="utf-8")


def test_page_has_no_html_injection_sinks() -> None:
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert sink not in PAGE, sink


def test_page_is_self_contained() -> None:
    # SVG's namespace is a name, never fetched (#86), and the PM view's link prefix a check
    # on the links it makes (#68); nothing else may look like a URL
    page = PAGE.replace('"http://www.w3.org/2000/svg"', "", 1).replace(
        '"https://github.com/"', "", 1
    )
    for ref in ("http://", "https://", "//cdn", "<script src"):
        assert ref not in page, ref
    # the icons come from the daemon itself (#106), never from elsewhere
    assert re.findall(r"<link[^>]*>", PAGE) == [
        '<link rel="icon" type="image/svg+xml" href="/icon.svg">',
        '<link rel="apple-touch-icon" href="/icon-180.png">',
    ]
    assert PAGE.count("<script>") == 1 and PAGE.count("<style>") == 1


def test_page_has_no_inline_style_attributes() -> None:
    assert not re.search(r"\sstyle=", PAGE)  # the hash-based CSP would block them
    assert not re.search(r"\son[a-z]+=", PAGE)  # nor inline handlers


def test_page_copy() -> None:
    for text in (
        "open the link from `cardak web setup` (or scan its QR code) on this device",
        "this link's key is no longer valid · run `cardak web setup` on the computer",
        "can't reach cardak · last data from ",
        "this session has ended",
        "#k=",
        "Bearer ",
        "3000",
        "visibilitychange",
        "Waiting on you",
    ):
        assert text in PAGE, text


def test_csp_hashes_match_page() -> None:
    for tag in ("script", "style"):
        body = re.search(rf"<{tag}>(.*?)</{tag}>", PAGE, re.DOTALL)
        assert body is not None
        digest = base64.b64encode(hashlib.sha256(body.group(1).encode()).digest()).decode()
        assert f"{tag}-src 'sha256-{digest}'" in csp()


def test_fetches_time_out_and_never_overlap() -> None:
    assert "AbortController" in PAGE and "FETCH_TIMEOUT_MS = 5000" in PAGE
    assert "if (inflight) return;" in PAGE


def test_sheet_parses_before_clearing() -> None:
    sheet = PAGE[PAGE.index("async function loadSheet") : PAGE.index("function openSheet")]
    assert sheet.index("await r.json()") < sheet.index("clear(body)")


def _js_function(name: str) -> str:
    """One top-level function's source: a one-liner, or up to the first `}` in column 0."""
    found = re.search(rf"^function {name}\(.*\}}$", PAGE, re.M) or re.search(
        rf"^function {name}\(.*?^\}}$", PAGE, re.M | re.S
    )
    assert found is not None, name
    return found.group(0) + "\n"


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_ram_shows_share_of_the_machine() -> None:
    gib = 2**30
    script = "".join(_js_function(f) for f in ("gb", "share", "ram")) + (
        f"console.log(JSON.stringify([ram({int(13.9 * gib)}, {43 * gib}), "
        f"ram({100 * 2**20}, {43 * gib}), ram(0, {43 * gib}), ram({gib}, null), "
        f"share({22 * gib}, {32 * gib}), share(1, 200), share(5, 200)]));"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [
        "13.9 GB (32%)",
        "100 MB (<1%)",
        "0 MB (0%)",
        "1.0 GB",
        " (69%)",
        " (1%)",
        " (3%)",
    ]


def test_every_ram_figure_carries_its_share() -> None:
    # gb() stands alone only inside ram() and for the machine's total; every other figure is ram()
    calls = [line.strip() for line in PAGE.splitlines() if "gb(" in line]
    assert calls == [
        "function gb(bytes) {",
        "function ram(bytes, total) { return gb(bytes) + share(bytes, total); }",
        'const of = (m.mem_used / 2 ** 30).toFixed(1) + " / " + gb(m.mem_total) + '
        '(m.swap_full ? " · swap full" : "");',
    ]
    assert "share(m.mem_used, m.mem_total)" in PAGE


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_usd_matches_the_deck() -> None:
    from cardak.ui.widgets import fmt_usd

    values = [0.421, 9.994, 37.4, 1204.6, 0.0, 12345.0, 0.004, 0.0004]
    script = _js_function("usd") + f"console.log(JSON.stringify({values}.map(usd)));"
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [fmt_usd(v) for v in values]


def test_page_names_the_daemons_version() -> None:
    assert '<h1 id="name">cardak</h1>' in PAGE
    assert '$("name").textContent = snap.version ? "cardak " + snap.version : "cardak";' in PAGE


def test_page_shows_spend() -> None:
    assert '<div id="spend"></div>' in PAGE
    assert '"This month"' in PAGE and '" this month"' in PAGE  # the tile, and each project's
    assert "g.spend_usd" in PAGE


def test_page_has_trends_view() -> None:
    assert 'id="trends"' in PAGE and '"/api/trends"' in PAGE
    assert "TRENDS_EVERY_MS = 30000" in PAGE


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_count_matches_the_deck() -> None:
    from cardak.ui.widgets import fmt_count

    values = [
        0,
        999,
        1234,
        340000,
        1234567,
        3400000000,
        12.6,
        999.5,
        9995,
        999500,
        999400,
        500.5,
        2.5e12,
        1250,
        0.4,
    ]
    script = _js_function("count") + f"console.log(JSON.stringify({values}.map(count)));"
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [fmt_count(v) for v in values]


def test_page_has_context_view() -> None:
    assert 'figure === "context"' in PAGE and "createElementNS" in PAGE
    assert '" ended without one"' in PAGE
    assert (
        '"/api/trends" + (asked ? "?context=1" : "")' in PAGE
        and 'const asked = figure === "context"' in PAGE
    )


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_log_position_matches_the_deck() -> None:
    from cardak.core.context import position

    values = [0, 5, 10_000, 31_623, 100_000, 400_000, 1_000_000, 5_000_000]
    consts = re.search(r"^const LOG_LOW = .*$", PAGE, re.MULTILINE)
    assert consts is not None
    script = consts.group(0) + "\n" + _js_function("ctxPos")
    script += f"console.log(JSON.stringify({values}.map(ctxPos)));"
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == pytest.approx([position(v) for v in values])


def test_page_has_limits_row() -> None:
    assert '<div id="limits"></div>' in PAGE
    assert "renderLimits(snap.plan_limits, snap.now)" in PAGE
    for level in ("lim-low", "lim-critical", "lim-unknown"):
        assert f".{level}" in PAGE


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_limits_text_matches_the_deck() -> None:
    from datetime import datetime

    from cardak.core.limits import LimitsView, LimitView
    from cardak.ui.widgets import limits_label

    now = datetime(2026, 10, 30, 12, 0).timestamp()
    five = datetime(2026, 10, 30, 16, 40).timestamp()
    view = LimitsView(LimitView(27, five, "ok"), LimitView(None, None, "unknown"), 1500.0)
    limits = {
        "five_hour": {"used": 27, "resets_at": five, "level": "ok"},
        "seven_day": {"used": None, "resets_at": None, "level": "unknown"},
        "age_s": 1500.0,
    }
    consts = re.search(r"^const LIMIT_BAR = .*$", PAGE, re.MULTILINE)
    assert consts is not None
    script = consts.group(0) + "\n"
    script += "".join(
        _js_function(f) for f in ("limitBar", "limitUntil", "limitReset", "limitParts")
    ) + (f"console.log(limitParts({json.dumps(limits)}, {now}).map(p => p[0]).join(''));")
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == limits_label(view, now).plain


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_page_script_parses(tmp_path: Path) -> None:
    # #70: a second `const STALE_S` made the whole page stop at "connecting…"
    script = re.search(r"<script>(.*?)</script>", PAGE, re.DOTALL)
    assert script is not None
    (tmp_path / "page.js").write_text(script.group(1))
    done = subprocess.run(["node", "--check", str(tmp_path / "page.js")], capture_output=True)
    assert done.returncode == 0, done.stderr.decode()


def test_page_has_projects_sheet() -> None:
    assert 'id="pm"' in PAGE and '"/api/pm"' in PAGE and "PM_EVERY_MS = 30000" in PAGE
    assert ".lc0" in PAGE and ".lc7" in PAGE
    assert 'const GITHUB = "https://github.com/"' in PAGE and "url.startsWith(GITHUB)" in PAGE


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_a_new_link_replaces_a_bad_key_without_a_reload() -> None:
    # #113: opening the right link in a tab that had a bad key changes only the fragment, so
    # the page never reloads; it takes the new key on `hashchange`
    assert 'window.addEventListener("hashchange", onHash);' in PAGE
    assert PAGE.count("stop(BAD_KEY)") == 1  # every 401 goes through badKey()
    stubs = """
let key = null, timer = null, stopped = false;
const BAD_KEY = "bad", NO_KEY = "none", POLL_MS = 3000;
const location = { hash: "#k=old" }, stored = {}, log = [];
const localStorage = { setItem: (k, v) => { stored[k] = v; }, getItem: (k) => stored[k] ?? null };
function notice(text) { log.push("notice:" + (text || "")); }
function stop(text) { stopped = true; log.push("stop:" + text); }
function closeSheet() { log.push("close"); }
function poll() { log.push("poll:" + key); }
function setInterval() { return 1; }
function clearInterval() {}
const sentWith = new WeakMap();
"""
    script = stubs + "".join(_js_function(f) for f in ("readKey", "begin", "onHash", "badKey"))
    script += """
begin();
const old = { status: 401 };
sentWith.set(old, "old");
const out = [badKey(old), stopped];
location.hash = "#k=new";
onHash();
out.push(key, stopped, stored["cardak-key"]);
out.push(badKey(old), stopped);  // a late answer to the old key's request
location.hash = "#top";
onHash();  // a fragment without a key changes nothing
out.push(key, badKey({ status: 200 }));
console.log(JSON.stringify([out, log]));
"""
    done = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    out, log = json.loads(done.stdout)
    assert out == [True, True, "new", False, "new", True, False, "new", False]
    assert log == ["notice:", "poll:old", "close", "stop:bad", "notice:", "poll:new"]


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_context_line_is_steps() -> None:
    # #117: context holds until the next reply, then jumps, as the deck draws it; not a slope
    script = _js_function("steps") + (
        "console.log(JSON.stringify(steps([[0, 10], [5, 30], [9, 4]], (t) => t, (v) => v)));"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [[0, 10], [5, 10], [5, 30], [9, 30], [9, 4]]


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_picked_context_day_is_a_date() -> None:
    # #117: kept as an index, a picked day moved to the next one at midnight
    script = _js_function("dayIso") + (
        'const trends = {first: "2026-10-11"};'
        "console.log(JSON.stringify([dayIso(0), dayIso(14), dayIso(29)]));"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == ["2026-10-11", "2026-10-25", "2026-11-09"]


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_a_band_error_says_when_it_retries() -> None:
    script = "".join(_js_function(f) for f in ("limitUntil", "pmError")) + (
        "console.log(JSON.stringify([pmError({error: 'offline', retry_in: 250}), "
        "pmError({error: 'offline', retry_in: 0}), pmError({error: 'offline', retry_in: null})]));"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == ["offline · retry in 4m", "offline · retrying", "offline"]
    assert 'el("p", "small pm-error", pmError(b))' in PAGE


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_spark_bars() -> None:
    # the deck's RAM graph, one bar per character (#188)
    script = _js_function("sparkBars") + 'console.log(JSON.stringify(sparkBars("▁▄█ x")));'
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [0.125, 0.5, 1, 0, 0]


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_limit_tiles() -> None:
    # the tiles say what the deck's label says: they are cut from the same pieces (#188)
    from datetime import datetime

    now = datetime(2026, 10, 30, 12, 0).timestamp()
    five = datetime(2026, 10, 30, 16, 40).timestamp()
    limits = {
        "five_hour": {"used": 27, "resets_at": five, "level": "low"},
        "seven_day": {"used": None, "resets_at": None, "level": "unknown"},
        "age_s": 1500.0,
    }
    consts = re.search(r"^const LIMIT_BAR = .*$", PAGE, re.MULTILINE)
    assert consts is not None
    names = ("limitBar", "limitUntil", "limitReset", "limitParts", "limitTiles")
    script = consts.group(0) + "\n" + "".join(_js_function(f) for f in names)
    script += f"console.log(JSON.stringify(limitTiles({json.dumps(limits)}, {now})));"
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == {
        "tiles": [
            {"name": "5h", "value": "27%", "cls": "lim-low", "used": 27, "sub": "4h40m (16:40)"},
            {"name": "week", "value": "—", "cls": "lim-unknown", "used": None, "sub": ""},
        ],
        "note": "read 25 min ago",
    }


def test_page_has_tabs_and_gauges() -> None:
    for part in ('id="now"', 'id="pm"', 'id="trends"', 'id="gauges"', 'id="tabs"'):
        assert part in PAGE, part


_DOM = """
function el(tag, cls, text) { return {tag, cls, text: text === undefined ? null : text,
  kids: [], attrs: {},
  setAttribute(k, v) { this.attrs[k] = v; }, appendChild(k) { this.kids.push(k); }}; }
const GITHUB = "https://github.com/";
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_a_band_links_to_a_new_issue() -> None:
    # #198: a plain link, so a phone with GitHub's app opens the form there
    band = "{repo: 'a/b', fetched_ago: 60, error: null, todo: [1, 2], onit: [], new_issue: %s}"
    script = (
        _DOM
        + "".join(_js_function(f) for f in ("add", "age", "githubLink", "pmOpen", "pmHead"))
        + f"const on = pmHead({band % "'https://github.com/a/b/issues/new'"}).kids;"
        + f"const off = pmHead({band % 'null'}).kids;"
        + f"const bad = pmHead({band % "'javascript:alert(1)'"}).kids;"
        + "const none = pmHead({repo: null, fetched_ago: null, error: null, new_issue: null});"
        + "console.log(JSON.stringify([on[0].text, on[1].text, on[1].tag, on[1].attrs, "
        + "off.length, bad.length, none]));"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    link = {"href": "https://github.com/a/b/issues/new", "target": "_blank", "rel": "noopener"}
    assert json.loads(out.stdout) == ["2 open · fetched 1m ago", "New issue", "a", link, 1, 1, None]
    assert "pmHead(b)" in _js_function("pmBand")


def _style() -> str:
    found = re.search(r"<style>(.*?)</style>", PAGE, re.DOTALL)
    assert found is not None
    return found.group(1)


def _vars(selector: str) -> str:
    found = re.search(rf"{re.escape(selector)} \{{(.*?)\}}", _style(), re.DOTALL)
    assert found is not None, selector
    return " ".join(found.group(1).split())


def test_page_has_a_light_and_a_dark_look() -> None:
    # #199: the device picks until the button sets data-theme; the dark values are written twice
    assert '<meta name="color-scheme" content="light dark">' in PAGE
    light = _vars(":root")
    by_device = _vars(':root:not([data-theme="light"])')
    assert "@media (prefers-color-scheme: dark) { :root:not(" in PAGE
    assert by_device == _vars(':root[data-theme="dark"]')
    assert (
        "--bg: #fbf8f2" in light and "--text: #0f2a44" in light and "color-scheme: light" in light
    )
    assert "--bg: #0b1826" in by_device and "color-scheme: dark" in by_device
    names = set(re.findall(r"(--[a-z0-9-]+):", by_device))
    assert names and names <= set(re.findall(r"(--[a-z0-9-]+):", light))


def test_colors_live_in_the_themes() -> None:
    # a color written into a rule would stay the same in both looks; the label chips are filled
    # tiles with their own dark text, the same on either ground
    rest = _style()
    for selector in (":root", ':root:not([data-theme="light"])', ':root[data-theme="dark"]'):
        found = re.search(rf"{re.escape(selector)} \{{(.*?)\}}", rest, re.DOTALL)
        assert found is not None
        rest = rest.replace(found.group(0), "")
    rest = re.sub(r"/\*.*?\*/", "", rest, flags=re.DOTALL)
    rest = "\n".join(x for x in rest.splitlines() if ".lc" not in x)
    # what is left: the shade behind a sheet, and the chips' text
    assert re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)", rest) == [
        "rgba(3, 9, 16, .62)",
        "#111",
    ]


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_theme_cycles_and_survives_a_bad_store() -> None:
    script = (
        "let saved = null; let broken = false;"
        "const localStorage = {getItem() {"
        " if (broken) throw new Error('private'); return saved; }};"
        'const THEMES = ["auto", "light", "dark"];'
        + _js_function("storedTheme")
        + _js_function("nextTheme")
        + "const out = [storedTheme()]; saved = 'light'; out.push(storedTheme());"
        + "saved = 'sepia'; out.push(storedTheme()); broken = true; out.push(storedTheme());"
        + "out.push(nextTheme('auto'), nextTheme('light'), nextTheme('dark'));"
        + "console.log(JSON.stringify(out));"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == ["auto", "light", "auto", "auto", "light", "dark", "auto"]
    assert 'const THEMES = ["auto", "light", "dark"];' in PAGE
    assert 'id="theme" type="button" data-mode="auto"' in PAGE
    assert 'localStorage.setItem("cardak-theme", t)' in PAGE
    assert "applyTheme(storedTheme());" in PAGE
