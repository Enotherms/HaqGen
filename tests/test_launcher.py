import os
import subprocess
from pathlib import Path

import pytest

from haqgen.launcher import LAUNCHER_HEADER, install_launcher, launcher_path
from haqgen.manifest import load_manifest

PRINT = 'printf "%s|%s|%s|%s" "${LSFGVK_PROFILE-}" "${DISABLE_LSFGVK-}" "${ENABLE_GAMESCOPE_WSI-unset}" "${LSFGVK_CONFIG-}"'


def run_launcher(script: Path, home: Path, **env_extra) -> dict:
    env = {"HOME": str(home), "PATH": os.environ["PATH"], **env_extra}
    out = subprocess.run([str(script), "sh", "-c", PRINT], env=env, capture_output=True, text=True, timeout=10)
    assert out.returncode == 0, out.stderr
    profile, disabled, wsi, config = out.stdout.split("|")
    return {"profile": profile, "disabled": disabled, "wsi": wsi, "config": config}


@pytest.fixture
def setup(tmp_path):
    home = tmp_path / "home"
    script = install_launcher(home, tmp_path / "m.json")
    games = home / ".config" / "haqgen" / "games"
    games.mkdir(parents=True)
    return home, script, games


def test_install_writes_executable_in_home_and_records_it(tmp_path):
    home = tmp_path / "home"
    script = install_launcher(home, tmp_path / "m.json")
    assert script == launcher_path(home) == home / "haqgen"
    assert os.access(script, os.X_OK)
    assert LAUNCHER_HEADER in script.read_text()
    assert load_manifest(tmp_path / "m.json").paths == [str(script)]


def test_install_updates_own_script_without_duplicate_manifest(tmp_path):
    home = tmp_path / "home"
    install_launcher(home, tmp_path / "m.json")
    install_launcher(home, tmp_path / "m.json")
    assert load_manifest(tmp_path / "m.json").paths == [str(home / "haqgen")]


