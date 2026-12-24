from collections.abc import Callable
from pathlib import Path

import pytest

from cardak.core.config import (
    SPOTS,
    THEMES,
    BackgroundSettings,
    Config,
    ConfigError,
    NotifySettings,
    PmSettings,
    Project,
    ProviderSettings,
    ResourceSettings,
    SummarySettings,
    WebSettings,
    add_project,
    config_dir,
    config_path,
    key_file,
    load,
    remove_provider,
    set_muted,
    set_project_background,
    set_project_position,
    set_project_theme,
    set_provider,
    set_summary_provider,
    set_web_enabled,
    spot_name,
    step_spot,
    summary_ready,
    web_key_path,
    write_resource_defaults,
)

SAMPLE = """\
# my projects
[defaults]
theme = "Tokyo Night"

[[project]]
name  = "webshop"
path  = "~/repos/webshop"
theme = "Catppuccin Mocha"
accent = "#cba6f7"
github = "example/webshop"

[[project]]
name = "api-gw"
path = "/srv/api-gw"
"""


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


def test_missing_file_is_empty_config(tmp_path: Path) -> None:
    assert load(tmp_path / "nope.toml") == Config()


def test_load_sample(tmp_path: Path, home: Path) -> None:
    f = tmp_path / "projects.toml"
    f.write_text(SAMPLE)
    cfg = load(f)
    assert cfg.projects == (
        Project(
            name="webshop",
            path=home / "repos/webshop",
            theme="Catppuccin Mocha",
            accent="#cba6f7",
            github="example/webshop",
        ),
        Project(name="api-gw", path=Path("/srv/api-gw")),
    )
    assert cfg.defaults == {"theme": "Tokyo Night"}


def test_invalid_toml_reports_line(tmp_path: Path) -> None:
    f = tmp_path / "projects.toml"
    f.write_text('[[project]]\nname = "x"\npath = \n')
    with pytest.raises(ConfigError) as exc:
        load(f)
    assert exc.value.line == 3
    assert str(exc.value).startswith("projects.toml line 3: ")


def test_project_without_path_is_an_error(tmp_path: Path) -> None:
    f = tmp_path / "projects.toml"
    f.write_text('[[project]]\nname = "x"\n')
    with pytest.raises(ConfigError, match="project #1 needs a string 'name' and 'path'"):
        load(f)


def test_project_must_be_array_of_tables(tmp_path: Path) -> None:
    f = tmp_path / "projects.toml"
    f.write_text('project = "x"\n')
    with pytest.raises(ConfigError, match=r"\[\[project\]\]"):
        load(f)


def test_defaults_must_be_table(tmp_path: Path) -> None:
    f = tmp_path / "projects.toml"
    f.write_text('defaults = "x"\n')
    with pytest.raises(ConfigError, match=r"\[defaults\]"):
        load(f)


def test_add_project_creates_file_and_dirs(tmp_path: Path, home: Path) -> None:
    f = tmp_path / "cfg" / "cardak" / "projects.toml"
    add_project(f, "cardak", home / "repos" / "cardak")
    assert f.read_text() == '[[project]]\nname = "cardak"\npath = "~/repos/cardak"\n'
    assert load(f).projects == (Project(name="cardak", path=home / "repos/cardak"),)


def test_add_project_keeps_comments_and_layout(tmp_path: Path, home: Path) -> None:
    f = tmp_path / "projects.toml"
    f.write_text(SAMPLE)
    add_project(f, "notes", Path("/opt/notes"))
    text = f.read_text()
    assert text.startswith(SAMPLE)
    assert text.endswith('\n[[project]]\nname = "notes"\npath = "/opt/notes"\n')
    assert [p.name for p in load(f).projects] == ["webshop", "api-gw", "notes"]


def test_add_project_refuses_duplicate(tmp_path: Path, home: Path) -> None:
    f = tmp_path / "projects.toml"
    f.write_text(SAMPLE)
    with pytest.raises(ConfigError, match="already configured"):
        add_project(f, "again", home / "repos" / "webshop")


def test_add_project_refuses_broken_file_and_leaves_it(tmp_path: Path) -> None:
    f = tmp_path / "projects.toml"
    f.write_text("this is = = not toml\n")
    with pytest.raises(ConfigError):
        add_project(f, "x", Path("/x"))
    assert f.read_text() == "this is = = not toml\n"
    assert [p.name for p in tmp_path.iterdir()] == ["projects.toml"]


def test_config_path_precedence(tmp_path: Path) -> None:
    assert config_path("/a/b.toml", env={"CARDAK_CONFIG": "/c.toml"}) == Path("/a/b.toml")
    assert config_path(None, env={"CARDAK_CONFIG": "/c.toml"}) == Path("/c.toml")
    assert config_path(None, env={"XDG_CONFIG_HOME": "/xdg"}) == Path("/xdg/cardak/projects.toml")
    assert (
        config_path(None, env={"HOME": str(tmp_path)}) == tmp_path / ".config/cardak/projects.toml"
    )


def test_unreadable_or_undecodable_file_is_a_config_error(tmp_path: Path) -> None:
    f = tmp_path / "projects.toml"
    f.write_bytes(b"\xff\xfe not utf-8")
    with pytest.raises(ConfigError):
        load(f)
    with pytest.raises(ConfigError):
        load(tmp_path)  # a directory


