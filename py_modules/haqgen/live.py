"""What a running game was actually started with, read from the environment the launcher gave it.

Settings that need a restart are saved straight away, so the panel can show a saved value that the
running game does not use yet. Comparing the two tells the panel when a restart is still pending.
"""

from pathlib import Path

APP_ID_KEYS = ("SteamAppId", "SteamGameId", "STEAM_COMPAT_APP_ID")


def _environ(pid_dir: Path) -> dict[str, str] | None:
    try:
        raw = (pid_dir / "environ").read_bytes()
    except OSError:
        return None
    env = {}
    for item in raw.split(b"\0"):
        key, sep, value = item.partition(b"=")
        if sep:
            env[key.decode("utf-8", "replace")] = value.decode("utf-8", "replace")
    return env


def _cap(env: dict[str, str]) -> int:
    for key in ("HAQENGINE_CAP", "DXVK_FRAME_RATE", "VKD3D_FRAME_RATE"):
        value = env.get(key, "")
        if value.isdigit():
            return int(value)
    return 0


def launched_with(app_id: int, proc: Path = Path("/proc")) -> dict | None:
    """The engine, FPS cap and Gamescope compatibility the game's launcher set, or None when unknown.

    None means no process of the game was started through the HaqGen launcher, so there is nothing to compare.
    """
    wanted = str(int(app_id))
    try:
        pids = [p for p in proc.iterdir() if p.name.isdigit()]
    except OSError:
        return None
    for pid_dir in pids:
        env = _environ(pid_dir)
        if not env or "LSFGVK_CONFIG" not in env:
            continue
        if not any(env.get(key) == wanted for key in APP_ID_KEYS):
            continue
        if env.get("HAQENGINE") == "1":
            engine = "haqengine"
        elif env.get("DISABLE_LSFGVK") == "1":
            engine = "off"
        else:
            engine = "lsfg"
        return {
            "engine": engine,
            "fps_cap": _cap(env),
            "gamescope_compat": env.get("ENABLE_GAMESCOPE_WSI") == "0",
        }
    return None
