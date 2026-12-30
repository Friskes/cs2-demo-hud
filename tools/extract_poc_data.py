from __future__ import annotations

import bisect
import hashlib
import json
import math
import os
import re
import struct
import subprocess
import sys
import threading
import types
import winreg
import zipfile
from array import array
from pathlib import Path
from typing import Callable

import lz4.block
import pyarrow as pa
import pyarrow.compute as pc
import vpk
from PySide6.QtGui import QImage

from tools.aim_lines import attack_lags, collect_aim_lines

KEY_W = 1 << 0
KEY_A = 1 << 1
KEY_S = 1 << 2
KEY_D = 1 << 3
KEY_SHIFT = 1 << 4
KEY_CTRL = 1 << 5
KEY_SPACE = 1 << 6
KEY_LMB = 1 << 7
KEY_RMB = 1 << 8
KEY_E = 1 << 9
KEY_R = 1 << 10
KEY_F = 1 << 11
KEY_SLOT1 = 1 << 12
KEY_SLOT2 = 1 << 13
KEY_SLOT3 = 1 << 14
KEY_SLOT4 = 1 << 15
KEY_SLOT5 = 1 << 16
SLOT_KEYS = (KEY_SLOT1, KEY_SLOT2, KEY_SLOT3, KEY_SLOT4, KEY_SLOT5)
SLOT_FLASH_TICKS = 16
ACCURATE_SPEED_RATIO = 0.34
VOICE_MERGE_GAP_TICKS = 20

_FIREARM_SPEEDS: dict[str, tuple[int, int]] = {
    "deagle": (230, 230),
    "desert eagle": (230, 230),
    "revolver": (220, 220),
    "r8 revolver": (220, 220),
    "elite": (240, 240),
    "dual berettas": (240, 240),
    "fiveseven": (240, 240),
    "five-seven": (240, 240),
    "glock": (240, 240),
    "glock-18": (240, 240),
    "hkp2000": (240, 240),
    "p2000": (240, 240),
    "usp_silencer": (240, 240),
    "usp-s": (240, 240),
    "p250": (240, 240),
    "cz75a": (240, 240),
    "cz75-auto": (240, 240),
    "tec9": (240, 240),
    "tec-9": (240, 240),
    "mag7": (225, 225),
    "mag-7": (225, 225),
    "nova": (220, 220),
    "sawedoff": (210, 210),
    "sawed-off": (210, 210),
    "xm1014": (215, 215),
    "bizon": (240, 240),
    "pp-bizon": (240, 240),
    "mac10": (240, 240),
    "mac-10": (240, 240),
    "mp7": (220, 220),
    "mp5sd": (235, 235),
    "mp5-sd": (235, 235),
    "mp9": (240, 240),
    "p90": (230, 230),
    "ump45": (230, 230),
    "ump-45": (230, 230),
    "ak47": (215, 215),
    "ak-47": (215, 215),
    "aug": (220, 150),
    "famas": (220, 220),
    "galilar": (215, 215),
    "galil ar": (215, 215),
    "m4a1": (225, 225),
    "m4a4": (225, 225),
    "m4a1_silencer": (225, 225),
    "m4a1-s": (225, 225),
    "sg556": (210, 150),
    "sg 553": (210, 150),
    "m249": (195, 195),
    "negev": (150, 150),
    "awp": (200, 100),
    "g3sg1": (215, 120),
    "scar20": (215, 120),
    "scar-20": (215, 120),
    "ssg08": (230, 230),
    "ssg 08": (230, 230),
}


_NADE_WEAPON_CODES: dict[str, str] = {
    "hegrenade": "he",
    "flashbang": "flash",
    "smokegrenade": "smoke",
    "molotov": "molly",
    "incgrenade": "inc",
    "decoy": "decoy",
}


def get_weapon_max_speed(weapon_name: str | None, is_scoped: bool = False) -> tuple[int, bool]:
    w = str(weapon_name or "").strip().lower()
    if w.startswith("weapon_"):
        w = w[7:]
    pair = _FIREARM_SPEEDS.get(w)
    if pair is not None:
        return (pair[1] if is_scoped else pair[0], True)
    if any(g in w for g in ("grenade", "flashbang", "molotov", "smoke", "decoy", "incendiary")):
        return (245, False)
    return (250, False)


_PISTOLS = frozenset(
    (
        "deagle", "desert eagle", "revolver", "r8 revolver", "elite", "dual berettas",
        "fiveseven", "five-seven", "glock", "glock-18", "hkp2000", "p2000",
        "usp_silencer", "usp-s", "p250", "cz75a", "cz75-auto", "tec9", "tec-9",
    )
)


def get_weapon_slot(weapon_name: str | None) -> int:
    """Номер слота (1-5), которым игрок достаёт это оружие; 0, если оружия нет."""
    w = str(weapon_name or "").strip().lower()
    if not w:
        return 0
    if w.startswith("weapon_"):
        w = w[7:]
    if w in _PISTOLS:
        return 2
    if w in _FIREARM_SPEEDS:
        return 1
    if "c4" in w:
        return 5
    if any(g in w for g in ("grenade", "flashbang", "molotov", "smoke", "decoy", "incendiary")):
        return 4
    return 3


MOUSE_FLAG_SCOPED = 1
MOUSE_FLAG_NEW_LIFE = 2
READY_DRAW = 1
READY_RELOAD = 2
WHEEL_NEXT = 1
WHEEL_PREV = 2
WHEEL_JUMP = 3
WHEEL_GAP_TICKS = 5
_JUMP_BIT = 2
_NO_PING = 0xFFFFFF
_WHEEL_NADES = ("high explosive grenade", "flashbang", "smoke grenade", "decoy grenade")
_M_YAW = 0.022
IMPACT_SHOTGUN_DEFS = frozenset({25, 27, 29, 35})
IMPACT_MAX_LAT = 80.0
IMPACT_MIN_DZ = -40.0
IMPACT_MAX_DZ = 130.0
IMPACT_KEEP_TARGET_TICKS = 64
IMPACT_SEEN_BEFORE_TICKS = 48
IMPACT_SEEN_AFTER_TICKS = 16
IMPACT_KEEP_TARGET_SLACK = 24.0
IMPACT_HIT_MAX_LAT = 24.0
IMPACT_HIT_DZ = (-6.0, 80.0)
_HITBOX_HALF_W = 16.0
_HITBOX_H = 72.0
_NADE_PROJECTILE_CODES = {
    "CHEGrenadeProjectile": "he",
    "CFlashbangProjectile": "flash",
    "CSmokeGrenadeProjectile": "smoke",
    "CMolotovProjectile": "molly",
    "CDecoyProjectile": "decoy",
}
BOMB_PLANT_TICKS = 200
BOMB_DEFUSE_TICKS = 640
BOMB_DEFUSE_KIT_TICKS = 320
KILL_FEED_FLAGS = ("headshot", "penetrated", "noscope", "thrusmoke", "attackerblind", "assistedflash", "attackerinair")
NADE_PATH_STEP_TICKS = 2
NADE_REST_TICKS = 96
NADE_MIN_TRAVEL = 48.0


def _wrap_deg(a: float) -> float:
    return (a + 180.0) % 360.0 - 180.0


def _build_mouse_tracks(ticks_col, sids, alives, dxs, dys, pitches, yaws, scoped, sid_get, n_players: int) -> tuple[list[dict], str]:
    """Движение мыши и угол взгляда по тикам для каждого игрока.

    Пишем только тики, где игрок жив и что-то сдвинулось: кэш растёт на единицы МБ, а не на десятки.
    Нет usercmd в демке (часть сторонних серверов): dx/dy восстанавливаем из поворота взгляда при сенсе 1.
    """
    per_player: list[list[tuple]] = [[] for _ in range(n_players)]
    has_usercmd = False
    for t_raw, sid_raw, alive_raw, dx_r, dy_r, p_r, y_r, sc_r in zip(ticks_col, sids, alives, dxs, dys, pitches, yaws, scoped):
        if sid_raw is None:
            continue
        p_idx = sid_get(sid_raw)
        if p_idx is None:
            continue
        if not alive_raw or _is_na(p_r) or _is_na(y_r):
            per_player[p_idx].append((int(t_raw), None))
            continue
        dx_i = 0 if _is_na(dx_r) else int(dx_r)
        dy_i = 0 if _is_na(dy_r) else int(dy_r)
        if dx_i or dy_i:
            has_usercmd = True
        per_player[p_idx].append((int(t_raw), (dx_i, dy_i, float(p_r), float(y_r), 1 if sc_r else 0)))

    tracks: list[dict] = []
    for rows in per_player:
        rows.sort(key=lambda r: r[0])
        t_l: list[int] = []
        dx_l: list[int] = []
        dy_l: list[int] = []
        p_l: list[int] = []
        y_l: list[int] = []
        f_l: list[int] = []
        prev = None
        new_life = True
        for ti, st in rows:
            if st is None:
                prev = None
                new_life = True
                continue
            dx_i, dy_i, p_f, y_f, sc = st
            if not has_usercmd and prev is not None:
                dx_i = int(round(-_wrap_deg(y_f - prev[1]) / _M_YAW))
                dy_i = int(round((p_f - prev[0]) / _M_YAW))
            flags = (MOUSE_FLAG_SCOPED if sc else 0) | (MOUSE_FLAG_NEW_LIFE if new_life else 0)
            changed = (
                new_life
                or dx_i
                or dy_i
                or abs(p_f - prev[0]) > 0.004
                or abs(_wrap_deg(y_f - prev[1])) > 0.004
                or sc != prev[2]
            )
            prev = (p_f, y_f, sc)
            new_life = False
            if not changed:
                continue
            t_l.append(ti)
            dx_l.append(dx_i)
            dy_l.append(dy_i)
            p_l.append(int(round(p_f * 100)))
            y_l.append(int(round(y_f * 100)))
            f_l.append(flags)
        tracks.append({"t": t_l, "dx": dx_l, "dy": dy_l, "p": p_l, "y": y_l, "f": f_l})
    return tracks, ("usercmd" if has_usercmd else "angles")


class _SourceRandom:
    """CUniformRandomStream из Source: этим генератором CS2 раскладывает разброс пули по seed из fire_bullets."""

    _IA, _IM, _IQ, _IR, _NTAB = 16807, 2147483647, 127773, 2836, 32
    _NDIV = 1 + (_IM - 1) // _NTAB

    def __init__(self, seed: int):
        seed = (seed + 2**31) % 2**32 - 2**31
        self._idum = seed if seed < 0 else -seed
        self._iy = 0
        self._iv = [0] * self._NTAB

    def _step(self):
        k = self._idum // self._IQ
        self._idum = self._IA * (self._idum - k * self._IQ) - self._IR * k
        if self._idum < 0:
            self._idum += self._IM

    def uniform(self, lo: float, hi: float) -> float:
        if self._idum <= 0 or not self._iy:
            self._idum = max(1, -self._idum)
            for j in range(self._NTAB + 7, -1, -1):
                self._step()
                if j < self._NTAB:
                    self._iv[j] = self._idum
            self._iy = self._iv[0]
        self._step()
        j = self._iy // self._NDIV
        self._iy = self._iv[j]
        self._iv[j] = self._idum
        return min(self._iy / self._IM, 1.0 - 1.2e-7) * (hi - lo) + lo


def _bullet_direction(
    pitch: float, yaw: float, seed: int, inaccuracy: float, spread: float, def_idx: int, recoil_index: float
) -> tuple[float, float, float]:
    """Единичный вектор полёта пули с разбросом, как его считает CS2 (сверено с bullet_damage: ошибка ~0.03°)."""
    rng = _SourceRandom(seed + 1)
    r1 = rng.uniform(0.0, 1.0)
    a1 = rng.uniform(0.0, 2.0 * math.pi)
    r2 = rng.uniform(0.0, 1.0)
    a2 = rng.uniform(0.0, 2.0 * math.pi)
    if def_idx == 28 and recoil_index < 3.0:
        j = 3
        while j > recoil_index:
            r1 *= r1
            r2 *= r2
            j -= 1
        r1, r2 = 1.0 - r1, 1.0 - r2
    sx = math.cos(a1) * r1 * inaccuracy + math.cos(a2) * r2 * spread
    sy = math.sin(a1) * r1 * inaccuracy + math.sin(a2) * r2 * spread
    sp, cp = math.sin(math.radians(pitch)), math.cos(math.radians(pitch))
    sw, cw = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
    d = (cp * cw + sx * sw + sy * sp * cw, cp * sw - sx * cw + sy * sp * sw, -sp + sy * cp)
    ln = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]) or 1.0
    return d[0] / ln, d[1] / ln, d[2] / ln


def _project_on_target(
    origin: tuple[float, float, float], d: tuple[float, float, float], target: tuple[float, float, float]
) -> tuple[float, float, float] | None:
    """Где луч пули проходит вертикальную плоскость через ноги цели поперёк линии стрельбы.

    Возвращает (смещение вправо от цели, высота над её ногами, дальность по горизонтали) или None, если цель позади.
    """
    hx, hy = target[0] - origin[0], target[1] - origin[1]
    dist = math.hypot(hx, hy)
    if dist < 1.0:
        return None
    nx, ny = hx / dist, hy / dist
    dn = d[0] * nx + d[1] * ny
    if dn < 0.05:
        return None
    t = dist / dn
    px, py, pz = origin[0] + d[0] * t, origin[1] + d[1] * t, origin[2] + d[2] * t
    return (px - target[0]) * ny - (py - target[1]) * nx, pz - target[2], dist