def test_add_project_write_failure_is_a_config_error(tmp_path: Path) -> None:
    d = tmp_path / "ro"
    d.mkdir()
    d.chmod(0o500)
    try:
        with pytest.raises(ConfigError):
            add_project(d / "projects.toml", "x", Path("/x"))
    finally:
        d.chmod(0o700)


def test_add_project_refuses_when_result_would_not_parse(tmp_path: Path) -> None:
    f = tmp_path / "projects.toml"
    inline = 'project = [{ name = "a", path = "/a" }]\n'
    f.write_text(inline)
    assert [p.name for p in load(f).projects] == ["a"]
    with pytest.raises(ConfigError, match="add it by hand"):
        add_project(f, "b", Path("/b"))
    assert f.read_text() == inline


def test_add_project_keeps_symlink_and_mode(tmp_path: Path) -> None:
    dotfiles = tmp_path / "dotfiles"
    dotfiles.mkdir()
    target = dotfiles / "projects.toml"
    target.write_text(SAMPLE)
    target.chmod(0o644)
    link = tmp_path / "projects.toml"
    link.symlink_to(target)
    add_project(link, "notes", Path("/opt/notes"))
    assert link.is_symlink()
    assert target.read_text().endswith('path = "/opt/notes"\n')
    assert target.stat().st_mode & 0o777 == 0o644


def test_new_config_file_is_world_readable(tmp_path: Path) -> None:
    f = tmp_path / "projects.toml"
    add_project(f, "x", Path("/x"))
    assert f.stat().st_mode & 0o777 == 0o644


def test_tint_is_loaded(tmp_path: Path) -> None:
    f = tmp_path / "projects.toml"
    f.write_text('[[project]]\nname = "a"\npath = "/a"\ntint = "#102030"\n')
    assert load(f).projects[0].tint == "#102030"


def test_config_dir(tmp_path: Path) -> None:
    assert config_dir({"XDG_CONFIG_HOME": "/xdg"}) == Path("/xdg/cardak")
    assert config_dir({"HOME": str(tmp_path)}) == tmp_path / ".config/cardak"


def test_add_project_with_theme(tmp_path: Path, home: Path) -> None:
    f = tmp_path / "projects.toml"
    add_project(f, "notes", Path("/opt/notes"), theme="Nord")
    assert f.read_text() == '[[project]]\nname = "notes"\npath = "/opt/notes"\ntheme = "Nord"\n'


def test_set_project_theme_keeps_comments_and_layout(tmp_path: Path, home: Path) -> None:
    f = tmp_path / "projects.toml"
    f.write_text(SAMPLE.replace('theme = "Catppuccin Mocha"', 'theme = "Catppuccin Mocha"  # mine'))
    set_project_theme(f, home / "repos" / "webshop", "Tokyo Night")
    assert f.read_text() == SAMPLE.replace(
        'theme = "Catppuccin Mocha"', 'theme = "Tokyo Night"  # mine'
    )


def test_set_project_theme_inserts_when_absent(tmp_path: Path, home: Path) -> None:
    f = tmp_path / "projects.toml"
    f.write_text(SAMPLE)
    set_project_theme(f, Path("/srv/api-gw"), "Nord")
    text = f.read_text()
    assert text.startswith("# my projects\n")
    assert [(p.name, p.theme) for p in load(f).projects] == [
        ("webshop", "Catppuccin Mocha"),
        ("api-gw", "Nord"),
    ]


def test_set_project_theme_unknown_project(tmp_path: Path, home: Path) -> None:
    f = tmp_path / "projects.toml"
    f.write_text(SAMPLE)
    with pytest.raises(ConfigError, match="not a configured project"):
        set_project_theme(f, Path("/nope"), "Nord")
    assert f.read_text() == SAMPLE


def test_set_project_theme_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not a configured project"):
        set_project_theme(tmp_path / "projects.toml", Path("/a"), "Nord")


def test_set_project_theme_refuses_inline_projects(tmp_path: Path) -> None:
    f = tmp_path / "projects.toml"
    inline = 'project = [{ name = "a", path = "/a" }]\n'
    f.write_text(inline)
    with pytest.raises(ConfigError, match="edit it by hand"):
        set_project_theme(f, Path("/a"), "Nord")
    assert f.read_text() == inline


def test_set_project_theme_refuses_broken_file(tmp_path: Path) -> None:
    f = tmp_path / "projects.toml"
    f.write_text("this is = = not toml\n")
    with pytest.raises(ConfigError):
        set_project_theme(f, Path("/a"), "Nord")
    assert f.read_text() == "this is = = not toml\n"


def test_set_project_theme_keeps_symlink_and_mode(tmp_path: Path, home: Path) -> None:
    target = tmp_path / "dotfiles.toml"
    target.write_text(SAMPLE)
    target.chmod(0o640)
    link = tmp_path / "projects.toml"
    link.symlink_to(target)
    set_project_theme(link, Path("/srv/api-gw"), "Nord")
    assert link.is_symlink()
    assert target.stat().st_mode & 0o777 == 0o640
    assert load(link).projects[1].theme == "Nord"


def test_set_project_theme_inserts_before_the_next_sections_comment(tmp_path: Path) -> None:
    f = tmp_path / "projects.toml"
    before = (
        '[[project]]\nname = "a"\npath = "/a"\n\n'
        '# --- section b ---\n[[project]]\nname = "b"\npath = "/b"\n'
    )
    f.write_text(before)
    set_project_theme(f, Path("/a"), "Nord")
    assert f.read_text() == (
        '[[project]]\nname = "a"\npath = "/a"\ntheme = "Nord"\n\n'
        '# --- section b ---\n[[project]]\nname = "b"\npath = "/b"\n'
    )


