import html
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).parent.parent
SITE = ROOT / "site"
PAGE = SITE / "index.html"
REPO = "https://github.com/brlauuu/cardak"


class _Tags(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str], int]] = []
        self.comments: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, {k: v or "" for k, v in attrs}, self.getpos()[0]))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_comment(self, data: str) -> None:
        self.comments.append(data)


def _page() -> _Tags:
    tags = _Tags()
    tags.feed(PAGE.read_text())
    return tags


def _refs(tags: _Tags) -> list[tuple[str, str, str]]:
    """Every (tag, attribute, url) the page points at, srcset entries split."""
    out = []
    for tag, attrs, _ in tags.tags:
        for name in ("src", "href"):
            if name in attrs:
                out.append((tag, name, attrs[name]))
        if "srcset" in attrs:
            out += [(tag, "srcset", part.split()[0]) for part in attrs["srcset"].split(",")]
    return out


def _find(tags: _Tags, tag: str, **want: str) -> list[dict[str, str]]:
    return [a for t, a, _ in tags.tags if t == tag and all(a.get(k) == v for k, v in want.items())]


def test_every_asset_it_references_exists() -> None:
    for _, _, url in _refs(_page()):
        if url.startswith("assets/"):
            assert (SITE / url).is_file(), url


def test_it_requests_nothing_from_elsewhere() -> None:
    tags = _page()
    for tag, _, url in _refs(tags):
        if tag == "a":
            # links only lead away; they load nothing
            continue
        assert not re.match(r"(https?:)?//", url), url
    assert not [a for t, a, _ in tags.tags if t == "script" and "src" in a]


def test_paths_are_relative() -> None:
    # the page is served under /cardak/ behind a proxy: a root path would miss it
    for _, _, url in _refs(_page()):
        assert not url.startswith("/") or url.startswith("//"), url


def test_wordmark_follows_the_color_scheme() -> None:
    tags = _page()
    dark = "(prefers-color-scheme: dark)"
    assert _find(tags, "source", media=dark, srcset="assets/cardak-wordmark-dark.svg")
    assert _find(tags, "img", src="assets/cardak-wordmark-light.svg", alt="cardak")


def test_favicons_are_linked() -> None:
    tags = _page()
    assert _find(tags, "link", rel="icon", type="image/svg+xml", href="assets/cardak-icon.svg")
    assert _find(tags, "link", rel="icon", sizes="32x32", href="assets/cardak-icon-32.png")
    assert _find(tags, "link", rel="apple-touch-icon", href="assets/cardak-icon-180.png")


def test_only_the_builds_placeholders() -> None:
    text = PAGE.read_text()
    assert set(re.findall(r"__[A-Z_]{2,}__", text)) == {"__VERSION__", "__RELEASED__"}


def test_video_placeholder_says_how_to_swap() -> None:
    tags = _page()
    assert _find(tags, "section", id="demo")
    assert any("<video" in c and "assets/cardak-demo.mp4" in c for c in tags.comments)


def test_it_tells_how_to_install() -> None:
    # with every extra (#131): the art and Anthropic summaries are optional since 0.18
    assert f"uv tool install 'cardak[all] @ git+{REPO}'" in PAGE.read_text()


def test_sections_in_order() -> None:
    # #106: the tagline, the video beside the install, then the carousel of screens
    tags = _page()
    line: dict[str | None, int] = {}
    for t, a, n in tags.tags:  # the first of each: the wordmark's picture, not the phone slide's
        line.setdefault(t if t in ("picture", "footer") else a.get("id"), n)
    order = [
        line["release-banner"],
        line["picture"],
        line["tagline"],
        line["demo"],
        line["install"],
        line["screens"],
    ]
    assert order == sorted(order)
    assert order[-1] < line["footer"]


def test_has_a_description_and_social_tags() -> None:
    tags = _page()
    assert _find(tags, "meta", name="description")
    for prop in ("og:title", "og:description", "og:image"):
        assert _find(tags, "meta", property=prop), prop
    # crawlers need an absolute URL for the preview image; the only absolute asset URL
    image = _find(tags, "meta", property="og:image")[0]["content"]
    assert image == "https://brlauuu.dev/cardak/assets/cardak-og.png"


