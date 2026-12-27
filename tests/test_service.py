import io
import tarfile
import tomllib
from pathlib import Path

import pytest

from haqgen import service
from haqgen.config import Config, Profile, load_config, save_config
from haqgen.manifest import load_manifest
from haqgen.service import Paths


@pytest.fixture
def paths(tmp_path):
    return Paths(
        config_path=tmp_path / "cfg" / "conf.toml",
        manifest_path=tmp_path / "data" / "manifest.json",
        data_dir=tmp_path / "data",
        steam_roots=[tmp_path / "steam"],
        log_path=tmp_path / "plugin.log",
        local_dir=tmp_path / "local",
        haqgen_dir=tmp_path / ".config" / "haqgen",
    )


def add_dll(tmp_path):
    d = tmp_path / "steam" / "steamapps" / "common" / "Lossless Scaling"
    d.mkdir(parents=True)
    (d / "lsfg-vk.dll").write_bytes(b"MZ")
    return d / "lsfg-vk.dll"


LAYER = "share/vulkan/implicit_layer.d/VkLayer_LSFGVK_frame_generation.json"


def fake_fetch(url, dest):
    with tarfile.open(dest, "w:gz") as tar:
        for name, data in {
            "./bin/lsfg-vk-cli": b"#!/bin/sh\nexit 0\n",
            "./lib/liblsfg-vk-layer.so": b"so",
            "./" + LAYER: b"{}",
        }.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o755
            tar.addfile(info, io.BytesIO(data))


def test_launch_option_is_universal():
    assert service.launch_option() == "~/haqgen %command%"


def test_get_state_without_dll(paths):
    s = service.get_state(paths)
    assert s["dll_found"] is False and s["installed"] is False
    assert s["profiles"] == [] and s["error"] is None


def test_setup_reports_missing_dll(paths):
    r = service.setup(paths, fetch=fake_fetch, url="u")
    assert r["ok"] is False and r["error"] == "dll_not_found"


def test_setup_installs_and_writes_dll_path(paths, tmp_path):
    dll = add_dll(tmp_path)
    r = service.setup(paths, fetch=fake_fetch, url="u")
    assert r["ok"] is True, r
    assert load_config(paths.config_path).dll == str(dll)
    assert load_manifest(paths.manifest_path).paths
    assert service.get_state(paths)["installed"] is True


def test_setup_without_url_says_so(paths, tmp_path):
    add_dll(tmp_path)
    r = service.setup(paths, fetch=None, url=None)
    assert r["ok"] is False and r["error"] == "install_url_unknown"


def test_save_profile_clamps_and_writes(paths):
    r = service.save_profile(
        paths, 7, "G", {"multiplier": 9, "flow_scale": 5.0, "performance_mode": True, "exe_names": ["g.exe"]}
    )
    assert r["ok"] is True
    p = load_config(paths.config_path).profiles[0]
    assert (p.name, p.multiplier, p.flow_scale, p.performance_mode, p.active_in) == (
        "HaqGen 7 G", 4, 1.0, True, ["g.exe"],
    )


def test_save_profile_applies_preset_then_overrides(paths):
    service.save_profile(paths, 7, "G", {"preset": "battery", "multiplier": 3})
    p = load_config(paths.config_path).profiles[0]
    assert (p.multiplier, p.flow_scale, p.performance_mode) == (3, 0.5, True)


def test_save_profile_unknown_preset_is_error_not_exception(paths):
    r = service.save_profile(paths, 7, "G", {"preset": "turbo"})
    assert r["ok"] is False


def test_save_profile_keeps_user_profiles(paths):
    save_config(paths.config_path, Config(profiles=[Profile(name="Mine", active_in=["mpv"])]))
    service.save_profile(paths, 7, "G", {"preset": "balanced"})
    names = [p.name for p in load_config(paths.config_path).profiles]
    assert names == ["Mine", "HaqGen 7 G"]


def test_get_profile_defaults_when_missing(paths):
    r = service.get_profile(paths, 7, "G")
    assert r["exists"] is False and r["multiplier"] == 2 and r["flow_scale"] == 0.75


def test_corrupt_config_returns_error_not_exception(paths):
    paths.config_path.parent.mkdir(parents=True)
    paths.config_path.write_text("[[profile\n", encoding="utf-8")
    assert service.get_state(paths)["error"]
    assert service.save_profile(paths, 7, "G", {})["ok"] is False
    assert paths.config_path.read_text(encoding="utf-8") == "[[profile\n"


def test_remove_all_requires_confirmed(paths, tmp_path):
    add_dll(tmp_path)
    service.setup(paths, fetch=fake_fetch, url="u")
    r = service.remove_all(paths, confirmed=False)
    assert r["ok"] is False and r["error"] == "not_confirmed"
    assert (paths.local_dir / "bin" / "lsfg-vk-cli").exists()


def test_removal_preview_lists_exact_paths(paths, tmp_path):
    add_dll(tmp_path)
    service.setup(paths, fetch=fake_fetch, url="u")
    service.save_profile(paths, 7, "G", {})
    pv = service.removal_preview(paths)
    assert sorted(pv["delete"]) == sorted(
        [
            str(paths.local_dir / "bin" / "lsfg-vk-cli"),
            str(paths.local_dir / "lib" / "liblsfg-vk-layer.so"),
            str(paths.local_dir / LAYER),
            str(paths.home() / "haqgen"),
            str(paths.haqgen_config() / "games"),
        ]
    )
    assert pv["profiles"] == ["HaqGen Default", "HaqGen 7 G"]
    assert pv["refused"] == []


def test_remove_all_deletes_only_haqgen_things(paths, tmp_path):
    dll = add_dll(tmp_path)
    save_config(paths.config_path, Config(profiles=[Profile(name="Mine", active_in=["mpv"])]))
    service.setup(paths, fetch=fake_fetch, url="u")
    service.save_profile(paths, 7, "G", {})
    r = service.remove_all(paths, confirmed=True)
    assert r["ok"] is True
    assert not (paths.local_dir / "bin" / "lsfg-vk-cli").exists()
    assert dll.exists()
    assert [p.name for p in load_config(paths.config_path).profiles] == ["Mine"]
    assert load_manifest(paths.manifest_path).paths == []


def test_reset_defaults_only_touches_haqgen_profiles(paths):
    save_config(paths.config_path, Config(profiles=[Profile(name="Mine")]))
    service.save_profile(paths, 7, "G", {})
    r = service.reset_defaults(paths)
    assert r["ok"] is True
    assert [p.name for p in load_config(paths.config_path).profiles] == ["Mine"]


