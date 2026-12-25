"""Скачивание демок матчей своего аккаунта напрямую с серверов Valve, без клиента CS2 и его требований обновиться.

Список матчей со ссылками берётся со страницы личных данных CS2 в Steam (gcpd), туда нужен вход: QR-код
подтверждается в мобильном приложении Steam, refresh token хранится зашифрованным ключом учётки Windows.
"""

from __future__ import annotations

import base64
import bz2
import calendar
import ctypes
import hashlib
import http.client
import http.cookiejar
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from tools.app_info import APP_NAME
from tools.extract_poc_data import CACHE_DIR

SESSION_PATH = CACHE_DIR / "steam_session.bin"
REMOTE_CACHE_PATH = CACHE_DIR / "remote_matches.json"
GCPD_TABS = (
    ("matchhistorypremier", "Premier"),
    ("matchhistorycompetitive", "Competitive"),
    ("matchhistorywingman", "Wingman"),
    ("matchhistoryscrimmage", "Scrimmage"),
)
GCPD_MAX_PAGES = 40
REPLAY_KEEP_DAYS = 31
DOWNLOAD_WORKERS = 2
RETRY_MAX_DELAY = 60.0
GONE_CONFIRMATIONS = 3
CORRUPT_LIMIT = 3
CHUNK = 1 << 18
DEM_MAGIC = b"PBDEMS2\x00"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
_REPLAY_RE = re.compile(r"https?://replay(\d+)\.valve\.net/730/(\d+)_(\d+)\.dem\.bz2")
_TIME_RE = re.compile(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) GMT")
_LOCAL_DEMO_RE = re.compile(r"^match730_(\d+)_(\d+)_\d+\.dem$", re.IGNORECASE)
_GCPD_TITLE_RE = re.compile(r"csgo_scoreboard_inner_left.*?<td[^>]*>\s*([^<]+?)\s*</td>", re.S)
_GCPD_MODE_RE = re.compile(r"^(Premier|Competitive|Wingman|Scrimmage)\s+", re.I)
_GCPD_SCORE_RE = re.compile(r"csgo_scoreboard_score[^>]*>\s*(\d+)\s*:\s*(\d+)")
_NET_ERRORS = (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError, socket.timeout)


class SteamAuthError(Exception):
    """Вход в Steam недействителен или отозван: нужен новый QR-код."""


class SteamClientError(Exception):
    """Запасной путь через запущенный Steam не сработал: Steam выключен, не вошёл или CS2 открыта."""


class DownloadStopped(Exception):
    pass


class _ReplayGone(Exception):
    pass


class _ReplayCorrupt(Exception):
    pass


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data: bytes, protect: bool) -> bytes:
    """Шифрование ключом текущей учётки Windows (DPAPI): с другой учётки или ПК токен не расшифровать."""
    buf = ctypes.create_string_buffer(data, len(data))
    src = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    dst = _Blob()
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(dst)):
        raise OSError("DPAPI call failed")
    try:
        return ctypes.string_at(dst.pbData, dst.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(dst.pbData, ctypes.c_void_p))


def _multipart(fields: dict) -> tuple[bytes, str]:
    boundary = "----demohud" + secrets.token_hex(8)
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8") for k, v in fields.items()
    ]
    return b"".join(parts) + f"--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


def _jwt_subject(token: str) -> str:
    try:
        payload = token.split(".")[1]
        return str(json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))).get("sub", ""))
    except (IndexError, ValueError):
        return ""


