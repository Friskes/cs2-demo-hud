from __future__ import annotations

import json
import os
import re
import threading
import urllib.request
import zipfile
from pathlib import Path

from tools.extract_poc_data import CACHE_DIR, DemoParser, _is_na, _to_list, find_cs2_dir, find_steam_dir

LIBRARY_CACHE_PATH = CACHE_DIR / "library.json"
AVATAR_DIR = CACHE_DIR / "avatars"
DEMO_SUFFIXES = (".dem", ".dem.zst", ".zip")
SUMMARY_VERSION = 1
STEAMID64_BASE = 76561197960265728
_STEAMID_RE = re.compile(r'"(7656\d{13})"')
_WHEEL_BIND_RE = re.compile(r'"(MWHEELUP|MWHEELDOWN)"\s+"([^"]*)"')


def default_demo_dirs() -> list[Path]:
    dirs: list[Path] = []
    cs2 = find_cs2_dir()
    if cs2 is not None:
        dirs.append(cs2 / "game" / "csgo" / "replays")
    dirs.append(Path.home() / "Downloads")
    return dirs


def local_steam_ids() -> set[str]:
    """SteamID аккаунтов, входивших в Steam на этом ПК: по ним в списке отмечаются свои матчи."""
    steam = find_steam_dir()
    if steam is None:
        return set()
    try:
        return set(_STEAMID_RE.findall((steam / "config" / "loginusers.vdf").read_text(encoding="utf-8", errors="ignore")))
    except OSError:
        return set()


def local_wheel_binds() -> dict[str, tuple[set[str], set[str]]]:
    """Команды CS2 на колесе вверх и вниз для аккаунтов этого ПК, по SteamID. В файле игры лежат только отличия от стандартных."""
    steam = find_steam_dir()
    out: dict[str, tuple[set[str], set[str]]] = {}
    for path in (steam / "userdata").glob("*/730/local/cfg/cs2_user_keys_0_slot0.vcfg") if steam else ():
        account = path.parents[3].name
        try:
            binds = {"MWHEELUP": "invprev", "MWHEELDOWN": "invnext"} | dict(
                _WHEEL_BIND_RE.findall(path.read_text(encoding="utf-8", errors="replace"))
            )
        except OSError:
            continue
        if account.isdigit():
            up, down = ({cmd.strip() for cmd in binds[key].split(";")} for key in ("MWHEELUP", "MWHEELDOWN"))
            out[str(STEAMID64_BASE + int(account))] = (up, down)
    return out


def list_demo_files(dirs: list[Path]) -> list[Path]:
    seen: set[str] = set()
    out: list[Path] = []
    for d in dirs:
        try:
            entries = list(d.iterdir())
        except OSError:
            continue
        for p in entries:
            name = p.name.lower()
            if not name.endswith(DEMO_SUFFIXES) or name == "truepov_active.dem" or not p.is_file():
                continue
            if name.endswith(".zip") and not _zip_has_demo(p):
                continue
            key = os.path.normcase(str(p.resolve()))
            if key not in seen:
                seen.add(key)
                out.append(p)
    return out


def _file_key(p: Path) -> str:
    st = p.stat()
    return f"{os.path.normcase(str(p.resolve()))}|{st.st_size}|{int(st.st_mtime)}"


def _read_varint(buf: bytes, i: int) -> tuple[int, int]:
    shift = val = 0
    while True:
        b = buf[i]
        i += 1
        val |= (b & 0x7F) << shift
        if not b & 0x80:
            return val, i
        shift += 7


def read_match_time(dem: Path) -> int | None:
    """Время матча из .dem.info рядом с MM-демкой (поле matchtime протобафа CDataGCCStrike15_v2_MatchInfo)."""
    info = dem.with_name(dem.name + ".info")
    try:
        buf = info.read_bytes()
    except OSError:
        return None
    i = 0
    try:
        while i < len(buf):
            key, i = _read_varint(buf, i)
            field, wire = key >> 3, key & 7
            if wire == 0:
                val, i = _read_varint(buf, i)
                if field == 2:
                    return val
            elif wire == 1:
                i += 8
            elif wire == 2:
                ln, i = _read_varint(buf, i)
                i += ln
            elif wire == 5:
                i += 4
            else:
                return None
    except IndexError:
        return None
    return None


def map_display_name(map_name: str) -> str:
    base = map_name.split("/")[-1]
    for pref in ("de_", "cs_", "ar_", "dz_"):
        if base.startswith(pref):
            base = base[len(pref):]
            break
    return base.replace("_", " ").title() or map_name


def _records(tbl) -> list[dict]:
    if tbl is None:
        return []
    if hasattr(tbl, "to_dict"):
        return tbl.to_dict("records")
    cols = {k: _to_list(v) for k, v in tbl.items()}
    n = max((len(v) for v in cols.values()), default=0)
    return [{k: (v[i] if i < len(v) else None) for k, v in cols.items()} for i in range(n)]