def test_notify_defaults(tmp_path: Path) -> None:
    f = tmp_path / "p.toml"
    f.write_text(SAMPLE)
    assert load(f).notify == NotifySettings(desktop=True, sound="random", sounds_dir=None)


def test_notify_parsed(tmp_path: Path, home: Path) -> None:
    f = tmp_path / "p.toml"
    f.write_text('[notify]\ndesktop = false\nsound = "bell"\nsounds_dir = "~/sounds"\n')
    assert load(f).notify == NotifySettings(False, "bell", home / "sounds")


@pytest.mark.parametrize(
    "text",
    [
        '[notify]\ndesktop = "yes"\n',
        "notify = 3\n",
        "[notify]\nsound = 1\n",
        "[notify]\nsounds_dir = []\n",
        "[notify]\nmemory_sound = 2\n",
    ],
)
def test_notify_bad_types(tmp_path: Path, text: str) -> None:
    f = tmp_path / "p.toml"
    f.write_text(text)
    with pytest.raises(ConfigError, match=r"notify"):
        load(f)


def _summary_cfg(tmp_path: Path, body: str) -> Config:
    f = tmp_path / "p.toml"
    f.write_text(body)
    return load(f)


def test_summary_defaults(tmp_path: Path) -> None:
    cfg = _summary_cfg(tmp_path, "")
    assert cfg.summary == SummarySettings(monthly_limit_usd=5.0)
    assert cfg.summary.enabled


def test_summary_limit_zero_disables(tmp_path: Path) -> None:
    assert not _summary_cfg(tmp_path, "[summary]\nmonthly_limit_usd = 0\n").summary.enabled


def test_summary_limit_accepts_int_and_float(tmp_path: Path) -> None:
    assert (
        _summary_cfg(tmp_path, "[summary]\nmonthly_limit_usd = 2\n").summary.monthly_limit_usd
        == 2.0
    )
    assert (
        _summary_cfg(tmp_path, "[summary]\nmonthly_limit_usd = 0.5\n").summary.monthly_limit_usd
        == 0.5
    )


@pytest.mark.parametrize(
    "body",
    [
        "[summary]\nmonthly_limit_usd = -1\n",
        '[summary]\nmonthly_limit_usd = "5"\n',
        "[summary]\nmonthly_limit_usd = true\n",
        "summary = 3\n",
    ],
)
def test_summary_rejects_bad_values(tmp_path: Path, body: str) -> None:
    with pytest.raises(ConfigError, match=r"\[summary\]"):
        _summary_cfg(tmp_path, body)


def test_key_file() -> None:
    assert key_file(config_dir({"XDG_CONFIG_HOME": "/x"}), "anthropic") == Path(
        "/x/cardak/anthropic_key"
    )
    assert key_file(Path("/k"), "fireworks") == Path("/k/fireworks_key")


def test_summary_defaults_to_anthropic(tmp_path: Path) -> None:
    cfg = _summary_cfg(tmp_path, "[summary]\nmonthly_limit_usd = 3\n")
    assert cfg.summary.provider == "anthropic" and cfg.summary.error is None
    assert cfg.summary.active == ProviderSettings()


def test_summary_provider_tables(tmp_path: Path) -> None:
    body = '[summary]\nprovider = "ollama"\n[summary.ollama]\nmodel = "m"\n'
    cfg = _summary_cfg(tmp_path, body)
    assert cfg.summary.active == ProviderSettings(url="http://127.0.0.1:11434", model="m")
    assert cfg.summary.enabled


def test_summary_fireworks_url_is_fixed(tmp_path: Path) -> None:
    body = '[summary]\nprovider = "fireworks"\n[summary.fireworks]\nmodel = "f"\nurl = "x"\n'
    active = _summary_cfg(tmp_path, body).summary.active
    assert active == ProviderSettings(url="https://api.fireworks.ai/inference/v1", model="f")


@pytest.mark.parametrize(
    "text",
    [
        '[summary]\nprovider = ["ollama", "codex"]\n',
        '[summary]\nprovider = "gpt"\n',
        '[summary]\nprovider = "fireworks"\n',
        '[summary]\nprovider = "openai"\n[summary.openai]\nmodel = "m"\n',
        '[summary]\nprovider = "ollama"\n[summary.ollama]\nurl = "u"\n',
        "[summary.ollama]\nmodel = 3\n",
        '[summary]\nollama = "x"\n',
    ],
)
def test_bad_provider_keeps_projects(tmp_path: Path, text: str) -> None:
    cfg = _summary_cfg(tmp_path, '[[project]]\nname = "webshop"\npath = "/w"\n' + text)
    assert cfg.projects[0].name == "webshop"
    assert cfg.summary.error and not cfg.summary.enabled


def test_set_provider_keeps_comments(tmp_path: Path) -> None:
    path = tmp_path / "p.toml"
    path.write_text("# mine\n[summary] # cap\nmonthly_limit_usd = 2\n")
    set_provider(path, "ollama", None, "gemma4:e4b")
    set_summary_provider(path, "ollama", tmp_path)
    text = path.read_text()
    assert "# mine" in text and "# cap" in text
    cfg = load(path)
    assert cfg.summary.provider == "ollama" and cfg.summary.monthly_limit_usd == 2.0
    assert cfg.summary.active.model == "gemma4:e4b"


