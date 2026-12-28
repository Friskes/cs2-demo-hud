"""Линии наводки: как двигался прицел перед каждым убийством из огнестрела.

Участки: флик (быстрый рывок к врагу), доводка (всё после него до убийства) и очередь, где мышь в основном гасит отдачу.
Углы в градусах, время в тиках демки, 64 в секунду. Пороги подобраны по 1021 убийству из восьми матчей.
"""

from __future__ import annotations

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
_RECOIL_BASE = _RECOIL + "m_predictableBaseAngle"
_RECOIL_VEL = _RECOIL + "m_predictableBaseAngleVel"
_FOV = (_CAM + "m_iFOV", _CAM + "m_iFOVStart", _CAM + "m_flFOVTime", _CAM + "m_flFOVRate")
_PROPS = ["X", "Y", "Z", "pitch", "yaw", "is_alive", "duck_amount", "game_time", _VIEW_PUNCH, _RECOIL_BASE, _RECOIL_VEL, *_FOV]

_ZEUS_DEF = 31
_BODY_GUN_DEFS = frozenset({9, 11, 38, 40})
_LAG_DEFAULT = 5.5
_BACK_TICKS = 56
_SPAN_TICKS = 128
_NO_FLICK_TICKS = 24
_SHOT_GAP = 40
_SHOT_MAX_ERR = 12.0
_PAUSE_TICKS = 16
_BURST_GAP = 10
_BURST_FROM = 3
_BURST_TAIL = 4

_MOVE_STOP = 18.0
_MOVE_STOP_K = 0.14
_MOVE_VALLEY = 0.38
_MOVE_MIN_PEAK = 20.0
_FLICK_MIN_PEAK = 36.0
_FLICK_PEAK_K = 6.0
_FLICK_MIN_DEG = 2.0
_FLICK_MIN_HEADS = 4.0
_FLICK_GAIN = 0.4
_CHASE_GAIN = 0.6
_CHASE_SPEED = 2.5

_HEAD_R = 4.6
_BODY_R = 8.0
_RECOIL_STEP = 1.0 / 128.0
_BULLET_RECOIL = 2.0
_VIEW_RECOIL = 0.9
_VIEW_PUNCH_DECAY = 18.0
_VIEW_LEAD = 1.9
_VIEW_LEAD_LAG = 0.5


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
    return {(t, a, v): t + shift - ren for t, a, v, _, ren in rows if 0.0 <= t + shift - ren <= 32.0}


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


def _recoil_track(bases: list, vels: list) -> list[tuple[float, float]]:
    """Отдача на каждом тике, как её гасит CS2: в демке есть только значения на момент выстрела, между ними считаем сами."""
    out, prev = [], None
    a, v = [0.0, 0.0], [0.0, 0.0]
    k_exp, k_vel = math.exp(-8.0 * _RECOIL_STEP), math.exp(-4.5 * _RECOIL_STEP)
    for base, vel in zip(bases, vels):
        now = (*(base or (0.0, 0.0))[:2], *(vel or (0.0, 0.0))[:2])
        if now != prev:
            prev, a, v = now, list(now[:2]), list(now[2:])
        else:
            for _ in range(2):
                a = [x * k_exp for x in a]
                ln = math.hypot(*a)
                k = max(0.0, ln - 18.0 * _RECOIL_STEP) / ln if ln > 1e-9 else 0.0
                a = [x * k + y * _RECOIL_STEP * 0.5 for x, y in zip(a, v)]
                v = [y * k_vel for y in v]
                a = [x + y * _RECOIL_STEP * 0.5 for x, y in zip(a, v)]
        out.append((a[0], a[1]))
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
    """Потиковые строки демки в окнах вокруг убийств: быстрый доступ по игроку и тику."""

    def __init__(self, cols: dict[str, list]):
        self.cols = cols
        self.at: dict[str, dict[int, int]] = {}
        for i, (t, sid) in enumerate(zip(cols["tick"], cols["steamid"])):
            self.at.setdefault(str(sid), {})[int(t)] = i

    def rows(self, sid: str, ticks: range) -> list[int] | None:
        got = self.at.get(sid, {})
        idx = [got.get(t) for t in ticks]
        return None if None in idx else idx

    def place(self, sid: str, tick: float) -> tuple[float, float, float, float, float] | None:
        """(x, y, z, поворот, присед) на дробном тике."""
        t0 = math.floor(tick)
        i0, i1 = self.at.get(sid, {}).get(t0), self.at.get(sid, {}).get(t0 + 1)
        if i0 is None or i1 is None:
            return None
        u, c = tick - t0, self.cols
        turn = (c["yaw"][i1] - c["yaw"][i0] + 180.0) % 360.0 - 180.0
        x, y, z, duck = (c[k][i0] + (c[k][i1] - c[k][i0]) * u for k in ("X", "Y", "Z", "duck_amount"))
        return x, y, z, c["yaw"][i0] + turn * u, duck