def _zip_has_demo(p: Path) -> bool:
    try:
        with zipfile.ZipFile(p) as zf:
            return any(n.lower().endswith((".dem", ".dem.zst")) for n in zf.namelist())
    except (OSError, zipfile.BadZipFile):
        return False


def _demo_source(server_name: str) -> str:
    s = server_name.lower()
    if "valve" in s:
        return "Valve"
    if "faceit" in s:
        return "FACEIT"
    return "Other"


def summarize_demo(p: Path) -> dict:
    """Карточка демки без полного разбора: карта, счёт, игроки с K/D/A. На MM-демку уходит меньше секунды."""
    st = p.stat()
    summary: dict = {
        "v": SUMMARY_VERSION,
        "path": str(p),
        "size": st.st_size,
        "mtime": int(st.st_mtime),
        "match_time": read_match_time(p) or int(st.st_mtime),
        "map": "",
        "source": "Other",
        "duration_sec": 0,
        "rounds": 0,
        "scores": {},
        "players": [],
        "indexed": False,
    }
    if not p.name.lower().endswith(".dem"):
        return summary
    parser = DemoParser(str(p))
    header = parser.parse_header()
    summary["map"] = str(header.get("map_name", ""))
    summary["source"] = _demo_source(str(header.get("server_name", "")))
    try:
        end_ticks = [int(r["tick"]) for r in _records(parser.parse_event("round_end")) if not _is_na(r.get("tick"))]
    except Exception:
        end_ticks = []
    if end_ticks:
        last = max(end_ticks)
        summary["duration_sec"] = int(last / 64)
        summary["rounds"] = len(set(end_ticks))
        props = ["name", "team_num", "kills_total", "deaths_total", "assists_total", "team_rounds_total"]
        rows = _records(parser.parse_ticks(props, ticks=[last + 64])) or _records(parser.parse_ticks(props, ticks=[last]))
        for r in rows:
            team = 0 if _is_na(r.get("team_num")) else int(r["team_num"])
            if team not in (2, 3):
                continue
            if not _is_na(r.get("team_rounds_total")):
                summary["scores"][str(team)] = int(r["team_rounds_total"])
            summary["players"].append(
                {
                    "steamid": str(r.get("steamid", "")),
                    "name": "" if _is_na(r.get("name")) else str(r["name"]),
                    "team": team,
                    "k": 0 if _is_na(r.get("kills_total")) else int(r["kills_total"]),
                    "d": 0 if _is_na(r.get("deaths_total")) else int(r["deaths_total"]),
                    "a": 0 if _is_na(r.get("assists_total")) else int(r["assists_total"]),
                }
            )
    else:
        for r in _records(parser.parse_player_info()):
            team = 0 if _is_na(r.get("team_number")) else int(r["team_number"])
            if team in (2, 3):
                summary["players"].append(
                    {"steamid": str(r.get("steamid", "")), "name": str(r.get("name", "")), "team": team, "k": 0, "d": 0, "a": 0}
                )
    summary["players"].sort(key=lambda pl: (pl["team"], -pl["k"], pl["d"]))
    summary["indexed"] = True
    return summary


class DemoLibraryCache:
    """Сводки демок на диске: ключ — путь, размер и время файла, поэтому изменённый файл разберётся заново."""

    def __init__(self, path: Path = LIBRARY_CACHE_PATH):
        self.path = path
        self._lock = threading.Lock()
        self._data: dict[str, dict] = {}
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._data = {k: v for k, v in raw.items() if isinstance(v, dict) and v.get("v") == SUMMARY_VERSION}
        except (OSError, ValueError):
            pass

    def get(self, p: Path) -> dict | None:
        try:
            key = _file_key(p)
        except OSError:
            return None
        with self._lock:
            return self._data.get(key)

    def put(self, p: Path, summary: dict):
        try:
            key = _file_key(p)
        except OSError:
            return
        with self._lock:
            self._data[key] = summary

    def save(self):
        with self._lock:
            payload = json.dumps(self._data, ensure_ascii=False)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, self.path)


def avatar_path(steamid: str) -> Path:
    return AVATAR_DIR / f"{steamid}.jpg"


def fetch_avatar(steamid: str, timeout: float = 6.0) -> Path | None:
    """Скачивает аватар через мини-профиль Steam (открытый JSON, без API-ключа) и кладёт в кэш.

    Steam отвечает 429 на частые запросы: вызывающий код должен делать паузы и повторять позже.
    """
    if not steamid.startswith("7656"):
        return None
    dst = avatar_path(steamid)
    if dst.exists():
        return dst
    account_id = int(steamid) - STEAMID64_BASE
    req = urllib.request.Request(
        f"https://steamcommunity.com/miniprofile/{account_id}/json", headers={"User-Agent": "cs2-demo-hud"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        info = json.loads(resp.read().decode("utf-8", errors="ignore"))
    url = str(info.get("avatar_url") or "")
    if not url:
        return None
    url = url.replace("_full.jpg", "_medium.jpg")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "cs2-demo-hud"}), timeout=timeout) as resp:
        data = resp.read()
    AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, dst)
    return dst