def test_set_provider_on_empty_file_and_replace(tmp_path: Path) -> None:
    path = tmp_path / "p.toml"
    set_provider(path, "openai", "http://127.0.0.1:8080/v1", "a")
    set_provider(path, "openai", "http://127.0.0.1:8080/v1", "b")
    assert load(path).summary.providers["openai"].model == "b"


def test_set_summary_provider_refuses_unset(tmp_path: Path) -> None:
    path = tmp_path / "p.toml"
    path.write_text("# mine\n")
    keys = tmp_path / "cfg"
    with pytest.raises(ConfigError, match="codex"):
        set_summary_provider(path, "codex", keys)
    with pytest.raises(ConfigError, match="anthropic"):
        set_summary_provider(path, "anthropic", keys)  # no key file
    with pytest.raises(ConfigError, match="nope"):
        set_summary_provider(path, "nope", keys)
    assert path.read_text() == "# mine\n"
    keys.mkdir()
    (keys / "anthropic_key").write_text("k")
    set_summary_provider(path, "anthropic", keys)
    assert load(path).summary.provider == "anthropic"


def test_remove_provider(tmp_path: Path) -> None:
    path = tmp_path / "p.toml"
    set_provider(path, "codex", None, None)
    set_provider(path, "ollama", None, "m")
    set_summary_provider(path, "codex", tmp_path)
    with pytest.raises(ConfigError, match="in use"):
        remove_provider(path, "codex")
    remove_provider(path, "ollama")
    remove_provider(path, "ollama")  # already gone: nothing to do
    assert set(load(path).summary.providers) == {"codex"}


def test_summary_ready(tmp_path: Path) -> None:
    keys = tmp_path / "cfg"

    def ready(body: str) -> bool:
        return summary_ready(_summary_cfg(tmp_path, body).summary, keys)

    assert not ready("")  # anthropic, no key
    assert ready('[summary]\nprovider = "ollama"\n[summary.ollama]\nmodel = "m"\n')
    assert ready('[summary]\nprovider = "codex"\n[summary.codex]\n')
    fw = '[summary]\nprovider = "fireworks"\n[summary.fireworks]\nmodel = "m"\n'
    assert not ready(fw)
    oa = '[summary]\nprovider = "openai"\n[summary.openai]\nurl = "u"\nmodel = "m"\n'
    assert ready(oa)
    keys.mkdir()
    (keys / "fireworks_key").write_text("k")
    assert ready(fw)
    assert not ready(fw.replace("[summary]\n", "[summary]\nmonthly_limit_usd = 0\n"))
    assert not ready('[summary]\nprovider = "gpt"\n')


def test_summary_ready_needs_the_anthropic_extra(
    tmp_path: Path, block_extra: Callable[[str], None]
) -> None:
    keys = tmp_path / "cfg"
    keys.mkdir()
    (keys / "anthropic_key").write_text("k")
    anthropic = _summary_cfg(tmp_path, "").summary
    assert summary_ready(anthropic, keys)
    block_extra("anthropic")
    assert not summary_ready(anthropic, keys)  # the hook spawns no summarize that would fail
    ollama = '[summary]\nprovider = "ollama"\n[summary.ollama]\nmodel = "m"\n'
    assert summary_ready(_summary_cfg(tmp_path, ollama).summary, keys)


def test_resources_default_to_derived(tmp_path: Path) -> None:
    assert _summary_cfg(tmp_path, "").resources == ResourceSettings()