class _Kill:
    """Одно убийство: взгляд стрелка и враг на его экране по тикам, от начала окна до убийства."""

    def __init__(self, rows: _Rows, shooter: str, victim: str, tick: int, lag: float, body_gun: bool):
        c = rows.cols
        self.ok = False
        first = tick - _SPAN_TICKS
        got = rows.at.get(shooter, {})
        while first < tick and (first not in got or not c["is_alive"][got[first]]):
            first += 1
        idx = rows.rows(shooter, range(first, tick + 1))
        if idx is None or len(idx) < 4 or any(not c["is_alive"][i] for i in idx):
            return
        self.first, self.n, self.body_gun = first, len(idx), body_gun
        self.recoil = _recoil_track([c[_RECOIL_BASE][i] for i in idx], [c[_RECOIL_VEL][i] for i in idx])
        self.view = [_direction(c["pitch"][i], c["yaw"][i]) for i in idx]
        self.aim = [
            _direction(c["pitch"][i] + _BULLET_RECOIL * r[0], c["yaw"][i] + _BULLET_RECOIL * r[1]) for i, r in zip(idx, self.recoil)
        ]
        self.head, self.dist, self.body = [], [], []
        for k, i in enumerate(idx):
            place = rows.place(victim, min(first + k - lag, tick - 1.0))
            if place is None:
                return
            x, y, z, yaw, duck = place
            fwd = 5.0 + 3.0 * duck
            eye = (c["X"][i], c["Y"][i], c["Z"][i] + 64.0 - 18.0 * c["duck_amount"][i])
            head = (x + math.cos(math.radians(yaw)) * fwd - eye[0], y + math.sin(math.radians(yaw)) * fwd - eye[1], z + 62.0 - 15.4 * duck - eye[2])
            self.head.append(_unit(*head))
            self.dist.append(max(1.0, math.sqrt(_dot(head, head))))
            self.body.append((head, (x - eye[0], y - eye[1], z + 38.0 - eye[2])))
        self.err = [_angle(a, h) for a, h in zip(self.aim, self.head)]
        raw = [0.0] + [_angle(self.view[k - 1], self.view[k]) * 64.0 for k in range(1, self.n)]
        self.raw_speed = raw
        self.speed = raw[:1] + [(raw[k - 1] + 2.0 * raw[k] + raw[k + 1]) / 4.0 for k in range(1, self.n - 1)] + raw[-1:]
        self.ok = True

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

    def first_shot(self, shots: list[int], hits: dict[int, int]) -> int:
        """Первый выстрел последней перестрелки с этим врагом (номер тика в окне)."""
        first = self.n - 1
        for t in reversed(shots):
            k = t - self.first
            if k < 0 or first - k > _SHOT_GAP or (self.err[k] > _SHOT_MAX_ERR and t not in hits):
                break
            first = k
        return first

    def find_flick(self, shot0: int, lo: int, shots: list[int]) -> tuple[int, int] | None:
        """Флик: самое размашистое из быстрых движений к врагу в цепочке, которая без долгих остановок ведёт к убийству.

        Остановка дольше _PAUSE_TICKS не на враге рвёт цепочку: до неё игрок смотрел на что-то другое.
        """
        chain: list[tuple[int, int, int]] = []
        for m in reversed([m for m in _moves(self.speed) if m[1] >= lo]):
            after = [t - self.first for t in shots if t - self.first > m[2]]
            until = min([chain[-1][0] if chain else shot0, *after])
            if until - m[2] > _PAUSE_TICKS:
                miss = statistics.median(self.body_err(k) for k in range(m[2], until + 1))
                if miss > self.head_deg(m[2]):
                    break
            chain.append(m)
        best = None
        for start, _, b in chain:
            a = max(0, start - 1)
            size, peak = _angle(self.view[a], self.view[b]), max(self.raw_speed[a:b + 1])
            if size < max(_FLICK_MIN_DEG, _FLICK_MIN_HEADS * self.head_deg(b)) or peak < max(_FLICK_MIN_PEAK, _FLICK_PEAK_K * size):
                continue
            enemy_speed = _angle(self.head[a], self.head[b]) / max(1, b - a) * 64.0
            chased = _angle(self.aim[a], self.head[b]) - self.err[b] >= _CHASE_GAIN * size and peak >= _CHASE_SPEED * enemy_speed
            if (self.err[a] - self.err[b] >= _FLICK_GAIN * size or chased) and (best is None or size > best[0]):
                best = (size, a, b)
        return None if best is None else (best[1], best[2])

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


