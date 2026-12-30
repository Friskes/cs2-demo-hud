"""Линии наводки: как двигался прицел перед стрельбой по врагу и во время неё, по записи на каждую перестрелку из огнестрела.

Участки: флик (быстрый рывок, который привёл прицел к врагу), доводка (всё остальное) и очередь, где мышь в основном гасит отдачу.
Углы в градусах, длины в единицах игры, время в тиках демки, 64 в секунду. Пороги подобраны по 2007 перестрелкам из шести матчей.
"""

from __future__ import annotations

import bisect
import math
import statistics

AIM_ON_HEAD = 1
AIM_ON_BODY = 2
AIM_SHORT = 3
AIM_PAST = 4
AIM_HOLD_TICKS = 160

_CAM = "CCSPlayerPawn.CCSPlayer_CameraServices."
_RECOIL = "CCSPlayerPawn.CCSPlayer_AimPunchServices."
_VIEW_PUNCH = _CAM + "m_vecCsViewPunchAngle"
_VIEW_PUNCH_TIME = (_CAM + "m_nCsViewPunchAngleTick", _CAM + "m_flCsViewPunchAngleTickRatio")
_RECOIL_BASE = _RECOIL + "m_predictableBaseAngle"
_RECOIL_VEL = _RECOIL + "m_predictableBaseAngleVel"
_RECOIL_TIME = (_RECOIL + "m_predictableBaseTick", _RECOIL + "m_predictableBaseTickInterpAmount")
_FOV = (_CAM + "m_iFOV", _CAM + "m_iFOVStart", _CAM + "m_flFOVTime", _CAM + "m_flFOVRate")
_PROPS = [
    "X", "Y", "Z", "pitch", "yaw", "is_alive", "is_airborne", "duck_amount", "game_time",
    _VIEW_PUNCH, *_VIEW_PUNCH_TIME, _RECOIL_BASE, _RECOIL_VEL, *_RECOIL_TIME, *_FOV,
]

_ZEUS_DEF = 31
_BODY_GUN_DEFS = frozenset({9, 11, 38, 40})
_LAG_DEFAULT = 5.5
_LAG_MAX = 32.0
_LOOK_TICKS = 128
_LINE_TICKS = 960
_NO_FLICK_TICKS = 48
_WARM_TICKS = 40
_CHAIN_TICKS = 96
_DEATH_TICKS = 4
_SHOT_GAP = 40
_SHOT_MAX_ERR = 12.0
_SEEN_BEFORE = 64
_SEEN_AFTER = 16
_UNSEEN_MAX_ERR = 4.0
_SAME_ENEMY_DEG = 3.0
_SAME_ENEMY_TICKS = 96
_BURST_GAP = 10
_BURST_FROM = 3
_BURST_TAIL = 4

_MOVE_STOP = 18.0
_MOVE_STOP_K = 0.14
_MOVE_VALLEY = 0.38
_MOVE_MIN_PEAK = 20.0
_FLICK_MIN_PEAK = 36.0
_FLICK_PEAK_K = 6.0
_FLICK_BIG_PEAK = 48.0
_FLICK_MIN_DEG = 2.0
_FLICK_MIN_HEADS = 4.0
_FLICK_GAIN = 0.4
_FLICK_TICKS = 26
_FLICK_MEAN = 80.0
_CHASE_GAIN = 0.6
_CHASE_SPEED = 2.5
_FAR_DEG = 2.0
_NEAR_DEG = 12.0
_NEAR_K = 0.5

_HEAD_R = 4.6
_BODY_R = 8.0
_AIM_HALF_W = 16.0
_STEP_REACH = 13.0
_STEP_TICKS = 24
_STEP_MAX = 24.0
_RECOIL_STEP = 1.0 / 128.0
_RECOIL_EXP = math.exp(-8.0 * _RECOIL_STEP)
_RECOIL_VEL_EXP = math.exp(-4.5 * _RECOIL_STEP)
_RECOIL_FORGET = 128.0
_BULLET_RECOIL = 2.0
_VIEW_RECOIL = 0.9
_KICK_EARLY = 0.5