def test_read_log_returns_tail(paths):
    paths.log_path.write_text("\n".join(f"line{i}" for i in range(500)), encoding="utf-8")
    out = service.read_log(paths, max_lines=3)
    assert out.splitlines() == ["line497", "line498", "line499"]


def test_read_log_missing_file_is_empty(paths):
    assert service.read_log(paths) == ""


def test_delete_profile_removes_only_that_game(paths):
    save_config(paths.config_path, Config(profiles=[Profile(name="Mine")]))
    service.save_profile(paths, 7, "G", {})
    service.save_profile(paths, 8, "H", {})
    r = service.delete_profile(paths, 7, "G")
    assert r["ok"] is True
    assert [p.name for p in load_config(paths.config_path).profiles] == ["Mine", "HaqGen 8 H"]


def test_delete_profile_missing_is_ok(paths):
    assert service.delete_profile(paths, 7, "G")["ok"] is True


def test_setup_uses_existing_lsfg_vk_without_installing_or_claiming(paths, tmp_path):
    add_dll(tmp_path)
    for rel in ("bin/lsfg-vk-cli", "lib/liblsfg-vk-layer.so", LAYER):
        f = paths.local_dir / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("other tool")
    r = service.setup(paths, fetch=None, url=None)
    assert r["ok"] is True, r
    assert load_manifest(paths.manifest_path).paths == [str(paths.home() / "haqgen")]
    assert (paths.local_dir / "bin" / "lsfg-vk-cli").read_text() == "other tool"
    service.remove_all(paths, confirmed=True)
    assert (paths.local_dir / "bin" / "lsfg-vk-cli").read_text() == "other tool"


def test_setup_rejects_bad_checksum(paths, tmp_path):
    add_dll(tmp_path)
    r = service.setup(paths, fetch=fake_fetch, url="u", sha256="0" * 64)
    assert r["ok"] is False and r["error"] == "install_failed"
    assert not (paths.local_dir / "bin").exists()


def test_find_ca_bundle_picks_first_existing(tmp_path):
    a = tmp_path / "missing.pem"
    b = tmp_path / "b.pem"
    c = tmp_path / "c.pem"
    b.write_text("x")
    c.write_text("y")
    assert service.find_ca_bundle((a, b, c)) == str(b)


def test_find_ca_bundle_none_when_nothing_exists(tmp_path):
    assert service.find_ca_bundle((tmp_path / "nope.pem",)) is None


def test_download_verifies_tls_with_system_bundle(tmp_path, monkeypatch):
    import ssl
    import urllib.request

    bundle = tmp_path / "bundle.pem"
    bundle.write_text("x")
    seen = {}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(url, timeout=None, context=None):
        seen["context"] = context
        return Resp(b"data")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(service, "CA_BUNDLES", (bundle,))
    monkeypatch.setattr(ssl, "create_default_context", lambda cafile=None: ("ctx", cafile))
    dest = tmp_path / "out.bin"
    service.download("https://example.invalid/x", dest)
    assert dest.read_bytes() == b"data"
    assert seen["context"] == ("ctx", str(bundle))


def test_service_list_games(paths, tmp_path):
    d = tmp_path / "steam" / "steamapps"
    d.mkdir(parents=True)
    (d / "appmanifest_4.acf").write_text('"AppState"\n{\n"appid" "4"\n"name" "Four"\n}\n', encoding="utf-8")
    assert service.list_games(paths) == [{"app_id": 4, "name": "Four"}]


def _game(tmp_path, app_id=5, installdir="Five Dir"):
    d = tmp_path / "steam" / "steamapps"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"appmanifest_{app_id}.acf").write_text(
        f'"AppState"\n{{\n"appid" "{app_id}"\n"name" "Five"\n"installdir" "{installdir}"\n}}\n',
        encoding="utf-8",
    )


def test_set_default_preset_rejects_unknown(paths):
    assert service.set_default_preset(paths, "turbo")["ok"] is False
    assert service.get_settings(paths)["default_preset"] == "balanced"


def test_new_profile_uses_default_preset(paths):
    assert service.set_default_preset(paths, "battery")["ok"] is True
    service.save_profile(paths, 7, "G", {})
    p = load_config(paths.config_path).profiles[0]
    assert (p.flow_scale, p.performance_mode) == (0.5, True)
    assert service.get_profile(paths, 8, "H")["preset"] == "battery"


def test_profile_dict_reports_matching_preset(paths):
    service.save_profile(paths, 7, "G", {"preset": "quality"})
    assert service.get_profile(paths, 7, "G")["preset"] == "quality"


def test_profile_dict_custom_is_none(paths):
    service.save_profile(paths, 7, "G", {"preset": "quality", "flow_scale": 0.4})
    assert service.get_profile(paths, 7, "G")["preset"] is None


def test_health_check_without_cli(paths):
    r = service.health_check(paths)
    assert r["ok"] is False and r["summary"] == "lsfg-vk is not installed."


def test_health_check_reports_output(paths, tmp_path):
    cli = tmp_path / "fakecli"
    cli.write_text('#!/bin/sh\necho "result for $1"\n', encoding="utf-8")
    cli.chmod(0o755)
    paths.cli_path = cli
    r = service.health_check(paths)
    assert r["ok"] is True
    assert "result for validate" in r["details"] and "result for healthcheck" in r["details"]
    assert r["summary"] == "Everything looks good."


def test_health_check_failure_summary(paths, tmp_path):
    cli = tmp_path / "badcli"
    cli.write_text('#!/bin/sh\necho "Unknown key" >&2\nexit 1\n', encoding="utf-8")
    cli.chmod(0o755)
    paths.cli_path = cli
    r = service.health_check(paths)
    assert r["ok"] is False and "Unknown key" in r["details"]
    assert r["summary"].startswith("lsfg-vk found a problem")


def test_preset_keeps_multiplier_and_still_matches(paths):
    service.save_profile(paths, 7, "G", {"multiplier": 3})
    service.save_profile(paths, 7, "G", {"preset": "quality"})
    r = service.get_profile(paths, 7, "G")
    assert (r["multiplier"], r["flow_scale"], r["preset"]) == (3, 1.0, "quality")


def games_dir(paths):
    return paths.haqgen_config() / "games"


def test_setup_installs_launcher(paths, tmp_path):
    add_dll(tmp_path)
    assert service.setup(paths, fetch=fake_fetch, url="u")["ok"] is True
    assert (paths.home() / "haqgen").exists()
    assert service.get_state(paths)["launcher_installed"] is True