def _collect_ready_spans(
    tick_slices: list[tuple[int, int, int]],
    p_idxs: list[int | None],
    n_players: int,
    next_attack_col: list,
    game_time_col: list,
    reload_col: list,
    ammo_col: list,
) -> list[list[list]]:
    """Когда предмет в руках ещё не готов, по игрокам: [тик начала, тик готовности, READY_*, доля до зачисления патронов * 1000].

    Готовность берётся у самой игры (m_flNextAttack): она сдвигает её при доставании любого предмета и в начале перезарядки.
    """
    spans: list[list[list]] = [[] for _ in range(n_players)]
    last_ready: list[float | None] = [None] * n_players
    reload_ammo: list[float | None] = [None] * n_players
    for tick, start, end in tick_slices:
        for i in range(start, end):
            p_idx, ready, now = p_idxs[i], next_attack_col[i], game_time_col[i]
            if p_idx is None or ready is None or now is None or ready != ready:
                continue
            reloading, ammo = bool(reload_col[i]), ammo_col[i]
            prev, last_ready[p_idx] = last_ready[p_idx], ready
            if prev is not None and ready != prev and ready - now > 0.05:
                kind = READY_RELOAD if reloading else READY_DRAW
                spans[p_idx].append([tick, round(tick + (ready - now) * 64.0, 1), kind, 0])
                reload_ammo[p_idx] = ammo if reloading else None
            elif reload_ammo[p_idx] is not None:
                span = spans[p_idx][-1]
                if not reloading or tick >= span[1]:
                    reload_ammo[p_idx] = None
                elif ammo is not None and ammo > reload_ammo[p_idx]:
                    span[3] = round(1000.0 * (tick - span[0]) / (span[1] - span[0]))
                    reload_ammo[p_idx] = None
    return spans


def _rows_with(col, bits: int | None = None) -> list[int]:
    """Номера строк, где число в колонке не ноль, а с bits - где в нём есть эти биты."""
    if col is None:
        return []
    col = pc.fill_null(col, 0)
    if bits is not None:
        col = pc.bit_wise_and(col, pa.scalar(bits, col.type))
    return pc.indices_nonzero(col).to_pylist()


def _wheel_rank(weapon: str) -> tuple[int, int]:
    """Место в списке, по которому колесо листает оружие: слот, Zeus после ножа, гранаты в порядке клавиш 6-0."""
    w = weapon.lower()
    slot = get_weapon_slot(w)
    if slot != 4:
        return slot, int("zeus" in w)
    return slot, _WHEEL_NADES.index(w) if w in _WHEEL_NADES else len(_WHEEL_NADES)


def _collect_weapon_scroll(
    select_rows: list[int], ticks: list, sids: list, alives: list, weapons: list, inventories, sid_get, n_players: int
) -> list[list[list[int]]]:
    """Листание оружия колесом по игрокам: [тик, WHEEL_NEXT или WHEEL_PREV]. Сами щелчки в демку не пишутся.

    Соседнее оружие подряд в одну сторону дают и колесо, и пальцы, прокатанные по цифрам. У колеса между шагами чаще всего 1-3
    тика, у пальцев 4 и больше, поэтому сначала по игроку решается, крутит ли он колесо, и лишь потом засчитываются шаги.
    """
    steps: list[list[tuple[int, int, int]]] = [[] for _ in range(n_players)]
    for i in select_rows:
        p_idx = sid_get(sids[i])
        prev = next((j for j in range(i - 1, max(-1, i - 65), -1) if sids[j] == sids[i]), i)
        was, now = weapons[prev], weapons[i]
        if p_idx is None or not alives[i] or _is_na(was) or _is_na(now) or was == now:
            continue
        ring = sorted({w for w in inventories[i] or () if w}, key=_wheel_rank)
        if len(ring) >= 3 and was in ring and now in ring:
            shift = (ring.index(now) - ring.index(was)) % len(ring)
            steps[p_idx].append((int(ticks[i]), 1 if shift == 1 else -1 if shift == len(ring) - 1 else 0, len(ring)))
    out: list[list[list[int]]] = [[] for _ in range(n_players)]
    for p_idx, p_steps in enumerate(steps):
        gaps = [t1 - t0 if d0 and d0 == d1 else 999 for (t0, d0, _), (t1, d1, _) in zip(p_steps, p_steps[1:])]
        fast, slow = sum(g <= 3 for g in gaps), sum(6 <= g <= 13 for g in gaps)
        full = [d for _, d, size in p_steps if size >= 5]
        wheel_only = len(full) >= 30 and full.count(0) <= 0.05 * len(full)
        if not wheel_only and fast < max(8, slow):
            continue
        near = [min(pair) <= WHEEL_GAP_TICKS for pair in zip([999, *gaps], [*gaps, 999])]
        out[p_idx] = [[t, WHEEL_NEXT if d > 0 else WHEEL_PREV] for (t, d, _), quick in zip(p_steps, near) if d and (quick or wheel_only)]
    return out


def _collect_pings(handles, sids, ticks: list, steamids: list[str]) -> list[list[int]]:
    """Тики меток по игрокам: на каждую новую метку у игрока меняется ссылка на неё."""
    if handles is None:
        return [[] for _ in steamids]
    out = []
    for sid in steamids:
        rows = pc.indices_nonzero(pc.equal(sids, pa.scalar(int(sid), sids.type)))
        own = handles.take(rows)
        fresh = pc.and_(pc.not_equal(own[1:], own[:-1]), pc.not_equal(own[1:], _NO_PING))
        out.append([int(ticks[rows[k + 1].as_py()]) for k in pc.indices_nonzero(fresh).to_pylist()])
    return out


def _extract_bullets(parser: DemoParser, sid_get, n_players: int, frames: list) -> tuple[list, list, dict]:
    """Выстрелы для разбора спрея, следы пуль на ближайшем враге и задержка картинки врага при попаданиях (attack_lags).

    bullets: [тик, угол пули (взгляд + отдача), угол взгляда, оружие, номер пули в очереди * 100, разброс * 1e5],
    углы в сотых градуса; разброс - inaccuracy из fire_bullets (движение, отдача прошлых выстрелов, воздух, присед).
    impacts: [тик, цель, вбок * 10, высота * 10, часть тела или -1 при промахе, дальность, оружие]. Разброс
    восстановлен по seed, поэтому промахи тоже точные; попадания берутся из bullet_damage и player_bullet_hit.
    Промах привязывается только к врагу, которого стрелок видел рядом по времени: спам по невидимым целям не в счёт.
    """
    bullets: list[list[list[int]]] = [[] for _ in range(n_players)]
    impacts: list[list[list[int]]] = [[] for _ in range(n_players)]
    if n_players == 0:
        return bullets, impacts, {}
    try:
        evs = dict(parser.parse_events(["fire_bullets", "bullet_damage", "player_bullet_hit"], player=["pitch", "yaw"]))
    except Exception:
        evs = {}

    def idx_of(sid):
        if _is_na(sid):
            return None
        got = sid_get(sid)
        return got if got is not None else sid_get(str(sid))

    pbh = evs.get("player_bullet_hit") or {}
    n_pbh = len(_to_list(pbh.get("tick")))
    hit_info: dict[int, list[tuple]] = {}
    for t, grp, vx, vy, vz in zip(
        _col(pbh, "tick", n_pbh),
        _col(pbh, "hit_group", n_pbh, 0),
        _col(pbh, "victim_pos_x", n_pbh),
        _col(pbh, "victim_pos_y", n_pbh),
        _col(pbh, "victim_pos_z", n_pbh),
    ):
        if _is_na(t):
            continue
        pos = None if any(_is_na(v) for v in (vx, vy, vz)) else (float(vx), float(vy), float(vz))
        hit_info.setdefault(int(t), []).append((0 if _is_na(grp) else int(grp), pos))

    bd = evs.get("bullet_damage") or {}
    n_bd = len(_to_list(bd.get("tick")))
    damage: dict[tuple[int, int], list[tuple]] = {}
    for t, asid, vsid, ax, ay, dx, dy, dz, dist in zip(
        _col(bd, "tick", n_bd),
        _col(bd, "attacker_steamid", n_bd),
        _col(bd, "victim_steamid", n_bd),
        _col(bd, "shoot_ang_x", n_bd),
        _col(bd, "shoot_ang_y", n_bd),
        _col(bd, "damage_dir_x", n_bd),
        _col(bd, "damage_dir_y", n_bd),
        _col(bd, "damage_dir_z", n_bd),
        _col(bd, "distance", n_bd),
    ):
        if _is_na(t):
            continue
        same_tick = hit_info.get(int(t))
        grp, vpos = same_tick.pop(0) if same_tick else (0, None)
        a_idx, v_idx = idx_of(asid), idx_of(vsid)
        if a_idx is None or v_idx is None or any(_is_na(v) for v in (ax, ay, dx, dy, dz, dist)):
            continue
        damage.setdefault((a_idx, int(t)), []).append(
            (float(ax), float(ay), v_idx, (float(dx), float(dy), float(dz)), float(dist), vpos, grp)
        )
    lags = attack_lags(
        _col(bd, "tick", n_bd),
        *([idx_of(sid) for sid in _col(bd, name, n_bd)] for name in ("attacker_steamid", "victim_steamid")),
        *(_col(bd, name, n_bd) for name in ("attack_tick_count", "attack_tick_frac", "render_tick_count", "render_tick_frac")),
    )

    frame_ticks = [f[0] for f in frames]
    frame_cache: dict[int, dict[int, tuple]] = {}

    def frame_players(i: int) -> dict[int, tuple]:
        got = frame_cache.get(i)
        if got is None:
            got = {p[0]: (p[1], p[2], p[3], int(p[5]), p[6] == 1) for p in frames[i][2]}
            frame_cache[i] = got
        return got

    def players_at(tick: int) -> dict[int, tuple]:
        if not frame_ticks:
            return {}
        i1 = min(len(frame_ticks) - 1, bisect.bisect_left(frame_ticks, tick))
        i0 = max(0, i1 - 1)
        f0, f1 = frame_players(i0), frame_players(i1)
        t0, t1 = frame_ticks[i0], frame_ticks[i1]
        u = 0.0 if t1 <= t0 else max(0.0, min(1.0, (tick - t0) / (t1 - t0)))
        out = {}
        for p_idx, b in f1.items():
            a = f0.get(p_idx, b)
            out[p_idx] = (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u, b[3], b[4])
        return out

    def seen_by(shooter: int, enemy: int, tick: int) -> bool:
        lo = bisect.bisect_left(frame_ticks, tick - IMPACT_SEEN_BEFORE_TICKS)
        hi = bisect.bisect_right(frame_ticks, tick + IMPACT_SEEN_AFTER_TICKS)
        for fi in range(lo, hi):
            pst = next((p for p in frames[fi][2] if p[0] == enemy), None)
            if pst is not None and shooter in pst[9]:
                return True
        return False

    fb = evs.get("fire_bullets") or {}
    n_fb = len(_to_list(fb.get("tick")))
    rows = sorted(
        zip(
            _col(fb, "tick", n_fb),
            _col(fb, "user_steamid", n_fb),
            _col(fb, "angles_x", n_fb),
            _col(fb, "angles_y", n_fb),
            _col(fb, "user_pitch", n_fb),
            _col(fb, "user_yaw", n_fb),
            _col(fb, "item_def_index", n_fb, 0),
            _col(fb, "recoil_index", n_fb, 0.0),
            _col(fb, "origin_x", n_fb),
            _col(fb, "origin_y", n_fb),
            _col(fb, "origin_z", n_fb),
            _col(fb, "seed", n_fb),
            _col(fb, "inaccuracy", n_fb, 0.0),
            _col(fb, "spread", n_fb, 0.0),
        ),
        key=lambda r: -1 if _is_na(r[0]) else int(r[0]),
    )
    last_target: dict[int, tuple[int, int]] = {}
    for t, sid, bp, by, ep, ey, def_raw, rec_raw, ox, oy, oz, seed, inacc, spread in rows:
        if _is_na(t) or any(_is_na(v) for v in (bp, by, ep, ey)):
            continue
        p_idx = idx_of(sid)
        if p_idx is None:
            continue
        t_i = int(t)
        def_idx = 0 if _is_na(def_raw) else int(def_raw)
        rec_idx = 0.0 if _is_na(rec_raw) else float(rec_raw)
        bullets[p_idx].append(
            [
                t_i,
                int(round(bp * 100)),
                int(round(by * 100)),
                int(round(ep * 100)),
                int(round(ey * 100)),
                def_idx,
                int(round(rec_idx * 100)),
                0 if _is_na(inacc) else int(round(float(inacc) * 100000)),
            ]
        )
        if def_idx in IMPACT_SHOTGUN_DEFS or any(_is_na(v) for v in (ox, oy, oz, seed)):
            continue
        origin = (float(ox), float(oy), float(oz))
        here = players_at(t_i)
        me = here.get(p_idx)
        if me is None:
            continue
        hit = None
        for cand in damage.get((p_idx, t_i), []):
            if abs(cand[0] - bp) < 0.01 and abs(_wrap_deg(cand[1] - by)) < 0.01 and (hit is None or cand[4] < hit[4]):
                hit = cand
        if hit is not None:
            v_state = here.get(hit[2])
            if v_state is None or v_state[3] == me[3]:
                hit = None
        if hit is not None:
            _, _, v_idx, ddir, dist, vpos, grp = hit
            vpos = vpos or here[hit[2]][:3]
            hx, hy = vpos[0] - origin[0], vpos[1] - origin[1]
            h_len = math.hypot(hx, hy) or 1.0
            px, py, pz = (origin[k] + ddir[k] * dist for k in range(3))
            lat = ((px - vpos[0]) * hy - (py - vpos[1]) * hx) / h_len
            dz = pz - vpos[2]
            if abs(lat) > IMPACT_HIT_MAX_LAT or not IMPACT_HIT_DZ[0] <= dz <= IMPACT_HIT_DZ[1]:
                proj = _project_on_target(origin, ddir, vpos)
                if proj is None:
                    continue
                lat, dz = proj[0], proj[1]
            impacts[p_idx].append([t_i, v_idx, round(lat * 10), round(dz * 10), grp, round(h_len), def_idx])
            last_target[p_idx] = (t_i, v_idx)
            continue

        d = _bullet_direction(bp, by, int(seed), float(inacc or 0.0), float(spread or 0.0), def_idx, rec_idx)
        best = None
        options: dict[int, tuple] = {}
        for e_idx, e in here.items():
            if not e[4] or e[3] not in (2, 3) or e[3] == me[3] or me[3] not in (2, 3):
                continue
            proj = _project_on_target(origin, d, e[:3])
            if proj is None:
                continue
            lat, dz, dist = proj
            if abs(lat) > IMPACT_MAX_LAT or not IMPACT_MIN_DZ <= dz <= IMPACT_MAX_DZ or not seen_by(p_idx, e_idx, t_i):
                continue
            outside =math.hypot(max(0.0, abs(lat) - _HITBOX_HALF_W), max(0.0, -dz, dz - _HITBOX_H))
            options[e_idx] = (outside, dist, lat, dz)
            if best is None or (outside, dist) < options[best][:2]:
                best = e_idx
        if best is None:
            continue
        prev = last_target.get(p_idx)
        if (
            prev is not None
            and prev[1] != best
            and prev[1] in options
            and t_i - prev[0] <= IMPACT_KEEP_TARGET_TICKS
            and options[prev[1]][0] <= options[best][0] + IMPACT_KEEP_TARGET_SLACK
        ):
            best = prev[1]
        _, dist, lat, dz = options[best]
        impacts[p_idx].append([t_i, best, round(lat * 10), round(dz * 10), -1, round(dist), def_idx])
        last_target[p_idx] = (t_i, best)
    return bullets, impacts, lags