def attack_lags(ticks, attackers, victims, attack_ticks, attack_fracs, render_ticks, render_fracs) -> dict[tuple[int, int, int], float]:
    """На сколько тиков враг на экране стрелявшего отставал от сервера, по каждому попаданию: {(тик, стрелок, цель): тики}.

    Счётчик тиков сервера сдвинут относительно демки на постоянное целое число, а атака обрабатывается через тик после клика.
    """
    rows = [
        (int(t), a, v, at + af, rt + rf)
        for t, a, v, at, af, rt, rf in zip(ticks, attackers, victims, attack_ticks, attack_fracs, render_ticks, render_fracs)
        if None not in (t, a, v, at, af, rt, rf)
    ]
    if not rows:
        return {}
    shift = round(statistics.median(att - t for t, _, _, att, _ in rows) + 1)
    return {(t, a, v): t + shift - ren for t, a, v, _, ren in rows if 0.0 <= t + shift - ren <= _LAG_MAX}


def aimed_enemies(frames: list, bullets: list) -> list[dict[int, int]]:
    """В кого целился игрок на каждом выстреле: {тик: враг}. Попадания и пули впритирку известны точно, а здесь и промахи подальше.

    Враг, которого стрелок видел, подходит и в _SHOT_MAX_ERR градусах от прицела, невидимый (за стеной, в дыму) - только рядом с ним.
    """
    frame_ticks = [f[0] for f in frames]
    states: dict[int, dict[int, list]] = {}

    def at(i: int) -> dict[int, list]:
        if i not in states:
            states[i] = {p[0]: p for p in frames[i][2]}
        return states[i]

    def seen(shooter: int, enemy: int, tick: int) -> bool:
        first, last = bisect.bisect_left(frame_ticks, tick - _SEEN_BEFORE), bisect.bisect_right(frame_ticks, tick + _SEEN_AFTER)
        return any(shooter in at(i)[enemy][9] for i in range(first, last) if enemy in at(i))

    def off(me: list, enemy: list, pitch: float, yaw: float) -> float:
        """Сколько градусов от прицела до края тела врага; стоит стрелок или сидит, здесь не известно, поэтому годится любая высота глаз."""
        dx, dy = enemy[1] - me[1], enemy[2] - me[2]
        dist = max(1.0, math.hypot(dx, dy))
        side = abs((yaw - math.degrees(math.atan2(dy, dx)) + 180.0) % 360.0 - 180.0) - math.degrees(math.atan2(_AIM_HALF_W, dist))
        low, high = (math.degrees(math.atan2(enemy[3] + z - me[3], dist)) for z in (-64.0, 72.0 - 46.0))
        return math.hypot(max(0.0, side), max(0.0, low + pitch, -pitch - high))

    out: list[dict[int, int]] = []
    for shooter, shots in enumerate(bullets):
        found: dict[int, int] = {}
        last = (-_SAME_ENEMY_TICKS - 1, -1)
        for tick, pitch, yaw, *_ in shots if frames else ():
            now = at(min(len(frames) - 1, bisect.bisect_left(frame_ticks, tick)))
            me = now.get(shooter)
            if me is None or me[5] not in (2, 3):
                continue
            errs = {}
            for i, p in now.items():
                if p[5] in (2, 3) and p[5] != me[5] and p[6]:
                    err = off(me, p, pitch / 100.0, yaw / 100.0)
                    if err <= _UNSEEN_MAX_ERR or err <= _SHOT_MAX_ERR and seen(shooter, i, tick):
                        errs[i] = err
            if not errs:
                continue
            enemy = min(errs, key=errs.get)
            if last[1] in errs and tick - last[0] <= _SAME_ENEMY_TICKS and errs[last[1]] <= errs[enemy] + _SAME_ENEMY_DEG:
                enemy = last[1]
            found[tick], last = enemy, (tick, enemy)
        out.append(found)
    return out


def _direction(pitch: float, yaw: float) -> tuple[float, float, float]:
    p, y = math.radians(pitch), math.radians(yaw)
    return math.cos(p) * math.cos(y), math.cos(p) * math.sin(y), -math.sin(p)