def test_setup_installs_launcher_when_lsfg_already_present(paths, tmp_path):
    add_dll(tmp_path)
    for rel in ("bin/lsfg-vk-cli", "lib/liblsfg-vk-layer.so", LAYER):
        f = paths.local_dir / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("other")
    assert service.setup(paths)["ok"] is True
    assert (paths.home() / "haqgen").exists()


def test_scope_without_game_is_default(paths):
    r = service.get_scope(paths, None, None)
    assert r["scope"] == "default" and r["game"] is None and r["enabled"] is True
    assert r["profile"]["name"] == "HaqGen Default"


def test_scope_game_without_profile_uses_default(paths):
    r = service.get_scope(paths, 7, "G")
    assert r["scope"] == "default" and r["game"] == "G"


def test_scope_game_with_own_profile(paths):
    service.save_profile(paths, 7, "G", {"multiplier": 3})
    r = service.get_scope(paths, 7, "G")
    assert r["scope"] == "game" and r["profile"]["multiplier"] == 3
    assert (games_dir(paths) / "7.profile").read_text().strip() == "HaqGen 7 G"


def test_new_game_profile_copies_default(paths):
    service.save_default(paths, {"multiplier": 4, "preset": "battery"})
    service.save_profile(paths, 7, "G", {})
    p = service.get_scope(paths, 7, "G")["profile"]
    assert (p["multiplier"], p["flow_scale"], p["performance_mode"]) == (4, 0.5, True)


def test_save_default_updates_only_default(paths):
    service.save_profile(paths, 7, "G", {"multiplier": 2})
    service.save_default(paths, {"multiplier": 3})
    assert service.get_scope(paths, None, None)["profile"]["multiplier"] == 3
    assert service.get_scope(paths, 7, "G")["profile"]["multiplier"] == 2


def test_delete_profile_removes_markers(paths):
    service.save_profile(paths, 7, "G", {})
    service.set_enabled(paths, 7, False)
    service.delete_profile(paths, 7, "G")
    assert not (games_dir(paths) / "7.profile").exists()
    assert not (games_dir(paths) / "7.off").exists()
    assert service.get_scope(paths, 7, "G")["scope"] == "default"


def test_set_enabled_markers(paths):
    service.set_enabled(paths, None, False)
    assert (games_dir(paths) / "default.off").exists()
    assert service.get_scope(paths, None, None)["enabled"] is False
    service.set_enabled(paths, None, True)
    assert not (games_dir(paths) / "default.off").exists()
    service.save_profile(paths, 7, "G", {})
    service.set_enabled(paths, 7, False)
    assert service.get_scope(paths, 7, "G")["enabled"] is False


def test_reset_defaults_removes_markers(paths):
    service.save_profile(paths, 7, "G", {})
    service.set_enabled(paths, None, False)
    service.reset_defaults(paths)
    assert not any(games_dir(paths).iterdir())


def test_remove_all_removes_launcher_and_markers(paths, tmp_path):
    add_dll(tmp_path)
    service.setup(paths, fetch=fake_fetch, url="u")
    service.save_profile(paths, 7, "G", {})
    r = service.remove_all(paths, confirmed=True)
    assert r["ok"] is True, r
    assert not (paths.home() / "haqgen").exists()
    assert not games_dir(paths).exists()
    assert [p.name for p in load_config(paths.config_path).profiles] == []


def test_list_profiles_default_first_then_games(paths):
    service.save_profile(paths, 7, "Zelda", {})
    service.save_profile(paths, 8, "Alpha Game", {})
    save_config(paths.config_path, Config(profiles=load_config(paths.config_path).profiles + [Profile(name="Mine")]))
    assert service.list_profiles(paths) == [
        {"app_id": None, "game": None, "label": "Default"},
        {"app_id": 8, "game": "Alpha Game", "label": "Alpha Game"},
        {"app_id": 7, "game": "Zelda", "label": "Zelda"},
    ]


def test_list_profiles_handles_corrupt_config(paths):
    paths.config_path.parent.mkdir(parents=True)
    paths.config_path.write_text("[[profile\n", encoding="utf-8")
    assert service.list_profiles(paths) == [{"app_id": None, "game": None, "label": "Default"}]


def test_list_profiles_round_trips_into_get_scope(paths):
    service.save_profile(paths, 9, "Odd  Name: Ed.", {"multiplier": 3})
    entry = [p for p in service.list_profiles(paths) if p["app_id"] == 9][0]
    assert service.get_scope(paths, entry["app_id"], entry["game"])["profile"]["multiplier"] == 3


def test_state_reports_wrong_branch(paths, tmp_path):
    d = tmp_path / "steam" / "steamapps" / "common" / "Lossless Scaling"
    d.mkdir(parents=True)
    (d / "Lossless.dll").write_bytes(b"MZ")
    s = service.get_state(paths)
    assert s["dll_found"] is False and s["wrong_branch"] is True


def test_state_updates_stale_dll_path_and_writes_version(paths, tmp_path):
    from haqgen.launcher import install_launcher
    install_launcher(paths.home(), paths.manifest_path)
    dll = add_dll(tmp_path)
    paths.config_path.parent.mkdir(parents=True)
    paths.config_path.write_text('[global]\ndll = "/old/Lossless.dll"\n', encoding="utf-8")
    service.get_state(paths)
    import tomllib
    parsed = tomllib.loads(paths.config_path.read_text(encoding="utf-8"))
    assert parsed["global"]["dll"] == str(dll)
    assert parsed["version"] == 2


def test_state_does_not_create_config_when_none_exists(paths, tmp_path):
    add_dll(tmp_path)
    service.get_state(paths)
    assert not paths.config_path.exists()


def test_state_upgrades_config_missing_version(paths, tmp_path):
    from haqgen.launcher import install_launcher
    install_launcher(paths.home(), paths.manifest_path)
    dll = add_dll(tmp_path)
    paths.config_path.parent.mkdir(parents=True)
    paths.config_path.write_text(f'[global]\ndll = "{dll}"\nlog_level = "debug"\n', encoding="utf-8")
    service.get_state(paths)
    import tomllib
    parsed = tomllib.loads(paths.config_path.read_text(encoding="utf-8"))
    assert parsed["version"] == 2 and parsed["global"]["log_level"] == "debug"


def test_state_removes_keys_lsfg_vk_rejects(paths, tmp_path):
    from haqgen.launcher import install_launcher
    install_launcher(paths.home(), paths.manifest_path)
    dll = add_dll(tmp_path)
    paths.config_path.parent.mkdir(parents=True)
    paths.config_path.write_text(f'version = 2\n[global]\ndll = "{dll}"\ncurrent_profile = "old"\n', encoding="utf-8")
    service.get_state(paths)
    import tomllib
    assert "current_profile" not in tomllib.loads(paths.config_path.read_text(encoding="utf-8"))["global"]