class _PositionTrack:
    """X/Y каждого живого игрока на каждом тике демки, чтобы считать скорость так же, как её считает игра."""

    def __init__(self, tbl, sid_get, n_players: int):
        cols = {k: tbl.get(k) for k in ("tick", "steamid", "X", "Y", "is_alive")}
        self.t0 = 0
        self.size = 0
        self.xs: list[array] = []
        self.ys: list[array] = []
        if n_players == 0 or any(v is None for v in cols.values()):
            return
        if isinstance(cols["tick"], (pa.Array, pa.ChunkedArray)):
            keep = pc.fill_null(cols["is_alive"], False)
            cols = {k: v.filter(keep) for k, v in cols.items()}
        ticks = _to_list(cols["tick"])
        if not ticks:
            return
        self.t0 = int(min(ticks))
        self.size = int(max(ticks)) - self.t0 + 1
        nan_row = array("d", [math.nan]) * self.size
        self.xs = [array("d", nan_row) for _ in range(n_players)]
        self.ys = [array("d", nan_row) for _ in range(n_players)]
        for t, sid, x, y, alive in zip(ticks, _to_list(cols["steamid"]), _to_list(cols["X"]), _to_list(cols["Y"]), _to_list(cols["is_alive"])):
            if not alive or x is None or y is None:
                continue
            p_idx = sid_get(sid)
            if p_idx is None:
                p_idx = sid_get(str(sid))
            if p_idx is not None:
                off = int(t) - self.t0
                self.xs[p_idx][off] = x
                self.ys[p_idx][off] = y

    def game_speed(self, p_idx: int, tick: int) -> float | None:
        """Скорость, по которой игра считает разброс выстрела на тике T: |P(T+1) - P(T-1)| * 32, ед/с.

        velocity_X/Y из демки отстаёт на ~1.5 тика и на контрстрейфе завышает скорость. None, если игрока
        нет на T-1 или T+1 (смерть, конец демки, пропуск тика).
        """
        o0, o1 = tick - 1 - self.t0, tick + 1 - self.t0
        if p_idx >= len(self.xs) or o0 < 0 or o1 >= self.size:
            return None
        xs, ys = self.xs[p_idx], self.ys[p_idx]
        x0, x1, y0, y1 = xs[o0], xs[o1], ys[o0], ys[o1]
        if x0 != x0 or x1 != x1 or y0 != y0 or y1 != y1:
            return None
        return math.hypot(x1 - x0, y1 - y0) * 32.0


def _extract_nade_paths(parser: DemoParser, sid_get, team_at: Callable[[int, int], int]) -> list[list]:
    """Полёт каждой гранаты от броска до места, где она взорвалась или легла, по позициям снаряда на каждом тике.

    Строка: [вид, игрок, команда, тик броска, тик конца, [[тик от броска, x, y], ...]], точки через
    NADE_PATH_STEP_TICKS. Конец: исчезновение снаряда, но не позже NADE_REST_TICKS после остановки
    (дым и декой лежат на месте ещё долго). Id снарядов переиспользуются, поэтому полёты делятся по разрывам в тиках.
    """
    try:
        tbl = parser.parse_grenades()
    except Exception:
        return []
    keys = ("grenade_type", "grenade_entity_id", "x", "y", "tick", "steamid")
    cols = {k: tbl.get(k) for k in keys}
    if any(v is None for v in cols.values()):
        return []
    if isinstance(cols["x"], (pa.Array, pa.ChunkedArray)):
        keep = pc.and_(pc.ends_with(cols["grenade_type"], "Projectile"), pc.invert(pc.is_nan(cols["x"])))
        cols = {k: v.filter(keep) for k, v in cols.items()}
    by_ent: dict[tuple[int, str], list[tuple[int, float, float, object]]] = {}
    for typ, eid, x, y, t, sid in zip(*(_to_list(cols[k]) for k in keys)):
        kind = _NADE_PROJECTILE_CODES.get(str(typ))
        if kind is None or any(_is_na(v) for v in (eid, x, y, t)):
            continue
        by_ent.setdefault((int(eid), kind), []).append((int(t), float(x), float(y), sid))

    paths: list[list] = []

    def add_path(kind: str, seg: list[tuple[int, float, float, object]]):
        if len(seg) < 2:
            return
        x0, y0 = seg[0][1], seg[0][2]
        if max(math.hypot(p[1] - x0, p[2] - y0) for p in seg) < NADE_MIN_TRAVEL:
            return
        last_move = max(
            (i for i in range(1, len(seg)) if math.hypot(seg[i][1] - seg[i - 1][1], seg[i][2] - seg[i - 1][2]) > 0.5),
            default=len(seg) - 1,
        )
        p_idx = None if _is_na(seg[0][3]) else sid_get(str(seg[0][3]))
        if p_idx is None:
            return
        t0 = seg[0][0]
        team = team_at(p_idx, t0)
        if kind == "molly" and team == 3:
            kind = "inc"
        pts = [
            [t - t0, round(x), round(y)]
            for i, (t, x, y, _) in enumerate(seg[: last_move + 1])
            if (t - t0) % NADE_PATH_STEP_TICKS == 0 or i == last_move
        ]
        paths.append([kind, p_idx, team, t0, min(seg[-1][0], seg[last_move][0] + NADE_REST_TICKS), pts])

    for (_, kind), pts in by_ent.items():
        pts.sort(key=lambda p: p[0])
        seg = [pts[0]]
        for prev, cur in zip(pts, pts[1:]):
            if cur[0] - prev[0] > 4:
                add_path(kind, seg)
                seg = []
            seg.append(cur)
        add_path(kind, seg)
    paths.sort(key=lambda p: p[3])
    return paths


class _LiteTable(dict):
    def reindex(self, columns=None, axis=None, *args, **kwargs):
        if columns is None and args:
            columns = args[0]
        if columns is None:
            return self
        return _LiteTable({c: self[c] for c in columns if c in self})

    def insert(self, loc, column, value, allow_duplicates=False):
        self[column] = value


class _LiteDataFrame:
    def __init__(self, cols):
        self.cols = cols
        self.columns = []

    def to_pandas(self, *args, **kwargs):
        return _LiteTable(zip(self.columns, self.cols))


class _LitePolars(types.ModuleType):
    def from_arrow(self, arr):
        return arr

    def DataFrame(self, cols=None, *args, **kwargs):
        return _LiteDataFrame(cols or [])


if not isinstance(sys.modules.get("polars"), _LitePolars):
    sys.modules["polars"] = _LitePolars("polars")

from demoparser2 import DemoParser


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def find_steam_dir() -> Path | None:
    for hive, subkey, val_name in (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
    ):
        try:
            with winreg.OpenKey(hive, subkey) as k:
                val, _ = winreg.QueryValueEx(k, val_name)
                if val:
                    p = Path(str(val))
                    if p.exists():
                        return p
        except OSError:
            continue
    fallback = Path(r"C:\Program Files (x86)\Steam")
    return fallback if fallback.exists() else None


def find_steam_exe() -> Path | None:
    steam_dir = find_steam_dir()
    if steam_dir is not None:
        exe = steam_dir / "steam.exe"
        if exe.exists():
            return exe
    fallback = Path(r"C:\Program Files (x86)\Steam\steam.exe")
    return fallback if fallback.exists() else None


def find_cs2_dir() -> Path | None:
    candidates: list[Path] = []
    steam_dir = find_steam_dir()
    if steam_dir is not None:
        vdf = steam_dir / "steamapps" / "libraryfolders.vdf"
        if vdf.exists():
            txt = vdf.read_text(encoding="utf-8", errors="ignore")
            blocks = re.split(r'\n\t"\d+"\s*\n', txt)
            prioritized: list[Path] = []
            others: list[Path] = []
            for blk in blocks:
                m = re.search(r'"path"\s+"([^"]+)"', blk)
                if not m:
                    continue
                lib = Path(m.group(1).replace("\\\\", "\\"))
                if '"730"' in blk:
                    prioritized.append(lib)
                else:
                    others.append(lib)
            for lib in prioritized + others:
                candidates.append(lib / "steamapps" / "common" / "Counter-Strike Global Offensive")
        candidates.append(steam_dir / "steamapps" / "common" / "Counter-Strike Global Offensive")
    candidates.append(Path(r"C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive"))

    seen: set[Path] = set()
    for c in candidates:
        if c in seen:
            continue
        seen.add(c)
        if (c / "game" / "bin" / "win64" / "cs2.exe").exists() or (c / "game" / "csgo").exists():
            return c
    return None


def get_cs2_pak01() -> Path | None:
    cs2 = find_cs2_dir()
    if cs2 is None:
        return None
    pak = cs2 / "game" / "csgo" / "pak01_dir.vpk"
    return pak if pak.exists() else None


_CS2_ENGLISH_PLACES: dict[str, str] | None = None


def _load_cs2_english_places() -> dict[str, str]:
    global _CS2_ENGLISH_PLACES
    if _CS2_ENGLISH_PLACES is not None:
        return _CS2_ENGLISH_PLACES
    lookup: dict[str, str] = {}
    try:
        pak_path = get_cs2_pak01()
        if pak_path is not None:
            pak = vpk.open(str(pak_path))
            if "resource/csgo_english.txt" in pak:
                raw = pak.get_file("resource/csgo_english.txt").read()
                txt = (
                    raw.decode("utf-16")
                    if raw[:2] in (b"\xff\xfe", b"\xfe\xff")
                    else raw.decode("utf-8", errors="replace")
                )
                for m in re.finditer(r'"([^"]+)"\s+"([^"]*)"', txt):
                    k = m.group(1).strip().lower()
                    v = m.group(2).strip()
                    if k and v:
                        lookup[k] = v
    except Exception:
        lookup = {}
    _CS2_ENGLISH_PLACES = lookup
    return lookup


def _format_place_name(raw_token: str, lookup: dict[str, str]) -> str:
    tok = raw_token.strip()
    if not tok:
        return ""
    found = lookup.get(tok.lower())
    if found:
        return found
    return re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", tok)


APP_DIR = get_app_dir()
MAPS_DIR = APP_DIR / "maps"
CACHE_DIR = APP_DIR / "cache"
_VTEX_BGRA8888 = 28

SUPPORTED_MAPS = [
    "de_ancient",
    "de_anubis",
    "de_cache",
    "de_cbble",
    "de_dust2",
    "de_inferno",
    "de_mirage",
    "de_nuke",
    "de_overpass",
    "de_train",
    "de_vertigo",
    "cs_italy",
    "cs_office",
]


def _is_na(v) -> bool:
    if v is None:
        return True
    if hasattr(v, "__iter__") and not isinstance(v, (str, bytes)):
        return False
    try:
        return math.isnan(float(v))
    except (TypeError, ValueError):
        return False


def _decode_vtex_to_png(data: bytes, png_out: Path) -> bool:
    num_blocks = struct.unpack_from("<I", data, 12)[0]
    data_end = 0
    w = h = 1024
    pixels = QImage.Format_RGBA8888
    for i in range(num_blocks):
        base = 16 + i * 12
        tag = data[base : base + 4]
        rel_off, sz = struct.unpack_from("<II", data, base + 4)
        abs_off = base + 4 + rel_off
        if tag == b"DATA":
            data_end = abs_off + sz
            w, h = struct.unpack_from("<HH", data, abs_off + 20)
            if data[abs_off + 26] == _VTEX_BGRA8888:
                pixels = QImage.Format_ARGB32
            break
    if not data_end:
        return False
    raw = data[data_end:]
    try:
        dec = lz4.block.decompress(raw, uncompressed_size=w * h * 4)
    except Exception:
        return False
    if len(dec) != w * h * 4:
        return False
    img = QImage(dec, w, h, w * 4, pixels).convertToFormat(QImage.Format_RGBA8888)
    return img.save(str(png_out), "PNG")