def test_readme_shows_the_wordmark() -> None:
    text = (ROOT / "README.md").read_text()
    head, _, rest = text.partition("# cardak\n")
    # the picture comes first; the heading stays for anything that reads the text
    assert rest
    tags = _Tags()
    tags.feed(head)
    links = [a for t, a, _ in tags.tags if t == "a"]
    assert links and links[0]["href"] == "https://brlauuu.dev/cardak/"
    dark = "(prefers-color-scheme: dark)"
    assert _find(tags, "source", media=dark, srcset="site/assets/cardak-wordmark-dark.svg")
    assert _find(tags, "img", src="site/assets/cardak-wordmark-light.svg", alt="cardak")


def test_install_says_what_the_wezterm_step_needs() -> None:
    # `cardak wezterm install` asks nothing; the user adds one line to wezterm.lua
    text = PAGE.read_text()
    assert "require('cardak').apply(config)" in text
    assert "Each one shows what it will change" not in text


def test_a_video_fits_however_it_is_swapped_in() -> None:
    # replacing the placeholder or its contents: either way the video is never wider than the page
    css = re.search(r"<style>(.*?)</style>", PAGE.read_text(), flags=re.S)
    assert css
    rule = re.search(r"(?m)^\s*video\s*\{([^}]*)\}", css.group(1))
    assert rule and "width: 100%" in rule.group(1) and "height: auto" in rule.group(1)