def test_gamescope_compat_defaults_on_and_toggles_per_scope(paths):
    assert service.get_scope(paths, None, None)["gamescope_compat"] is True
    assert service.set_gamescope_compat(paths, None, False)["ok"] is True
    assert (games_dir(paths) / "default.gamescope-wsi").exists()
    assert service.get_scope(paths, None, None)["gamescope_compat"] is False
    service.save_profile(paths, 7, "G", {})
    assert service.get_scope(paths, 7, "G")["gamescope_compat"] is True
    service.set_gamescope_compat(paths, None, True)
    assert not (games_dir(paths) / "default.gamescope-wsi").exists()


def test_delete_profile_removes_gamescope_marker(paths):
    service.save_profile(paths, 7, "G", {})
    service.set_gamescope_compat(paths, 7, False)
    service.delete_profile(paths, 7, "G")
    assert not (games_dir(paths) / "7.gamescope-wsi").exists()


def _ls_manifest(tmp_path, body):
    d = tmp_path / "steam" / "steamapps"
    d.mkdir(parents=True, exist_ok=True)
    (d / "appmanifest_993090.acf").write_text('"AppState"\n{\n"appid" "993090"\n' + body + "}\n", encoding="utf-8")


def test_branch_status_on_lsfg_vk_branch(paths, tmp_path):
    _ls_manifest(tmp_path, '"UserConfig"\n{\n"BetaKey" "lsfg-vk"\n}\n"MountedConfig"\n{\n"BetaKey" "lsfg-vk"\n}\n')
    s = service.get_state(paths)
    assert s["ls_branch"] == {"installed": True, "selected": "lsfg-vk", "current": "lsfg-vk"}


def test_branch_status_default_and_switching(paths, tmp_path):
    _ls_manifest(tmp_path, '"UserConfig"\n{\n"BetaKey" "lsfg-vk"\n}\n"MountedConfig"\n{\n}\n')
    assert service.get_state(paths)["ls_branch"] == {"installed": True, "selected": "lsfg-vk", "current": "default"}


def test_branch_status_not_installed(paths):
    assert service.get_state(paths)["ls_branch"] == {"installed": False, "selected": None, "current": None}


def test_state_lists_other_vulkan_layers(paths):
    d = paths.local_dir / "share" / "vulkan" / "implicit_layer.d"
    d.mkdir(parents=True)
    for n in ("VkLayer_MAKO_render.json", "VkLayer_MAKO_render.x86.json", "VkLayer_LSFGVK_frame_generation.json", "steamoverlay_x86_64.json", "steamfossilize_i386.json", "vkBasalt.json"):
        (d / n).write_text("{}")
    assert service.get_state(paths)["other_layers"] == ["VkLayer_MAKO_render", "vkBasalt"]


def test_state_restores_missing_default_profile(paths, tmp_path):
    from haqgen.launcher import install_launcher
    install_launcher(paths.home(), paths.manifest_path)
    dll = add_dll(tmp_path)
    paths.config_path.parent.mkdir(parents=True)
    paths.config_path.write_text(f'version = 2\n\n[global]\ndll = "{dll}"\n', encoding="utf-8")
    service.get_state(paths)
    assert "HaqGen Default" in [p.name for p in load_config(paths.config_path).profiles]


def test_state_drops_markers_for_missing_profiles(paths, tmp_path):
    from haqgen.launcher import install_launcher
    install_launcher(paths.home(), paths.manifest_path)
    add_dll(tmp_path)
    service.save_profile(paths, 7, "G", {})
    service.set_enabled(paths, 7, False)
    cfg = load_config(paths.config_path)
    save_config(paths.config_path, Config(dll=cfg.dll, profiles=[p for p in cfg.profiles if p.name != "HaqGen 7 G"]))
    service.get_state(paths)
    assert not (games_dir(paths) / "7.profile").exists()
    assert not (games_dir(paths) / "7.off").exists()


def test_debug_log_toggle(paths, tmp_path):
    add_dll(tmp_path)
    service.save_default(paths, {})
    assert service.get_state(paths)["debug_log"] is False
    assert service.set_debug_log(paths, True)["ok"] is True
    cfg = load_config(paths.config_path)
    assert cfg.log_level == "debug" and cfg.log_file == str(paths.home() / "lsfg-vk.log")
    assert service.get_state(paths)["debug_log"] is True
    (paths.home() / "lsfg-vk.log").write_text("old lines")
    assert service.set_debug_log(paths, False)["ok"] is True
    cfg = load_config(paths.config_path)
    assert cfg.log_level is None and cfg.log_file is None
    assert not (paths.home() / "lsfg-vk.log").exists()


def test_debug_log_off_keeps_profiles(paths):
    service.save_profile(paths, 7, "G", {"multiplier": 3})
    service.set_debug_log(paths, True)
    service.set_debug_log(paths, False)
    assert service.get_scope(paths, 7, "G")["profile"]["multiplier"] == 3


def test_read_log_includes_lsfg_vk_log_when_present(paths):
    paths.log_path.write_text("plugin line\n", encoding="utf-8")
    (paths.home() / "lsfg-vk.log").write_text("lsfg line\n", encoding="utf-8")
    out = service.read_log(paths)
    assert "plugin line" in out and "lsfg line" in out


def test_state_after_removal_does_not_recreate_profiles(paths, tmp_path):
    add_dll(tmp_path)
    service.setup(paths, fetch=fake_fetch, url="u")
    service.save_profile(paths, 7, "G", {})
    assert service.remove_all(paths, confirmed=True)["ok"] is True
    service.get_state(paths)
    assert [p.name for p in load_config(paths.config_path).profiles] == []
    assert not paths.games_dir().exists()


def test_self_repair_runs_only_while_launcher_is_installed(paths, tmp_path):
    dll = add_dll(tmp_path)
    paths.config_path.parent.mkdir(parents=True)
    paths.config_path.write_text(f'version = 2\n\n[global]\ndll = "{dll}"\n', encoding="utf-8")
    service.get_state(paths)
    assert load_config(paths.config_path).profiles == []