def _unit(x: float, y: float, z: float) -> tuple[float, float, float]:
    ln = math.sqrt(x * x + y * y + z * z) or 1.0
    return x / ln, y / ln, z / ln


def _dot(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _angle(a, b) -> float:
    return math.degrees(math.acos(max(-1.0, min(1.0, _dot(a, b)))))


def _recoil_step(ap: float, ay: float, vp: float, vy: float) -> tuple[float, float, float, float]:
    """Шаг затухания отдачи CS2 за 1/128 с: угол и его скорость."""
    ap, ay = ap * _RECOIL_EXP, ay * _RECOIL_EXP
    size = math.hypot(ap, ay)
    k = max(0.0, size - 18.0 * _RECOIL_STEP) / size if size > 1e-9 else 0.0
    half = _RECOIL_STEP * 0.5
    ap, ay, vp2, vy2 = ap * k + vp * half, ay * k + vy * half, vp * _RECOIL_VEL_EXP, vy * _RECOIL_VEL_EXP
    return ap + vp2 * half, ay + vy2 * half, vp2, vy2


def _recoil_track(events: list[tuple], first: int, count: int) -> list[tuple[float, float]]:
    """Отдача на каждом тике: в демке есть только угол и скорость на момент выстрела (events), затухание между ними считаем сами."""
    out = []
    t, state, k = float(first), (0.0, 0.0, 0.0, 0.0), 0
    for q in range(first, first + count):
        while k < len(events) and events[k][0] <= q:
            t, state = events[k][0], events[k][1:]
            k += 1
        if q - t > _RECOIL_FORGET or not any(state):
            t, state = float(q), (0.0, 0.0, 0.0, 0.0)
        while t + 0.5 <= q:
            state = _recoil_step(*state)
            t += 0.5
        ahead, u = _recoil_step(*state) if q > t else state, 2.0 * (q - t)
        out.append((state[0] + (ahead[0] - state[0]) * u, state[1] + (ahead[1] - state[1]) * u))
    return out


def _moves(speed: list[float]) -> list[tuple[int, int, int]]:
    """Отдельные движения прицела (начало, пик, конец): между ними остановка или провал скорости."""
    n = len(speed)
    peaks = [
        i
        for i in range(1, n)
        if speed[i] >= _MOVE_MIN_PEAK and speed[i] >= speed[i - 1] and (i == n - 1 and speed[i] > speed[i - 1] or i < n - 1 and speed[i] > speed[i + 1])
    ]
    used = [False] * n
    out = []
    for p in sorted(peaks, key=lambda i: -speed[i]):
        if used[p]:
            continue
        stop, valley = max(_MOVE_STOP, _MOVE_STOP_K * speed[p]), _MOVE_VALLEY * speed[p]
        a = b = p
        while a > 0 and not used[a - 1] and speed[a] >= stop and not (speed[a - 1] > speed[a] and speed[a] < valley):
            a -= 1
        while b < n - 1 and not used[b + 1] and speed[b] >= stop and not (speed[b + 1] > speed[b] and speed[b] < valley):
            b += 1
        used[a:b + 1] = [True] * (b + 1 - a)
        out.append((a, p, b))
    return sorted(out)


class _Rows:
    """Потиковые строки демки, только нужные игроки и окна: быстрый доступ по игроку и тику."""

    def __init__(self, tbl, need: dict[str, set[int]]):
        def column(name: str) -> list:
            return tbl[name].to_pylist() if hasattr(tbl[name], "to_pylist") else list(tbl[name])

        self.at: dict[str, dict[int, int]] = {sid: {} for sid in need}
        by_id = {key: (need[sid], self.at[sid]) for sid in need for key in (sid, int(sid) if sid.isdigit() else sid)}
        keep: list[int] = []
        for i, (t, sid) in enumerate(zip(column("tick"), column("steamid"))):
            ticks, at = by_id.get(sid, ((), {}))
            if t in ticks:
                at[t] = len(keep)
                keep.append(i)

        def picked(name: str) -> list:
            col = tbl[name] if name in tbl else [None] * (keep[-1] + 1 if keep else 0)
            return col.take(keep).to_pylist() if hasattr(col, "take") else [col[i] for i in keep]

        self.cols = {name: picked(name) for name in _PROPS}
        count, part = (self.cols[name] for name in _VIEW_PUNCH_TIME)
        late = [
            ((count[i] or 0) + (part[i] or 0.0)) / 2.0 - t
            for at in self.at.values()
            for t, i in at.items()
            if t - 1 in at and count[i] != count[at[t - 1]]
        ]
        self.game_shift = round(statistics.median(late) + 0.3) if late else None

    def changes(self, sid: str, first: int, last: int, what: tuple[str, ...], when: tuple[str, str]) -> list[tuple]:
        """Моменты, когда у игрока сменились поля what: (дробный тик демки, значения по порядку). when - счётчик 1/128 с и его доля."""
        got, c = self.at.get(sid, {}), self.cols
        out, before = [], None
        for t in range(first, last + 1):
            i = got.get(t)
            now = None if i is None else tuple(v for name in what for v in (c[name][i] or (0.0, 0.0))[:2])
            if now is not None and before is not None and now != before:
                count, part = (c[name][i] for name in when)
                exact = (count + (part or 0.0)) / 2.0 - self.game_shift if count and self.game_shift is not None else t
                out.append(((exact if abs(exact - t) <= 2.0 else t) - _KICK_EARLY, *now))
            before = now
        return out

    def recoil(self, sid: str, first: int, count: int) -> list[tuple[float, float]]:
        shots = self.changes(sid, first - _WARM_TICKS, first + count - 1, (_RECOIL_BASE, _RECOIL_VEL), _RECOIL_TIME)
        return _recoil_track(shots, first, count)

    def alive_from(self, sid: str, first: int, last: int) -> int | None:
        """С какого тика игрок живёт без перерыва до last; None - на last он мёртв или его нет."""
        got, alive = self.at.get(sid, {}), self.cols["is_alive"]
        t = last + 1
        while t > first and t - 1 in got and alive[got[t - 1]]:
            t -= 1
        return t if t <= last else None

    def place(self, sid: str, tick: float) -> tuple[float, float, float, float, float] | None:
        """(x, y, z, поворот, присед) живого игрока на дробном тике."""
        t0 = math.floor(tick)
        got, c = self.at.get(sid, {}), self.cols
        i0, i1 = got.get(t0), got.get(t0 + 1)
        if i0 is None or i1 is None or not c["is_alive"][i0]:
            return None
        u = tick - t0
        turn = (c["yaw"][i1] - c["yaw"][i0] + 180.0) % 360.0 - 180.0
        x, y, z, duck = (c[k][i0] + (c[k][i1] - c[k][i0]) * u for k in ("X", "Y", "Z", "duck_amount"))
        return x, y, z, c["yaw"][i0] + turn * u, duck

    def eyes(self, sid: str, first: int, last: int) -> list[tuple[float, float, float]]:
        """Где камера игрока на каждом тике.

        На ступеньках и скатах CS2 держит её над землёй под серединой игрока, а не под краем, которым он стоит: эту высоту берём с его
        же пути чуть раньше и чуть позже.
        """
        c, got = self.cols, self.at.get(sid, {})
        idx = []
        for t in range(first - _STEP_TICKS, last + _STEP_TICKS + 1):
            i = got.get(t)
            idx.append(i if i is not None and c["is_alive"][i] else None)
        xs, ys, zs, air = ([None if i is None else c[k][i] for i in idx] for k in ("X", "Y", "Z", "is_airborne"))
        uneven = bytearray(len(idx))
        for k in range(1, len(idx)):
            if idx[k] is not None and idx[k - 1] is not None and abs(zs[k] - zs[k - 1]) > 0.01:
                a, b = max(0, k - _STEP_TICKS), min(len(idx), k + _STEP_TICKS)
                uneven[a:b] = b"\x01" * (b - a)
        out = []
        for k in range(_STEP_TICKS, _STEP_TICKS + last - first + 1):
            if idx[k] is None:
                break
            z = ground = zs[k]
            if uneven[k] and not air[k]:
                for side in (-1, 1):
                    j, way = k, 0.0
                    while way < _STEP_REACH and abs(j + side - k) <= _STEP_TICKS and idx[j + side] is not None and not air[j + side]:
                        way += math.hypot(xs[j + side] - xs[j], ys[j + side] - ys[j])
                        j += side
                    if way >= 0.5 * _STEP_REACH and z - _STEP_MAX < zs[j] < ground:
                        ground = zs[j]
            out.append((xs[k], ys[k], ground + 64.0 - 18.0 * (c["duck_amount"][idx[k]] or 0.0)))
        return out


class _Fight:
    """Перестрелка: куда смотрел стрелок и где на его экране был враг, по тикам от начала окна до последнего выстрела."""

    def __init__(self, rows: _Rows, shooter: str, enemy: str, first: int, last: int, killed: bool, lag: float, body_gun: bool):
        c = rows.cols
        self.n, self.body_gun = 0, body_gun
        start = rows.alive_from(shooter, first, last)
        if start is None:
            return
        spots = []
        for t in range(last, start - 1, -1):
            spot = rows.place(enemy, min(t - lag, last - 1.0) if killed else t - lag)
            if spot is None:
                break
            spots.append(spot)
        self.first, self.n = last + 1 - len(spots), len(spots)
        idx = [rows.at[shooter][t] for t in range(self.first, last + 1)]
        self.idx = idx
        self.recoil = rows.recoil(shooter, self.first, self.n)
        self.view = [_direction(c["pitch"][i], c["yaw"][i]) for i in idx]
        self.aim = [
            _direction(c["pitch"][i] + _BULLET_RECOIL * r[0], c["yaw"][i] + _BULLET_RECOIL * r[1]) for i, r in zip(idx, self.recoil)
        ]
        self.head, self.dist, self.body = [], [], []
        for i, (x, y, z, yaw, duck) in zip(idx, reversed(spots)):
            fwd = 5.0 + 3.0 * duck
            ex, ey, ez = c["X"][i], c["Y"][i], c["Z"][i] + 64.0 - 18.0 * c["duck_amount"][i]
            head = (x + math.cos(math.radians(yaw)) * fwd - ex, y + math.sin(math.radians(yaw)) * fwd - ey, z + 62.0 - 15.4 * duck - ez)
            self.head.append(_unit(*head))
            self.dist.append(max(1.0, math.sqrt(_dot(head, head))))
            self.body.append((head, (x - ex, y - ey, z + 38.0 - ez)))
        self.err = [_angle(a, h) for a, h in zip(self.aim, self.head)]
        raw = [0.0] + [_angle(self.view[k - 1], self.view[k]) * 64.0 for k in range(1, self.n)]
        self.raw_speed = raw
        self.speed = raw[:1] + [(raw[k - 1] + 2.0 * raw[k] + raw[k + 1]) / 4.0 for k in range(1, self.n - 1)] + raw[max(1, self.n - 1):]

    def head_deg(self, k: int) -> float:
        return math.degrees(math.atan(_HEAD_R / self.dist[k]))

    def body_err(self, k: int) -> float:
        """Сколько градусов от прицела до ближайшей точки тела от головы до таза; 0 - прицел на враге."""
        head, hips = self.body[k]
        best = 180.0
        for step in range(9):
            f = step / 8.0
            p = tuple(h + (b - h) * f for h, b in zip(head, hips))
            radius = _HEAD_R + (_BODY_R - _HEAD_R) * min(1.0, f * 3.0)
            best = min(best, _angle(self.aim[k], _unit(*p)) - math.degrees(math.atan(radius / math.sqrt(_dot(p, p)))))
        return max(0.0, best)

    def first_shot(self, shots: list[int], enemy: int, targets: dict[int, int]) -> int:
        """Первый выстрел по этому врагу (номер тика в окне): дальше в прошлое долгая пауза, другая цель или прицел далеко от него."""
        first = self.n - 1
        for t in reversed(shots):
            k = t - self.first
            target = targets.get(t)
            if k < 0 or first - k > _SHOT_GAP or (target is None and self.err[k] > _SHOT_MAX_ERR) or target not in (None, enemy):
                break
            first = k
        return first

    def approach(self, shot0: int, lo: int) -> tuple[int | None, list[tuple[int, int]]]:
        """Начало линии и флики: повороты к врагу до первого выстрела, после которых прицел уже не уходил из его окрестности.

        Медленный поворот тоже начинает линию, но фликом не считается.
        """
        turns = []
        for start, p, b in _moves(self.speed):
            if p < lo or start >= shot0:
                continue
            a = max(0, start - 1)
            size, peak = _angle(self.view[a], self.view[b]), max(self.raw_speed[a:b + 1])
            if size < max(_FLICK_MIN_DEG, _FLICK_MIN_HEADS * self.head_deg(b), self.err[b] - _FAR_DEG):
                continue
            if peak < max(_FLICK_MIN_PEAK, min(_FLICK_BIG_PEAK, _FLICK_PEAK_K * size)):
                continue
            enemy_speed = _angle(self.head[a], self.head[b]) / max(1, b - a) * 64.0
            chased = _angle(self.aim[a], self.head[b]) - self.err[b] >= _CHASE_GAIN * size and peak >= _CHASE_SPEED * enemy_speed
            if self.err[a] - self.err[b] >= _FLICK_GAIN * size or chased:
                turns.append((a, b, size))
        begin, flicks = None, []
        for a, b, size in reversed(turns):
            if b < shot0 and max(self.err[b:shot0 + 1]) > max(_NEAR_DEG, _NEAR_K * size):
                break
            begin = a
            if b - a <= _FLICK_TICKS or size * 64.0 / (b - a) >= _FLICK_MEAN:
                flicks.append((a, b))
        return begin, flicks[::-1]

    def verdict(self, a: int, b: int) -> tuple[int, float]:
        """Где остановился флик: AIM_* и сколько градусов оставалось до головы (для AWP и других винтовок с зумом - до тела)."""
        if self.err[b] <= 1.25 * self.head_deg(b):
            return AIM_ON_HEAD, self.err[b]
        body = self.body_err(b)
        if body <= 0.0:
            return AIM_ON_BODY, self.err[b]
        aim, head = self.aim[b], self.head[b]
        path = tuple(q - p for p, q in zip(self.view[a], self.view[b]))
        left = tuple(h - x * _dot(head, aim) for h, x in zip(head, aim))
        along = _dot(left, tuple(p - x * _dot(path, aim) for p, x in zip(path, aim)))
        return AIM_SHORT if along > 0.0 else AIM_PAST, body if self.body_gun else self.err[b]


def _split_fights(shots: list[int], targets: dict[int, int], kills: set[tuple[int, int]]) -> list[tuple[int, int, int, bool]]:
    """Перестрелки игрока: (враг, первый и последний выстрел по нему, убит ли последним). Новая - после убийства, паузы и смены врага."""
    out: list[list] = []
    cur = None
    for t in shots:
        enemy = targets.get(t)
        if enemy is None:
            continue
        if cur is None or cur[0] != enemy or t - cur[2] > _SHOT_GAP:
            cur = [enemy, t, t, False]
            out.append(cur)
        cur[2] = t
        if (t, enemy) in kills:
            cur[3], cur = True, None
    return [tuple(f) for f in out]


def _bursts(shots: list[int], last: int) -> list[list[int]]:
    """Участки очередей, где отдача уже большая: от _BURST_FROM-й пули подряд до конца очереди."""
    out, run = [], []
    for t in [*shots, 10**9]:
        if run and t - run[-1] > _BURST_GAP:
            if len(run) >= _BURST_FROM:
                out.append([run[_BURST_FROM - 1], min(last, run[-1] + _BURST_TAIL)])
            run = []
        run.append(t)
    return [r for r in out if r[1] > r[0]]


def _steady_lift(recoil: list[tuple[float, float]], shots: dict[int, tuple[float, float]]) -> list[tuple[float, float]]:
    """Прибавка отдачи к взгляду по тикам, с которой линия проходит через точки пуль и не дёргается от подброса между ними.

    shots - номер тика выстрела и отдача в этот миг.
    """
    lift = [(_BULLET_RECOIL * p, _BULLET_RECOIL * y) for p, y in (recoil[k] if k not in shots else shots[k] for k in range(len(recoil)))]
    order = sorted(shots)
    for a, b in zip(order, order[1:]):
        for k in range(a + 1, b):
            u = (k - a) / (b - a)
            line = tuple(x + (y - x) * u for x, y in zip(lift[a], lift[b]))
            if math.hypot(*line) < math.hypot(*lift[k]):
                lift[k] = line
    return lift


def _on_path(before: tuple[float, float], after: tuple[float, float], pitch: float, yaw: float) -> tuple[float, float]:
    """Точка выстрела на отрезке пути между двумя тиками: клик попадает внутрь тика, а не на его край."""
    k = math.cos(math.radians(after[0]))
    turn = (after[1] - before[1] + 180.0) % 360.0 - 180.0
    dp, dy = after[0] - before[0], turn * k
    size = dp * dp + dy * dy
    seen = (yaw - before[1] + 180.0) % 360.0 - 180.0
    u = max(0.0, min(1.0, ((pitch - before[0]) * dp + seen * k * dy) / size)) if size > 1e-9 else 1.0
    return before[0] + dp * u, before[1] + turn * u


def _camera(rows: _Rows, shooter: str, first: int, last: int) -> dict[str, list]:
    """Что двигает картинку кроме взгляда: без этого линии прыгали бы вместе с прицелом, а не лежали на мире.

    kicks - толчки камеры от выстрелов (тик, вверх-вниз, вбок), sway - доля отдачи по тикам, всё в сотых; fov - угол обзора * 10.
    """
    c, got = rows.cols, rows.at.get(shooter, {})
    fov, t = [], first
    while t <= last and (i := got.get(t)) is not None and c["is_alive"][i]:
        target, start, since, rate = (c[name][i] or 0 for name in _FOV)
        target, start = target or 90, start or 90
        done = min(1.0, max(0.0, (c["game_time"][i] - since) / rate)) if rate > 0 else 1.0
        fov.append(round(10.0 * (start + (target - start) * done)))
        t += 1
    sway = [[round(100.0 * _VIEW_RECOIL * r) for r in row] for row in rows.recoil(shooter, first, t - first)]
    while sway and sway[-1] == [0, 0]:
        sway.pop()
    kicks = rows.changes(shooter, first - _WARM_TICKS, t - 1, (_VIEW_PUNCH,), _VIEW_PUNCH_TIME)
    return {
        "kicks": [[round(100.0 * v) for v in kick] for kick in kicks],
        "sway": [[row[axis] for row in sway] for axis in (0, 1)],
        "fov": fov if any(f != 900 for f in fov) else [],
    }


def _line(rows: _Rows, shooter: str, fight: _Fight, fired: list[int], hits: dict[int, int], bullets: dict, flicks: list, s: int) -> dict:
    """Запись для HUD. path и eye - точки мира по тикам (x, y, z подряд, десятые единицы): след прицела на расстоянии врага и камера."""
    start, last = fight.first + s, fight.first + fight.n - 1
    eyes = rows.eyes(shooter, start, last + AIM_HOLD_TICKS)
    c = rows.cols
    lift = _steady_lift(fight.recoil, {t - fight.first: (c[_RECOIL_BASE][fight.idx[t - fight.first]] or (0.0, 0.0))[:2] for t in fired})
    looks = [(c["pitch"][i] + up[0], c["yaw"][i] + up[1]) for i, up in zip(fight.idx, lift)]

    def point(k: int, look: tuple[float, float]) -> list[int]:
        return [round(10.0 * (e + d * fight.dist[k])) for e, d in zip(eyes[k - s], _direction(*look))]

    return {
        "start": start,
        "end": last,
        "flicks": [
            [fight.first + a, fight.first + b, round(10.0 * _angle(fight.view[a], fight.view[b])), stop, round(10.0 * left)]
            for a, b in flicks
            for stop, left in (fight.verdict(a, b),)
        ],
        "bursts": _bursts([t for t in fired if t >= start], last),
        "shots": [
            [t, hits.get(t, -1), *point(t - fight.first, _on_path(looks[max(s, t - fight.first - 1)], looks[t - fight.first], *bullets[t]))]
            for t in fired
            if t >= start
        ],
        "path": [v for k in range(s, fight.n) for v in point(k, looks[k])],
        "eye": [round(10.0 * v) for eye in eyes for v in eye],
        **_camera(rows, shooter, start, last + AIM_HOLD_TICKS),
    }


def collect_aim_lines(
    parser, steamids: list[str], frames: list, kill_events: list, bullets: list, impacts: list, lags: dict
) -> list[list[dict]]:
    """Линии наводки по игрокам, по записи на перестрелку: флики, где каждый остановился (AIM_*), очереди, выстрелы, путь и камера.

    Редкие выстрелы по одному врагу - отдельные записи, но путь между ними не рвётся: следующая начинается там, где кончилась прошлая.
    """
    out: list[list[dict]] = [[] for _ in steamids]
    plans, need = [], {}
    for a, (sid, aimed) in enumerate(zip(steamids, aimed_enemies(frames, bullets))):
        guns = {b[0]: b for b in bullets[a] if b[5] != _ZEUS_DEF}
        kills = {(t, v) for t, v in kill_events[a] if t in guns}
        targets = {t: v for t, v in aimed.items() if t in guns} | {r[0]: r[1] for r in impacts[a] if r[0] in guns} | dict(kills)
        fired = sorted(guns)
        seen = [lag for (_, shooter, _), lag in lags.items() if shooter == a]
        usual = statistics.median(seen) if seen else _LAG_DEFAULT
        before, fought = 0, None
        for enemy, shot, last, killed in _split_fights(fired, targets, kills):
            first = max(1, shot - _LOOK_TICKS - _SHOT_GAP, last - _LINE_TICKS)
            chained = enemy == fought and shot - before <= _CHAIN_TICKS
            fought = None if killed else enemy
            plans.append((a, enemy, first, last, killed, before, chained, usual, guns, targets, fired))
            need.setdefault(sid, set()).update(range(max(1, first - _WARM_TICKS), last + AIM_HOLD_TICKS + _STEP_TICKS + 2))
            need.setdefault(steamids[enemy], set()).update(range(max(1, first - int(_LAG_MAX) - 1), last + 2))
            before = last
    if not plans:
        return out
    try:
        rows = _Rows(parser.parse_ticks(_PROPS, ticks=sorted(set().union(*need.values()))), need)
    except Exception:
        return out
    for a, enemy, first, last, killed, before, chained, usual, guns, targets, fired in plans:
        lag = next((lags[t, a, enemy] for t in reversed(fired) if first <= t <= last and (t, a, enemy) in lags), usual)
        shooter, body_gun = steamids[a], guns[last][5] in _BODY_GUN_DEFS
        last = next((t for t in range(last, last - _DEATH_TICKS, -1) if rows.alive_from(shooter, first, t) is not None), last)
        fight = _Fight(rows, shooter, steamids[enemy], first, last, killed, lag, body_gun)
        if fight.n < 4:
            continue
        mine = [t for t in fired if max(before + 1, fight.first) <= t <= last]
        shot0 = fight.first_shot(mine, enemy, targets)
        lo = max(1, shot0 - _LOOK_TICKS, before - 2 - fight.first)
        s, flicks = fight.approach(shot0, lo)
        if chained:
            s = lo
        elif s is None:
            s = max(lo, shot0 - _NO_FLICK_TICKS)
        hits = {r[0]: r[4] for r in impacts[a] if fight.first <= r[0] <= last and r[1] == enemy and r[4] >= 0}
        if killed and last in guns:
            hits.setdefault(last, 0)
        aims = {t: (guns[t][1] / 100.0, guns[t][2] / 100.0) for t in mine}
        out[a].append(_line(rows, shooter, fight, mine, hits, aims, flicks, s))
    return out