def _extract_vtex_embedded_jpg(data: bytes, jpg_out: Path) -> bool:
    idx = data.find(b"\x89PNG\r\n\x1a\n")
    if idx < 0:
        return False
    img = QImage.fromData(data[idx:])
    if img.isNull():
        return False
    return img.save(str(jpg_out), "JPG", 82)


def _parse_overview_txt(txt: str, map_name: str) -> dict:
    clean_txt = re.sub(r"//[^\r\n]*", "", txt)
    meta: dict = {
        "map_name": map_name,
        "pos_x": -2000.0,
        "pos_y": 3250.0,
        "scale": 5.5,
        "image": f"maps/{map_name}_radar.png",
        "lower_image": None,
        "lower_max_z": None,
        "bombs": {},
    }
    for key in ("pos_x", "pos_y", "scale"):
        m = re.search(rf'"{key}"\s+"([^"]+)"', clean_txt)
        if m:
            meta[key] = float(m.group(1))

    for site, kx, ky in (("A", "bombA_x", "bombA_y"), ("B", "bombB_x", "bombB_y")):
        mx = re.search(rf'"{kx}"\s+"([^"]+)"', clean_txt)
        my = re.search(rf'"{ky}"\s+"([^"]+)"', clean_txt)
        if mx and my:
            meta["bombs"][site] = [float(mx.group(1)), float(my.group(1))]

    m_lower = re.search(r'"lower"\s*\{([^}]*)\}', clean_txt, re.IGNORECASE | re.DOTALL)
    if m_lower:
        m_max = re.search(r'"AltitudeMax"\s+"([^"]+)"', m_lower.group(1), re.IGNORECASE)
        if m_max:
            meta["lower_max_z"] = float(m_max.group(1))
    return meta


def extract_map_overview(map_name: str, pak=None) -> dict:
    MAPS_DIR.mkdir(parents=True, exist_ok=True)
    meta_file = MAPS_DIR / f"{map_name}.json"
    png_out = MAPS_DIR / f"{map_name}_radar.png"
    lower_png_out = MAPS_DIR / f"{map_name}_lower_radar.png"
    bg_jpg_out = MAPS_DIR / f"{map_name}_bg.jpg"

    def _open_pak_if_needed():
        nonlocal pak
        if pak is None:
            pak_path = get_cs2_pak01()
            if pak_path is not None:
                pak = vpk.open(str(pak_path))
        return pak

    def _ensure_bg():
        if bg_jpg_out.exists():
            return
        p = _open_pak_if_needed()
        if p is None:
            return
        for res in ("360p", "720p"):
            shot_path = f"panorama/images/map_icons/screenshots/{res}/{map_name}_png.vtex_c"
            if shot_path in p:
                if _extract_vtex_embedded_jpg(p.get_file(shot_path).read(), bg_jpg_out):
                    return

    if meta_file.exists() and png_out.exists():
        _ensure_bg()
        return json.loads(meta_file.read_text(encoding="utf-8"))

    pak = _open_pak_if_needed()

    meta: dict = {
        "map_name": map_name,
        "pos_x": -2000.0,
        "pos_y": 3250.0,
        "scale": 5.5,
        "image": f"maps/{map_name}_radar.png",
        "lower_image": None,
        "lower_max_z": None,
        "bombs": {},
    }

    if pak is not None:
        txt_path = f"resource/overviews/{map_name}.txt"
        if txt_path in pak:
            txt = pak.get_file(txt_path).read().decode("utf-8", errors="replace")
            meta = _parse_overview_txt(txt, map_name)

        vtex_path = f"panorama/images/overheadmaps/{map_name}_radar_psd.vtex_c"
        if vtex_path in pak and not png_out.exists():
            _decode_vtex_to_png(pak.get_file(vtex_path).read(), png_out)

        lower_vtex_path = f"panorama/images/overheadmaps/{map_name}_lower_radar_psd.vtex_c"
        if lower_vtex_path in pak:
            if not lower_png_out.exists():
                _decode_vtex_to_png(pak.get_file(lower_vtex_path).read(), lower_png_out)
            if lower_png_out.exists():
                meta["lower_image"] = f"maps/{map_name}_lower_radar.png"

        _ensure_bg()

    meta_file.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def extract_all_active_maps() -> list[str]:
    pak_path = get_cs2_pak01()
    if pak_path is None:
        return []
    pak = vpk.open(str(pak_path))
    extracted = []
    for m in SUPPORTED_MAPS:
        if f"panorama/images/overheadmaps/{m}_radar_psd.vtex_c" in pak:
            extract_map_overview(m, pak=pak)
            extracted.append(m)
    return extracted


def _report_progress(progress_cb: Callable[[int], None] | None, pct: int, last: list[int]):
    if progress_cb is None:
        return
    clamped = max(0, min(100, int(pct)))
    if clamped != last[0]:
        last[0] = clamped
        progress_cb(clamped)


def resolve_demo_file(input_path: Path, progress_cb: Callable[[int], None] | None = None) -> Path:
    last = [-1]
    lower = input_path.name.lower()
    if lower.endswith(".dem"):
        _report_progress(progress_cb, 12, last)
        return input_path

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    if lower.endswith(".zst"):
        import zstandard as zstd

        out_dem = CACHE_DIR / input_path.name[:-4]
        if not out_dem.exists() or out_dem.stat().st_mtime < input_path.stat().st_mtime:
            _report_progress(progress_cb, 2, last)
            total_sz = max(1, input_path.stat().st_size)
            dctx = zstd.ZstdDecompressor()
            with input_path.open("rb") as fin, out_dem.open("wb") as fout:
                with dctx.stream_reader(fin) as reader:
                    while True:
                        chunk = reader.read(1024 * 1024)
                        if not chunk:
                            break
                        fout.write(chunk)
                        _report_progress(progress_cb, 2 + int(10 * min(1.0, fin.tell() / total_sz)), last)
        _report_progress(progress_cb, 12, last)
        return out_dem

    if lower.endswith(".zip"):
        with zipfile.ZipFile(input_path, "r") as zf:
            dem_members = [n for n in zf.namelist() if n.lower().endswith(".dem")]
            if not dem_members:
                raise ValueError(f"No .dem found inside zip: {input_path}")
            target_name = dem_members[0]
            out_dem = CACHE_DIR / Path(target_name).name
            if not out_dem.exists():
                _report_progress(progress_cb, 2, last)
                total_sz = max(1, zf.getinfo(target_name).file_size)
                done = 0
                with zf.open(target_name) as src, out_dem.open("wb") as dst:
                    while True:
                        chunk = src.read(1024 * 1024)
                        if not chunk:
                            break
                        dst.write(chunk)
                        done += len(chunk)
                        _report_progress(progress_cb, 2 + int(10 * min(1.0, done / total_sz)), last)
            _report_progress(progress_cb, 12, last)
            return out_dem

    raise ValueError(f"Unsupported demo file extension: {input_path.name}")


def get_cache_path(dem_path: Path) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    st = dem_path.stat()
    key = hashlib.md5(f"v30-fh16:{dem_path.name}:{st.st_size}:{int(st.st_mtime)}".encode()).hexdigest()[:10]
    return CACHE_DIR / f"{dem_path.stem}_{key}.json"


def find_c4_extractor() -> Path | None:
    roots = [APP_DIR]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass))
    for root in roots:
        for rel in ("tools/c4_extractor.exe", "c4_extractor.exe"):
            cand = root / rel
            if cand.is_file():
                return cand
    return None