def test_reset_lsfg_config_backs_up_and_writes_clean_config(paths, tmp_path):
    dll = add_dll(tmp_path)
    paths.config_path.parent.mkdir(parents=True)
    paths.config_path.write_text("version = 2\n[profile]\nname = 'broken'\n", encoding="utf-8")
    r = service.reset_lsfg_config(paths)
    assert r["ok"] is True
    backup = Path(r["backup"])
    assert backup.read_text(encoding="utf-8") == "version = 2\n[profile]\nname = 'broken'\n"
    cfg = load_config(paths.config_path)
    assert cfg.dll == str(dll)
    assert [p.name for p in cfg.profiles] == ["HaqGen Default"]


def test_reset_lsfg_config_clears_per_game_links(paths):
    service.save_profile(paths, 7, "G", {})
    service.reset_lsfg_config(paths)
    assert not (games_dir(paths) / "7.profile").exists()


def test_reset_lsfg_config_without_existing_file(paths):
    r = service.reset_lsfg_config(paths)
    assert r["ok"] is True and r["backup"] is None
    assert [p.name for p in load_config(paths.config_path).profiles] == ["HaqGen Default"]


def test_fps_cap_set_get_and_clear(paths):
    assert service.get_scope(paths, None, None)["fps_cap"] == 0
    assert service.set_fps_cap(paths, None, 30)["ok"] is True
    assert (games_dir(paths) / "default.fpscap").read_text().strip() == "30"
    assert service.get_scope(paths, None, None)["fps_cap"] == 30
    assert service.set_fps_cap(paths, None, 0)["ok"] is True
    assert not (games_dir(paths) / "default.fpscap").exists()


@pytest.mark.parametrize("bad", [5, 1000, -1, "30; rm", 30.5, None, True])
def test_fps_cap_rejects_bad_values(paths, bad):
    assert service.set_fps_cap(paths, None, bad)["ok"] is False
    assert not (games_dir(paths) / "default.fpscap").exists()


def test_fps_cap_per_game_and_removed_with_profile(paths):
    service.save_profile(paths, 7, "G", {})
    service.set_fps_cap(paths, 7, 45)
    assert service.get_scope(paths, 7, "G")["fps_cap"] == 45
    assert service.get_scope(paths, None, None)["fps_cap"] == 0
    service.delete_profile(paths, 7, "G")
    assert not (games_dir(paths) / "7.fpscap").exists()


@pytest.mark.parametrize(
    "call",
    [
        lambda p: service.set_fps_cap(p, "abc", 30),
        lambda p: service.set_enabled(p, "abc", False),
        lambda p: service.set_gamescope_compat(p, "abc", False),
        lambda p: service.delete_profile(p, "abc", "G"),
        lambda p: service.save_profile(p, "abc", "G", {}),
        lambda p: service.save_profile(p, 7, "G", None),
        lambda p: service.save_default(p, None),
        lambda p: service.save_profile(p, 7, 123, {}),
        lambda p: service.save_profile(p, True, "G", {}),
        lambda p: service.save_profile(p, -5, "G", {}),
    ],
)
def test_bad_input_returns_error(paths, call):
    r = call(paths)
    assert r["ok"] is False and r["error"]


def test_exe_names_must_be_a_list(paths):
    assert service.save_profile(paths, 7, "G", {"exe_names": "game.exe"})["ok"] is False
    assert service.save_profile(paths, 7, "G", {"exe_names": ["game.exe"]})["profile"]["exe_names"] == ["game.exe"]