class SteamSession:
    """Вход на steamcommunity.com по QR-коду из мобильного Steam и куки для страницы истории матчей."""

    def __init__(self, path: Path = SESSION_PATH):
        self.path = path
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.steamid = ""
        self.refresh_token = ""
        self._cookies_ok = False
        try:
            saved = json.loads(_dpapi(self.path.read_bytes(), protect=False).decode("utf-8"))
            self.steamid = str(saved.get("steamid", ""))
            self.refresh_token = str(saved.get("refresh_token", ""))
        except (OSError, ValueError):
            pass

    @property
    def has_login(self) -> bool:
        return bool(self.refresh_token and self.steamid)

    def forget(self):
        self.steamid = self.refresh_token = ""
        self._cookies_ok = False
        self.jar.clear()
        try:
            self.path.unlink()
        except OSError:
            pass

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        blob = _dpapi(json.dumps({"steamid": self.steamid, "refresh_token": self.refresh_token}).encode("utf-8"), protect=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_bytes(blob)
        os.replace(tmp, self.path)

    def _auth_api(self, method: str, data: dict) -> dict:
        req = urllib.request.Request(
            f"https://api.steampowered.com/IAuthenticationService/{method}/v1/",
            data=urllib.parse.urlencode(data).encode(),
            headers={"Origin": "https://steamcommunity.com", "Referer": "https://steamcommunity.com/", "User-Agent": UA},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}").get("response") or {}

    def begin_qr(self) -> dict:
        """Новый QR-вход: challenge_url рисуется QR-кодом, client_id и request_id нужны для опроса."""
        got = self._auth_api(
            "BeginAuthSessionViaQR", {"device_friendly_name": APP_NAME, "platform_type": 2, "website_id": "Community"}
        )
        if not got.get("client_id") or not got.get("challenge_url"):
            raise SteamAuthError("Steam did not start a QR login")
        return got

    def poll_qr(self, client_id: str, request_id: str) -> dict:
        """Ответ опроса: done=True после подтверждения в телефоне, новый challenge_url, если Steam обновил QR."""
        got = self._auth_api("PollAuthSessionStatus", {"client_id": client_id, "request_id": request_id})
        token = str(got.get("refresh_token") or "")
        if token:
            self.refresh_token = token
            self.steamid = _jwt_subject(token)
            self._cookies_ok = False
            self._save()
            return {"done": True}
        return {"challenge_url": got.get("new_challenge_url"), "client_id": got.get("new_client_id")}

    def refresh_cookies(self):
        """Куки steamcommunity по refresh token, как это делает сам сайт (finalizelogin и перенос токена на домены)."""
        if not self.has_login:
            raise SteamAuthError("not logged in")
        sessionid = secrets.token_hex(12)
        body, ctype = _multipart(
            {"nonce": self.refresh_token, "sessionid": sessionid, "redir": "https://steamcommunity.com/login/home/?goto="}
        )
        headers = {"Content-Type": ctype, "Origin": "https://steamcommunity.com", "Referer": "https://steamcommunity.com/", "User-Agent": UA}
        with self.opener.open(urllib.request.Request("https://login.steampowered.com/jwt/finalizelogin", data=body, headers=headers), timeout=30) as resp:
            try:
                answer = json.loads(resp.read().decode("utf-8"))
            except ValueError as exc:
                raise SteamAuthError("unexpected finalizelogin answer") from exc
        if answer.get("error") or not answer.get("transfer_info"):
            raise SteamAuthError(f"login expired (error {answer.get('error')})")
        for transfer in answer["transfer_info"]:
            url = str(transfer.get("url", ""))
            fields = dict(transfer.get("params") or {})
            fields["steamID"] = answer.get("steamID") or self.steamid
            body, ctype = _multipart(fields)
            headers["Content-Type"] = ctype
            try:
                with self.opener.open(urllib.request.Request(url, data=body, headers=headers), timeout=30) as resp:
                    resp.read()
            except urllib.error.HTTPError:
                if "steamcommunity.com" in url:
                    raise
        self.jar.set_cookie(
            http.cookiejar.Cookie(
                0, "sessionid", sessionid, None, False, "steamcommunity.com", False, False, "/", True,
                True, None, False, None, None, {},
            )
        )
        if not any(c.name == "steamLoginSecure" and "steamcommunity" in c.domain for c in self.jar):
            raise SteamAuthError("Steam did not issue community cookies")
        self._cookies_ok = True

    def gcpd_page(self, tab: str, continue_token: str | None) -> dict | None:
        """Страница истории матчей одной вкладки (JSON с html и continue_token) или None, если вкладки нет."""
        if not self._cookies_ok:
            self.refresh_cookies()
        query = {"ajax": 1, "tab": tab}
        if continue_token:
            query["continue_token"] = continue_token
        url = f"https://steamcommunity.com/profiles/{self.steamid}/gcpd/730?{urllib.parse.urlencode(query)}"
        for attempt in range(2):
            req = urllib.request.Request(url, headers={"User-Agent": UA, "X-Requested-With": "XMLHttpRequest"})
            try:
                with self.opener.open(req, timeout=30) as resp:
                    final_url, body = resp.geturl(), resp.read()
            except urllib.error.HTTPError as exc:
                if exc.code in (400, 404):
                    return None
                raise
            on_page = "/gcpd/730" in final_url
            if on_page:
                try:
                    return json.loads(body.decode("utf-8"))
                except ValueError:
                    if attempt == 1:
                        return None
            if attempt == 0:
                self.refresh_cookies()
        raise SteamAuthError("Steam did not open the match history")


@dataclass
class ReplayInfo:
    url: str
    server: int
    match_id: str
    token: str
    played_at: int
    mode: str
    info: bytes = b""
    map_name: str = ""
    score: str = ""

    @property
    def file_name(self) -> str:
        return f"match730_{self.match_id}_{self.token}_{self.server}.dem"

    def to_dict(self) -> dict:
        return {
            "url": self.url, "server": self.server, "match_id": self.match_id, "token": self.token,
            "played_at": self.played_at, "mode": self.mode, "info": base64.b64encode(self.info).decode("ascii"),
            "map_name": self.map_name, "score": self.score,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "ReplayInfo":
        return cls(
            str(d["url"]), int(d["server"]), str(d["match_id"]), str(d["token"]), int(d.get("played_at") or 0),
            str(d.get("mode") or ""), base64.b64decode(d.get("info") or ""), str(d.get("map_name") or ""), str(d.get("score") or ""),
        )


def load_remote_replays() -> list[ReplayInfo]:
    """Матчи аккаунта со ссылкой на запись из прошлого чтения истории; записи старше REPLAY_KEEP_DAYS Valve уже удалила."""
    try:
        raw = json.loads(REMOTE_CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    horizon = time.time() - REPLAY_KEEP_DAYS * 86400
    out = []
    for d in raw if isinstance(raw, list) else []:
        try:
            r = ReplayInfo.from_dict(d)
        except (KeyError, ValueError, TypeError):
            continue
        if not r.played_at or r.played_at >= horizon:
            out.append(r)
    return out


def save_remote_replays(found: list[ReplayInfo]):
    """Дописывает найденные матчи к сохранённым: карта и счёт из прошлого чтения не теряются, если сейчас их нет."""
    merged = {r.url: r for r in load_remote_replays()}
    for r in found:
        old = merged.get(r.url)
        if old is not None:
            r.map_name = r.map_name or old.map_name
            r.score = r.score or old.score
            r.info = r.info or old.info
            if r.mode == "Recent":
                r.mode = old.mode
        merged[r.url] = r
    REMOTE_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = REMOTE_CACHE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps([r.to_dict() for r in merged.values()]), encoding="utf-8")
    os.replace(tmp, REMOTE_CACHE_PATH)


def list_recent_via_steam(cs2_dir: Path) -> list[ReplayInfo]:
    """Последние матчи (Valve отдаёт до 8) через запущенный Steam, отдельным процессом tools/gc_matchlist.py."""
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, "--gc-matchlist", str(cs2_dir)]
    else:
        cmd = [sys.executable, str(Path(__file__).with_name("gc_matchlist.py")), str(cs2_dir)]
    try:
        done = subprocess.run(
            cmd, capture_output=True, text=True, timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
    except subprocess.TimeoutExpired as exc:
        raise SteamClientError("Steam did not answer in 90 s") from exc
    lines = [ln for ln in (done.stdout or "").splitlines() if ln.strip().startswith("{")]
    try:
        answer = json.loads(lines[-1])
    except (IndexError, ValueError) as exc:
        raise SteamClientError(f"helper failed: {(done.stderr or done.stdout or '').strip()[-300:]}") from exc
    if "matches" not in answer:
        raise SteamClientError(str(answer.get("message") or answer.get("error") or "unknown error"))
    out = []
    for m in answer["matches"]:
        link = _REPLAY_RE.search(str(m.get("url", "")))
        if link is not None:
            info = base64.b64decode(m.get("info") or "")
            out.append(
                ReplayInfo(
                    link.group(0), int(link.group(1)), link.group(2), link.group(3), int(m.get("matchtime") or 0), "Recent",
                    info, str(m.get("map") or ""), str(m.get("score") or ""),
                )
            )
    return out


def parse_gcpd_html(html: str, mode: str) -> tuple[list[ReplayInfo], int]:
    """Матчи со ссылкой на запись и число строк матчей на странице (строки без ссылки значат, что запись удалена).

    Карта - первая ячейка таблицы матча ("Premier Mirage"), счёт - ячейка csgo_scoreboard_score; нет их - пусто.
    """
    out = []
    cells = html.split('class="val_left"')[1:]
    for cell in cells:
        link = _REPLAY_RE.search(cell)
        if link is None:
            continue
        stamp = _TIME_RE.search(cell)
        played = calendar.timegm(time.strptime(stamp.group(1), "%Y-%m-%d %H:%M:%S")) if stamp else 0
        title = _GCPD_TITLE_RE.search(cell)
        map_name = _GCPD_MODE_RE.sub("", title.group(1)).strip() if title else ""
        score = _GCPD_SCORE_RE.search(cell)
        out.append(
            ReplayInfo(
                link.group(0), int(link.group(1)), link.group(2), link.group(3), played, mode, b"", map_name,
                f"{score.group(1)} : {score.group(2)}" if score else "",
            )
        )
    return out, len(cells)


def local_match_keys(dirs: list[Path]) -> set[tuple[str, str]]:
    """(match_id, token) уже лежащих демок: CS2 называет их match730_<match>_<token>_<сервер>.dem."""
    keys = set()
    for d in dirs:
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for name in names:
            m = _LOCAL_DEMO_RE.match(name)
            if m:
                keys.add((m.group(1), m.group(2)))
    return keys


class ReplayDownloadJob:
    """Скачивает все доступные демки аккаунта, которых ещё нет на диске, и не сдаётся на сетевых сбоях.

    Обрыв связи, таймауты, 5xx и 429 повторяются бесконечно с паузой до RETRY_MAX_DELAY, файл докачивается
    с места обрыва (Range). Целостность: MD5 из заголовка x-goog-hash и заголовок PBDEMS2 после распаковки.
    Запись считается удалённой Valve только после GONE_CONFIRMATIONS ответов 403/404/410 подряд.
    on_event получает словари со статусом; события вызываются из рабочих потоков.
    """

    def __init__(
        self,
        session: SteamSession | None,
        dest_dir: Path,
        scan_dirs: list[Path],
        on_event: Callable[[dict], None],
        cs2_dir: Path | None = None,
        only: list[ReplayInfo] | None = None,
        list_only: bool = False,
    ):
        """session=None: список через запущенный Steam (cs2_dir обязателен), иначе история матчей по входу QR.

        only: скачать именно эти демки без чтения списка (кнопка в строке демки).
        """
        self.session = session
        self.cs2_dir = cs2_dir
        self.only = only
        self.list_only = list_only
        self._queue: list[ReplayInfo] = []
        self._taken: set[str] = set()
        self._total = 0
        self._accepting = True
        self.dest_dir = dest_dir
        self.scan_dirs = scan_dirs
        self.on_event = on_event
        self.stop_event = threading.Event()
        self._lock = threading.Lock()
        self._progress: dict[str, tuple[int, int]] = {}
        self._received = 0
        self._speed_mark = (time.monotonic(), 0)
        self._speed = 0.0

    def stop(self):
        self.stop_event.set()

    def _sleep(self, sec: float):
        if self.stop_event.wait(sec):
            raise DownloadStopped()

    def _emit(self, **event):
        self.on_event(event)

    def _retrying(self, what: str, fn: Callable):
        delay = 2.0
        while True:
            if self.stop_event.is_set():
                raise DownloadStopped()
            try:
                return fn()
            except _NET_ERRORS as exc:
                if isinstance(exc, urllib.error.HTTPError) and exc.code in (401, 403) and what == "history":
                    raise SteamAuthError("Steam refused the match history") from exc
                self._emit(phase="retry", message=f"{what}: network error, retrying in {int(delay)} s ({exc})")
                self._sleep(delay)
                delay = min(RETRY_MAX_DELAY, delay * 2)

    def _list_all(self) -> list[ReplayInfo]:
        if self.session is None:
            self._emit(phase="listing", message="Asking the running Steam for your last matches...")
            return list_recent_via_steam(self.cs2_dir) if self.cs2_dir is not None else []
        found: dict[str, ReplayInfo] = {}
        horizon = time.time() - REPLAY_KEEP_DAYS * 86400
        any_page = False
        for tab, label in GCPD_TABS:
            token = None
            for page in range(GCPD_MAX_PAGES):
                self._emit(phase="listing", message=f"Reading {label} match history, page {page + 1}...")
                answer = self._retrying("history", lambda: self.session.gcpd_page(tab, token))
                if answer is None or not answer.get("success", True):
                    break
                any_page = True
                replays, rows = parse_gcpd_html(str(answer.get("html") or ""), label)
                for r in replays:
                    found.setdefault(r.url, r)
                token = answer.get("continue_token")
                oldest = min((r.played_at for r in replays), default=0)
                if not token or (rows and not replays) or (oldest and oldest < horizon):
                    break
        if not any_page:
            raise RuntimeError("Steam returned no match history pages")
        return list(found.values())

    def _report_progress(self, name: str, done: int, total: int, delta: int):
        with self._lock:
            self._progress[name] = (done, total)
            self._received += delta
            now = time.monotonic()
            t0, b0 = self._speed_mark
            if now - t0 >= 1.0:
                self._speed = (self._received - b0) / (now - t0)
                self._speed_mark = (now, self._received)
            got = sum(d for d, _ in self._progress.values())
            want = sum(t for _, t in self._progress.values() if t)
        self._emit(phase="bytes", name=name, file_done=done, file_total=total, done_bytes=got, total_bytes=want, speed=self._speed)

    def _download_once(self, info: ReplayInfo, part: Path) -> str:
        """Одна попытка скачать .bz2 до конца с места обрыва; возвращает ожидаемый MD5 (hex) или ''."""
        have = part.stat().st_size if part.exists() else 0
        headers = {"User-Agent": UA}
        if have:
            headers["Range"] = f"bytes={have}-"
        try:
            resp = urllib.request.urlopen(urllib.request.Request(info.url, headers=headers), timeout=30)
        except urllib.error.HTTPError as exc:
            if exc.code == 416 and have:
                part.unlink()
                raise ConnectionError("range not satisfiable, restarting the file") from exc
            if exc.code in (403, 404, 410):
                raise _ReplayGone() from exc
            raise
        with resp:
            md5_hex = ""
            for item in (resp.headers.get("x-goog-hash") or "").split(","):
                key, _, val = item.strip().partition("=")
                if key == "md5" and val:
                    md5_hex = base64.b64decode(val + "=" * (-len(val) % 4)).hex()
            length = int(resp.headers.get("Content-Length") or 0)
            if resp.status == 206:
                total = int((resp.headers.get("Content-Range") or "/0").rsplit("/", 1)[-1] or 0) or have + length
                mode = "ab"
            else:
                have, total, mode = 0, length, "wb"
            with open(part, mode) as out:
                while True:
                    if self.stop_event.is_set():
                        raise DownloadStopped()
                    chunk = resp.read(CHUNK)
                    if not chunk:
                        break
                    out.write(chunk)
                    have += len(chunk)
                    self._report_progress(info.file_name, have, total, len(chunk))
        if total and have != total:
            raise ConnectionError(f"connection closed at {have} of {total} bytes")
        return md5_hex

    def _unpack(self, part: Path, final: Path, played_at: int):
        tmp = final.with_name(final.name + ".part")
        try:
            with bz2.open(part, "rb") as src, open(tmp, "wb") as dst:
                head = src.read(CHUNK)
                if not head.startswith(DEM_MAGIC):
                    raise _ReplayCorrupt("not a CS2 demo")
                dst.write(head)
                shutil.copyfileobj(src, dst, CHUNK)
        except _ReplayCorrupt:
            tmp.unlink(missing_ok=True)
            raise
        except (EOFError, ValueError) as exc:
            tmp.unlink(missing_ok=True)
            raise _ReplayCorrupt(str(exc)) from exc
        except OSError as exc:
            tmp.unlink(missing_ok=True)
            if exc.errno is not None:
                raise
            raise _ReplayCorrupt(str(exc)) from exc
        os.replace(tmp, final)
        if played_at:
            os.utime(final, (played_at, played_at))

    def fetch(self, info: ReplayInfo) -> Path:
        final = self.dest_dir / info.file_name
        part = self.dest_dir / (info.file_name + ".bz2.part")
        gone = corrupt = 0
        delay = 2.0
        while True:
            if self.stop_event.is_set():
                raise DownloadStopped()
            try:
                md5_hex = self._download_once(info, part)
                if md5_hex:
                    with open(part, "rb") as fh:
                        if hashlib.file_digest(fh, "md5").hexdigest() != md5_hex:
                            raise _ReplayCorrupt("checksum mismatch")
                self._emit(phase="unpack", name=info.file_name)
                self._unpack(part, final, info.played_at)
                part.unlink(missing_ok=True)
                if info.info:
                    final.with_name(final.name + ".info").write_bytes(info.info)
                return final
            except _ReplayGone:
                gone += 1
                if gone >= GONE_CONFIRMATIONS:
                    raise
                self._sleep(5.0)
            except _ReplayCorrupt as exc:
                part.unlink(missing_ok=True)
                corrupt += 1
                self._emit(phase="retry", message=f"{info.file_name}: damaged download ({exc}), downloading again")
                if corrupt >= CORRUPT_LIMIT:
                    raise
            except _NET_ERRORS as exc:
                self._emit(phase="retry", message=f"{info.file_name}: network error, retrying in {int(delay)} s ({exc})")
                self._emit(phase="file_wait", name=info.file_name, message=f"network error, retry in {int(delay)} s")
                self._sleep(delay)
                delay = min(RETRY_MAX_DELAY, delay * 2)

    def enqueue(self, info: ReplayInfo) -> bool:
        """Добавляет демку в очередь идущей загрузки; False, если загрузка уже заканчивается и нужна новая."""
        with self._lock:
            if not self._accepting:
                return False
            if info.url not in self._taken and all(q.url != info.url for q in self._queue):
                self._queue.append(info)
                self._total += 1
        self._emit(phase="queued", total=self._total, already=0, names=[info.file_name])
        return True

    def run(self):
        """Список (без only), потом скачивание по DOWNLOAD_WORKERS файлов сразу. Итог приходит событием phase=finished.

        list_only: только прочитать список матчей аккаунта и сохранить его (серые строки нескачанных демок).
        """
        result = {"downloaded": 0, "already": 0, "gone": 0, "failed": 0}
        try:
            if self.only is None:
                found = self._list_all()
                try:
                    save_remote_replays(found)
                except OSError:
                    pass
                self._emit(phase="listed", replays=[r.to_dict() for r in found])
                if self.list_only:
                    self._emit(phase="finished", list_only=True, **result)
                    return
                have = local_match_keys(self.scan_dirs)
                missing = sorted((r for r in found if (r.match_id, r.token) not in have), key=lambda r: r.played_at, reverse=True)
                result["already"] = len(found) - len(missing)
            else:
                have = local_match_keys(self.scan_dirs)
                missing = [r for r in self.only if (r.match_id, r.token) not in have]
            with self._lock:
                for r in missing:
                    if all(q.url != r.url for q in self._queue):
                        self._queue.append(r)
                self._total = len(self._queue)
                queued_names = [r.file_name for r in self._queue]
            self._emit(phase="queued", total=self._total, already=result["already"], names=queued_names)
            failures: list[str] = []

            def worker():
                while True:
                    with self._lock:
                        if not self._queue:
                            return
                        info = self._queue.pop(0)
                        self._taken.add(info.url)
                    played = time.strftime("%d.%m %H:%M", time.localtime(info.played_at)) if info.played_at else ""
                    self._emit(phase="file", name=info.file_name, label=f"{info.mode} {played}".strip())
                    try:
                        path = self.fetch(info)
                        with self._lock:
                            result["downloaded"] += 1
                            self._progress.pop(info.file_name, None)
                        self._emit(phase="file_done", name=info.file_name, path=str(path), done=result["downloaded"], total=self._total)
                    except _ReplayGone:
                        with self._lock:
                            result["gone"] += 1
                            self._progress.pop(info.file_name, None)
                        self._emit(phase="file_end", name=info.file_name, outcome="gone")
                    except _ReplayCorrupt as exc:
                        with self._lock:
                            result["failed"] += 1
                            failures.append(f"{info.file_name}: {exc}")
                            self._progress.pop(info.file_name, None)
                        self._emit(phase="file_end", name=info.file_name, outcome="failed")

            self.dest_dir.mkdir(parents=True, exist_ok=True)
            while True:
                threads = [threading.Thread(target=self._guarded, args=(worker,), daemon=True) for _ in range(DOWNLOAD_WORKERS)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
                with self._lock:
                    if not self._queue or self.stop_event.is_set():
                        self._accepting = False
                        break
            if self.stop_event.is_set():
                raise DownloadStopped()
            self._emit(phase="finished", failures=failures, **result)
        except DownloadStopped:
            self._emit(phase="stopped", **result)
        except SteamAuthError as exc:
            self._emit(phase="auth", message=str(exc))
        except SteamClientError as exc:
            self._emit(phase="error", message=f"running Steam: {exc}")
        except Exception as exc:
            self._emit(phase="error", message=f"{type(exc).__name__}: {exc}")

    def _guarded(self, fn: Callable):
        try:
            fn()
        except DownloadStopped:
            pass
        except Exception as exc:
            self.stop_event.set()
            self._emit(phase="error", message=f"{type(exc).__name__}: {exc}")
