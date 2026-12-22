from haqgen.live import launched_with


def _proc(tmp_path, pid, env):
    d = tmp_path / str(pid)
    d.mkdir()
    (d / "environ").write_bytes(b"\0".join(f"{k}={v}".encode() for k, v in env.items()) + b"\0")


BASE = {"LSFGVK_CONFIG": "/home/deck/.config/lsfg-vk/conf.toml", "SteamAppId": "4732690"}


def test_unknown_when_game_not_started_by_launcher(tmp_path):
    _proc(tmp_path, 10, {"SteamAppId": "4732690"})
    assert launched_with(4732690, tmp_path) is None


def test_reads_lsfg_with_cap_and_gamescope(tmp_path):
    _proc(tmp_path, 10, {**BASE, "LSFGVK_PROFILE": "HaqGen Default", "DXVK_FRAME_RATE": "30", "ENABLE_GAMESCOPE_WSI": "0"})
    assert launched_with(4732690, tmp_path) == {"engine": "lsfg", "fps_cap": 30, "gamescope_compat": True}


def test_reads_haqengine_and_engine_cap(tmp_path):
    _proc(tmp_path, 10, {**BASE, "HAQENGINE": "1", "DISABLE_LSFGVK": "1", "HAQENGINE_CAP": "40"})
    assert launched_with(4732690, tmp_path) == {"engine": "haqengine", "fps_cap": 40, "gamescope_compat": False}


def test_reads_off(tmp_path):
    _proc(tmp_path, 10, {**BASE, "DISABLE_LSFGVK": "1", "VKD3D_FRAME_RATE": "30"})
    assert launched_with(4732690, tmp_path)["engine"] == "off"


def test_ignores_other_games_and_unreadable_entries(tmp_path):
    _proc(tmp_path, 10, {**BASE, "SteamAppId": "3513350", "HAQENGINE": "1"})
    (tmp_path / "11").mkdir()
    (tmp_path / "self").mkdir()
    assert launched_with(4732690, tmp_path) is None