def test_download_rejects_oversized_files(tmp_path, monkeypatch):
    import urllib.request

    class Resp(io.BytesIO):
        headers = {"Content-Length": str(200 * 1024 * 1024)}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(urllib.request, "urlopen", lambda url, timeout=None, context=None: Resp(b"x"))
    with pytest.raises(ValueError):
        service.download("https://example.invalid/x", tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_download_stops_when_body_exceeds_cap(tmp_path, monkeypatch):
    import urllib.request

    class Resp(io.BytesIO):
        headers = {}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(service, "MAX_DOWNLOAD", 1000)
    monkeypatch.setattr(urllib.request, "urlopen", lambda url, timeout=None, context=None: Resp(b"y" * 5000))
    with pytest.raises(ValueError):
        service.download("https://example.invalid/x", tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_marker_write_does_not_follow_symlinked_tmp(paths, tmp_path):
    victim = tmp_path / "victim.txt"
    victim.write_text("keep")
    games_dir(paths).mkdir(parents=True)
    import os as _os
    _os.symlink(victim, games_dir(paths) / "default.off.tmp")
    service.set_enabled(paths, None, False)
    assert victim.read_text() == "keep"
    assert (games_dir(paths) / "default.off").exists()


def test_reset_lsfg_config_keeps_three_backups(paths, monkeypatch):
    import itertools

    counter = itertools.count()
    monkeypatch.setattr(service.time, "strftime", lambda fmt: f"20261118-00000{next(counter)}")
    paths.config_path.parent.mkdir(parents=True)
    for _ in range(5):
        paths.config_path.write_text("version = 2\n", encoding="utf-8")
        assert service.reset_lsfg_config(paths)["ok"] is True
    backups = sorted(paths.config_path.parent.glob("conf.toml.haqgen-backup-*"))
    assert [b.name[-1] for b in backups] == ["2", "3", "4"]


def test_layers_with_enable_environment_are_not_reported(paths):
    d = paths.local_dir / "share" / "vulkan" / "implicit_layer.d"
    d.mkdir(parents=True)
    (d / "VkLayer_MAKO_render.json").write_text('{"layer": {"name": "VK_LAYER_MAKO", "enable_environment": {"ENABLE_MAKO": "1"}}}')
    (d / "vkBasalt.json").write_text('{"layer": {"name": "VK_LAYER_vkBasalt"}}')
    (d / "broken.json").write_text("{not json")
    assert service.get_state(paths)["other_layers"] == ["broken", "vkBasalt"]


from tests.test_flatpak import APPS, KDE_META, FakeFlatpak
from haqgen import flatpak as fp

DOLPHIN = "org.DolphinEmu.dolphin-emu"
HEROIC = "com.heroicgameslauncher.hgl"


def fake(installed="", remotes="flathub\n"):
    return FakeFlatpak(apps=APPS, runtimes=installed, metadata={"org.kde.Platform//6.8": KDE_META}, remotes=remotes)


def test_flatpak_state_lists_apps_with_enabled_flag(paths):
    s = service.flatpak_state(paths, run=fake())
    assert s["available"] is True
    assert [(a["app_id"], a["supported"], a["enabled"]) for a in s["apps"]] == [
        (DOLPHIN, True, False), (HEROIC, True, False), ("io.old.App", False, False)
    ]


def test_flatpak_state_when_flatpak_missing(paths):
    s = service.flatpak_state(paths, run=FakeFlatpak(fail={"--version"}))
    assert s == {"available": False, "apps": []}


def test_flatpak_enable_installs_missing_extension_and_adds_overrides(paths, tmp_path):
    dll = add_dll(tmp_path)
    run = fake()
    r = service.flatpak_set(paths, DOLPHIN, True, run=run)
    assert r["ok"] is True, r
    assert ["flatpak", "install", "--user", "--noninteractive", "-y", "flathub", f"{fp.EXTENSION_ID}//25.08"] in run.calls
    text = fp.override_path(paths.home(), DOLPHIN).read_text()
    assert f"{paths.config_path.parent}:ro" in text and ":rw" not in text
    assert f"{dll.parent}:ro" in text
    assert "LSFGVK_PROFILE=HaqGen Default" in text and "LSFGVK_CONFIG=" in text
    assert service.flatpak_state(paths, run=fake())["apps"][0]["enabled"] is True


def test_flatpak_enable_skips_install_when_extension_present(paths):
    run = fake(installed=f"{fp.EXTENSION_ID}\t24.08\n")
    assert service.flatpak_set(paths, HEROIC, True, run=run)["ok"] is True
    assert not any(c[:2] == ["flatpak", "install"] for c in run.calls)


def test_flatpak_enable_rejects_unsupported_and_unknown_apps(paths):
    assert service.flatpak_set(paths, "io.old.App", True, run=fake())["ok"] is False
    assert service.flatpak_set(paths, "org.not.installed", True, run=fake())["ok"] is False
    assert service.flatpak_set(paths, "bad id", True, run=fake())["ok"] is False


def test_flatpak_install_failure_reports_and_changes_nothing(paths):
    run = FakeFlatpak(apps=APPS, metadata={"org.kde.Platform//6.8": KDE_META}, fail={"install"})
    r = service.flatpak_set(paths, DOLPHIN, True, run=run)
    assert r["ok"] is False and r["error"] == "flatpak_install_failed"
    assert not fp.override_path(paths.home(), DOLPHIN).exists()


def test_flatpak_disable_restores_user_overrides(paths):
    path = fp.override_path(paths.home(), DOLPHIN)
    path.parent.mkdir(parents=True)
    path.write_text("[Environment]\nMY_VAR=1\n", encoding="utf-8")
    service.flatpak_set(paths, DOLPHIN, True, run=fake())
    service.flatpak_set(paths, DOLPHIN, False, run=fake())
    assert path.read_text().strip() == "[Environment]\nMY_VAR=1"


def test_remove_all_undoes_flatpak_changes(paths, tmp_path):
    add_dll(tmp_path)
    run = fake()
    service.flatpak_set(paths, DOLPHIN, True, run=run)
    service.remove_all(paths, confirmed=True, run=run)
    assert not fp.override_path(paths.home(), DOLPHIN).exists()
    assert ["flatpak", "uninstall", "--user", "--noninteractive", "-y", f"{fp.EXTENSION_ID}//25.08"] in run.calls


def test_remove_all_keeps_extensions_haqgen_did_not_install(paths):
    run = fake(installed=f"{fp.EXTENSION_ID}\t24.08\n")
    service.flatpak_set(paths, HEROIC, True, run=run)
    service.remove_all(paths, confirmed=True, run=run)
    assert not any(c[:2] == ["flatpak", "uninstall"] for c in run.calls)


def test_removal_preview_lists_flatpak_changes(paths):
    service.flatpak_set(paths, DOLPHIN, True, run=fake())
    pv = service.removal_preview(paths)
    assert pv["flatpak_apps"] == [DOLPHIN]
    assert pv["flatpak_extensions"] == ["25.08"]


def test_default_off_and_gamescope_reach_flatpak_apps(paths):
    run = fake()
    service.flatpak_set(paths, DOLPHIN, True, run=run)
    path = fp.override_path(paths.home(), DOLPHIN)
    assert "DISABLE_LSFGVK" not in path.read_text() and "ENABLE_GAMESCOPE_WSI=0" in path.read_text()
    service.set_enabled(paths, None, False, run=run)
    assert "DISABLE_LSFGVK=1" in path.read_text()
    service.set_enabled(paths, None, True, run=run)
    assert "DISABLE_LSFGVK" not in path.read_text()
    service.set_gamescope_compat(paths, None, False, run=run)
    assert "ENABLE_GAMESCOPE_WSI" not in path.read_text()
    service.flatpak_set(paths, DOLPHIN, False, run=run)
    assert not path.exists()


def test_flathub_user_remote_added_and_removed_only_by_haqgen(paths):
    run = fake(remotes="")
    service.flatpak_set(paths, DOLPHIN, True, run=run)
    assert ["flatpak", "remote-add", "--user", "--if-not-exists", "flathub", fp.FLATHUB_URL] in run.calls
    service.remove_all(paths, confirmed=True, run=run)
    assert ["flatpak", "remote-delete", "--user", "flathub"] in run.calls


def test_existing_flathub_remote_is_never_removed(paths):
    run = fake(remotes="flathub\n")
    service.flatpak_set(paths, DOLPHIN, True, run=run)
    service.remove_all(paths, confirmed=True, run=run)
    assert not any(c[:2] == ["flatpak", "remote-add"] for c in run.calls)
    assert not any(c[:2] == ["flatpak", "remote-delete"] for c in run.calls)


def test_state_refreshes_an_outdated_haqgen_launcher(paths, tmp_path):
    from haqgen.launcher import LAUNCHER_HEADER, SCRIPT, install_launcher

    add_dll(tmp_path)
    install_launcher(paths.home(), paths.manifest_path)
    old = f"#!/bin/sh\n{LAUNCHER_HEADER}. old version without the FPS cap\nexec \"$@\"\n"
    (paths.home() / "haqgen").write_text(old, encoding="utf-8")
    service.get_state(paths)
    assert (paths.home() / "haqgen").read_text(encoding="utf-8") == SCRIPT
    import os as _os
    assert _os.access(paths.home() / "haqgen", _os.X_OK)


def test_state_never_rewrites_a_foreign_launcher(paths, tmp_path):
    add_dll(tmp_path)
    (paths.home()).mkdir(parents=True, exist_ok=True)
    (paths.home() / "haqgen").write_text("#!/bin/sh\necho someone else's script\n", encoding="utf-8")
    service.get_state(paths)
    assert "someone else" in (paths.home() / "haqgen").read_text(encoding="utf-8")


def test_launcher_status_reports_outdated(paths, tmp_path):
    from haqgen.launcher import LAUNCHER_HEADER, launcher_current

    (paths.home()).mkdir(parents=True, exist_ok=True)
    assert launcher_current(paths.home()) is False
    (paths.home() / "haqgen").write_text(f"#!/bin/sh\n{LAUNCHER_HEADER}. old\n", encoding="utf-8")
    assert launcher_current(paths.home()) is False


def test_engine_defaults_to_lsfg(paths):
    scope = service.get_scope(paths, None, None)
    assert (scope["engine"], scope["haqengine_multiplier"]) == ("lsfg", None)


def test_scope_reports_whether_haqengine_is_installed(paths):
    assert service.get_scope(paths, None, None)["haqengine_installed"] is False
    layers = paths.local_dir / "share" / "vulkan" / "implicit_layer.d"
    layers.mkdir(parents=True, exist_ok=True)
    (layers / "haqengine.json").write_text("{}")
    assert service.get_scope(paths, None, None)["haqengine_installed"] is False


def test_set_engine_haqengine_writes_marker_and_scope_reports_it(paths):
    service.save_profile(paths, 7, "G", {})
    assert service.set_engine(paths, 7, "haqengine", 3)["ok"] is True
    assert (games_dir(paths) / "7.haqengine").read_text().strip() == "3"
    scope = service.get_scope(paths, 7, "G")
    assert (scope["engine"], scope["haqengine_multiplier"]) == ("haqengine", 3)
    assert service.get_scope(paths, None, None)["engine"] == "lsfg"


def test_set_engine_lsfg_removes_marker(paths):
    service.set_engine(paths, None, "haqengine", 2)
    assert (games_dir(paths) / "default.haqengine").exists()
    assert service.set_engine(paths, None, "lsfg", 2)["ok"] is True
    assert not (games_dir(paths) / "default.haqengine").exists()


@pytest.mark.parametrize("engine,mult", [("x", 2), ("haqengine", 1), ("haqengine", 5), ("haqengine", True), ("haqengine", "2"), ("haqengine", 2.0)])
def test_set_engine_rejects_bad_values(paths, engine, mult):
    assert service.set_engine(paths, None, engine, mult)["ok"] is False
    assert not (games_dir(paths) / "default.haqengine").exists()


def test_delete_profile_removes_haqengine_marker(paths):
    service.save_profile(paths, 7, "G", {})
    service.set_engine(paths, 7, "haqengine", 2)
    service.delete_profile(paths, 7, "G")
    assert not (games_dir(paths) / "7.haqengine").exists()


def _fake_lsfg(paths):
    from haqgen.install import REQUIRED_FILES
    for rel in REQUIRED_FILES:
        p = paths.local_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x")


def _haqengine_release(tmp_path):
    from tests.test_haqengine import fetcher, make_release
    release, sha = make_release(tmp_path)
    return fetcher(release), sha


def test_install_haqengine_requires_setup(paths, tmp_path):
    fetch, sha = _haqengine_release(tmp_path)
    r = service.install_haqengine(paths, fetch, "https://x.invalid/h.tar.gz", sha, "0.1.0")
    assert r == {"ok": False, "error": "not_set_up"}


def test_install_haqengine_reports_status(paths, tmp_path):
    _fake_lsfg(paths)
    fetch, sha = _haqengine_release(tmp_path)
    r = service.install_haqengine(paths, fetch, "https://x.invalid/h.tar.gz", sha, "0.1.0")
    assert (r["ok"], r["installed"], r["version"], r["update_available"]) == (True, True, "0.1.0", False)
    assert service.get_scope(paths, None, None)["haqengine_installed"] is True
    assert service.haqengine_status(paths, "0.1.0") == {"ok": True, **{k: r[k] for k in ("installed", "version", "pinned", "update_available")}}


def test_install_haqengine_failure_has_detail(paths, tmp_path):
    _fake_lsfg(paths)
    fetch, _ = _haqengine_release(tmp_path)
    r = service.install_haqengine(paths, fetch, "https://x.invalid/h.tar.gz", "0" * 64, "0.1.0")
    assert r["ok"] is False and r["error"] == "install_failed" and "Checksum" in r["detail"]


def test_remove_all_removes_installed_haqengine(paths, tmp_path):
    from haqgen import haqengine
    _fake_lsfg(paths)
    fetch, sha = _haqengine_release(tmp_path)
    assert service.install_haqengine(paths, fetch, "https://x.invalid/h.tar.gz", sha, "0.1.0")["ok"]
    service.remove_all(paths, confirmed=True, run=lambda *a, **k: None)
    assert not haqengine.lib_path(paths.local_dir).exists()
    assert not haqengine.layer_manifest_path(paths.local_dir).exists()


def test_remove_haqengine_keeps_game_markers(paths, tmp_path):
    from haqgen import haqengine
    _fake_lsfg(paths)
    service.save_profile(paths, 7, "G", {})
    assert service.set_engine(paths, 7, "haqengine", 2)["ok"]
    fetch, sha = _haqengine_release(tmp_path)
    assert service.install_haqengine(paths, fetch, "https://x.invalid/h.tar.gz", sha, "0.1.0")["ok"]
    r = service.remove_haqengine(paths, "0.1.0")
    assert (r["ok"], r["installed"]) == (True, False)
    assert (games_dir(paths) / "7.haqengine").exists()
    assert not haqengine.lib_path(paths.local_dir).exists()


def test_remove_haqengine_refuses_foreign_manifest(paths):
    from haqgen import haqengine
    m = haqengine.layer_manifest_path(paths.local_dir)
    m.parent.mkdir(parents=True)
    m.write_text('{"layer": {"name": "VK_LAYER_OTHER"}}')
    r = service.remove_haqengine(paths, "0.1.0")
    assert r["ok"] is False and r["error"] == "not_haqengine" and r["detail"]
    assert m.exists()


def test_remove_haqengine_reports_a_failed_removal_as_such(paths, tmp_path, monkeypatch):
    from haqgen import haqengine
    _fake_lsfg(paths)
    fetch, sha = _haqengine_release(tmp_path)
    assert service.install_haqengine(paths, fetch, "https://x.invalid/h.tar.gz", sha, "0.1.0")["ok"]
    manifest = haqengine.layer_manifest_path(paths.local_dir)
    real_unlink = Path.unlink

    def failing_unlink(self, *args, **kwargs):
        if self == manifest:
            raise PermissionError("read-only")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", failing_unlink)
    r = service.remove_haqengine(paths, "0.1.0")
    assert (r["ok"], r["error"]) == (False, "remove_failed") and "read-only" in r["detail"]


def test_haqengine_options_default_off(paths):
    assert service.get_scope(paths, None, None)["haqengine_options"] == {"auto": False, "overlay": False, "engine_cap": False, "extra_image": False, "low_latency": False, "load_cap": 0}


def test_haqengine_options_write_markers_and_scope_reports_them(paths):
    service.save_profile(paths, 7, "G", {})
    assert service.set_haqengine_option(paths, 7, "auto", True)["ok"] is True
    assert service.set_haqengine_option(paths, 7, "overlay", True)["ok"] is True
    assert service.set_haqengine_option(paths, 7, "engine_cap", True)["ok"] is True
    assert service.set_haqengine_option(paths, 7, "extra_image", True)["ok"] is True
    assert service.set_haqengine_option(paths, 7, "low_latency", True)["ok"] is True
    assert service.set_haqengine_option(paths, 7, "load_cap", 90)["ok"] is True
    assert (games_dir(paths) / "7.hq-loadcap").read_text().strip() == "90"
    assert service.get_scope(paths, 7, "G")["haqengine_options"] == {"auto": True, "overlay": True, "engine_cap": True, "extra_image": True, "low_latency": True, "load_cap": 90}
    assert service.get_scope(paths, None, None)["haqengine_options"]["auto"] is False


def test_haqengine_options_turn_off(paths):
    for name, on in [("auto", True), ("overlay", True), ("engine_cap", True), ("extra_image", True), ("low_latency", True), ("load_cap", 85)]:
        service.set_haqengine_option(paths, None, name, on)
    for name, off in [("auto", False), ("overlay", False), ("engine_cap", False), ("extra_image", False), ("low_latency", False), ("load_cap", 0)]:
        assert service.set_haqengine_option(paths, None, name, off)["ok"] is True
    assert not any(games_dir(paths).glob("default.hq-*"))


@pytest.mark.parametrize(
    "name,value",
    [("speed", True), ("auto", 1), ("overlay", "yes"), ("load_cap", 70), ("load_cap", True), ("load_cap", 90.0), ("engine_cap", None)],
)
def test_haqengine_options_reject_bad_values(paths, name, value):
    assert service.set_haqengine_option(paths, None, name, value)["ok"] is False
    assert not any(games_dir(paths).glob("default.hq-*")) if games_dir(paths).exists() else True


def test_delete_profile_removes_haqengine_options(paths):
    service.save_profile(paths, 7, "G", {})
    service.set_haqengine_option(paths, 7, "overlay", True)
    service.set_haqengine_option(paths, 7, "load_cap", 90)
    service.delete_profile(paths, 7, "G")
    assert not any(games_dir(paths).glob("7.hq-*"))


def test_repeated_reset_keeps_the_original_backup(paths, tmp_path):
    add_dll(tmp_path)
    paths.config_path.parent.mkdir(parents=True)
    original = "version = 2\n[global]\nallow_fp16 = false\n# mine\n"
    paths.config_path.write_text(original, encoding="utf-8")
    for _ in range(5):
        assert service.reset_lsfg_config(paths)["ok"] is True
    backups = sorted(paths.config_path.parent.glob("conf.toml.haqgen-backup-*"))
    assert [b.read_text(encoding="utf-8") for b in backups] == [original]


def test_two_resets_in_the_same_second_keep_both_backups(paths, tmp_path, monkeypatch):
    add_dll(tmp_path)
    paths.config_path.parent.mkdir(parents=True)
    monkeypatch.setattr(service.time, "strftime", lambda fmt, *a: "20261212-120000")
    paths.config_path.write_text("version = 2\n# first\n", encoding="utf-8")
    service.reset_lsfg_config(paths)
    paths.config_path.write_text("version = 2\n# second\n", encoding="utf-8")
    service.reset_lsfg_config(paths)
    texts = {b.read_text(encoding="utf-8") for b in paths.config_path.parent.glob("conf.toml.haqgen-backup-*")}
    assert texts == {"version = 2\n# first\n", "version = 2\n# second\n"}


def test_renamed_game_still_finds_its_profile(paths):
    assert service.save_profile(paths, 42, "Old Name", {"multiplier": 3})["ok"] is True
    scope = service.get_scope(paths, 42, "New Name")
    assert scope["scope"] == "game"
    assert scope["profile"]["multiplier"] == 3
    assert service.get_profile(paths, 42, "New Name")["multiplier"] == 3


def test_saving_a_renamed_game_updates_its_profile_instead_of_adding_one(paths):
    service.save_profile(paths, 42, "Old Name", {"multiplier": 3})
    service.save_profile(paths, 42, "New Name", {"multiplier": 4})
    names = [p.name for p in load_config(paths.config_path).profiles if p.name.startswith("HaqGen 42 ")]
    assert names == ["HaqGen 42 Old Name"]
    assert service.get_scope(paths, 42, "New Name")["profile"]["multiplier"] == 4


def test_deleting_a_renamed_game_removes_its_profile(paths):
    service.save_profile(paths, 42, "Old Name", {})
    assert service.delete_profile(paths, 42, "New Name")["ok"] is True
    assert not any(p.name.startswith("HaqGen 42 ") for p in load_config(paths.config_path).profiles)


def test_profile_marker_for_another_game_is_ignored(paths):
    service.save_profile(paths, 42, "Game", {})
    (games_dir(paths) / "42.profile").write_text("HaqGen Default\n", encoding="utf-8")
    assert service.get_scope(paths, 42, "Game")["scope"] == "game"


@pytest.mark.parametrize("app_id, name", [("7", "G"), (7, 5), (-1, "G"), (True, "G"), (7, "x" * 201)])
def test_read_calls_reject_bad_input(paths, app_id, name):
    with pytest.raises(ValueError):
        service.get_profile(paths, app_id, name)
    with pytest.raises(ValueError):
        service.get_scope(paths, app_id, name)


def test_get_scope_accepts_the_default_scope_and_an_unnamed_game(paths):
    assert service.get_scope(paths, None, None)["scope"] == "default"
    assert service.get_scope(paths, 7, "")["scope"] == "default"


@pytest.mark.parametrize("bad", [float("inf"), float("nan"), "3", True])
def test_save_profile_rejects_non_numeric_multiplier(paths, bad):
    assert service.save_profile(paths, 7, "G", {"multiplier": bad})["ok"] is False


def test_reset_of_a_clean_config_says_so(paths, tmp_path):
    add_dll(tmp_path)
    first = service.reset_lsfg_config(paths)
    assert first["ok"] is True and first.get("unchanged") is False
    again = service.reset_lsfg_config(paths)
    assert again["ok"] is True and again["backup"] is None and again["unchanged"] is True
