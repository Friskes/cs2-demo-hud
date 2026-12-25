"""Последние матчи аккаунта через запущенный Steam, без входа: процесс на пару секунд представляется CS2 (appid 730).

Запускается отдельным процессом: Steam считает его запущенной CS2, пока он жив, а Valve отвечает на запрос
только одному клиенту CS2, поэтому сама игра в это время должна быть закрыта. Печатает JSON в stdout:
{"matches": [{"url", "matchtime", "info"}]} или {"error", "message"}. info: байты .dem.info в base64.
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
import sys
import time
from pathlib import Path

PROTO_FLAG = 0x80000000
MSG_CLIENT_WELCOME = 4004
MSG_CLIENT_HELLO = 4006
MSG_MATCH_LIST = 9139
MSG_REQUEST_RECENT_GAMES = 9141
GC_INTERFACE = b"SteamGameCoordinator001"
HELLO_WAIT_SEC = 1.0
LIST_TIMEOUT_SEC = 4.0
LIST_ATTEMPTS = 5
GAME_MODE_WINGMAN = 10
GAME_TYPE_MAPS = {
    0: "de_warden", 1: "de_dust2", 2: "de_train", 3: "de_ancient", 4: "de_inferno", 5: "de_nuke", 6: "de_vertigo",
    7: "de_mirage", 8: "cs_office", 9: "de_poseidon", 10: "de_eldorado", 11: "de_sanctum", 12: "de_cache",
    13: "de_stronghold", 14: "de_boulder", 15: "de_anubis", 16: "de_tuscan", 18: "de_fachwerk", 19: "cs_shelter",
    20: "de_overpass", 21: "de_cbble", 22: "de_canals",
}


def _varint(value: int) -> bytes:
    out = bytearray()
    while True:
        b = value & 0x7F
        value >>= 7
        out.append(b | (0x80 if value else 0))
        if not value:
            return bytes(out)


def _fields(buf: bytes):
    """Поля протобафа: (номер, тип, значение); у вложенных сообщений и строк значение в байтах."""
    i, n = 0, len(buf)
    while i < n:
        key = shift = 0
        while True:
            b = buf[i]
            i += 1
            key |= (b & 0x7F) << shift
            shift += 7
            if not b & 0x80:
                break
        field, wire = key >> 3, key & 7
        if wire == 0:
            val = shift = 0
            while True:
                b = buf[i]
                i += 1
                val |= (b & 0x7F) << shift
                shift += 7
                if not b & 0x80:
                    break
            yield field, wire, val
        elif wire == 2:
            ln = shift = 0
            while True:
                b = buf[i]
                i += 1
                ln |= (b & 0x7F) << shift
                shift += 7
                if not b & 0x80:
                    break
            yield field, wire, buf[i:i + ln]
            i += ln
        elif wire == 1:
            yield field, wire, buf[i:i + 8]
            i += 8
        elif wire == 5:
            yield field, wire, buf[i:i + 4]
            i += 4
        else:
            raise ValueError(f"unsupported wire type {wire}")


def _packed_ints(wire: int, val) -> list[int]:
    if wire == 0:
        return [val]
    out, i = [], 0
    while i < len(val):
        v = shift = 0
        while True:
            b = val[i]
            i += 1
            v |= (b & 0x7F) << shift
            shift += 7
            if not b & 0x80:
                break
        out.append(v)
    return out


def map_from_game_type(game_type: int) -> str:
    """Карта по game_type брони сервера: младший байт - режим, остальные биты - карта.

    Таблица битов как в CS Demo Manager (src/node/valve-match/get-map-name.ts); Valve может менять её между операциями.
    """
    bits = game_type >> 8
    if not bits or bits & (bits - 1):
        return ""
    idx = bits.bit_length() - 1
    if idx == 7 and game_type & 0xFF == GAME_MODE_WINGMAN:
        return "de_debris"
    return GAME_TYPE_MAPS.get(idx, "")


def parse_match_list(body: bytes) -> list[dict]:
    """CMsgGCCStrike15_v2_MatchList: ссылка на запись лежит в поле map последней roundstats матча, счёт - в её
    team_scores (12), карта - в watchablematchinfo.game_map (10), а если его нет, в reservation.game_type (2.2)."""
    out = []
    for field, wire, val in _fields(body):
        if field != 4 or wire != 2:
            continue
        match_time, url, game_map, scores, game_type = 0, "", "", [], 0
        for f2, w2, v2 in _fields(val):
            if f2 == 2 and w2 == 0:
                match_time = v2
            elif f2 == 3 and w2 == 2:
                for f3, w3, v3 in _fields(v2):
                    if f3 == 10 and w3 == 2:
                        game_map = v3.decode("utf-8", "replace")
            elif f2 in (4, 5) and w2 == 2:
                round_scores = []
                for f3, w3, v3 in _fields(v2):
                    if f3 == 3 and w3 == 2 and v3.startswith(b"http"):
                        url = v3.decode("utf-8", "replace")
                    elif f3 == 2 and w3 == 2:
                        game_type = next((v4 for f4, w4, v4 in _fields(v3) if f4 == 2 and w4 == 0), game_type)
                    elif f3 == 12 and w3 in (0, 2):
                        round_scores.extend(_packed_ints(w3, v3))
                if round_scores:
                    scores = round_scores
        if url:
            out.append({
                "url": url, "matchtime": match_time, "info": base64.b64encode(val).decode("ascii"),
                "map": game_map or map_from_game_type(game_type),
                "score": f"{scores[0]} : {scores[1]}" if len(scores) >= 2 else "",
            })
    return out


class _GameCoordinator:
    def __init__(self, ptr: int):
        self.ptr = ctypes.c_void_p(ptr)
        vtable = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        u32p = ctypes.POINTER(ctypes.c_uint32)
        self._send = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32)(vtable[0])
        self._available = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, u32p)(vtable[1])
        self._retrieve = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, u32p, ctypes.c_void_p, ctypes.c_uint32, u32p)(vtable[2])

    def send(self, msg_type: int, body: bytes) -> int:
        data = (msg_type | PROTO_FLAG).to_bytes(4, "little") + (0).to_bytes(4, "little") + body
        buf = ctypes.create_string_buffer(data, len(data))
        return self._send(self.ptr, msg_type | PROTO_FLAG, buf, len(data))

    def receive(self) -> tuple[int, bytes] | None:
        size = ctypes.c_uint32(0)
        if not self._available(self.ptr, ctypes.byref(size)):
            return None
        buf = ctypes.create_string_buffer(max(1, size.value))
        msg_type, got = ctypes.c_uint32(0), ctypes.c_uint32(0)
        if self._retrieve(self.ptr, ctypes.byref(msg_type), buf, size.value, ctypes.byref(got)) != 0:
            return None
        raw = buf.raw[: got.value]
        header_len = int.from_bytes(raw[4:8], "little") if len(raw) >= 8 else 0
        return msg_type.value & ~PROTO_FLAG, raw[8 + header_len:]


def _wait_for(dll, gc: _GameCoordinator, wanted: int, timeout: float) -> bytes | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        dll.SteamAPI_RunCallbacks()
        got = gc.receive()
        if got is not None and got[0] == wanted:
            return got[1]
        if got is None:
            time.sleep(0.05)
    return None


def fetch_recent_matches(cs2_dir: Path) -> dict:
    os.environ["SteamAppId"] = "730"
    os.environ["SteamGameId"] = "730"
    dll_path = cs2_dir / "game" / "bin" / "win64" / "steam_api64.dll"
    try:
        dll = ctypes.WinDLL(str(dll_path))
    except OSError as exc:
        return {"error": "no_steam_api", "message": f"cannot load {dll_path}: {exc}"}
    dll.SteamAPI_InitFlat.restype = ctypes.c_int
    dll.SteamAPI_InitFlat.argtypes = [ctypes.c_char_p]
    dll.SteamAPI_SteamUser_v023.restype = ctypes.c_void_p
    dll.SteamAPI_ISteamUser_BLoggedOn.restype = ctypes.c_bool
    dll.SteamAPI_ISteamUser_BLoggedOn.argtypes = [ctypes.c_void_p]
    dll.SteamAPI_ISteamUser_GetSteamID.restype = ctypes.c_uint64
    dll.SteamAPI_ISteamUser_GetSteamID.argtypes = [ctypes.c_void_p]
    dll.SteamAPI_GetHSteamUser.restype = ctypes.c_int32
    dll.SteamInternal_FindOrCreateUserInterface.restype = ctypes.c_void_p
    dll.SteamInternal_FindOrCreateUserInterface.argtypes = [ctypes.c_int32, ctypes.c_char_p]
    err = ctypes.create_string_buffer(1024)
    if dll.SteamAPI_InitFlat(err) != 0:
        detail = err.value.decode("utf-8", "replace").strip()
        return {"error": "steam_init", "message": "start Steam and sign in, then try again" + (f" ({detail})" if detail else "")}
    try:
        user = dll.SteamAPI_SteamUser_v023()
        if not user or not dll.SteamAPI_ISteamUser_BLoggedOn(user):
            return {"error": "not_logged_on", "message": "Steam is not signed in"}
        account_id = dll.SteamAPI_ISteamUser_GetSteamID(user) & 0xFFFFFFFF
        gc_ptr = dll.SteamInternal_FindOrCreateUserInterface(dll.SteamAPI_GetHSteamUser(), GC_INTERFACE)
        if not gc_ptr:
            return {"error": "no_gc", "message": "Steam did not give access to the game coordinator"}
        gc = _GameCoordinator(gc_ptr)
        request = b"\x08" + _varint(account_id)
        for _ in range(LIST_ATTEMPTS):
            gc.send(MSG_CLIENT_HELLO, b"")
            _wait_for(dll, gc, MSG_CLIENT_WELCOME, HELLO_WAIT_SEC)
            gc.send(MSG_REQUEST_RECENT_GAMES, request)
            body = _wait_for(dll, gc, MSG_MATCH_LIST, LIST_TIMEOUT_SEC)
            if body is not None:
                return {"matches": parse_match_list(body), "account_id": account_id}
        return {"error": "gc_timeout", "message": "Valve did not answer. Close CS2 completely and try again"}
    finally:
        dll.SteamAPI_Shutdown()


def main(argv: list[str]) -> int:
    if len(argv) < 1:
        print(json.dumps({"error": "usage", "message": "gc_matchlist.py <cs2 dir>"}))
        return 2
    try:
        result = fetch_recent_matches(Path(argv[0]))
    except Exception as exc:
        result = {"error": "crash", "message": f"{type(exc).__name__}: {exc}"}
    print(json.dumps(result))
    sys.stdout.flush()
    return 0 if "matches" in result else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