def test_install_refuses_foreign_file(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    (home / "haqgen").write_text("#!/bin/sh\necho someone else\n")
    with pytest.raises(FileExistsError):
        install_launcher(home, tmp_path / "m.json")
    assert "someone else" in (home / "haqgen").read_text()


def test_sets_config_path(setup):
    home, script, games = setup
    assert run_launcher(script, home, SteamAppId="1")["config"] == f"{home}/.config/lsfg-vk/conf.toml"


def test_game_without_profile_uses_default(setup):
    home, script, games = setup
    r = run_launcher(script, home, SteamAppId="123")
    assert (r["profile"], r["disabled"]) == ("HaqGen Default", "")


def test_game_with_own_profile(setup):
    home, script, games = setup
    (games / "123.profile").write_text("HaqGen 123 Some Game\n")
    assert run_launcher(script, home, SteamAppId="123")["profile"] == "HaqGen 123 Some Game"


def test_game_off(setup):
    home, script, games = setup
    (games / "123.profile").write_text("HaqGen 123 G")
    (games / "123.off").write_text("")
    assert run_launcher(script, home, SteamAppId="123")["disabled"] == "1"


def test_default_off_applies_only_to_games_without_profile(setup):
    home, script, games = setup
    (games / "default.off").write_text("")
    (games / "5.profile").write_text("HaqGen 5 Own")
    assert run_launcher(script, home, SteamAppId="9")["disabled"] == "1"
    assert run_launcher(script, home, SteamAppId="5")["profile"] == "HaqGen 5 Own"


@pytest.mark.parametrize(
    "env,expected",
    [
        ({"SteamAppId": "7"}, "HaqGen 7 Own"),
        ({"SteamAppId": "abc", "SteamGameId": "7"}, "HaqGen 7 Own"),
        ({"STEAM_COMPAT_APP_ID": "7"}, "HaqGen 7 Own"),
        ({"SteamAppId": "", "SteamGameId": "x1", "STEAM_COMPAT_APP_ID": "7"}, "HaqGen 7 Own"),
        ({}, "HaqGen Default"),
        ({"SteamAppId": "../7"}, "HaqGen Default"),
    ],
)
def test_app_id_sources_numeric_only(setup, env, expected):
    home, script, games = setup
    (games / "7.profile").write_text("HaqGen 7 Own")
    assert run_launcher(script, home, **env)["profile"] == expected


def test_gamescope_compat_on_by_default(setup):
    home, script, games = setup
    assert run_launcher(script, home, SteamAppId="9")["wsi"] == "0"


def test_gamescope_compat_can_be_turned_off_per_scope(setup):
    home, script, games = setup
    (games / "default.gamescope-wsi").write_text("")
    assert run_launcher(script, home, SteamAppId="9")["wsi"] == "unset"
    (games / "5.profile").write_text("HaqGen 5 Own")
    assert run_launcher(script, home, SteamAppId="5")["wsi"] == "0"
    (games / "5.gamescope-wsi").write_text("")
    assert run_launcher(script, home, SteamAppId="5")["wsi"] == "unset"


def test_runs_the_game_command_with_arguments(setup):
    home, script, games = setup
    out = subprocess.run([str(script), "printf", "%s,%s", "a b", "c"], env={"HOME": str(home), "PATH": os.environ["PATH"]}, capture_output=True, text=True, timeout=10)
    assert out.stdout == "a b,c"


def test_gamescope_compat_not_applied_when_frame_generation_is_off(setup):
    home, script, games = setup
    (games / "default.off").write_text("")
    r = run_launcher(script, home, SteamAppId="9")
    assert r["disabled"] == "1" and r["wsi"] == "unset"
    (games / "5.profile").write_text("HaqGen 5 Own")
    (games / "5.off").write_text("")
    r = run_launcher(script, home, SteamAppId="5")
    assert r["disabled"] == "1" and r["wsi"] == "unset"


CAP = 'printf "%s|%s|%s" "${VKD3D_FRAME_RATE-unset}" "${DXVK_FRAME_RATE-unset}" "${DXVK_CONFIG-unset}"'


def run_cap(script, home, **env_extra):
    env = {"HOME": str(home), "PATH": os.environ["PATH"], **env_extra}
    out = subprocess.run([str(script), "sh", "-c", CAP], env=env, capture_output=True, text=True, timeout=10)
    vkd3d, dxvk_rate, dxvk_cfg = out.stdout.split("|")
    return vkd3d, dxvk_rate, dxvk_cfg


def test_fps_cap_not_set_by_default(setup):
    home, script, games = setup
    assert run_cap(script, home, SteamAppId="9") == ("unset", "unset", "unset")


def test_fps_cap_sets_vkd3d_and_dxvk(setup):
    home, script, games = setup
    (games / "default.fpscap").write_text("30\n")
    vkd3d, rate, cfg = run_cap(script, home, SteamAppId="9")
    assert vkd3d == "30" and rate == "30"
    assert cfg == "dxgi.maxFrameRate = 30; d3d9.maxFrameRate = 30; dxvk.maxFrameRate = 30"


def test_fps_cap_appends_to_existing_dxvk_config(setup):
    home, script, games = setup
    (games / "default.fpscap").write_text("45")
    _, _, cfg = run_cap(script, home, SteamAppId="9", DXVK_CONFIG="dxgi.hideAmdGpu = True")
    assert cfg == "dxgi.hideAmdGpu = True; dxgi.maxFrameRate = 45; d3d9.maxFrameRate = 45; dxvk.maxFrameRate = 45"


def test_fps_cap_uses_game_scope_and_ignores_garbage(setup):
    home, script, games = setup
    (games / "default.fpscap").write_text("30")
    (games / "5.profile").write_text("HaqGen 5 Own")
    (games / "5.fpscap").write_text("60")
    assert run_cap(script, home, SteamAppId="5")[0] == "60"
    (games / "5.fpscap").write_text("$(touch /tmp/pwned)")
    assert run_cap(script, home, SteamAppId="5") == ("unset", "unset", "unset")


ENGINE = 'printf "%s|%s|%s|%s|%s" "${HAQENGINE-unset}" "${HAQENGINE_MULTIPLIER-unset}" "${DISABLE_LSFGVK-unset}" "${LSFGVK_PROFILE-unset}" "${ENABLE_GAMESCOPE_WSI-unset}"'


def run_engine(script: Path, home: Path, **env_extra) -> dict:
    env = {"HOME": str(home), "PATH": os.environ["PATH"], **env_extra}
    out = subprocess.run([str(script), "sh", "-c", ENGINE], env=env, capture_output=True, text=True, timeout=10)
    assert out.returncode == 0, out.stderr
    haq, mult, disabled, profile, wsi = out.stdout.split("|")
    return {"haq": haq, "mult": mult, "disabled": disabled, "profile": profile, "wsi": wsi}


def install_haqengine_layer(home: Path) -> None:
    layers = home / ".local" / "share" / "vulkan" / "implicit_layer.d"
    layers.mkdir(parents=True, exist_ok=True)
    (layers / "haqengine.json").write_text("{}")


def test_haqengine_marker_sets_engine_env(setup):
    home, script, games = setup
    install_haqengine_layer(home)
    (games / "7.profile").write_text("HaqGen 7 Game")
    (games / "7.haqengine").write_text("3\n")
    got = run_engine(script, home, SteamAppId="7")
    assert got == {"haq": "1", "mult": "3", "disabled": "1", "profile": "unset", "wsi": "0"}


def test_haqengine_marker_without_layer_falls_back_to_lsfg(setup):
    home, script, games = setup
    (games / "7.profile").write_text("HaqGen 7 Game")
    (games / "7.haqengine").write_text("2\n")
    got = run_engine(script, home, SteamAppId="7")
    assert (got["haq"], got["disabled"], got["profile"]) == ("unset", "unset", "HaqGen 7 Game")


def test_off_wins_over_haqengine(setup):
    home, script, games = setup
    install_haqengine_layer(home)
    (games / "7.profile").write_text("HaqGen 7 Game")
    (games / "7.haqengine").write_text("2\n")
    (games / "7.off").write_text("")
    got = run_engine(script, home, SteamAppId="7")
    assert (got["haq"], got["disabled"]) == ("unset", "1")


def test_bad_haqengine_marker_is_ignored(setup):
    home, script, games = setup
    install_haqengine_layer(home)
    (games / "7.profile").write_text("HaqGen 7 Game")
    for bad in ["", "abc", "9", "1", "$(touch /tmp/pwned)"]:
        (games / "7.haqengine").write_text(bad)
        got = run_engine(script, home, SteamAppId="7")
        assert (got["haq"], got["profile"]) == ("unset", "HaqGen 7 Game"), bad


def test_default_scope_haqengine_applies_to_other_games(setup):
    home, script, games = setup
    install_haqengine_layer(home)
    (games / "default.haqengine").write_text("4")
    got = run_engine(script, home, SteamAppId="99")
    assert (got["haq"], got["mult"], got["disabled"]) == ("1", "4", "1")


def test_fps_cap_still_applies_with_haqengine(setup):
    home, script, games = setup
    install_haqengine_layer(home)
    (games / "default.haqengine").write_text("2")
    (games / "default.fpscap").write_text("30")
    assert run_cap(script, home, SteamAppId="9")[0] == "30"


OPTIONS = 'printf "%s|%s|%s|%s|%s|%s" "${HAQENGINE_CADENCE-unset}" "${HAQENGINE_OVERLAY-unset}" "${HAQENGINE_LOAD_CAP-unset}" "${HAQENGINE_CAP-unset}" "${VKD3D_FRAME_RATE-unset}" "${DXVK_FRAME_RATE-unset}"'


def run_options(script: Path, home: Path, **env_extra) -> dict:
    env = {"HOME": str(home), "PATH": os.environ["PATH"], **env_extra}
    out = subprocess.run([str(script), "sh", "-c", OPTIONS], env=env, capture_output=True, text=True, timeout=10)
    assert out.returncode == 0, out.stderr
    cadence, overlay, load, cap, vkd3d, dxvk = out.stdout.split("|")
    return {"cadence": cadence, "overlay": overlay, "load": load, "cap": cap, "vkd3d": vkd3d, "dxvk": dxvk}


def test_haqengine_options_set_their_variables(setup):
    home, script, games = setup
    install_haqengine_layer(home)
    (games / "default.haqengine").write_text("3")
    for name in ["hq-auto", "hq-overlay"]:
        (games / f"default.{name}").write_text("")
    (games / "default.hq-loadcap").write_text("90\n")
    got = run_options(script, home, SteamAppId="9")
    assert (got["cadence"], got["overlay"], got["load"]) == ("auto", "1", "90")


def test_haqengine_options_need_haqengine(setup):
    home, script, games = setup
    install_haqengine_layer(home)
    for name in ["hq-auto", "hq-overlay", "hq-enginecap"]:
        (games / f"default.{name}").write_text("")
    (games / "default.hq-loadcap").write_text("90")
    (games / "default.fpscap").write_text("30")
    got = run_options(script, home, SteamAppId="9")
    assert got == {"cadence": "unset", "overlay": "unset", "load": "unset", "cap": "unset", "vkd3d": "30", "dxvk": "30"}


def test_engine_cap_moves_the_fps_cap_into_haqengine(setup):
    home, script, games = setup
    install_haqengine_layer(home)
    (games / "default.haqengine").write_text("2")
    (games / "default.fpscap").write_text("30")
    (games / "default.hq-enginecap").write_text("")
    got = run_options(script, home, SteamAppId="9")
    assert (got["cap"], got["vkd3d"], got["dxvk"]) == ("30", "unset", "unset")


EXTRA = 'printf "%s" "${HAQENGINE_EXTRA_IMAGES-unset}"'


def run_extra(script: Path, home: Path) -> str:
    env = {"HOME": str(home), "PATH": os.environ["PATH"], "SteamAppId": "9"}
    out = subprocess.run([str(script), "sh", "-c", EXTRA], env=env, capture_output=True, text=True, timeout=10)
    assert out.returncode == 0, out.stderr
    return out.stdout


@pytest.mark.parametrize("multiplier,expected", [("2", "1"), ("3", "unset"), ("4", "unset")])
def test_extra_image_applies_only_at_2x(setup, multiplier, expected):
    home, script, games = setup
    install_haqengine_layer(home)
    (games / "default.haqengine").write_text(multiplier)
    (games / "default.hq-extraimage").write_text("")
    assert run_extra(script, home) == expected


def test_extra_image_is_off_without_its_marker(setup):
    home, script, games = setup
    install_haqengine_layer(home)
    (games / "default.haqengine").write_text("2")
    assert run_extra(script, home) == "unset"


def run_var(script: Path, home: Path, name: str) -> str:
    env = {"HOME": str(home), "PATH": os.environ["PATH"], "SteamAppId": "9"}
    out = subprocess.run([str(script), "sh", "-c", f'printf "%s" "${{{name}-unset}}"'], env=env, capture_output=True, text=True, timeout=10)
    assert out.returncode == 0, out.stderr
    return out.stdout


@pytest.mark.parametrize(
    "markers,expected",
    [
        ({"hq-lowlatency": "", "hq-enginecap": "", "fpscap": "45"}, "1"),
        ({"hq-lowlatency": "", "fpscap": "45"}, "unset"),
        ({"hq-lowlatency": "", "hq-enginecap": ""}, "unset"),
        ({"hq-enginecap": "", "fpscap": "45"}, "unset"),
    ],
)
def test_low_latency_needs_the_engine_cap_and_an_fps_cap(setup, markers, expected):
    home, script, games = setup
    install_haqengine_layer(home)
    (games / "default.haqengine").write_text("2")
    for name, text in markers.items():
        (games / f"default.{name}").write_text(text)
    assert run_var(script, home, "HAQENGINE_LOW_LATENCY") == expected


@pytest.mark.parametrize("multiplier,expected", [("2", "unset"), ("3", "auto"), ("4", "auto")])
def test_automatic_multiplier_needs_more_than_2x(setup, multiplier, expected):
    home, script, games = setup
    install_haqengine_layer(home)
    (games / "default.haqengine").write_text(multiplier)
    (games / "default.hq-auto").write_text("")
    assert run_var(script, home, "HAQENGINE_CADENCE") == expected


def test_bad_load_cap_marker_is_ignored(setup):
    home, script, games = setup
    install_haqengine_layer(home)
    (games / "default.haqengine").write_text("2")
    for bad in ["", "70", "abc", "$(touch /tmp/pwned)"]:
        (games / "default.hq-loadcap").write_text(bad)
        assert run_options(script, home, SteamAppId="9")["load"] == "unset", bad