def _crosshair_path(rows: _Rows, shooter: str, start: int, recoil: list, anchor: int) -> tuple[list[list[int]], list[tuple]]:
    """Путь прицела по тикам (сотые градуса) и прибавка к взгляду на каждом: до точки anchor она равна отдаче на экране.

    Дальше прибавка постоянная: линия продолжается от места, где встал флик, но рисует движение мыши, а не подброс от выстрелов.
    """
    got, c = rows.at[shooter], rows.cols
    lifts = [tuple(_VIEW_RECOIL * r for r in recoil[min(k, anchor)]) for k in range(len(recoil))]
    return [[round(100.0 * (c[axis][got[start + k]] + up)) for axis, up in zip(("pitch", "yaw"), lift)] for k, lift in enumerate(lifts)], lifts


def _on_path(before: list[int], after: list[int], pitch: float, yaw: float) -> list[int]:
    """Точка выстрела на отрезке пути между двумя тиками (сотые градуса): клик попадает внутрь тика, а не на его край."""
    k = math.cos(math.radians(after[0] / 100.0))
    turn = (after[1] - before[1] + 18000) % 36000 - 18000
    dp, dy = after[0] - before[0], turn * k
    size = dp * dp + dy * dy
    seen = (yaw - before[1] + 18000.0) % 36000.0 - 18000.0
    u = max(0.0, min(1.0, ((pitch - before[0]) * dp + seen * k * dy) / size)) if size else 1.0
    return [round(before[0] + dp * u), round(before[1] + turn * u)]


def _camera(rows: _Rows, shooter: str, first: int, last: int, warm: int) -> tuple[list[list[int]], list[int]]:
    """Насколько картинка сдвинута от направления взгляда на каждом тике (сотые градуса) и угол обзора * 10.

    Сдвиг дают толчок камеры при выстреле и часть отдачи; без него линии прыгали бы вместе с прицелом, а не лежали на мире.
    """
    c, got = rows.cols, rows.at.get(shooter, {})
    idx = []
    for t in range(warm, last + 1):
        i = got.get(t)
        if i is None or not c["is_alive"][i]:
            break
        idx.append(i)
    recoil = _recoil_track([c[_RECOIL_BASE][i] for i in idx], [c[_RECOIL_VEL][i] for i in idx])
    shift, fov, kick, age = [], [], None, 0
    for k, i in enumerate(idx):
        punch = tuple((c[_VIEW_PUNCH][i] or (0.0, 0.0))[:2])
        kick, age = (punch, 0) if punch != kick else (kick, age + 1)
        if warm + k < first:
            continue
        fade = math.exp(-_VIEW_PUNCH_DECAY * age / 64.0)
        shift.append([round(100.0 * (p * fade + _VIEW_RECOIL * r)) for p, r in zip(punch, recoil[k])])
        target, start, since, rate = (c[name][i] or 0 for name in _FOV)
        target, start = target or 90, start or 90
        done = min(1.0, max(0.0, (c["game_time"][i] - since) / rate)) if rate > 0 else 1.0
        fov.append(round(10.0 * (start + (target - start) * done)))
    while shift and shift[-1] == [0, 0]:
        shift.pop()
    return [[row[axis] for row in shift] for axis in (0, 1)], fov if any(f != 900 for f in fov) else []