def test_preview_image_is_1200_by_630() -> None:
    # link previews want at least 200 px, ideally 1200×630 (#106)
    import struct

    head = (SITE / "assets" / "cardak-og.png").read_bytes()[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n"
    assert struct.unpack(">II", head[16:24]) == (1200, 630)


TAGLINE = "Your control deck for multi-project agentic development."
FULL = f"uv tool install 'cardak[all] @ git+{REPO}'"
BASIC = f"uv tool install git+{REPO}"
SLIDES = (
    "overview",
    "waiting",
    "summaries",
    "providers",
    "find",
    "fold",
    "add",
    "docker",
    "usage",
    "context",
    "events",
    "board",
    "recap",
    "cleanup",
    "colors",
    "logo",
    "tabs",
    "sounds",
    "phone",
)  # a slide per feature (#164)


def _content(tags: _Tags, **want: str) -> str:
    return _find(tags, "meta", **want)[0]["content"]


def test_tagline() -> None:
    tags = _page()
    text = PAGE.read_text()
    found = re.search(r'id="tagline"[^>]*>(.*?)</p>', text, flags=re.S)
    assert found and re.sub(r"<[^>]+>", "", found.group(1)).strip() == TAGLINE
    assert TAGLINE in re.search(r"<title>(.*?)</title>", text).group(1)  # type: ignore[union-attr]
    assert _content(tags, name="description").startswith(TAGLINE)
    assert _content(tags, property="og:description") == TAGLINE


def test_link_preview() -> None:
    tags = _page()
    assert _content(tags, property="og:url") == "https://brlauuu.dev/cardak/"
    assert _content(tags, property="og:image:width") == "1200"
    assert _content(tags, property="og:image:height") == "630"


def _code(code_id: str) -> list[str]:
    text = PAGE.read_text()
    found = re.search(rf'<code id="{code_id}">(.*?)</code>', text, flags=re.S)
    assert found, code_id
    return [html.unescape(re.sub(r"<[^>]+>", "", x)) for x in found.group(1).splitlines()]


def test_install_panel() -> None:
    # a terminal box per tab: every command to run, each under a shell comment saying what it does
    text = PAGE.read_text()
    section = text[text.index('id="install"') : text.index('id="screens"')]
    for code_id, install in (("cmd-full", FULL), ("cmd-basic", BASIC)):
        lines = _code(code_id)
        commands = [x for x in lines if x and not x.startswith("#")]
        assert commands == [install, "cardak wezterm install", "cardak hooks install", "cardak"]
        for command in commands:  # a comment above each one
            assert lines[lines.index(command) - 1].startswith("# "), command
        assert not any("require(" in x for x in lines)
    assert section.count("data-copy") == 3


def test_the_config_line_has_a_box_of_its_own() -> None:
    # what goes in wezterm.lua apart from what runs in a terminal, both as code (#164)
    assert _code("cmd-lua") == ["require('cardak').apply(config)"]
    text = PAGE.read_text()
    section = text[text.index('id="install"') : text.index('id="screens"')]
    labels = [
        " ".join(re.sub(r"<[^>]+>", "", x).split())
        for x in re.findall(r'<span class="label">(.*?)</span>', section, flags=re.S)
    ]
    assert labels == [
        "In a terminal",
        "In a terminal",
        "In ~/.config/wezterm/wezterm.lua, before return config",
    ]


def test_copy_is_an_icon() -> None:
    text = PAGE.read_text()
    buttons = re.findall(
        r'<button type="button" class="copy"[^>]*>(.*?)</button>', text, flags=re.S
    )
    assert len(buttons) == 3
    for inner in buttons:
        assert "<svg" in inner and not re.sub(r"<[^>]+>", "", inner).strip()


def test_copy_leaves_the_comments_out() -> None:
    # zsh without interactivecomments runs "#" as a command: copy only the commands
    assert '.filter((l) => l && !l.startsWith("#"))' in _script()


def test_docs_and_github_are_icons_in_the_install_card() -> None:
    # as on the owner's other pages: icon buttons, the name in aria-label and title (#164)
    text = PAGE.read_text()
    card = text[text.index('<section id="install"') : text.index('<div role="tablist"')]
    for label, href in (("Docs", f"{REPO}#readme"), ("Source on GitHub", REPO)):
        found = re.search(
            rf'<a class="icon" href="{re.escape(href)}" aria-label="{label}" title="{label}">'
            r"\s*<svg",
            card,
        )
        assert found, label
    assert "github.com/brlauuu/cardak</a>" not in text  # no spelled-out repo link any more


def test_each_install_says_its_size() -> None:
    # the reason there are two: Basic is a fifth of Full (#164)
    tabs = re.findall(r'<button[^>]*role="tab"[^>]*>(.*?)</button>', PAGE.read_text(), flags=re.S)
    sizes = [re.sub(r"<[^>]+>", " ", x).split() for x in tabs]
    assert sizes == [["Full", "~72", "MB"], ["Basic", "~14", "MB"]]


def test_each_install_says_what_it_has() -> None:
    text = PAGE.read_text()
    for panel, what in (
        ("full", "Everything."),
        ("basic", "Everything minus ASCII logo and AI summaries."),
    ):
        found = re.search(rf'id="panel-{panel}".*?<p class="what">(.*?)</p>', text, flags=re.S)
        assert found and " ".join(found.group(1).split()) == what


def test_needs_is_two_lines() -> None:
    # what cardak runs on, then what the agent features need (#164)
    found = re.search(r'<p class="needs">(.*?)</p>', PAGE.read_text(), flags=re.S)
    assert found
    lines = [" ".join(re.sub(r"<[^>]+>", "", x).split()) for x in found.group(1).split("<br>")]
    assert lines == ["Needs Linux, WezTerm and uv.", "The agent features need Claude Code."]


def test_carousel() -> None:
    tags = _page()
    region = _find(tags, "section", id="screens")
    assert region and region[0].get("aria-roledescription") == "carousel"
    assert region[0].get("aria-label")
    imgs = [
        a for t, a, _ in tags.tags if t == "img" and a.get("src", "").startswith("assets/screens/")
    ]
    assert [Path(a["src"]).stem for a in imgs] == list(SLIDES)
    for i, a in enumerate(imgs):
        assert a.get("alt") and a.get("width") and a.get("height"), a
        assert (a.get("loading") == "lazy") == (i > 0), a
    # no heading, no arrows, no counter: the dots alone (#164)
    labels = [a.get("aria-label", "") for t, a, _ in tags.tags if t == "button"]
    assert not any("Previous" in x or "Next" in x for x in labels)
    text = PAGE.read_text()
    assert (
        "What it does" not in text and 'class="steps"' not in text and 'class="where"' not in text
    )


def test_carousel_turns_by_itself() -> None:
    # a slide every few seconds while it's on screen, from the last back to the first; it
    # stops for good once the visitor takes over, and never starts for reduced motion (#164)
    script = _script()
    assert "setInterval(" in script
    assert "IntersectionObserver" in script and "document.hidden" in script
    assert 'if (e.pointerType !== "touch") stop();' in script  # a mouse or pen
    assert 'dots.addEventListener("click", stop)' in script
    # a finger or wheel scrolling the page past it doesn't stop it; a sideways one does
    assert script.count("Math.abs(") == 4
    assert "let auto = !still.matches;" in script


def test_dots_are_hacheks() -> None:
    # the háček from the mark, cut out of a block by a mask: grey, the shown one paprika
    rule = _rule(".dots button::before")
    assert "M38 14 L50 33 L62 14" in rule and "mask:" in rule


def test_dots_are_a_row_above_the_slides() -> None:
    # the háčeks on top, the caption below the screen (#164 follow-up)
    text = PAGE.read_text()
    region = text[text.index('id="screens"') :]
    assert region.index('class="dots"') < region.index('class="track"')
    dots = re.findall(r"\.dots \{([^}]*)\}", _css())
    assert dots and not any("column" in x for x in dots)
    assert "#screens { display: grid" not in _css()


def test_video_sits_in_a_card_as_tall_as_the_install() -> None:
    # side by side the two cards stretch to one height, the video centered in its own
    found = re.search(r"@media \(min-width: 1120px\) \{\s*\.pair \{([^}]*)\}", _css())
    assert found and "align-items: stretch" in found.group(1)
    demo = _rule("#demo")
    assert "background: var(--panel)" in demo and "border-radius: 14px" in demo
    assert "justify-content: center" in demo


def test_slides_open_full_size() -> None:
    # a 160-column deck is small on a phone: a tap opens the image to zoom in (#106)
    text = PAGE.read_text()
    for name in SLIDES:
        assert re.search(
            rf'<a [^>]*href="assets/screens/{name}\.webp"[^>]*>\s*(<picture>.*?)?<img',
            text,
            flags=re.S,
        ), name


def test_phone_slide_is_upright_on_phones() -> None:
    tags = _page()
    assert _find(tags, "source", srcset="assets/screens/phone-portrait.webp")


def test_feature_list_is_gone() -> None:
    assert 'class="features"' not in PAGE.read_text()


def test_script_is_inline_and_small() -> None:
    scripts = re.findall(r"<script>(.*?)</script>", PAGE.read_text(), flags=re.S)
    assert len(scripts) == 1 and len(scripts[0]) < 7500  # 6000 before the theme (#199)
    assert "eval(" not in scripts[0]


def _css() -> str:
    found = re.search(r"<style>(.*?)</style>", PAGE.read_text(), flags=re.S)
    assert found
    return found.group(1)


def _rule(selector: str) -> str:
    found = re.search(r"(?m)^\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", _css())
    assert found, selector
    return found.group(1)


def test_slides_keep_their_own_height() -> None:
    # the upright phone slide must not stretch the others on a phone (#106 review)
    assert "align-items: flex-start" in _rule(".track")


def test_a_picture_fills_its_frame() -> None:
    # the phone slide's <picture> is the frame's flex item: without this its img overflows
    rule = _rule(".shot picture")
    assert "display: contents" in rule


def test_tap_targets_are_44px() -> None:
    rule = _rule(".copy")
    sizes = [int(v) for v in re.findall(r"(?:min-)?(?:height|width):\s*(\d+)px", rule)]
    assert sizes and min(sizes) >= 44, rule
    # 19 dots: 24 px each way at least (WCAG 2.5.8), wrapping to a second row on a phone
    for found in re.findall(r"\.dots button \{([^}]*)\}", _css()):
        sizes = [int(v) for v in re.findall(r"(?:height|width):\s*(\d+)px", found)]
        assert sizes and min(sizes) >= 24, found
    assert "flex-wrap: wrap" in _rule(".dots")


def test_arrow_keys_leave_browser_shortcuts_alone() -> None:
    # Alt+← is "back" on Linux and Windows; the carousel only takes plain arrows
    script = re.search(r"<script>(.*?)</script>", PAGE.read_text(), flags=re.S).group(1)  # type: ignore[union-attr]
    assert "e.altKey" in script and "e.ctrlKey" in script and "e.metaKey" in script


def test_track_takes_the_shown_slides_height() -> None:
    # a flex row is as tall as its tallest item: the script fits it to the tallest caption, so
    # the dots stay put, and to the upright phone slide only while it's shown (#106, #164)
    script = re.search(r"<script>(.*?)</script>", PAGE.read_text(), flags=re.S).group(1)  # type: ignore[union-attr]
    assert "track.style.height" in script and '.classList.contains("tall")' in script
    assert 'addEventListener("load"' in script
    assert "overflow-y: hidden" in _rule(".track")


def test_release_banner() -> None:
    # as on the owner's other pages (#164): hidden until the script finds the release recent
    tags = _page()
    banner = _find(tags, "a", id="release-banner")
    assert banner and "hidden" in banner[0]
    assert banner[0]["href"] == f"{REPO}/releases/tag/v__VERSION__"
    assert banner[0]["data-released"] == "__RELEASED__"
    script = re.search(r"<script>(.*?)</script>", PAGE.read_text(), flags=re.S).group(1)  # type: ignore[union-attr]
    assert "WINDOW_DAYS = 30" in script and "banner.hidden = false" in script


def test_header_is_centered() -> None:
    assert "text-align: center" in _rule("header")
    # one line from tablet width up; a phone may wrap it once (#164)
    assert re.search(r"@media \(min-width: 700px\) \{\s*#tagline \{ white-space: nowrap;", _css())
    # on a phone, two lines: "Your control deck for" / "multi-project agentic development."
    assert '<span class="nowrap">multi-project agentic development.</span>' in PAGE.read_text()
    assert "calc((100vw - 32px) / 19)" in _rule("#tagline")
    # on one line it must shrink with the window, or it scrolls the page sideways at 768 px
    one_line = r"#tagline \{ white-space: nowrap; font-size: min\(1\.9rem, calc\(\(100vw"
    assert re.search(one_line, _css())


def test_video_beside_the_install() -> None:
    # side by side on a wide screen, the video above the install below it (#164)
    text = PAGE.read_text()
    pair = text[text.index('<div class="pair">') : text.index('id="screens"')]
    assert pair.index('id="demo"') < pair.index('id="install"')
    found = re.search(r"@media \(min-width: 1120px\) \{\s*\.pair \{([^}]*)\}", _css())
    assert found and "display: grid" in found.group(1)
    # the video two thirds, the install a third
    assert "grid-template-columns: minmax(0, 2fr) minmax(0, 1fr)" in found.group(1)


def test_tagline_is_not_bold() -> None:
    assert "font-weight: 400" in _rule("#tagline")


def test_install_tabs() -> None:
    # one card, Full and Basic as tabs, Full selected (#164)
    tags = _page()
    assert _find(tags, "div", role="tablist")
    tabs = _find(tags, "button", role="tab")
    assert [a["id"] for a in tabs] == ["tab-full", "tab-basic"]
    assert [a["aria-selected"] for a in tabs] == ["true", "false"]
    panels = _find(tags, "div", role="tabpanel")
    assert [a["aria-labelledby"] for a in panels] == ["tab-full", "tab-basic"]
    assert "hidden" not in panels[0]  # without JS both show; the script hides the other
    text = PAGE.read_text()
    assert ">Basic <" in text and "Lite" not in text
    assert 'html:not(.js) [role="tablist"]' in _css()


def test_tabs_follow_the_arrow_keys() -> None:
    # the ARIA tabs pattern: ←/→ move between tabs, the selected one is the only one in Tab order
    script = re.search(r"<script>(.*?)</script>", PAGE.read_text(), flags=re.S).group(1)  # type: ignore[union-attr]
    assert '"aria-selected"' in script and "tabIndex" in script
    tabs = _find(_page(), "button", role="tab")
    assert [a.get("tabindex") for a in tabs] == [None, "-1"]


def test_footer_names_the_author_and_the_changelog() -> None:
    text = PAGE.read_text()
    footer = text[text.index("<footer") : text.index("</footer>")]
    assert 'Created by <a href="https://brlauuu.dev">brlauuu</a>' in footer
    assert f'href="{REPO}/blob/main/CHANGELOG.md">changelog</a>' in footer
    assert "v__VERSION__" in footer
    assert footer.index("Created by") < footer.index("changelog")
    assert "text-align: center" in _rule("footer")


def test_captions_are_centered() -> None:
    assert "text-align: center" in _rule("figcaption")


def test_slides_are_numbered_in_order() -> None:
    labels = [a["aria-label"] for a in _find(_page(), "li", **{"class": "slide"})]
    assert labels == [f"{i} of {len(SLIDES)}" for i in range(1, len(SLIDES) + 1)]


def test_fast_clicks_count_every_step() -> None:
    # a click during the smooth scroll steps on from where the last click was headed (#164)
    script = re.search(r"<script>(.*?)</script>", PAGE.read_text(), flags=re.S).group(1)  # type: ignore[union-attr]
    assert "go((target ?? current) + 1)" in script and "go((target ?? current) - 1)" in script
    # ←/→ still step it from the keyboard, with no arrows on screen


def _script() -> str:
    return re.search(r"<script>(.*?)</script>", PAGE.read_text(), flags=re.S).group(1)  # type: ignore[union-attr]


def test_a_go_that_does_not_move_leaves_no_target() -> None:
    # #164 review: Safari has no `scrollend`; a go() that doesn't scroll (resize, ← on the first
    # slide, the shown slide's dot) must not leave a target that sends the next click astray
    script = _script()
    assert "target = i === current ? null : i;" in script
    assert "setTimeout(() => { target = null; mark(); }, 150)" in script  # scrolling went idle
    assert (
        'addEventListener("resize", () => { track.scrollLeft = slides[current].offsetLeft;'
        in script
    )


def test_tab_keys_leave_browser_shortcuts_alone() -> None:
    assert _script().count("if (e.altKey || e.ctrlKey || e.metaKey) return;") == 2  # tabs, slides


def test_tagline_fits_a_320px_phone() -> None:
    assert "clamp(.95rem, calc((100vw - 32px) / 19), 1.6rem)" in _rule("#tagline")


def test_alt_text_says_what_the_add_dialog_shows() -> None:
    add = [a for a in _find(_page(), "img") if a.get("src") == "assets/screens/add.webp"][0]
    assert "/home/demo/code/blog" in add["alt"]


def _block(css: str, selector: str) -> str:
    """The declarations of the first rule with exactly this selector, whitespace folded."""
    found = re.search(rf"(?m)^\s*{re.escape(selector)} \{{(.*?)\}}", css, flags=re.S)
    assert found is not None, selector
    return " ".join(found.group(1).split())


def test_the_two_dark_blocks_are_the_same() -> None:
    # #199: one for a device in dark mode, one for the button's choice; CSS can't share them
    css = _css()
    by_device = _block(css, ':root:not([data-theme="light"])')
    assert "@media (prefers-color-scheme: dark) {\n    :root:not(" in css
    assert by_device == _block(css, ':root[data-theme="dark"]')
    assert "--bg: var(--night)" in by_device and "color-scheme: dark" in by_device
    assert "color-scheme: light" in _block(css, ":root")


def test_theme_button_cycles_and_is_remembered() -> None:
    tags = _page()
    button = _find(tags, "button", id="theme")
    assert (
        button and button[0]["data-mode"] == "auto" and button[0]["aria-label"] == "Theme: device"
    )
    assert "html:not(.js) #theme { display: none; }" in _css()  # it does nothing without the script
    script = _script()
    assert 'const THEMES = ["auto", "light", "dark"]' in script
    assert 'localStorage.setItem("cardak-theme", t)' in script
    assert "applyTheme(stored());" in script
    # the wordmark's <picture> follows the device on its own: a picked theme overrides it
    assert 'light: "not all", dark: "all"' in script
    assert 'document.querySelector("header source").media = MEDIA[t]' in script