def _start_c4_extractor(dem_path: Path) -> subprocess.Popen | None:
    exe = find_c4_extractor()
    if exe is None:
        return None
    kwargs: dict = {
        "stdout": subprocess.PIPE,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        return subprocess.Popen([str(exe), str(dem_path)], **kwargs)
    except OSError:
        return None


def _collect_c4_timeline(proc: subprocess.Popen | None, sid_to_idx: dict) -> list[list]:
    if proc is None:
        return []
    try:
        out_bytes, _ = proc.communicate(timeout=60)
    except Exception:
        try:
            proc.kill()
        except OSError:
            pass
        return []
    if proc.returncode != 0 or not out_bytes:
        return []
    try:
        raw = json.loads(out_bytes.decode("utf-8"))
    except Exception:
        return []

    sid_get = sid_to_idx.get
    out: list[list] = []
    for ev in raw.get("events") or ():
        if len(ev) < 7:
            continue
        tk, st, x, y, z, carrier_sid, spot_sids = ev[:7]
        c_idx = sid_get(str(carrier_sid), -1) if carrier_sid else -1
        if c_idx is None:
            c_idx = -1
        sp_idxs = [si for s in (spot_sids or ()) if (si := sid_get(str(s))) is not None]
        out.append([int(tk), str(st), float(x), float(y), float(z), int(c_idx), sp_idxs])
    return out


def _to_list(col) -> list:
    if col is None:
        return []
    if hasattr(col, "to_pylist"):
        return col.to_pylist()
    return list(col)


def _take_list(col, indices: list[int], pa_indices: pa.Array | None = None) -> list:
    if col is None:
        return [None] * len(indices)
    if hasattr(col, "take"):
        idx_arr = pa_indices if pa_indices is not None else pa.array(indices, type=pa.int32())
        return col.take(idx_arr).to_pylist()
    return [col[i] for i in indices]


def _col(tbl: dict, key: str, n: int, default=None):
    raw = tbl.get(key)
    return _to_list(raw) if raw is not None else [default] * n


def _extract_match_info_from_rows(
    ticks: list,
    team_nums: list,
    clan_names: list,
    rounds_total: list,
) -> dict:
    teams: dict[int, tuple[str, int]] = {}
    rows = sorted(zip(ticks, team_nums, clan_names, rounds_total), key=lambda x: int(x[0]))
    for _, team_num, clan, score in rows:
        if team_num is None or team_num != team_num:
            continue
        t_num = int(team_num)
        if t_num not in (2, 3):
            continue
        c_name = "" if (clan is None or clan != clan) else str(clan).strip()
        if not c_name:
            c_name = "CT" if t_num == 3 else "T"
        t_score = int(score) if (score is not None and score == score) else 0
        teams[t_num] = (c_name, t_score)

    t3 = teams.get(3, ("CT", 0))
    t2 = teams.get(2, ("T", 0))
    ordered = sorted([(3, t3[0], t3[1]), (2, t2[0], t2[1])], key=lambda x: (x[2], 1 if x[0] == 3 else 0), reverse=True)
    return {
        "team1": ordered[0][1],
        "score1": ordered[0][2],
        "team2": ordered[1][1],
        "score2": ordered[1][2],
    }


def _write_cache_atomic(out_json: Path, payload: dict):
    """Пишет разбор в кэш и удаляет разборы той же демки прошлыми версиями: прочесть их уже нельзя, а весят они десятки мегабайт."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = out_json.with_name(f".{out_json.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        tmp_path.write_text(json.dumps(payload, separators=(",", ":"), allow_nan=False), encoding="utf-8")
        os.replace(tmp_path, out_json)
        if out_json.parent == CACHE_DIR:
            same_demo = re.compile(re.escape(out_json.stem[:-10]) + r"[0-9a-f]{10}")
            for p in CACHE_DIR.glob("*.json"):
                if p != out_json and same_demo.fullmatch(p.stem):
                    p.unlink(missing_ok=True)
    except Exception:
        tmp_path.unlink(missing_ok=True)


def parse_demo(
    dem_input: Path,
    out_json: Path | None = None,
    tick_step: int = 2,
    progress_cb: Callable[[int], None] | None = None,
    async_cache: bool = True,
) -> tuple[dict, Path]:
    last_pct = [-1]
    _report_progress(progress_cb, 1, last_pct)
    dem_path = dem_input if dem_input.name.lower().endswith(".dem") else resolve_demo_file(dem_input, progress_cb=progress_cb)
    if out_json is None:
        out_json = get_cache_path(dem_path)
        if out_json.exists():
            payload = json.loads(out_json.read_text(encoding="utf-8"))
            _report_progress(progress_cb, 100, last_pct)
            return payload, out_json

    c4_proc = _start_c4_extractor(dem_path)

    parser = DemoParser(str(dem_path))
    header = parser.parse_header()
    map_name = header.get("map_name", "de_cache")
    overview = extract_map_overview(map_name)
    _report_progress(progress_cb, 16, last_pct)

    ev_map = dict(
        parser.parse_events(
            [
                "round_start",
                "round_freeze_end",
                "round_end",
                "bomb_planted",
                "bomb_beginplant",
                "bomb_begindefuse",
                "bomb_defused",
                "weapon_fire",
                "player_death",
                "player_hurt",
                "player_footstep",
                "smokegrenade_detonate",
                "smokegrenade_expired",
                "inferno_startburn",
                "inferno_expire",
                "player_blind",
                "hegrenade_detonate",
                "flashbang_detonate",
                "decoy_started",
                "decoy_detonate",
            ]
        )
    )
    _report_progress(progress_cb, 25, last_pct)

    round_start_ticks: list[int] = []
    round_start_exclude: set[int] = set()
    if "round_start" in ev_map:
        for rt in _to_list(ev_map["round_start"].get("tick")):
            if not _is_na(rt):
                ri = int(rt)
                round_start_ticks.append(ri)
                round_start_exclude.update((ri, ri + 1, ri + 2))
    round_start_ticks.sort()

    freeze_ticks = (
        sorted(int(t) for t in _to_list(ev_map["round_freeze_end"].get("tick")))
        if "round_freeze_end" in ev_map
        else []
    )
    re_tbl = ev_map.get("round_end", {})
    re_ticks = _to_list(re_tbl.get("tick"))
    valid_ends = sorted(int(t) for t in re_ticks if not _is_na(t) and int(t) > 10)
    winner_by_end: dict[int, int] = {}
    for t_raw, w_raw in zip(re_ticks, _col(re_tbl, "winner", len(re_ticks), "")):
        if not _is_na(t_raw):
            w_s = str(w_raw or "").upper()
            winner_by_end[int(t_raw)] = 3 if w_s in ("CT", "3") else (2 if w_s in ("T", "TERRORIST", "2") else 0)
    max_end_tick = valid_ends[-1] if valid_ends else 0
    rounds = []
    for r_i, end_tick in enumerate(valid_ends):
        prev_freezes = [ft for ft in freeze_ticks if ft < end_tick]
        start_tick = prev_freezes[-1] if prev_freezes else max(1, end_tick - 4000)
        rs_pos = bisect.bisect_right(round_start_ticks, end_tick)
        next_rs = round_start_ticks[rs_pos] if rs_pos < len(round_start_ticks) else None
        rounds.append(
            {
                "id": r_i,
                "start_tick": max(1, start_tick - 192),
                "freeze_end_tick": start_tick,
                "end_tick": min(end_tick + 128, max_end_tick + 128),
                "next_round_start_tick": next_rs,
                "winner": winner_by_end.get(end_tick, 0),
            }
        )

    bomb_events = []
    if "bomb_planted" in ev_map:
        b_tbl = ev_map["bomb_planted"]
        b_ticks = _to_list(b_tbl.get("tick"))
        for t, usid in zip(b_ticks, _col(b_tbl, "user_steamid", len(b_ticks), "")):
            bomb_events.append(
                {"type": "bomb_planted", "tick": int(t), "user_sid": "" if _is_na(usid) else str(usid)}
            )
    bomb_events.sort(key=lambda e: e["tick"])
    _report_progress(progress_cb, 30, last_pct)

    wanted_ticks_tbl = parser.parse_ticks(
        [
            "X",
            "Y",
            "Z",
            "yaw",
            "team_num",
            "is_alive",
            "life_state",
            "health",
            "balance",
            "armor_value",
            "has_helmet",
            "has_defuser",
            "player_color",
            "approximate_spotted_by",
            "inventory",
            "is_bomb_planted",
            "team_clan_name",
            "team_rounds_total",
            "FORWARD",
            "BACK",
            "LEFT",
            "RIGHT",
            "is_walking",
            "DUCK",
            "JUMP",
            "FIRE",
            "RIGHTCLICK",
            "USE",
            "RELOAD",
            "INSPECT",
            "pitch",
            "usercmd_mouse_dx",
            "usercmd_mouse_dy",
            "usercmd_buttonstate_3",
            "usercmd_weapon_select",
            "CCSPlayerPawn.CCSPlayer_PingServices.m_hPlayerPing",
            "velocity_X",
            "velocity_Y",
            "active_weapon_name",
            "is_scoped",
            "is_airborne",
            "next_attack_time",
            "game_time",
            "is_in_reload",
            "active_weapon_ammo",
            "user_id",
            "CCSPlayerPawn.m_flEmitSoundTime",
            "CCSPlayerPawn.m_flVelocityModifier",
            "last_place_name",
        ]
    )
    _report_progress(progress_cb, 45, last_pct)

    ticks_col = _to_list(wanted_ticks_tbl.get("tick"))
    n_rows = len(ticks_col)
    score_tick_lo = max_end_tick if max_end_tick > 0 else -1
    score_tick_hi = max_end_tick + 64 if max_end_tick > 0 else -1
    score_row_idxs: list[int] = []

    monotonic = True
    tick_spans: list[tuple[int, int, int]] = []
    prev_t = -10**9
    span_start = 0
    for row_i, t_raw in enumerate(ticks_col):
        ti = int(t_raw)
        if score_tick_lo <= ti <= score_tick_hi:
            score_row_idxs.append(row_i)
        if ti < prev_t:
            monotonic = False
            break
        if ti != prev_t:
            if prev_t != -10**9:
                tick_spans.append((prev_t, span_start, row_i))
            prev_t = ti
            span_start = row_i

    sampled_indices: list[int] = []
    tick_slices: list[tuple[int, int, int]] = []
    if monotonic:
        if n_rows > 0:
            tick_spans.append((prev_t, span_start, n_rows))
        for cur_tick, s_row, e_row in tick_spans[::tick_step]:
            s_pos = len(sampled_indices)
            sampled_indices.extend(range(s_row, e_row))
            tick_slices.append((cur_tick, s_pos, len(sampled_indices)))
    else:
        all_ticks = sorted(set(int(t) for t in ticks_col))
        sampled_order = all_ticks[::tick_step]
        by_tick: dict[int, list[int]] = {t: [] for t in sampled_order}
        score_row_idxs.clear()
        for row_i, t_raw in enumerate(ticks_col):
            ti = int(t_raw)
            bucket = by_tick.get(ti)
            if bucket is not None:
                bucket.append(row_i)
            if score_tick_lo <= ti <= score_tick_hi:
                score_row_idxs.append(row_i)
        for cur_tick in sampled_order:
            idxs = by_tick[cur_tick]
            s_pos = len(sampled_indices)
            sampled_indices.extend(idxs)
            tick_slices.append((cur_tick, s_pos, len(sampled_indices)))

    if not score_row_idxs and n_rows > 0:
        score_row_idxs = list(range(max(0, n_rows - 40), n_rows))

    pa_score_idx = pa.array(score_row_idxs, type=pa.int32()) if score_row_idxs else None
    match_info = _extract_match_info_from_rows(
        [ticks_col[i] for i in score_row_idxs],
        _take_list(wanted_ticks_tbl.get("team_num"), score_row_idxs, pa_score_idx),
        _take_list(wanted_ticks_tbl.get("team_clan_name"), score_row_idxs, pa_score_idx),
        _take_list(wanted_ticks_tbl.get("team_rounds_total"), score_row_idxs, pa_score_idx),
    )

    pa_idx = pa.array(sampled_indices, type=pa.int32()) if sampled_indices else None
    sids_col = _take_list(wanted_ticks_tbl.get("steamid"), sampled_indices, pa_idx)
    names_col = _take_list(wanted_ticks_tbl.get("name"), sampled_indices, pa_idx)
    xs_col = _take_list(wanted_ticks_tbl.get("X"), sampled_indices, pa_idx)
    ys_col = _take_list(wanted_ticks_tbl.get("Y"), sampled_indices, pa_idx)
    zs_col = _take_list(wanted_ticks_tbl.get("Z"), sampled_indices, pa_idx)
    yaws_col = _take_list(wanted_ticks_tbl.get("yaw"), sampled_indices, pa_idx)
    teams_col = _take_list(wanted_ticks_tbl.get("team_num"), sampled_indices, pa_idx)
    alives_col = _take_list(wanted_ticks_tbl.get("is_alive"), sampled_indices, pa_idx)
    life_states_col = _take_list(wanted_ticks_tbl.get("life_state"), sampled_indices, pa_idx)
    healths_col = _take_list(wanted_ticks_tbl.get("health"), sampled_indices, pa_idx)
    balances_col = _take_list(wanted_ticks_tbl.get("balance"), sampled_indices, pa_idx)
    armors_col = _take_list(wanted_ticks_tbl.get("armor_value"), sampled_indices, pa_idx)
    helmets_col = _take_list(wanted_ticks_tbl.get("has_helmet"), sampled_indices, pa_idx)
    defusers_col = _take_list(wanted_ticks_tbl.get("has_defuser"), sampled_indices, pa_idx)
    colors_col = _take_list(wanted_ticks_tbl.get("player_color"), sampled_indices, pa_idx)
    spots_col = _take_list(wanted_ticks_tbl.get("approximate_spotted_by"), sampled_indices, pa_idx)
    invs_col = _take_list(wanted_ticks_tbl.get("inventory"), sampled_indices, pa_idx)
    planted_col = _take_list(wanted_ticks_tbl.get("is_bomb_planted"), sampled_indices, pa_idx)
    vxs_col = _take_list(wanted_ticks_tbl.get("velocity_X"), sampled_indices, pa_idx)
    vys_col = _take_list(wanted_ticks_tbl.get("velocity_Y"), sampled_indices, pa_idx)
    weapons_col = _take_list(wanted_ticks_tbl.get("active_weapon_name"), sampled_indices, pa_idx)
    scoped_col = _take_list(wanted_ticks_tbl.get("is_scoped"), sampled_indices, pa_idx)
    air_col = _take_list(wanted_ticks_tbl.get("is_airborne"), sampled_indices, pa_idx)
    user_ids_col = _take_list(wanted_ticks_tbl.get("user_id"), sampled_indices, pa_idx)
    _report_progress(progress_cb, 60, last_pct)

    players = []
    sid_to_idx: dict = {}
    slot_counts: list[dict[int, int]] = []
    for sid_raw, name_raw, team_raw, uid_raw in zip(sids_col, names_col, teams_col, user_ids_col):
        if sid_raw is None:
            continue
        p_idx = sid_to_idx.get(sid_raw)
        if p_idx is None:
            p_idx = len(players)
            sid_to_idx[sid_raw] = p_idx
            sid_to_idx[str(sid_raw)] = p_idx
            t_num = int(team_raw) if (team_raw is not None and team_raw == team_raw) else 0
            n_str = "" if _is_na(name_raw) else str(name_raw)
            n_norm = n_str.strip()
            init_name = n_str if (n_norm and n_norm.lower() != "unconnected") else "Player"
            players.append(
                {
                    "idx": p_idx,
                    "steamid": str(sid_raw),
                    "name": init_name,
                    "init_team": t_num,
                }
            )
            slot_counts.append({})
        else:
            pl = players[p_idx]
            if name_raw is not None and name_raw != pl["name"] and name_raw == name_raw:
                n_str = str(name_raw)
                n_norm = n_str.strip()
                if n_norm and n_norm.lower() != "unconnected":
                    pl["name"] = n_str
            if pl["init_team"] not in (2, 3) and team_raw in (2, 3):
                pl["init_team"] = int(team_raw)
        if not _is_na(uid_raw):
            uid_i = int(uid_raw)
            if 0 <= uid_i < 64:
                counts = slot_counts[p_idx]
                counts[uid_i] = counts.get(uid_i, 0) + 1

    for p_idx, pl in enumerate(players):
        counts = slot_counts[p_idx]
        pl["voice_slot"] = max(counts, key=counts.get) if counts else -1

    ready_spans = _collect_ready_spans(
        tick_slices,
        [sid_to_idx.get(sid) for sid in sids_col],
        len(players),
        *(
            _take_list(wanted_ticks_tbl.get(name), sampled_indices, pa_idx)
            for name in ("next_attack_time", "game_time", "is_in_reload", "active_weapon_ammo")
        ),
    )

    init_teams = [pl["init_team"] for pl in players]
    weapon_names: list[str] = [""]
    weapon_to_id: dict[str, int] = {"": 0}

    def _weapon_id(name: str) -> int:
        wid = weapon_to_id.get(name)
        if wid is None:
            wid = len(weapon_names)
            weapon_names.append(name)
            weapon_to_id[name] = wid
        return wid

    gear: list[list[list]] = [[] for _ in players]
    last_gear: list[tuple | None] = [None] * len(players)
    frames = []
    total_ticks = len(tick_slices)
    report_step = max(1, total_ticks // 25)
    sid_get = sid_to_idx.get
    pos_track = _PositionTrack(wanted_ticks_tbl, sid_get, len(players))

    def _speed_now(p_idx: int, tick: int, vx_r, vy_r) -> int:
        """Скорость как у игры на тике (по соседним тикам), а если соседей нет, velocity из демки."""
        spd_f = pos_track.game_speed(p_idx, tick)
        if spd_f is None:
            if vx_r is None or vy_r is None or vx_r != vx_r or vy_r != vy_r:
                return 0
            spd_f = math.hypot(float(vx_r), float(vy_r))
        return 0 if spd_f > 1000.0 else int(round(spd_f))

    for tick_i, (cur_tick, s_pos, e_pos) in enumerate(tick_slices):
        cur_planted = False
        p_states = []
        for idx in range(s_pos, e_pos):
            if planted_col[idx]:
                cur_planted = True
            p_idx = sid_get(sids_col[idx])
            x_raw = xs_col[idx]
            y_raw = ys_col[idx]
            if p_idx is None or x_raw is None or y_raw is None or x_raw != x_raw or y_raw != y_raw:
                continue

            inv_raw = invs_col[idx]
            has_c4 = 1 if (isinstance(inv_raw, list) and any("C4" in item for item in inv_raw)) else 0

            spot_raw = spots_col[idx]
            if isinstance(spot_raw, list) and spot_raw:
                spot_idxs = [si for s in spot_raw if (si := sid_get(s)) is not None]
            else:
                spot_idxs = []

            z_raw = zs_col[idx]
            yaw_raw = yaws_col[idx]
            team_raw = teams_col[idx]
            alive_raw = alives_col[idx]
            ls_raw = life_states_col[idx]
            life_state = (0 if alive_raw else 2) if (ls_raw is None or ls_raw != ls_raw) else int(ls_raw)
            col_raw = colors_col[idx]
            spd = _speed_now(p_idx, cur_tick, vxs_col[idx], vys_col[idx]) if alive_raw else 0
            wpn_raw = weapons_col[idx]
            max_spd, _ = get_weapon_max_speed(wpn_raw, bool(scoped_col[idx]))
            is_air = 1 if (alive_raw and air_col[idx]) else 0
            wpn_id = _weapon_id("" if _is_na(wpn_raw) else str(wpn_raw))
            hp_raw = healths_col[idx]
            money_raw = balances_col[idx]
            armor_raw = armors_col[idx]
            kit = (
                0 if _is_na(armor_raw) or not alive_raw else int(armor_raw),
                1 if helmets_col[idx] and alive_raw else 0,
                1 if defusers_col[idx] and alive_raw else 0,
                tuple(_weapon_id(str(item)) for item in inv_raw) if isinstance(inv_raw, list) and alive_raw else (),
            )
            if kit != last_gear[p_idx]:
                last_gear[p_idx] = kit
                gear[p_idx].append([cur_tick, kit[0], kit[1], kit[2], list(kit[3])])

            p_states.append(
                [
                    p_idx,
                    round(float(x_raw), 1),
                    round(float(y_raw), 1),
                    0.0 if (z_raw is None or z_raw != z_raw) else round(float(z_raw), 1),
                    0.0 if (yaw_raw is None or yaw_raw != yaw_raw) else round(float(yaw_raw), 1),
                    init_teams[p_idx] if (team_raw is None or team_raw != team_raw) else int(team_raw),
                    1 if alive_raw else 0,
                    "gray" if (col_raw is None or col_raw != col_raw) else str(col_raw),
                    has_c4,
                    spot_idxs,
                    spd,
                    max_spd,
                    is_air,
                    life_state,
                    wpn_id,
                    0 if _is_na(hp_raw) or not alive_raw else max(0, min(100, int(hp_raw))),
                    -1 if _is_na(money_raw) else int(money_raw),
                ]
            )
        frames.append([cur_tick, 1 if cur_planted else 0, p_states])

        if tick_i % report_step == 0 and total_ticks > 0:
            _report_progress(progress_cb, 60 + int(25 * (tick_i / total_ticks)), last_pct)

    _report_progress(progress_cb, 86, last_pct)

    n_players = len(players)
    ks_ticks: list[list[int]] = [[] for _ in range(n_players)]
    ks_masks: list[list[int]] = [[] for _ in range(n_players)]
    shots: list[list[list[int]]] = [[] for _ in range(n_players)]
    bullet_hits: list[list[int]] = [[] for _ in range(n_players)]
    hurt_candidates: set[tuple[int, int]] = set()
    enemy_hit_rows: list[tuple[int, int, int]] = []
    raw_util_hurt_rows: list[tuple[int, str, int, int, int, int]] = []
    footsteps: list[list[int]] = [[] for _ in range(n_players)]

    if "player_hurt" in ev_map and n_players > 0:
        ph_tbl = ev_map["player_hurt"]
        ph_ticks = _to_list(ph_tbl.get("tick"))
        n_ph = len(ph_ticks)
        ph_vics = _col(ph_tbl, "user_steamid", n_ph, "")
        ph_atts = _col(ph_tbl, "attacker_steamid", n_ph, "")
        ph_wpns = _col(ph_tbl, "weapon", n_ph, "")
        ph_hps = _col(ph_tbl, "health", n_ph, 0)
        ph_dhs = _col(ph_tbl, "dmg_health", n_ph, 0)
        ph_das = _col(ph_tbl, "dmg_armor", n_ph, 0)
        for ht, vsid, asid, wname, hp, dh, da in zip(
            ph_ticks, ph_vics, ph_atts, ph_wpns, ph_hps, ph_dhs, ph_das
        ):
            if _is_na(ht) or _is_na(vsid):
                continue
            v_idx = sid_get(vsid)
            if v_idx is None:
                v_idx = sid_get(str(vsid))
            if v_idx is None:
                continue
            a_idx = None
            if not _is_na(asid):
                a_idx = sid_get(asid)
                if a_idx is None:
                    a_idx = sid_get(str(asid))
            if a_idx is not None and a_idx == v_idx:
                continue
            w_norm = str(wname or "").strip().lower()
            if w_norm.startswith("weapon_"):
                w_norm = w_norm[7:]
            u_kind: str | None = None
            if w_norm == "hegrenade":
                u_kind = "he"
            elif w_norm in ("inferno", "molotov", "incgrenade"):
                u_kind = "fire"
            if u_kind is not None and a_idx is not None:
                dh_u = 0 if _is_na(dh) else int(dh)
                if dh_u > 0:
                    hp_u = 0 if _is_na(hp) else int(hp)
                    raw_util_hurt_rows.append((int(ht), u_kind, a_idx, v_idx, dh_u, 1 if hp_u <= 0 else 0))
            _, is_firearm = get_weapon_max_speed(wname)
            if not is_firearm:
                continue
            ti_h = int(ht)
            dh_i = 0 if _is_na(dh) else int(dh)
            da_i = 0 if _is_na(da) else int(da)
            if a_idx is not None and (dh_i > 0 or da_i > 0):
                enemy_hit_rows.append((ti_h, a_idx, v_idx))
            hp_i = 0 if _is_na(hp) else int(hp)
            if hp_i > 0:
                hurt_candidates.add((ti_h, v_idx))
    hurt_watch_keys: set[tuple[int, int]] = {
        (ht + d, v_idx) for ht, v_idx in hurt_candidates for d in (1, 2, 3, 4)
    }
    hurt_watch_ticks: set[int] = {t for t, _ in hurt_watch_keys}

    fire_lookup: dict[tuple[int, int], str] = {}
    raw_nade_throws: list[tuple[int, int, str]] = []
    if "weapon_fire" in ev_map and n_players > 0:
        wf_tbl = ev_map["weapon_fire"]
        wf_ticks = _to_list(wf_tbl.get("tick"))
        wf_sids = _col(wf_tbl, "user_steamid", len(wf_ticks), "")
        wf_wpns = _col(wf_tbl, "weapon", len(wf_ticks), "")
        for wt, wsid, wname in zip(wf_ticks, wf_sids, wf_wpns):
            if _is_na(wt) or _is_na(wsid):
                continue
            p_idx = sid_get(wsid)
            if p_idx is None:
                p_idx = sid_get(str(wsid))
            if p_idx is None:
                continue
            _, is_firearm = get_weapon_max_speed(wname)
            if is_firearm:
                fire_lookup[(int(wt), p_idx)] = str(wname)
            else:
                w_norm = str(wname or "").strip().lower()
                if w_norm.startswith("weapon_"):
                    w_norm = w_norm[7:]
                nade_code = _NADE_WEAPON_CODES.get(w_norm)
                if nade_code is not None:
                    raw_nade_throws.append((int(wt), p_idx, nade_code))
    for ev_name, radio_code in (("bomb_beginplant", "plant"), ("bomb_begindefuse", "defuse")):
        if ev_name in ev_map and n_players > 0:
            ev_tbl = ev_map[ev_name]
            ev_ticks = _to_list(ev_tbl.get("tick"))
            ev_sids = _col(ev_tbl, "user_steamid", len(ev_ticks), "")
            for bt, bsid in zip(ev_ticks, ev_sids):
                if _is_na(bt) or _is_na(bsid):
                    continue
                p_idx = sid_get(bsid)
                if p_idx is None:
                    p_idx = sid_get(str(bsid))
                if p_idx is not None:
                    raw_nade_throws.append((int(bt), p_idx, radio_code))

    def _build_shot_entry(
        p_idx: int, ti: int, vx_r, vy_r, wpn_r, fallback_wpn: str, scoped_r, air_r
    ) -> list[int]:
        shot_spd = _speed_now(p_idx, ti, vx_r, vy_r)
        w_name = str(wpn_r) if (wpn_r is not None and wpn_r == wpn_r and str(wpn_r)) else fallback_wpn
        shot_max_spd, _ = get_weapon_max_speed(w_name, bool(scoped_r))
        shot_air = 1 if air_r else 0
        thresh = shot_max_spd * ACCURATE_SPEED_RATIO
        if shot_air:
            acc_pct = 0
        elif shot_spd <= thresh:
            acc_pct = 100
        else:
            acc_pct = max(
                0,
                min(100, int(round(100.0 * (1.0 - (shot_spd - thresh) / max(1.0, shot_max_spd - thresh))))),
            )
        return [ti, shot_spd, shot_max_spd, acc_pct, shot_air, 0]

    places: list[str] = [""]
    place_to_id: dict[str, int] = {"": 0}
    raw_place_to_id: dict[str, int] = {"": 0}
    player_places: list[list[list[int]]] = [[] for _ in range(n_players)]
    wheel: list[list[list[int]]] = [[] for _ in range(n_players)]
    pings: list[list[int]] = [[] for _ in range(n_players)]

    if n_players > 0 and n_rows > 0:
        all_sids = _col(wanted_ticks_tbl, "steamid", n_rows, None)
        all_alives = _col(wanted_ticks_tbl, "is_alive", n_rows, False)
        all_w = _col(wanted_ticks_tbl, "FORWARD", n_rows, False)
        all_a = _col(wanted_ticks_tbl, "LEFT", n_rows, False)
        all_s = _col(wanted_ticks_tbl, "BACK", n_rows, False)
        all_d = _col(wanted_ticks_tbl, "RIGHT", n_rows, False)
        all_sh = _col(wanted_ticks_tbl, "is_walking", n_rows, False)
        all_ct = _col(wanted_ticks_tbl, "DUCK", n_rows, False)
        all_sp = _col(wanted_ticks_tbl, "JUMP", n_rows, False)
        all_lmb = _col(wanted_ticks_tbl, "FIRE", n_rows, False)
        all_rmb = _col(wanted_ticks_tbl, "RIGHTCLICK", n_rows, False)
        all_emit = _col(wanted_ticks_tbl, "CCSPlayerPawn.m_flEmitSoundTime", n_rows, None)
        place_lookup = _load_cs2_english_places()
        all_places = _col(wanted_ticks_tbl, "last_place_name", n_rows, "")

        def _resolve_pid(alive_now: bool, raw_p) -> int:
            if not alive_now or _is_na(raw_p):
                return 0
            raw_s = str(raw_p).strip()
            if not raw_s:
                return 0
            cached = raw_place_to_id.get(raw_s)
            if cached is not None:
                return cached
            disp = _format_place_name(raw_s, place_lookup)
            pid = place_to_id.get(disp)
            if pid is None:
                pid = len(places)
                places.append(disp)
                place_to_id[disp] = pid
            raw_place_to_id[raw_s] = pid
            return pid

        has_fires = bool(fire_lookup)
        all_vx = _col(wanted_ticks_tbl, "velocity_X", n_rows, 0.0) if has_fires else None
        all_vy = _col(wanted_ticks_tbl, "velocity_Y", n_rows, 0.0) if has_fires else None
        all_wpn = _col(wanted_ticks_tbl, "active_weapon_name", n_rows, "")
        all_scoped = _col(wanted_ticks_tbl, "is_scoped", n_rows, False) if has_fires else None
        all_air = _col(wanted_ticks_tbl, "is_airborne", n_rows, False) if has_fires else None
        has_hurts = bool(hurt_watch_keys)
        all_vm = _col(wanted_ticks_tbl, "CCSPlayerPawn.m_flVelocityModifier", n_rows, None) if has_hurts else None
        vm_samples: dict[tuple[int, int], float] = {}

        all_use = _col(wanted_ticks_tbl, "USE", n_rows, False)
        all_reload = _col(wanted_ticks_tbl, "RELOAD", n_rows, False)
        all_inspect = _col(wanted_ticks_tbl, "INSPECT", n_rows, False)
        prev_wpn: list[str | None] = [None] * n_players
        slot_flash: list[tuple[int, int]] = [(0, 0)] * n_players
        slot_cache: dict[str, int] = {}

        def _extra_keys(row_i: int) -> int:
            return (
                (KEY_E if all_use[row_i] else 0)
                | (KEY_R if all_reload[row_i] else 0)
                | (KEY_F if all_inspect[row_i] else 0)
            )

        def _slot_key(p_idx: int, ti: int, alive_now: bool, wpn_raw) -> int:
            """Клавиша 1-5, подсвеченная SLOT_FLASH_TICKS тиков после смены оружия в руках.

            Нажатия цифр в демке нет, поэтому слот выводим из того, что игрок достал.
            """
            if not alive_now:
                prev_wpn[p_idx] = None
                slot_flash[p_idx] = (0, 0)
                return 0
            wpn = "" if _is_na(wpn_raw) else str(wpn_raw)
            prev = prev_wpn[p_idx]
            prev_wpn[p_idx] = wpn
            if prev is not None and wpn and wpn != prev:
                slot = slot_cache.get(wpn)
                if slot is None:
                    slot = slot_cache[wpn] = get_weapon_slot(wpn)
                if slot:
                    slot_flash[p_idx] = (SLOT_KEYS[slot - 1], ti + SLOT_FLASH_TICKS)
            bit, until = slot_flash[p_idx]
            return bit if ti < until else 0

        prev_emit: list[float | None] = [None] * n_players
        prev_alive_fs: list[bool] = [False] * n_players

        def _track_sound_emit(p_idx: int, ti: int, is_alive_now: bool, emit_raw):
            if is_alive_now:
                if emit_raw is not None and emit_raw == emit_raw:
                    emit_f = float(emit_raw)
                    if (
                        prev_alive_fs[p_idx]
                        and prev_emit[p_idx] is not None
                        and emit_f > prev_emit[p_idx] + 1e-4
                        and ti not in round_start_exclude
                    ):
                        footsteps[p_idx].append(ti)
                    prev_emit[p_idx] = emit_f
                prev_alive_fs[p_idx] = True
            else:
                prev_emit[p_idx] = None
                prev_alive_fs[p_idx] = False

        if monotonic:
            wheel = _collect_weapon_scroll(
                _rows_with(wanted_ticks_tbl.get("usercmd_weapon_select")),
                ticks_col,
                all_sids,
                all_alives,
                all_wpn,
                wanted_ticks_tbl.get("inventory") or [None] * n_rows,
                sid_get,
                n_players,
            )
        pings = _collect_pings(
            wanted_ticks_tbl.get("CCSPlayerPawn.CCSPlayer_PingServices.m_hPlayerPing"),
            wanted_ticks_tbl.get("steamid"),
            ticks_col,
            [pl["steamid"] for pl in players],
        )
        for row_i in _rows_with(wanted_ticks_tbl.get("usercmd_buttonstate_3"), _JUMP_BIT):
            p_idx = sid_get(all_sids[row_i])
            if p_idx is None or not all_alives[row_i]:
                continue
            tap_tick = int(ticks_col[row_i])
            wheel[p_idx].append([tap_tick, WHEEL_JUMP])
            for j in range(row_i, n_rows):
                if ticks_col[j] > tap_tick + WHEEL_GAP_TICKS:
                    break
                if all_sids[j] == all_sids[row_i]:
                    all_sp[j] = True
        for p_wheel in wheel:
            p_wheel.sort()

        last_mask = [-1] * n_players
        last_place = [-1] * n_players
        if monotonic:
            for row_i, (t_raw, sid_raw, alive_raw, kw, ka, ks, kd, ksh, kct, ksp, kl, kr, emit_raw, raw_pl) in enumerate(
                zip(
                    ticks_col,
                    all_sids,
                    all_alives,
                    all_w,
                    all_a,
                    all_s,
                    all_d,
                    all_sh,
                    all_ct,
                    all_sp,
                    all_lmb,
                    all_rmb,
                    all_emit,
                    all_places,
                )
            ):
                if sid_raw is None:
                    continue
                p_idx = sid_get(sid_raw)
                if p_idx is None:
                    continue
                ti = int(t_raw)
                alive_now = bool(alive_raw)
                if has_hurts and ti in hurt_watch_ticks and (ti, p_idx) in hurt_watch_keys:
                    vm_r = all_vm[row_i]
                    if vm_r is not None and vm_r == vm_r:
                        vm_samples[(ti, p_idx)] = float(vm_r)
                _track_sound_emit(p_idx, ti, alive_now, emit_raw)
                pid = _resolve_pid(alive_now, raw_pl)
                if pid != last_place[p_idx]:
                    last_place[p_idx] = pid
                    player_places[p_idx].append([ti, pid])
                slot_bit = _slot_key(p_idx, ti, alive_now, all_wpn[row_i])
                if alive_now:
                    mask = (
                        (KEY_W if kw else 0)
                        | (KEY_A if ka else 0)
                        | (KEY_S if ks else 0)
                        | (KEY_D if kd else 0)
                        | (KEY_SHIFT if ksh else 0)
                        | (KEY_CTRL if kct else 0)
                        | (KEY_SPACE if ksp else 0)
                        | (KEY_LMB if kl else 0)
                        | (KEY_RMB if kr else 0)
                        | _extra_keys(row_i)
                        | slot_bit
                    )
                    if has_fires:
                        fw = fire_lookup.pop((ti, p_idx), None)
                        if fw is not None:
                            shots[p_idx].append(
                                _build_shot_entry(
                                    p_idx, ti, all_vx[row_i], all_vy[row_i], all_wpn[row_i], fw, all_scoped[row_i], all_air[row_i]
                                )
                            )
                else:
                    mask = 0
                if mask != last_mask[p_idx]:
                    last_mask[p_idx] = mask
                    ks_ticks[p_idx].append(ti)
                    ks_masks[p_idx].append(mask)
        else:
            per_player_raw: list[list[tuple[int, int, bool, object, int, object]]] = [[] for _ in range(n_players)]
            for row_i, (t_raw, sid_raw, alive_raw, kw, ka, ks, kd, ksh, kct, ksp, kl, kr, emit_raw, raw_pl) in enumerate(
                zip(
                    ticks_col,
                    all_sids,
                    all_alives,
                    all_w,
                    all_a,
                    all_s,
                    all_d,
                    all_sh,
                    all_ct,
                    all_sp,
                    all_lmb,
                    all_rmb,
                    all_emit,
                    all_places,
                )
            ):
                if sid_raw is None:
                    continue
                p_idx = sid_get(sid_raw)
                if p_idx is None:
                    continue
                ti = int(t_raw)
                alive_now = bool(alive_raw)
                if has_hurts and ti in hurt_watch_ticks and (ti, p_idx) in hurt_watch_keys:
                    vm_r = all_vm[row_i]
                    if vm_r is not None and vm_r == vm_r:
                        vm_samples[(ti, p_idx)] = float(vm_r)
                pid = _resolve_pid(alive_now, raw_pl)
                if alive_now:
                    mask = (
                        (KEY_W if kw else 0)
                        | (KEY_A if ka else 0)
                        | (KEY_S if ks else 0)
                        | (KEY_D if kd else 0)
                        | (KEY_SHIFT if ksh else 0)
                        | (KEY_CTRL if kct else 0)
                        | (KEY_SPACE if ksp else 0)
                        | (KEY_LMB if kl else 0)
                        | (KEY_RMB if kr else 0)
                        | _extra_keys(row_i)
                    )
                    if has_fires:
                        fw = fire_lookup.pop((ti, p_idx), None)
                        if fw is not None:
                            shots[p_idx].append(
                                _build_shot_entry(
                                    p_idx, ti, all_vx[row_i], all_vy[row_i], all_wpn[row_i], fw, all_scoped[row_i], all_air[row_i]
                                )
                            )
                else:
                    mask = 0
                per_player_raw[p_idx].append((ti, mask, alive_now, emit_raw, pid, all_wpn[row_i]))
            for p_idx, seq in enumerate(per_player_raw):
                seq.sort(key=lambda item: item[0])
                for ti, mask, alive_now, emit_raw, pid, wpn_raw in seq:
                    _track_sound_emit(p_idx, ti, alive_now, emit_raw)
                    if pid != last_place[p_idx]:
                        last_place[p_idx] = pid
                        player_places[p_idx].append([ti, pid])
                    slot_bit = _slot_key(p_idx, ti, alive_now, wpn_raw)
                    if alive_now:
                        mask |= slot_bit
                    if mask != last_mask[p_idx]:
                        last_mask[p_idx] = mask
                        ks_ticks[p_idx].append(ti)
                        ks_masks[p_idx].append(mask)

        for ht, v_idx in hurt_candidates:
            post_vms = [vm_samples[(ht + d, v_idx)] for d in (1, 2, 3, 4) if (ht + d, v_idx) in vm_samples]
            if (not post_vms) or (min(post_vms) < 0.99):
                bullet_hits[v_idx].append(ht)

    for i in range(n_players):
        if bullet_hits[i]:
            bullet_hits[i] = sorted(set(bullet_hits[i]))

    for s_list in shots:
        s_list.sort(key=lambda item: item[0])

    if n_players > 0 and n_rows > 0:
        mouse_tracks, mouse_source = _build_mouse_tracks(
            ticks_col,
            _col(wanted_ticks_tbl, "steamid", n_rows, None),
            _col(wanted_ticks_tbl, "is_alive", n_rows, False),
            _col(wanted_ticks_tbl, "usercmd_mouse_dx", n_rows, 0),
            _col(wanted_ticks_tbl, "usercmd_mouse_dy", n_rows, 0),
            _col(wanted_ticks_tbl, "pitch", n_rows, None),
            _col(wanted_ticks_tbl, "yaw", n_rows, None),
            _col(wanted_ticks_tbl, "is_scoped", n_rows, False),
            sid_get,
            n_players,
        )
    else:
        mouse_tracks, mouse_source = [], "angles"

    has_keystrokes = any(any(m != 0 for m in ms) for ms in ks_masks)
    keystrokes = [[ks_ticks[i], ks_masks[i]] for i in range(n_players)]

    if "player_footstep" in ev_map and n_players > 0:
        fs_tbl = ev_map["player_footstep"]
        fs_ticks = _to_list(fs_tbl.get("tick"))
        fs_sids = _col(fs_tbl, "user_steamid", len(fs_ticks), "")
        for ft, fsid in zip(fs_ticks, fs_sids):
            if _is_na(ft) or _is_na(fsid):
                continue
            p_idx = sid_get(fsid)
            if p_idx is None:
                p_idx = sid_get(str(fsid))
            if p_idx is not None:
                footsteps[p_idx].append(int(ft))
    for i in range(n_players):
        if footsteps[i]:
            footsteps[i] = sorted(set(footsteps[i]))

    def _pair_utility_events(start_tbl: dict | None, end_tbl: dict | None, max_dur_ticks: int) -> list[list]:
        if not start_tbl:
            return []
        ends_by_eid: dict[int, list[int]] = {}
        if end_tbl:
            e_ticks = _to_list(end_tbl.get("tick"))
            e_eids = _col(end_tbl, "entityid", len(e_ticks), None)
            for et, eeid in zip(e_ticks, e_eids):
                if _is_na(et) or _is_na(eeid):
                    continue
                ends_by_eid.setdefault(int(eeid), []).append(int(et))
            for lst in ends_by_eid.values():
                lst.sort()

        s_ticks = _to_list(start_tbl.get("tick"))
        n_s = len(s_ticks)
        s_eids = _col(start_tbl, "entityid", n_s, None)
        s_xs = _col(start_tbl, "x", n_s, None)
        s_ys = _col(start_tbl, "y", n_s, None)
        s_zs = _col(start_tbl, "z", n_s, 0.0)
        raw_starts = []
        for st_r, seid_r, sx_r, sy_r, sz_r in zip(s_ticks, s_eids, s_xs, s_ys, s_zs):
            if _is_na(st_r) or _is_na(sx_r) or _is_na(sy_r):
                continue
            eid_i = -1 if _is_na(seid_r) else int(seid_r)
            sz_v = 0.0 if _is_na(sz_r) else float(sz_r)
            raw_starts.append((int(st_r), eid_i, float(sx_r), float(sy_r), sz_v))
        raw_starts.sort(key=lambda item: item[0])

        out: list[list] = []
        for st_i, eid_i, sx_v, sy_v, sz_v in raw_starts:
            et_i = st_i + max_dur_ticks
            cand_list = ends_by_eid.get(eid_i)
            if cand_list:
                for pos, cand_et in enumerate(cand_list):
                    if st_i <= cand_et <= st_i + max_dur_ticks:
                        et_i = cand_et
                        cand_list.pop(pos)
                        break
            nf_pos = bisect.bisect_right(freeze_ticks, st_i)
            if nf_pos < len(freeze_ticks):
                et_i = min(et_i, freeze_ticks[nf_pos])
            if et_i > st_i:
                out.append([st_i, et_i, round(sx_v, 1), round(sy_v, 1), round(sz_v, 1)])
        return out

    smokes = _pair_utility_events(ev_map.get("smokegrenade_detonate"), ev_map.get("smokegrenade_expired"), 1440)
    fires = _pair_utility_events(ev_map.get("inferno_startburn"), ev_map.get("inferno_expire"), 480)
    decoys = _pair_utility_events(ev_map.get("decoy_started"), ev_map.get("decoy_detonate"), 1280)

    def _detonations(ev_name: str) -> list[list]:
        tbl = ev_map[ev_name] if ev_name in ev_map else {}
        n = len(_to_list(tbl.get("tick")))
        return sorted(
            [int(t), round(float(x), 1), round(float(y), 1), round(float(z), 1)]
            for t, x, y, z in zip(_col(tbl, "tick", n), _col(tbl, "x", n), _col(tbl, "y", n), _col(tbl, "z", n))
            if not any(_is_na(v) for v in (t, x, y, z))
        )

    he_blasts = _detonations("hegrenade_detonate")
    flash_pops = _detonations("flashbang_detonate")

    def _bomb_actions() -> list[list]:
        """Закладка и разминирование: [вид, игрок, начало, конец, полная длительность в тиках].

        Конец: успех, а без него смерть, движение или (у закладки) смена оружия: событий отмены в демке может не быть.
        """

        def rows(ev_name: str, extra: str | None = None) -> list[tuple]:
            tbl = ev_map[ev_name] if ev_name in ev_map else {}
            n = len(_to_list(tbl.get("tick")))
            cols = [_col(tbl, "tick", n), _col(tbl, "user_steamid", n)] + ([_col(tbl, extra, n, False)] if extra else [])
            out_rows = []
            for vals in zip(*cols):
                if _is_na(vals[0]) or _is_na(vals[1]):
                    continue
                p_idx = sid_get(vals[1])
                if p_idx is None:
                    p_idx = sid_get(str(vals[1]))
                if p_idx is not None:
                    out_rows.append((int(vals[0]), p_idx, *vals[2:]))
            return out_rows

        f_ticks = [f[0] for f in frames]
        c4_ids = {i for i, w in enumerate(weapon_names) if "C4" in w}
        actions = []
        for kind, begin_ev, done_ev in (("plant", "bomb_beginplant", "bomb_planted"), ("defuse", "bomb_begindefuse", "bomb_defused")):
            done = rows(done_ev)
            for row in rows(begin_ev, "haskit" if kind == "defuse" else None):
                t0, p_idx = row[0], row[1]
                full = BOMB_PLANT_TICKS if kind == "plant" else (BOMB_DEFUSE_KIT_TICKS if row[2] else BOMB_DEFUSE_TICKS)
                success = next((t for t, q in done if q == p_idx and t0 < t <= t0 + full + 32), None)
                end = success if success is not None else t0 + full
                if success is None:
                    fi = bisect.bisect_right(f_ticks, t0 + 4)
                    while fi < len(frames) and frames[fi][0] < end:
                        st = next((s for s in frames[fi][2] if s[0] == p_idx), None)
                        if st is None or st[6] != 1 or st[10] > 20 or (kind == "plant" and st[14] not in c4_ids):
                            end = frames[fi][0]
                            break
                        fi += 1
                actions.append([kind, p_idx, t0, end, full])
        actions.sort(key=lambda a: a[2])
        return actions

    bomb_actions = _bomb_actions()

    frame_ticks = [f[0] for f in frames]

    def _team_at_tick(p_idx: int, tick: int) -> int:
        if frame_ticks:
            f_pos = max(0, min(len(frames) - 1, bisect.bisect_right(frame_ticks, tick) - 1))
            for pst in frames[f_pos][2]:
                if pst[0] == p_idx:
                    return int(pst[5])
        return init_teams[p_idx]

    nade_paths = _extract_nade_paths(parser, sid_get, _team_at_tick)
    nade_throws: list[list] = []
    for t_i, p_idx, nade_code in sorted(raw_nade_throws, key=lambda item: (item[0], item[1])):
        t_num = _team_at_tick(p_idx, t_i)
        if t_num in (2, 3):
            nade_throws.append([t_i, p_idx, nade_code, t_num])

    kills: list[list[int]] = [[] for _ in range(n_players)]
    kill_events_raw: list[set[tuple[int, int]]] = [set() for _ in range(n_players)]
    shot_by_tick: list[dict[int, list[int]]] = [{s[0]: s for s in s_list} for s_list in shots]
    for t_i, a_idx, v_idx in enemy_hit_rows:
        a_team = _team_at_tick(a_idx, t_i)
        v_team = _team_at_tick(v_idx, t_i)
        if a_team not in (2, 3) or v_team not in (2, 3) or a_team == v_team:
            continue
        shot_entry = shot_by_tick[a_idx].get(t_i)
        if shot_entry is None:
            shot_entry = shot_by_tick[a_idx].get(t_i - 1)
        if shot_entry is not None and shot_entry[5] < 1:
            shot_entry[5] = 1

    util_damage: list[list[list]] = [[] for _ in range(n_players)]
    for t_i, u_kind, a_idx, v_idx, dh_i, killed_i in raw_util_hurt_rows:
        a_team = _team_at_tick(a_idx, t_i)
        v_team = _team_at_tick(v_idx, t_i)
        if a_team not in (2, 3) or v_team not in (2, 3) or a_team == v_team:
            continue
        util_damage[a_idx].append([t_i, u_kind, v_idx, dh_i, killed_i])
    for ud_list in util_damage:
        ud_list.sort(key=lambda item: (item[0], item[2]))

    kill_feed: list[list] = []
    if "player_death" in ev_map and n_players > 0:
        pd_tbl = ev_map["player_death"]
        pd_ticks = _to_list(pd_tbl.get("tick"))
        n_pd = len(pd_ticks)
        pd_att = _col(pd_tbl, "attacker_steamid", n_pd, "")
        pd_vic = _col(pd_tbl, "user_steamid", n_pd, "")
        pd_wpns = _col(pd_tbl, "weapon", n_pd, "")
        pd_ast = _col(pd_tbl, "assister_steamid", n_pd, "")
        flag_cols = [_col(pd_tbl, name, n_pd, 0) for name in KILL_FEED_FLAGS]

        def _sid_idx(raw) -> int:
            if _is_na(raw) or not raw:
                return -1
            idx = sid_get(raw)
            if idx is None:
                idx = sid_get(str(raw))
            return -1 if idx is None else idx

        for dt, asid, vsid, ast, wname, *flag_vals in zip(pd_ticks, pd_att, pd_vic, pd_ast, pd_wpns, *flag_cols):
            v_idx = _sid_idx(vsid)
            if _is_na(dt) or v_idx < 0:
                continue
            t_i = int(dt)
            a_idx, as_idx = _sid_idx(asid), _sid_idx(ast)
            flags = sum(1 << bit for bit, val in enumerate(flag_vals) if not _is_na(val) and val)
            kill_feed.append([
                t_i,
                a_idx, _team_at_tick(a_idx, t_i) if a_idx >= 0 else 0,
                v_idx, _team_at_tick(v_idx, t_i),
                as_idx, _team_at_tick(as_idx, t_i) if as_idx >= 0 else 0,
                "" if _is_na(wname) else str(wname),
                flags,
            ])
        kill_feed.sort(key=lambda e: e[0])

        for dt, asid, vsid, wname in zip(pd_ticks, pd_att, pd_vic, pd_wpns):
            if _is_na(dt) or _is_na(asid) or _is_na(vsid):
                continue
            a_idx = sid_get(asid)
            if a_idx is None:
                a_idx = sid_get(str(asid))
            v_idx = sid_get(vsid)
            if v_idx is None:
                v_idx = sid_get(str(vsid))
            if a_idx is None or v_idx is None or a_idx == v_idx:
                continue
            t_i = int(dt)
            a_team = _team_at_tick(a_idx, t_i)
            v_team = _team_at_tick(v_idx, t_i)
            if a_team not in (2, 3) or v_team not in (2, 3) or a_team == v_team:
                continue
            _, is_firearm_kill = get_weapon_max_speed(wname)
            if is_firearm_kill:
                shot_entry = shot_by_tick[a_idx].get(t_i)
                if shot_entry is None:
                    shot_entry = shot_by_tick[a_idx].get(t_i - 1)
                if shot_entry is not None:
                    shot_entry[5] = 2
            if rounds and not any(
                r["start_tick"] - 320
                <= t_i
                <= (
                    max(r["end_tick"] + 192, int(r["next_round_start_tick"]) - 1)
                    if r.get("next_round_start_tick") is not None
                    else r["end_tick"] + 448
                )
                for r in rounds
            ):
                continue
            kills[a_idx].append(t_i)
            kill_events_raw[a_idx].add((t_i, v_idx))
        for i in range(n_players):
            if kills[i]:
                kills[i] = sorted(set(kills[i]))
    kill_events: list[list[list[int]]] = [
        [[t_i, v_idx] for t_i, v_idx in sorted(evs)]
        for evs in kill_events_raw
    ]

    flashes: list[list[list]] = [[] for _ in range(n_players)]
    flash_hits: list[list[list]] = [[] for _ in range(n_players)]
    blinds: list[list[list[int]]] = [[] for _ in range(n_players)]
    if "player_blind" in ev_map and n_players > 0:
        pb_tbl = ev_map["player_blind"]
        pb_ticks = _to_list(pb_tbl.get("tick"))
        n_pb = len(pb_ticks)
        pb_att = _col(pb_tbl, "attacker_steamid", n_pb, "")
        pb_vic = _col(pb_tbl, "user_steamid", n_pb, "")
        pb_dur = _col(pb_tbl, "blind_duration", n_pb, 0.0)
        pb_eid = _col(pb_tbl, "entityid", n_pb, 0)

        flash_groups: dict[tuple[int, int, int], tuple[set[int], float]] = {}
        for bt, asid, vsid, bdur, beid in zip(pb_ticks, pb_att, pb_vic, pb_dur, pb_eid):
            if _is_na(bt) or _is_na(asid) or _is_na(vsid) or _is_na(bdur):
                continue
            dur_f = float(bdur)
            if dur_f < 0.5:
                continue
            a_idx = sid_get(asid)
            if a_idx is None:
                a_idx = sid_get(str(asid))
            v_idx = sid_get(vsid)
            if v_idx is None:
                v_idx = sid_get(str(vsid))
            if v_idx is not None:
                blinds[v_idx].append([int(bt), int(round(dur_f * 100))])
            if a_idx is None or v_idx is None or a_idx == v_idx:
                continue
            t_i = int(bt)
            a_team = _team_at_tick(a_idx, t_i)
            v_team = _team_at_tick(v_idx, t_i)
            if a_team not in (2, 3) or v_team not in (2, 3) or a_team == v_team:
                continue
            flash_hits[a_idx].append([t_i, v_idx, round(dur_f, 2)])
            eid_i = 0 if _is_na(beid) else int(beid)
            key = (t_i, a_idx, eid_i)
            grp = flash_groups.get(key)
            if grp is None:
                flash_groups[key] = ({v_idx}, dur_f)
            else:
                grp[0].add(v_idx)
                if dur_f > grp[1]:
                    flash_groups[key] = (grp[0], dur_f)

        for (t_i, a_idx, _), (victims, max_dur) in flash_groups.items():
            flashes[a_idx].append([t_i, len(victims), round(max_dur, 1)])
        for f_list in flashes:
            f_list.sort(key=lambda item: item[0])
        for fh_list in flash_hits:
            fh_list.sort(key=lambda item: (item[0], item[1]))
        for b_list in blinds:
            b_list.sort(key=lambda item: item[0])

    _report_progress(progress_cb, 97, last_pct)

    voice_intervals: list[list[list[int]]] = [[] for _ in range(n_players)]
    if n_players > 0:
        try:
            raw_voice = parser.parse_voice() or []
        except Exception:
            raw_voice = []
        ticks_by_player: list[list[int]] = [[] for _ in range(n_players)]
        for item in raw_voice:
            if not isinstance(item, dict):
                continue
            v_sid = item.get("steamid")
            v_tick = item.get("tick")
            if _is_na(v_sid) or _is_na(v_tick):
                continue
            p_idx = sid_get(v_sid)
            if p_idx is None:
                p_idx = sid_get(str(v_sid))
            if p_idx is not None:
                ticks_by_player[p_idx].append(int(v_tick))
        for p_idx, tks in enumerate(ticks_by_player):
            if not tks:
                continue
            tks.sort()
            ivs: list[list[int]] = []
            s_t = e_t = tks[0]
            for tk in tks[1:]:
                if tk <= e_t + VOICE_MERGE_GAP_TICKS:
                    if tk > e_t:
                        e_t = tk
                else:
                    ivs.append([s_t, e_t])
                    s_t = e_t = tk
            ivs.append([s_t, e_t])
            voice_intervals[p_idx] = ivs
    has_voice = any(bool(ivs) for ivs in voice_intervals)

    bullets, impacts, lags = _extract_bullets(parser, sid_get, n_players, frames)
    aim_lines = collect_aim_lines(parser, [p["steamid"] for p in players], frames, kill_events, bullets, impacts, lags)
    c4_timeline = _collect_c4_timeline(c4_proc, sid_to_idx)

    default_pov_idx = players[0]["idx"] if players else 0
    payload = {
        "demo": dem_path.name,
        "tickrate": 64,
        "overview": overview,
        "match_info": match_info,
        "players": players,
        "default_pov_idx": default_pov_idx,
        "rounds": rounds,
        "bomb_events": bomb_events,
        "bomb_actions": bomb_actions,
        "c4_timeline": c4_timeline,
        "frames": frames,
        "keystrokes": keystrokes,
        "has_keystrokes": has_keystrokes,
        "shots": shots,
        "bullet_hits": bullet_hits,
        "footsteps": footsteps,
        "smokes": smokes,
        "decoys": decoys,
        "gear": gear,
        "fires": fires,
        "he_blasts": he_blasts,
        "flash_pops": flash_pops,
        "nade_paths": nade_paths,
        "flashes": flashes,
        "flash_hits": flash_hits,
        "util_damage": util_damage,
        "nade_throws": nade_throws,
        "kills": kills,
        "kill_events": kill_events,
        "kill_feed": kill_feed,
        "voice_intervals": voice_intervals,
        "has_voice": has_voice,
        "places": places,
        "player_places": player_places,
        "weapon_names": weapon_names,
        "mouse_tracks": mouse_tracks,
        "mouse_source": mouse_source,
        "bullets": bullets,
        "impacts": impacts,
        "aim_lines": aim_lines,
        "blinds": blinds,
        "ready_spans": ready_spans,
        "wheel": wheel,
        "pings": pings,
    }

    if async_cache:
        threading.Thread(target=_write_cache_atomic, args=(out_json, payload), daemon=True).start()
    else:
        _write_cache_atomic(out_json, payload)
    _report_progress(progress_cb, 100, last_pct)
    return payload, out_json


def parse_demo_to_json(
    dem_input: Path,
    out_json: Path | None = None,
    tick_step: int = 2,
    progress_cb: Callable[[int], None] | None = None,
) -> Path:
    _, cached_path = parse_demo(
        dem_input,
        out_json=out_json,
        tick_step=tick_step,
        progress_cb=progress_cb,
        async_cache=False,
    )
    return cached_path


if __name__ == "__main__":
    maps = extract_all_active_maps()
    print(f"Extracted {len(maps)} maps into {MAPS_DIR}: {maps}")
    if len(sys.argv) > 1:
        dem = Path(sys.argv[1])
        out = parse_demo_to_json(dem)
        print(f"Cached demo JSON -> {out} ({out.stat().st_size / 1024 / 1024:.2f} MB)")