def collect_aim_lines(parser, steamids: list[str], kill_events: list, bullets: list, impacts: list, lags: dict) -> list[list[dict]]:
    """Линии наводки по игрокам, по записи на убийство: флик, где он остановился (stop - AIM_*), выстрелы, путь взгляда по тикам.

    Взгляд и сдвиг картинки в сотых градуса, остальные углы в десятых. lead: на сколько десятых тика взгляд игрока на экране CS2
    впереди остального мира демки; замерено по углу камеры в игре, растёт с его задержкой.
    """
    out: list[list[dict]] = [[] for _ in steamids]
    kills = [(t, a, v) for a, evs in enumerate(kill_events) for t, v in evs]
    ticks = sorted({x for t, _, _ in kills for x in range(max(1, t - _SPAN_TICKS - 40), t + AIM_HOLD_TICKS + 2)})
    if not ticks:
        return out
    try:
        tbl = parser.parse_ticks(_PROPS, ticks=ticks)
        cols = {name: tbl[name].to_pylist() if hasattr(tbl[name], "to_pylist") else list(tbl[name]) for name in ["tick", "steamid", *_PROPS]}
    except Exception:
        return out
    rows = _Rows(cols)
    prev_kill: dict[int, int] = {}
    for t, a, v in sorted(kills):
        before, prev_kill[a] = prev_kill.get(a), t
        shots = {b[0]: b for b in bullets[a] if t - _SPAN_TICKS <= b[0] <= t}
        last = shots.get(t)
        if last is None or last[5] == _ZEUS_DEF:
            continue
        hits = {r[0]: r[4] for r in impacts[a] if t - _SPAN_TICKS <= r[0] <= t and r[1] == v and r[4] >= 0}
        hits.setdefault(t, 0)
        lag = lags.get((t, a, v), _LAG_DEFAULT)
        kill = _Kill(rows, steamids[a], steamids[v], t, lag, last[5] in _BODY_GUN_DEFS)
        if not kill.ok:
            continue
        fired = sorted(shots)
        shot0 = kill.first_shot(fired, hits)
        lo = max(1, shot0 - _BACK_TICKS, before - 2 - kill.first if before is not None else 1)
        flick = kill.find_flick(shot0, lo, fired)
        s = flick[0] if flick else max(lo, shot0 - _NO_FLICK_TICKS)
        start = kill.first + s
        got = rows.at[steamids[a]]
        shift, fov = _camera(rows, steamids[a], start, t + AIM_HOLD_TICKS, max(start - 40, kill.first))
        path, lifts = _crosshair_path(rows, steamids[a], start, kill.recoil[s:], (flick[1] if flick else s) - s)
        line = {
            "kill": t,
            "start": start,
            "flick_end": 0,
            "lead": round(10.0 * (_VIEW_LEAD + _VIEW_LEAD_LAG * lag)),
            "bursts": _bursts([x for x in fired if x >= start], t),
            "shots": [],
            "path": path,
            "shift": shift,
            "fov": fov,
        }
        for x in fired:
            if x >= start:
                base = cols[_RECOIL_BASE][got[x]] or (0.0, 0.0)
                aimed = (b + 100.0 * (up - _BULLET_RECOIL * r) for b, up, r in zip(shots[x][1:3], lifts[x - start], base))
                line["shots"].append([x, hits.get(x, -1), *_on_path(path[max(0, x - start - 1)], path[x - start], *aimed)])
        if flick:
            size = _angle(kill.view[flick[0]], kill.view[flick[1]])
            stop, left = kill.verdict(*flick)
            line.update(flick_end=kill.first + flick[1], size=round(10.0 * size), stop=stop, left=round(10.0 * left))
        out[a].append(line)
    return out