def test_resources_section_parsed(tmp_path: Path) -> None:
    cfg = _summary_cfg(tmp_path, "[resources]\npane_ram_gb = 10.5\nsustain_s = 60\n")
    assert cfg.resources == ResourceSettings(pane_ram_gb=10.5, sustain_s=60.0)


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ("[resources]\npane_ram_gb = -1\n", r"\[resources\] pane_ram_gb must be a number > 0"),
        ("[resources]\npane_ram_gb = 0\n", r"\[resources\] pane_ram_gb must be a number > 0"),
        ("[resources]\npane_ram_gb = true\n", r"\[resources\] pane_ram_gb must be a number > 0"),
        ('[resources]\nsustain_s = "1"\n', r"\[resources\] sustain_s must be a number > 0"),
        (
            "[resources]\nmachine_cpu_pct = 150\n",
            r"\[resources\] machine_cpu_pct must be a number > 0 and ≤ 100",
        ),
        ("resources = 3\n", r"\[resources\] must be a table"),
    ],
)
def test_resources_rejects_bad_values(tmp_path: Path, body: str, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        _summary_cfg(tmp_path, body)


RESOURCE_ENTRIES = [
    ("ram_warn_available_gb", 4.8, "15% of 32 GB"),
    ("pane_ram_gb", 8.0, "25% of 32 GB"),
    ("pane_cpu_pct", 800.0, "half of 16 cores"),
    ("growth_gb_per_min", 1.0, ""),
]
MINE = """\
# my projects
[[project]]
name = "webshop"
path = "/r/webshop"

[resources]
pane_ram_gb = 4 # mine
"""


def test_write_resource_defaults_adds_missing_keys_only(tmp_path: Path) -> None:
    f = tmp_path / "p.toml"
    f.write_text(MINE)
    written = write_resource_defaults(f, RESOURCE_ENTRIES)
    assert written == ["ram_warn_available_gb", "pane_cpu_pct", "growth_gb_per_min"]
    text = f.read_text()
    assert text.startswith(MINE.rstrip("\n"))  # the user's text is untouched
    assert "pane_ram_gb = 4 # mine" in text
    assert "ram_warn_available_gb = 4.8 # 15% of 32 GB" in text
    assert "pane_cpu_pct = 800.0 # half of 16 cores" in text  # every setting is a float (#108)
    assert "growth_gb_per_min = 1.0\n" in text
    cfg = load(f)
    assert cfg.resources.pane_ram_gb == 4.0 and cfg.resources.ram_warn_available_gb == 4.8
    assert [p.name for p in cfg.projects] == ["webshop"]


def test_write_resource_defaults_writes_whole_numbers_as_floats(tmp_path: Path) -> None:
    f = tmp_path / "p.toml"
    write_resource_defaults(f, [("pane_ram_gb", 8.0, "25% of 32 GB"), ("sustain_s", 120.0, "")])
    text = f.read_text()
    assert "pane_ram_gb = 8.0 # 25% of 32 GB" in text and "sustain_s = 120.0\n" in text


def test_write_resource_defaults_refresh_overwrites(tmp_path: Path) -> None:
    f = tmp_path / "p.toml"
    f.write_text(MINE)
    write_resource_defaults(f, RESOURCE_ENTRIES, refresh=True)
    assert load(f).resources.pane_ram_gb == 8.0
    assert f.read_text().startswith("# my projects\n[[project]]")


def test_write_resource_defaults_creates_file_and_table(tmp_path: Path) -> None:
    f = tmp_path / "new" / "p.toml"
    assert write_resource_defaults(f, RESOURCE_ENTRIES) == [k for k, _, _ in RESOURCE_ENTRIES]
    assert load(f).resources.pane_cpu_pct == 800.0
    assert f.read_text().startswith("[resources]\n")


def test_write_resource_defaults_after_projects_only(tmp_path: Path) -> None:
    f = tmp_path / "p.toml"
    f.write_text('[[project]]\nname = "webshop"\npath = "/r/webshop"\n')
    write_resource_defaults(f, RESOURCE_ENTRIES)
    cfg = load(f)
    assert [p.name for p in cfg.projects] == ["webshop"] and cfg.resources.pane_ram_gb == 8.0


def test_write_resource_defaults_twice_writes_nothing(tmp_path: Path) -> None:
    f = tmp_path / "p.toml"
    write_resource_defaults(f, RESOURCE_ENTRIES)
    before = f.stat().st_mtime_ns
    assert write_resource_defaults(f, RESOURCE_ENTRIES) == []
    assert f.stat().st_mtime_ns == before


def test_write_resource_defaults_refuses_a_broken_file(tmp_path: Path) -> None:
    f = tmp_path / "p.toml"
    f.write_text("[[project]]\nname = \n")
    with pytest.raises(ConfigError):
        write_resource_defaults(f, RESOURCE_ENTRIES)


def test_web_defaults(tmp_path: Path) -> None:
    p = tmp_path / "projects.toml"
    p.write_text(SAMPLE)
    assert load(p).web == WebSettings()
    assert WebSettings() == WebSettings(enabled=False, port=8765, host="0.0.0.0")


def test_web_section_parsed(tmp_path: Path) -> None:
    p = tmp_path / "projects.toml"
    p.write_text('[web]\nenabled = true\nport = 9000\nhost = "192.168.1.5"\n')
    assert load(p).web == WebSettings(True, 9000, "192.168.1.5")


@pytest.mark.parametrize(
    "body", ['enabled = "yes"', "port = 0", "port = 70000", "port = true", "host = 5"]
)
def test_web_bad_values_raise(tmp_path: Path, body: str) -> None:
    p = tmp_path / "projects.toml"
    p.write_text(f"[web]\n{body}\n")
    with pytest.raises(ConfigError, match=r"\[web\]"):
        load(p)


def test_set_web_enabled_keeps_comments(tmp_path: Path) -> None:
    p = tmp_path / "projects.toml"
    p.write_text(SAMPLE)
    set_web_enabled(p, True)
    assert "# my projects" in p.read_text()
    assert load(p).web.enabled
    assert len(load(p).projects) == 2
    set_web_enabled(p, False)
    assert not load(p).web.enabled
    assert "# my projects" in p.read_text()


def test_web_key_path(tmp_path: Path) -> None:
    assert web_key_path({"XDG_CONFIG_HOME": str(tmp_path)}) == tmp_path / "cardak" / "web_key"


def test_theme_keys_parsed(tmp_path: Path) -> None:
    f = tmp_path / "p.toml"
    f.write_text('[notify]\nwaiting_sound = "peon/A"\nmemory_sound = "off"\nother_sound = "bell"\n')
    n = load(f).notify
    assert [n.theme_sound(t) for t in THEMES] == ["peon/A", "off", "bell"]
    assert n.theme_key("waiting") == "waiting_sound"
    assert n.theme_key("memory") == "memory_sound"


def test_theme_defaults() -> None:
    n = NotifySettings()
    assert [n.theme_sound(t) for t in THEMES] == ["random"] * 3
    assert n.theme_key("waiting") == "sound"


def test_legacy_sound_means_waiting() -> None:
    n = NotifySettings(sound="bell")
    assert [n.theme_sound(t) for t in THEMES] == ["bell", "random", "random"]


def test_legacy_off_silences_all() -> None:
    n = NotifySettings(sound="off")
    assert [n.theme_sound(t) for t in THEMES] == ["off"] * 3


def test_legacy_off_with_one_theme_key() -> None:
    n = NotifySettings(sound="off", memory_sound="peon/X")
    assert [n.theme_sound(t) for t in THEMES] == ["off", "peon/X", "random"]


def test_bad_provider_keeps_the_valid_tables(tmp_path: Path) -> None:
    body = (
        '[summary]\nprovider = "nope"\n'
        '[summary.ollama]\nmodel = "m"\n[summary.openai]\nmodel = "x"\n'
    )
    summary = _summary_cfg(tmp_path, body).summary
    assert summary.error and not summary.enabled
    assert set(summary.providers) == {"ollama"}  # openai has no url: left out, ollama still usable
    path = tmp_path / "p.toml"
    set_summary_provider(path, "ollama", tmp_path)
    assert load(path).summary.provider == "ollama"


def test_dotted_summary_keys_are_refused_not_crashed(tmp_path: Path) -> None:
    path = tmp_path / "p.toml"
    path.write_text("summary.monthly_limit_usd = 3\n\n[summary.codex]\n")
    with pytest.raises(ConfigError, match="by hand"):  # tomlkit hands back a plain dict here
        set_summary_provider(path, "codex", tmp_path)


def _cfg(tmp_path: Path, text: str) -> Path:
    f = tmp_path / "projects.toml"
    f.write_text(text)
    return f


def test_background_defaults(tmp_path: Path, home: Path) -> None:
    cfg = load(_cfg(tmp_path, SAMPLE))
    assert cfg.background == BackgroundSettings(True, 0.06)
    assert all(p.background for p in cfg.projects)


def test_project_background_off(tmp_path: Path) -> None:
    cfg = load(_cfg(tmp_path, '[[project]]\nname = "a"\npath = "/a"\nbackground = false\n'))
    assert cfg.projects[0].background is False


def test_background_table(tmp_path: Path) -> None:
    cfg = load(_cfg(tmp_path, "[background]\nenabled = false\nopacity = 0.1\n"))
    assert cfg.background == BackgroundSettings(False, 0.1)


@pytest.mark.parametrize(
    "body", ["opacity = 0", "opacity = 1.5", "opacity = 'x'", "opacity = true", "enabled = 'no'"]
)
def test_bad_background_table(tmp_path: Path, body: str) -> None:
    with pytest.raises(ConfigError, match="background"):
        load(_cfg(tmp_path, f"[background]\n{body}\n"))


def test_bad_project_background(tmp_path: Path) -> None:
    text = '[[project]]\nname = "a"\npath = "/a"\nbackground = "no"\n'
    with pytest.raises(ConfigError, match="project #1"):
        load(_cfg(tmp_path, text))


def test_background_position_global_and_per_project(tmp_path: Path) -> None:
    text = (
        "[background]\nposition = [2, 1]\n"
        '[[project]]\nname = "a"\npath = "/a"\nbackground_position = [10, 4]\n'
        '[[project]]\nname = "b"\npath = "/b"\n'
    )
    cfg = load(_cfg(tmp_path, text))
    assert cfg.background.position == (2, 1)
    assert [p.background_position for p in cfg.projects] == [(10, 4), None]


def test_background_position_defaults_to_none(tmp_path: Path) -> None:
    cfg = load(_cfg(tmp_path, '[[project]]\nname = "a"\npath = "/a"\n'))
    assert cfg.background.position is None and cfg.projects[0].background_position is None


def test_background_position_takes_names_and_numbers(tmp_path: Path) -> None:
    text = (
        '[background]\nposition = ["center", "bottom"]\n'
        '[[project]]\nname = "a"\npath = "/a"\nbackground_position = ["left", 2]\n'
        '[[project]]\nname = "b"\npath = "/b"\nbackground_position = [3, "center"]\n'
        '[[project]]\nname = "c"\npath = "/c"\nbackground_position = ["right", "top"]\n'
    )
    cfg = load(_cfg(tmp_path, text))
    assert cfg.background.position == ("center", "bottom")
    assert [p.background_position for p in cfg.projects] == [
        ("left", 2),
        (3, "center"),
        ("right", "top"),
    ]


BAD_POSITIONS = [
    "[1]",
    "[1, 2, 3]",
    "[-1, 0]",
    '["a", 1]',
    "[1.5, 2]",
    "[true, 1]",
    '"2,1"',
    '["top", 1]',  # a row's name in the columns
    '[1, "left"]',  # a column's name in the rows
    '["Left", 1]',
    '["middle", 1]',
]


def test_a_bad_position_names_the_choices(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as e:
        load(_cfg(tmp_path, '[background]\nposition = ["top", 1]\n'))
    assert (
        '[background] position must be [columns, rows]: columns "left", "center", "right" or a'
        ' whole number ≥ 0 counted from the right; rows "top", "center", "bottom" or a whole'
        " number ≥ 0 counted from the top"
    ) in str(e.value)


@pytest.mark.parametrize("value", BAD_POSITIONS)
def test_bad_background_position(tmp_path: Path, value: str) -> None:
    with pytest.raises(ConfigError, match=r"\[background\] position"):
        load(_cfg(tmp_path, f"[background]\nposition = {value}\n"))


@pytest.mark.parametrize("value", BAD_POSITIONS)
def test_bad_project_background_position(tmp_path: Path, value: str) -> None:
    text = f'[[project]]\nname = "a"\npath = "/a"\nbackground_position = {value}\n'
    with pytest.raises(ConfigError, match="project #1: 'background_position'"):
        load(_cfg(tmp_path, text))


def test_pm_issue_command_defaults_to_the_skill(tmp_path: Path) -> None:
    assert load(_cfg(tmp_path, "")).pm == PmSettings("/issue-to-pr {number}")


def test_pm_issue_command(tmp_path: Path) -> None:
    cfg = load(_cfg(tmp_path, '[pm]\nissue_command = "/work-on {number}"\n'))
    assert cfg.pm.issue_command == "/work-on {number}"


@pytest.mark.parametrize(
    "body", ['issue_command = "/work-on"', "issue_command = 3", 'issue_command = ""']
)
def test_bad_pm_issue_command(tmp_path: Path, body: str) -> None:
    with pytest.raises(ConfigError, match=r"\[pm\] issue_command"):
        load(_cfg(tmp_path, f"[pm]\n{body}\n"))


def test_pm_must_be_a_table(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match=r"\[pm\] must be a table"):
        load(_cfg(tmp_path, 'pm = "x"\n'))


def test_set_project_background_off_then_on_keeps_comments(tmp_path: Path, home: Path) -> None:
    f = _cfg(tmp_path, SAMPLE)
    set_project_background(f, home / "repos/webshop", False)
    text = f.read_text()
    assert "background = false" in text and "# my projects" in text
    assert load(f).projects[0].background is False
    set_project_background(f, home / "repos/webshop", True)
    assert f.read_text() == SAMPLE


def test_set_project_background_unknown_project(tmp_path: Path, home: Path) -> None:
    with pytest.raises(ConfigError, match="not a configured project"):
        set_project_background(_cfg(tmp_path, SAMPLE), home / "nope", False)


def test_add_project_with_background_off(tmp_path: Path, home: Path) -> None:
    f = tmp_path / "projects.toml"
    add_project(f, "x", home / "x", background=False)
    assert "background = false" in f.read_text()
    assert load(f).projects[0].background is False


def test_set_project_position_writes_replaces_and_removes(tmp_path: Path, home: Path) -> None:
    # #175: the picker's ctrl+l; None hands the project back to the default
    f = _cfg(tmp_path, SAMPLE)
    set_project_position(f, home / "repos/webshop", ("left", "top"))
    text = f.read_text()
    assert 'background_position = ["left", "top"]' in text and "# my projects" in text
    assert load(f).projects[0].background_position == ("left", "top")
    set_project_position(f, home / "repos/webshop", ("center", "bottom"))
    assert load(f).projects[0].background_position == ("center", "bottom")
    set_project_position(f, home / "repos/webshop", None)
    assert f.read_text() == SAMPLE


def test_set_project_position_unknown_project(tmp_path: Path, home: Path) -> None:
    with pytest.raises(ConfigError, match="not a configured project"):
        set_project_position(_cfg(tmp_path, SAMPLE), home / "nope", ("left", "top"))


def test_add_project_with_a_position(tmp_path: Path, home: Path) -> None:
    f = tmp_path / "projects.toml"
    add_project(f, "x", home / "x", position=("right", "top"))
    assert load(f).projects[0].background_position == ("right", "top")


def test_spots_are_the_nine_named_positions_in_reading_order() -> None:
    assert len(SPOTS) == 9 and SPOTS[0] == ("left", "top") and SPOTS[-1] == ("right", "bottom")
    assert [spot_name(s) for s in SPOTS[:3]] == ["top left", "top center", "top right"]
    assert spot_name(("center", "center")) == "center"
    assert spot_name(("left", "center")) == "center left"


def test_spot_name_words_numbers() -> None:
    assert spot_name((3, "top")) == "top, 3 cells from the right"
    assert spot_name(("left", 2)) == "left, 2 cells down"
    assert spot_name((1, 0)) == "1 cell from the right, 0 cells down"


def test_empty_sound_keys_are_unset(tmp_path: Path) -> None:
    # #116: "" was a sound named "" for memory and other, and unset for waiting
    f = tmp_path / "p.toml"
    f.write_text(
        '[notify]\nsound = "off"\nwaiting_sound = ""\nmemory_sound = ""\nother_sound = ""\n'
    )
    n = load(f).notify
    assert (n.waiting_sound, n.memory_sound, n.other_sound) == (None, None, None)
    assert [n.theme_sound(t) for t in ("waiting", "memory", "other")] == ["off", "off", "off"]
    f.write_text('[notify]\nsound = ""\n')
    assert load(f).notify.sound == "random"


NEXT = '\n# --- my projects below\n[[project]]\nname = "a"\npath = "/r/a"\n'


def _intro_stays(text: str) -> None:
    """The comment introducing [[project]] is still right above it (#119)."""
    assert "# --- my projects below\n[[project]]" in text, text


def test_adding_a_provider_keeps_the_next_tables_comment(tmp_path: Path) -> None:
    path = tmp_path / "p.toml"
    path.write_text('[summary]\nprovider = "anthropic"\n' + NEXT)
    set_provider(path, "ollama", "http://x", "m")
    _intro_stays(path.read_text())
    set_provider(path, "codex", None, "c")  # after a subtable this time
    text = path.read_text()
    _intro_stays(text)
    assert text.index("[summary.ollama]") < text.index("[summary.codex]") < text.index("# ---")
    assert load(path).summary.providers["codex"].model == "c"


def test_replacing_or_removing_a_provider_keeps_the_next_tables_comment(tmp_path: Path) -> None:
    path = tmp_path / "p.toml"
    path.write_text('[summary]\nprovider = "anthropic"\n\n[summary.ollama]\nmodel = "m"\n' + NEXT)
    set_provider(path, "ollama", "http://y", "m")
    _intro_stays(path.read_text())
    remove_provider(path, "ollama")
    text = path.read_text()
    _intro_stays(text)
    assert "ollama" not in text and load(path).projects[0].name == "a"
    assert "\n\n\n" not in text


def test_removing_a_middle_provider_keeps_the_comment_on_the_next_one(tmp_path: Path) -> None:
    path = tmp_path / "p.toml"
    path.write_text(
        '[summary]\nprovider = "anthropic"\n\n[summary.ollama]\nmodel = "m"\n'
        '\n# the other one\n[summary.codex]\nmodel = "o"\n' + NEXT
    )
    remove_provider(path, "ollama")
    text = path.read_text()
    assert 'provider = "anthropic"\n\n# the other one\n[summary.codex]' in text, text
    _intro_stays(text)
    assert set(load(path).summary.providers) == {"codex"}


def test_set_project_theme_none_removes_the_key_and_keeps_comments(tmp_path: Path) -> None:
    # #182: the picker's "none" row
    f = tmp_path / "projects.toml"
    f.write_text(
        '# mine\n[[project]]\nname = "web"\npath = "/r/web"\ntheme = "Nord"  # dark\n\n'
        "# next\n[notify]\ndesktop = false\n"
    )
    set_project_theme(f, Path("/r/web"), None)
    text = f.read_text()
    assert "theme" not in text and "# mine" in text and "# next\n[notify]" in text
    assert load(f).projects[0].theme is None
    set_project_theme(f, Path("/r/web"), None)  # already none: still fine
    assert f.read_text() == text


def test_step_spot_moves_and_stops_at_the_edges() -> None:
    assert step_spot(("center", "center"), 1, 0) == ("right", "center")
    assert step_spot(("center", "center"), 0, -1) == ("center", "top")
    assert step_spot(("right", "bottom"), 1, 1) == ("right", "bottom")
    assert step_spot(("left", "top"), -1, -1) == ("left", "top")
    assert step_spot((3, 1), -1, 0) == ("right", "bottom")  # custom: starts at bottom right


def test_muted_parsed(tmp_path: Path) -> None:
    f = tmp_path / "p.toml"
    f.write_text("[notify]\nmuted = true\n")
    assert load(f).notify.muted
    assert not NotifySettings().muted


def test_muted_must_be_a_boolean(tmp_path: Path) -> None:
    f = tmp_path / "p.toml"
    f.write_text('[notify]\nmuted = "yes"\n')
    with pytest.raises(ConfigError, match="muted must be true or false"):
        load(f)


def test_set_muted_keeps_the_file(tmp_path: Path) -> None:
    # #195: the theme keys and the comments are what unmuting gives back
    p = tmp_path / "projects.toml"
    before = (
        '# top\n[notify]\nwaiting_sound = "peon/A"  # mine\nmemory_sound = "off"\n\n'
        '# the projects\n[[project]]\nname = "a"\npath = "/srv/a"\n'
    )
    p.write_text(before)
    set_muted(p, True)
    assert load(p).notify.muted
    assert load(p).notify.theme_sound("waiting") == "peon/A"
    assert "muted = true\n\n# the projects\n[[project]]" in p.read_text()
    set_muted(p, False)
    assert p.read_text() == before


def test_mute_adds_the_table(tmp_path: Path) -> None:
    p = tmp_path / "projects.toml"
    p.write_text(SAMPLE)
    set_muted(p, True)
    assert load(p).notify.muted
    assert len(load(p).projects) == 2
    assert "# my projects" in p.read_text()


def test_unmute_without_the_key_writes_nothing(tmp_path: Path) -> None:
    p = tmp_path / "projects.toml"
    p.write_text(SAMPLE)
    stamp = p.stat().st_mtime_ns
    set_muted(p, False)
    assert p.read_text() == SAMPLE
    assert p.stat().st_mtime_ns == stamp


def test_unmute_takes_out_the_table_a_mute_added(tmp_path: Path) -> None:
    p = tmp_path / "projects.toml"
    p.write_text(SAMPLE)
    set_muted(p, True)
    set_muted(p, False)
    assert p.read_text() == SAMPLE


@pytest.mark.parametrize(
    ("notify", "how"),
    [
        ('notify.sound = "off"\n', "dotted keys"),
        ('notify = { sound = "off" }\n', "an inline table"),
    ],
)
def test_mute_refuses_a_table_it_could_not_unmute(tmp_path: Path, notify: str, how: str) -> None:
    # #195 review: a dotted [notify] took the mute and then refused the unmute
    p = tmp_path / "projects.toml"
    p.write_text(notify)
    with pytest.raises(ConfigError, match=how):
        set_muted(p, True)
    assert p.read_text() == notify
