from __future__ import annotations

import bisect
import ctypes
import ctypes.wintypes as wintypes
import http.server
import json
import math
import socket
import statistics
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QFontMetricsF,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
    QRegion,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from tools.extract_poc_data import (
    ACCURATE_SPEED_RATIO,
    KEY_A,
    KEY_CTRL,
    KEY_D,
    KEY_LMB,
    KEY_RMB,
    KEY_S,
    KEY_SHIFT,
    KEY_SPACE,
    KEY_W,
    MOUSE_FLAG_NEW_LIFE,
    MOUSE_FLAG_SCOPED,
    READY_DRAW,
    READY_RELOAD,
    SLOT_KEYS,
    WHEEL_JUMP,
    WHEEL_NEXT,
    WHEEL_PREV,
    get_app_dir,
    get_weapon_max_speed,
)
from tools.aim_lines import AIM_HOLD_TICKS, AIM_ON_BODY, AIM_ON_HEAD, AIM_PAST, AIM_SHORT
from tools.app_info import APP_NAME
from tools.crosshair_session import QUERY_CVARS, CrosshairSession, is_cs2_running, parse_console_values
from tools.demo_library import local_wheel_binds
from tools.i18n import localize_tree, tr
from tools.weapon_icons import ensure_icons, icon_path

BASE_DIR = get_app_dir()
MAPS_DIR = BASE_DIR / "maps"
GSI_PORT = 8766
NETCON_HOST = "127.0.0.1"
NETCON_PORT = 2121
CONFIG_PATH = BASE_DIR / "overlay_config.json"
Q_DECAY_SEC = 5.0
C4_DECAY_SEC = 8.0
DEATH_X_DECAY_SEC = 3.0
DEATH_X_DYING_FADE_SEC = 5.5
PLAYER_LOCK_DEATH_DELAY_MIN = 0
PLAYER_LOCK_DEATH_DELAY_MAX = 10
PLAYER_LOCK_DEATH_DELAY_DEFAULT = 2
LOCK_MANUAL_SWITCH_GRACE_SEC = 1.5
LOCK_SPEC_MAX_ATTEMPTS = 4
SPEC_RETRY_SEC = 0.2
SPEC_RETRY_MAX = 6
PLAYER_LOCK_ROUND_LEAD_AUTO = "auto"
PLAYER_LOCK_ROUND_LEAD_MIN = 0
PLAYER_LOCK_ROUND_LEAD_MAX = 20
PLAYER_LOCK_ROUND_LEAD_FALLBACK_SEC = 3
PLAYER_LOCK_ROUND_LEAD_VOICE_PRE_SEC = 1.0
PLAYER_LOCK_ROUND_LEAD_DEFAULT = 0
PLAYER_LOCK_ROUND_LEAD_AUTO_TOOLTIP = (
    "Jumps to 1s before the first freezetime voice comm, or 3s before round start if no one speaks."
)
PLAYER_LOCK_KILL_LEAD_SEC = 3.0
POV_CONE_FOV_DEG = 103.0
ELEV_ARROW_THRESHOLD = 180.0
HUD_FONT_FAMILIES = ["Bahnschrift", "Arial", "Segoe UI"]
VOICE_MODES = ("off", "team", "all")
STRAFE_STYLES = ("gauge", "graph")
STRAFE_SPEED_TOP = 320.0
STRAFE_WIDTH_MIN = 200
STRAFE_WIDTH_MAX = 800
STRAFE_WIDTH_DEFAULT = 360
STRAFE_TIME_MIN = 0.5
STRAFE_TIME_MAX = 10.0
STRAFE_TIME_DEFAULT = 3.0
RING_SIZE_MIN = 12
RING_SIZE_MAX = 300
RING_DEFAULTS = {"ring_x": -1, "ring_y": 0, "ring_size": 60}
RING_RGB = {READY_DRAW: (90, 200, 250), READY_RELOAD: (255, 176, 32)}
MOUSE_STYLES = ("pad", "screen")
MOUSE_WINDOW_MIN = 0.2
MOUSE_WINDOW_MAX = 2.0
MOUSE_WINDOW_DEFAULT = 0.5
MOUSE_PAD_KNEE = 8.0
MOUSE_PAD_FULL = 2500.0
MOUSE_VEL_SPAN_SEC = 0.1
MOUSE_RING_SEGMENTS = 48
MOUSE_RING_DECAY_SEC = 0.25
WHEEL_PING = 4
WHEEL_CMDS = {WHEEL_NEXT: "invnext", WHEEL_PREV: "invprev", WHEEL_JUMP: "+jump", WHEEL_PING: "player_ping"}
WHEEL_ONE_WAY_MIN = 12
WHEEL_FADE_SEC = 0.35
WHEEL_NOTCH_SEC = 0.09
WHEEL_UNSURE_RGB = (176, 186, 200)
MOUSE_MOVE_RGB = (253, 246, 120)
MOUSE_FIRE_RGB = (255, 84, 72)
MATCH_YAW_K = 0.33
MATCH_MIN_MOVE = 1.0
MATCH_RESYNC_TICKS = 8.0
TIMER_ONLY_SEC = 0.2
TIMER_SLACK_TICKS = 10.0
POV_LEAD_TICKS = 4.7
AIM_LINES_AHEAD_SEC = 0.003
AIM_TRAIL_TAPER = 0.6
AIM_LEGEND_FADE_SEC = 0.5
AIM_CFG_LIMITS = {"aim_trail_sec": (0.3, 1.0, 2.5), "aim_width": (0.4, 1.0, 2.5)}
CAM_KICK_DECAY = 18.0
AIM_FLICK_RGB = (38, 214, 240)
AIM_FIX_RGB = (255, 204, 51)
AIM_RECOIL_RGB = (206, 212, 220)
CS2_VFOV_TAN_HALF = 0.75
SPRAY_GAP_TICKS = 24
SPRAY_HOLD_SEC = 3.0
SPRAY_FADE_SEC = 1.0
BLIND_MAX_SEC = 7.0
BLIND_FADE_SEC = 0.3
BLIND_FULL_LEFT_SEC = 3.0
BLIND_SEE_ALPHA = 0.8
BLIND_SEE_LEFT_SEC = BLIND_FULL_LEFT_SEC * math.sqrt(BLIND_SEE_ALPHA)
BLIND_MIN_SEC = 0.05
CAM_SPEC_MODES = {"first": 2, "third": 3, "free": 4}
XRAY_JUMP_TICKS = (64.0, 200.0)
XRAY_REFRESH_SEC = (0.0, 0.6)
XRAY_REFRESH_CMD = "toggle spec_show_xray; toggle spec_show_xray"
# Высота панели демки CS2 при 1080p: panorama/styles/hud/huddemocontroller, .DemoControllerFull #Contents.
DEMO_BAR_PX_1080 = 96
FULLMAP_MIN_SIDE = 0.1
FULLMAP_HIDE_CVARS = ("r_drawworld", "r_drawskybox", "r_drawcsplayers", "r_drawparticles", "r_drawviewmodel", "r_drawropes", "r_drawdecals")
FULLMAP_ICON_SCALE = 0.66
FULLMAP_MAX_ZOOM = 8.0
FULLMAP_ZOOM_STEP = 1.25
RADAR_BOX_SAMPLE = 512
RADAR_BOX_ALPHA = 200
RADAR_BOX_PAD = 24.0
RADAR_DOT_R = 4.9
BLIND_RING_K = 1.3
BLIND_GLOW_K = 1.3
HE_BLAST_SEC = 1.5
HE_BLAST_GROW_SEC = 0.12
HE_BLAST_RADIUS = 200.0
FLASH_POP_SEC = 0.5
FLASH_POP_GROW_SEC = 0.05
FLASH_POP_RADIUS = 70.0
MAP_NAME_MAX_EM = 6.5
KILL_FEED_SEC = 6.0
KILL_FEED_FADE_SEC = 0.5
KILL_FEED_MAX = 8
KILL_FEED_SCALE = 1.3
KILL_FEED_FLAG_ICONS = (
    (16, "blind_kill"),
    (64, "inairkill"),
    (None, ""),
    (4, "noscope"),
    (8, "smoke_kill"),
    (2, "penetrate"),
    (1, "icon_headshot"),
)
KILL_FEED_TEXT = {
    "icon_headshot": "HS",
    "penetrate": "WB",
    "noscope": "NS",
    "smoke_kill": "SMOKE",
    "blind_kill": "BLIND",
    "inairkill": "AIR",
    "flashbang_assist": "FLASH",
    "icon_suicide": "X",
}
TRACER_SEC = 0.25
TRACER_MAX_LEN = 8000.0
WALL_MASK_SIZE = 512
WALL_ALPHA = 128
ROUND_TIME_SEC = 115
BOMB_TIMER_SEC = 40
WEAPON_SHORT_NAMES = {
    "Desert Eagle": "Deagle",
    "Glock-18": "Glock",
    "Dual Berettas": "Berettas",
    "High Explosive Grenade": "HE",
    "Incendiary Grenade": "Incendiary",
    "Smoke Grenade": "Smoke",
    "Decoy Grenade": "Decoy",
    "C4 Explosive": "C4",
    "Zeus x27": "Zeus",
    "armor": "Kevlar",
    "armor_helmet": "Kevlar+Helmet",
    "defuser": "Kit",
}
PISTOLS = frozenset(
    ("Glock-18", "USP-S", "P2000", "P250", "Desert Eagle", "Five-SeveN", "Tec-9", "CZ75-Auto", "Dual Berettas", "R8 Revolver")
)
GRENADE_ORDER = ("High Explosive Grenade", "Flashbang", "Smoke Grenade", "Molotov", "Incendiary Grenade", "Decoy Grenade")
NADE_PATH_FADE_SEC = 1.0
NADE_PATH_MAX_TICKS = 12 * 64
NADE_PATH_RGB = {
    "he": (240, 92, 80),
    "flash": (255, 214, 72),
    "smoke": (196, 206, 218),
    "molly": (246, 152, 68),
    "inc": (246, 152, 68),
    "decoy": (190, 170, 140),
}
SPRAY_TARGET_MAX_DEG = 12.0
CS2_EYE_STAND = 64.0
CS2_EYE_CROUCH = 46.0
CS2_DUCK_SEC = 0.25
SPRAY_TAP_HOLD_SEC = 0.6
SPRAY_TAP_FADE_SEC = 0.4
SPRAY_PATTERN_MAX_BULLETS = 150
SPRAY_WEAPON_DEFS = frozenset(
    (
        7, 8, 10, 13, 16, 39, 60,
        17, 19, 23, 24, 26, 33, 34,
        14, 28,
        63,
    )
)
SPRAY_IDEAL_RGB = (214, 160, 72)
SPRAY_PLAYER_RGB = (240, 72, 128)
MOVE_KEY_RGB = {KEY_W: (64, 170, 170), KEY_A: (72, 123, 176), KEY_S: (150, 104, 204), KEY_D: (196, 158, 92)}
MOVE_CONFLICT_RGB = (194, 82, 84)
SHOT_SPREAD_RGB = (240, 162, 62)
SPREAD_CLEAN_RATIO = 1.35
SPREAD_FULL_RATIO = 6.0
IMPACT_GAP_TICKS = 96
IMPACT_HOLD_SEC = 3.0
IMPACT_FADE_SEC = 1.0
IMPACT_MAX_DOTS = 40
IMPACT_LAT_HALF = 40.0
IMPACT_DZ_LO = -6.0
IMPACT_DZ_HI = 84.0
IMPACT_HEAD_LEAN = 4.2
IMPACT_CROUCH_BODY_DROP = 11.0
IMPACT_CROUCH_HEAD_DROP = 9.0
IMPACT_HEAD_RGB = (255, 72, 72)
IMPACT_BODY_RGB = (255, 164, 60)
IMPACT_LIMB_RGB = (236, 214, 92)
IMPACT_MISS_RGB = (232, 236, 240)
KEY_PRIMARY = SLOT_KEYS[0]
KEY_PISTOL = SLOT_KEYS[1]
KEY_KNIFE = SLOT_KEYS[2]
VOICE_HOLD_SEC = 0.25
VOICE_FADE_SEC = 0.18
VOICE_MAX_ROWS = 10
VOICE_REACTION_SEC_MIN = 1
VOICE_REACTION_SEC_MAX = 15
VOICE_REACTION_SEC_DEFAULT = 3
VOICE_PLAYER_COLORS: dict[str, QColor] = {
    "yellow": QColor(246, 238, 72),
    "purple": QColor(186, 128, 245),
    "green": QColor(42, 206, 148),
    "blue": QColor(126, 206, 252),
    "orange": QColor(255, 166, 62),
    "gray": QColor(218, 224, 232),
}
NADE_CHAT_FADE_IN_SEC = 0.5
NADE_CHAT_HOLD_SEC = 14.0
NADE_CHAT_FADE_OUT_END_SEC = 15.0
NADE_CHAT_MAX_ROWS = 8
NADE_CHAT_STYLES: dict[str, tuple[str, QColor]] = {
    "he": ("HE Grenade!", QColor(235, 78, 78)),
    "flash": ("Flashbang!", QColor(118, 168, 232)),
    "smoke": ("Smoke!", QColor(206, 224, 198)),
    "inc": ("Incendiary!", QColor(228, 168, 72)),
    "molly": ("Molotov!", QColor(228, 168, 72)),
    "decoy": ("Decoy!", QColor(218, 222, 228)),
    "plant": ("PLANTING!", QColor(232, 174, 68)),
    "defuse": ("DEFUSING!", QColor(232, 174, 68)),
}


def _u32_to_i32(val: int) -> int:
    val &= 0xFFFFFFFF
    return val - 0x100000000 if val >= 0x80000000 else val


def _normalize_round_lead(val) -> str | int:
    if isinstance(val, str) and val.strip().lower() == PLAYER_LOCK_ROUND_LEAD_AUTO:
        return PLAYER_LOCK_ROUND_LEAD_AUTO
    try:
        return max(PLAYER_LOCK_ROUND_LEAD_MIN, min(PLAYER_LOCK_ROUND_LEAD_MAX, int(val)))
    except (ValueError, TypeError):
        return PLAYER_LOCK_ROUND_LEAD_DEFAULT

CS_COLORS = {
    "green": QColor(14, 158, 118),
    "blue": QColor(108, 198, 250),
    "yellow": QColor(242, 232, 68),
    "purple": QColor(186, 48, 154),
    "orange": QColor(238, 132, 42),
    "gray": QColor(154, 164, 178),
}

HUD_COLOR_PRESETS: list[tuple[int, str, QColor | None]] = [
    (0, "Team Color", None),
    (12, "Player Color", None),
    (1, "White", QColor(232, 232, 232)),
    (2, "Bright White", QColor(255, 255, 255)),
    (3, "Light Blue", QColor(150, 200, 255)),
    (4, "Blue", QColor(36, 120, 255)),
    (5, "Purple", QColor(200, 100, 255)),
    (6, "Red", QColor(255, 41, 36)),
    (7, "Orange", QColor(255, 113, 36)),
    (8, "Yellow", QColor(255, 247, 36)),
    (9, "Green", QColor(62, 255, 36)),
    (10, "Aqua", QColor(112, 255, 219)),
    (11, "Pink", QColor(255, 156, 205)),
]
HUD_COLOR_BY_ID: dict[int, QColor | None] = {cid: col for cid, _, col in HUD_COLOR_PRESETS}
HUD_TEAM_COLORS: dict[int, QColor] = {
    3: QColor(150, 200, 250),
    2: QColor(234, 190, 84),
}
HUD_PLAYER_COLORS: dict[str, QColor] = {
    "yellow": QColor(248, 246, 45),
    "purple": QColor(192, 54, 153),
    "green": QColor(29, 162, 132),
    "blue": QColor(136, 206, 245),
    "orange": QColor(255, 155, 37),
}


def _make_hud_swatch_icon(color_id: int, color: QColor | None) -> QIcon:
    pm = QPixmap(10, 10)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    if color is not None:
        p.setBrush(color)
        p.setPen(QPen(QColor(0, 0, 0, 90), 0.8))
        p.drawRoundedRect(QRectF(0.5, 0.5, 9.0, 9.0), 2.0, 2.0)
    elif color_id == 0:
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0.5, 0.5, 9.0, 9.0), 2.0, 2.0)
        p.setClipPath(clip)
        p.fillRect(QRectF(0.5, 0.5, 4.5, 9.0), HUD_TEAM_COLORS[3])
        p.fillRect(QRectF(5.0, 0.5, 4.5, 9.0), HUD_TEAM_COLORS[2])
        p.setClipping(False)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 90), 0.8))
        p.drawRoundedRect(QRectF(0.5, 0.5, 9.0, 9.0), 2.0, 2.0)
    else:
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0.5, 0.5, 9.0, 9.0), 2.0, 2.0)
        p.setClipPath(clip)
        p.fillRect(QRectF(0.5, 0.5, 4.5, 4.5), HUD_PLAYER_COLORS["yellow"])
        p.fillRect(QRectF(5.0, 0.5, 4.5, 4.5), HUD_PLAYER_COLORS["purple"])
        p.fillRect(QRectF(0.5, 5.0, 4.5, 4.5), HUD_PLAYER_COLORS["green"])
        p.fillRect(QRectF(5.0, 5.0, 4.5, 4.5), HUD_PLAYER_COLORS["blue"])
        p.setClipping(False)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 90), 0.8))
        p.drawRoundedRect(QRectF(0.5, 0.5, 9.0, 9.0), 2.0, 2.0)
    p.end()
    return QIcon(pm)

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOPMOST = 0x00000008
WS_EX_NOACTIVATE = 0x08000000
WM_MOUSEACTIVATE = 0x0021
MA_NOACTIVATE = 3
WM_HOTKEY = 0x0312
HOTKEY_SETTINGS = 101
HOTKEY_ENEMIES = 103
HOTKEY_LOCK = 104
HOTKEY_EDIT = 105
VK_F1 = 0x70
VK_F2 = 0x71
HOTKEY_CFG = (
    (HOTKEY_SETTINGS, "key_settings", "F8"),
    (HOTKEY_ENEMIES, "key_enemies", "F7"),
    (HOTKEY_LOCK, "key_lock", "F1"),
    (HOTKEY_EDIT, "key_edit", "F2"),
)
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
VK_F7 = 0x76
VK_F8 = 0x77
VK_TAB = 0x09

_VK_TO_NAME: dict[int, str] = {
    **{0x70 + i: f"F{i + 1}" for i in range(24)},
    **{0x41 + i: chr(65 + i) for i in range(26)},
    **{0x30 + i: str(i) for i in range(10)},
    **{0x60 + i: f"Numpad{i}" for i in range(10)},
    0x2D: "Insert",
    0x2E: "Delete",
    0x24: "Home",
    0x23: "End",
    0x21: "PageUp",
    0x22: "PageDown",
    0x13: "Pause",
    0x20: "Space",
    0x08: "Backspace",
    0x0D: "Enter",
    0x26: "Up",
    0x28: "Down",
    0x25: "Left",
    0x27: "Right",
    0x14: "CapsLock",
    0x91: "ScrollLock",
    0xC0: "`",
    0xBD: "-",
    0xBB: "=",
    0xDB: "[",
    0xDD: "]",
    0xDC: "\\",
    0xBA: ";",
    0xDE: "'",
    0xBC: ",",
    0xBE: ".",
    0xBF: "/",
}
_NAME_TO_VK: dict[str, int] = {name.lower(): vk for vk, name in _VK_TO_NAME.items()}

_QT_KEY_TO_VK: dict[int, int] = {
    **{int(Qt.Key_F1) + i: 0x70 + i for i in range(24)},
    **{int(Qt.Key_A) + i: 0x41 + i for i in range(26)},
    **{int(Qt.Key_0) + i: 0x30 + i for i in range(10)},
    int(Qt.Key_Insert): 0x2D,
    int(Qt.Key_Delete): 0x2E,
    int(Qt.Key_Home): 0x24,
    int(Qt.Key_End): 0x23,
    int(Qt.Key_PageUp): 0x21,
    int(Qt.Key_PageDown): 0x22,
    int(Qt.Key_Pause): 0x13,
    int(Qt.Key_Space): 0x20,
    int(Qt.Key_Backspace): 0x08,
    int(Qt.Key_Return): 0x0D,
    int(Qt.Key_Enter): 0x0D,
    int(Qt.Key_Up): 0x26,
    int(Qt.Key_Down): 0x28,
    int(Qt.Key_Left): 0x25,
    int(Qt.Key_Right): 0x27,
    int(Qt.Key_CapsLock): 0x14,
    int(Qt.Key_ScrollLock): 0x91,
    int(Qt.Key_QuoteLeft): 0xC0,
    int(Qt.Key_Minus): 0xBD,
    int(Qt.Key_Equal): 0xBB,
    int(Qt.Key_BracketLeft): 0xDB,
    int(Qt.Key_BracketRight): 0xDD,
    int(Qt.Key_Backslash): 0xDC,
    int(Qt.Key_Semicolon): 0xBA,
    int(Qt.Key_Apostrophe): 0xDE,
    int(Qt.Key_Comma): 0xBC,
    int(Qt.Key_Period): 0xBE,
    int(Qt.Key_Slash): 0xBF,
}


def parse_hotkey(spec: str) -> tuple[int, int] | None:
    if not isinstance(spec, str):
        return None
    parts = [p.strip() for p in spec.split("+") if p.strip()]
    if not parts:
        return None
    mods = 0
    for mod_part in parts[:-1]:
        low = mod_part.lower()
        if low in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif low == "alt":
            mods |= MOD_ALT
        elif low == "shift":
            mods |= MOD_SHIFT
        else:
            return None
    vk = _NAME_TO_VK.get(parts[-1].lower())
    return (mods, vk) if vk is not None else None


def format_hotkey(mods: int, vk: int) -> str | None:
    key_name = _VK_TO_NAME.get(vk)
    if key_name is None:
        return None
    parts: list[str] = []
    if mods & MOD_CONTROL:
        parts.append("Ctrl")
    if mods & MOD_ALT:
        parts.append("Alt")
    if mods & MOD_SHIFT:
        parts.append("Shift")
    parts.append(key_name)
    return "+".join(parts)

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _apply_win32_overlay_styles(hwnd: int, click_through: bool, no_activate: bool | None = None):
    if no_activate is None:
        no_activate = click_through
    ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    ex |= WS_EX_LAYERED | WS_EX_TOPMOST
    if click_through:
        ex |= WS_EX_TRANSPARENT
    else:
        ex &= ~WS_EX_TRANSPARENT
    if no_activate:
        ex |= WS_EX_NOACTIVATE
    else:
        ex &= ~WS_EX_NOACTIVATE
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex)


def _is_cs2_pid(pid: int) -> bool:
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return False
    try:
        buf = ctypes.create_unicode_buffer(512)
        sz = wintypes.DWORD(512)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(sz)):
            return buf.value.lower().endswith("\\cs2.exe")
        return False
    finally:
        kernel32.CloseHandle(h)


@dataclass
class SyncState:
    lock: threading.Lock = field(default_factory=threading.Lock)
    gsi_connected: bool = False
    gsi_last_ts: float = 0.0
    activity: str = ""
    observed_steamid: str = ""
    gsi_has_player: bool = False
    gsi_map_live: bool = False
    round_num: int = 0
    gsi_prev_poses: dict[str, tuple[float, float, float, float]] = field(default_factory=dict)
    gsi_live_poses: dict[str, tuple[float, float, float, float]] = field(default_factory=dict)
    gsi_prev_ts: float = 0.0
    gsi_pos_seq: int = 0
    gsi_last_change_ts: float = 0.0
    gsi_bomb: tuple[str, float, float, float, str] | None = None
    gsi_has_weapons: bool = False
    gsi_phase: str = ""
    gsi_phase_ends_in: float = -1.0
    gsi_phase_ts: float = 0.0
    gsi_timer_seq: int = 0
    gsi_game_sec: float = 0.0
    netcon_connected: bool = False
    gsi_observer_slots: dict[str, int] = field(default_factory=dict)
    gsi_player_teams: dict[str, str] = field(default_factory=dict)


_cached_cs2_hwnd: int | None = None
_last_hwnd_enum_ts: float = 0.0


def _phys_rect_to_logical(x: int, y: int, w: int, h: int) -> tuple[int, int, int, int]:
    """Пиксели экрана из Win32 -> логические координаты Qt.

    При масштабе Windows выше 100% Qt ставит окна в логических единицах, и без пересчёта HUD уезжает
    от левого верхнего угла (на 125% в 1.25 раза). У каждого экрана Qt сохраняет исходный левый верхний угол.
    """
    cx, cy = x + w / 2.0, y + h / 2.0
    target = None
    for scr in QApplication.screens():
        g = scr.geometry()
        dpr = scr.devicePixelRatio()
        if g.x() <= cx < g.x() + g.width() * dpr and g.y() <= cy < g.y() + g.height() * dpr:
            target = scr
            break
    if target is None:
        target = QApplication.primaryScreen()
    if target is None:
        return (x, y, w, h)
    g = target.geometry()
    dpr = max(0.01, target.devicePixelRatio())
    return (
        int(round(g.x() + (x - g.x()) / dpr)),
        int(round(g.y() + (y - g.y()) / dpr)),
        int(round(w / dpr)),
        int(round(h / dpr)),
    )



def find_cs2_client_rect() -> tuple[int, int, int, int, bool] | None:
    global _cached_cs2_hwnd, _last_hwnd_enum_ts

    hwnd = _cached_cs2_hwnd
    if hwnd:
        if user32.IsWindow(hwnd) and user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd):
            rect = wintypes.RECT()
            if user32.GetClientRect(hwnd, ctypes.byref(rect)) and (rect.right - rect.left >= 320 and rect.bottom - rect.top >= 240):
                pt = wintypes.POINT(rect.left, rect.top)
                user32.ClientToScreen(hwnd, ctypes.byref(pt))
                fg = user32.GetForegroundWindow()
                return (*_phys_rect_to_logical(pt.x, pt.y, rect.right - rect.left, rect.bottom - rect.top), fg == hwnd)
        _cached_cs2_hwnd = None

    now = time.perf_counter()
    if now - _last_hwnd_enum_ts < 0.5:
        return None
    _last_hwnd_enum_ts = now

    target_hwnd = None

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def enum_cb(cur_hwnd, lparam):
        nonlocal target_hwnd
        if not user32.IsWindowVisible(cur_hwnd) or user32.IsIconic(cur_hwnd):
            return True
        rect = wintypes.RECT()
        user32.GetClientRect(cur_hwnd, ctypes.byref(rect))
        if rect.right - rect.left < 320 or rect.bottom - rect.top < 240:
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(cur_hwnd, ctypes.byref(pid))
        if _is_cs2_pid(pid.value):
            target_hwnd = cur_hwnd
            return False
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(cur_hwnd, buf, 256)
        if "Counter-Strike 2" in buf.value:
            target_hwnd = cur_hwnd
            return False
        return True

    user32.EnumWindows(enum_cb, 0)
    if not target_hwnd:
        return None

    _cached_cs2_hwnd = target_hwnd
    rect = wintypes.RECT()
    if not user32.GetClientRect(target_hwnd, ctypes.byref(rect)):
        return None
    pt = wintypes.POINT(rect.left, rect.top)
    user32.ClientToScreen(target_hwnd, ctypes.byref(pt))
    fg = user32.GetForegroundWindow()
    return (*_phys_rect_to_logical(pt.x, pt.y, rect.right - rect.left, rect.bottom - rect.top), fg == target_hwnd)


class GSIHandler(http.server.BaseHTTPRequestHandler):
    sync_state: SyncState = None
    control_callback = None

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        self.send_response(200)
        self.end_headers()
        try:
            payload = json.loads(body.decode("utf-8"))
        except Exception:
            return

        if self.path == "/control" and self.control_callback is not None:
            self.control_callback(payload)
            return

        now = time.perf_counter()
        with self.sync_state.lock:
            self.sync_state.gsi_connected = True
            self.sync_state.gsi_last_ts = now
            player = payload.get("player") or {}
            self.sync_state.activity = str(player.get("activity", ""))
            sid = player.get("steamid")
            self.sync_state.gsi_has_player = bool(sid)
            if sid:
                self.sync_state.observed_steamid = str(sid)
            mp = payload.get("map") or {}
            self.sync_state.gsi_map_live = bool(mp)
            if "round" in mp:
                self.sync_state.round_num = int(mp["round"])

            pose_map: dict[str, tuple[float, float, float, float]] = {}

            def _extract_pose(p_obj: dict, prev_yaw: float) -> tuple[float, float, float, float] | None:
                pos_str = p_obj.get("position")
                if not pos_str:
                    return None
                parts = pos_str.split(",")
                if len(parts) < 2:
                    return None
                try:
                    gx, gy = float(parts[0]), float(parts[1])
                    gz = float(parts[2]) if len(parts) >= 3 else 0.0
                except ValueError:
                    return None
                yaw = prev_yaw
                fwd_str = p_obj.get("forward")
                if fwd_str:
                    fparts = fwd_str.split(",")
                    if len(fparts) >= 2:
                        try:
                            fx, fy = float(fparts[0]), float(fparts[1])
                            if abs(fx) > 1e-6 or abs(fy) > 1e-6:
                                yaw = round(math.degrees(math.atan2(fy, fx)), 1)
                        except ValueError:
                            pass
                return (gx, gy, gz, yaw)

            def _has_c4_weapon(p_obj: dict) -> bool:
                weapons = p_obj.get("weapons")
                if not isinstance(weapons, dict):
                    return False
                for w in weapons.values():
                    if not isinstance(w, dict):
                        continue
                    if str(w.get("name", "")).lower() == "weapon_c4" or str(w.get("type", "")).lower() == "c4":
                        return True
                return False

            prev_poses = self.sync_state.gsi_live_poses
            allp = payload.get("allplayers") or {}
            has_weapons_data = False
            c4_weapon_sid = ""
            obs_slots: dict[str, int] = {}
            p_teams: dict[str, str] = {}
            for p_sid, p_obj in allp.items():
                if not isinstance(p_obj, dict):
                    continue
                sid_s = str(p_sid)
                if p_obj.get("team"):
                    p_teams[sid_s] = str(p_obj["team"]).upper()
                slot_raw = p_obj.get("observer_slot")
                if slot_raw is not None:
                    try:
                        obs_slots[sid_s] = int(slot_raw)
                    except (TypeError, ValueError):
                        pass
                if isinstance(p_obj.get("weapons"), dict):
                    has_weapons_data = True
                st = p_obj.get("state") or {}
                if st.get("health", 1) <= 0:
                    continue
                if not c4_weapon_sid and _has_c4_weapon(p_obj):
                    c4_weapon_sid = sid_s
                prev_yaw = prev_poses[sid_s][3] if sid_s in prev_poses else 0.0
                pose = _extract_pose(p_obj, prev_yaw)
                if pose is not None:
                    pose_map[sid_s] = pose

            if sid:
                sid_s = str(sid)
                slot_raw = player.get("observer_slot")
                if slot_raw is not None and sid_s not in obs_slots:
                    try:
                        obs_slots[sid_s] = int(slot_raw)
                    except (TypeError, ValueError):
                        pass
                if isinstance(player.get("weapons"), dict):
                    has_weapons_data = True
                st_p = player.get("state") or {}
                if st_p.get("health", 1) > 0:
                    if not c4_weapon_sid and _has_c4_weapon(player):
                        c4_weapon_sid = sid_s
                    if sid_s not in pose_map:
                        prev_yaw = prev_poses[sid_s][3] if sid_s in prev_poses else 0.0
                        pose = _extract_pose(player, prev_yaw)
                        if pose is not None:
                            pose_map[sid_s] = pose

            if obs_slots:
                self.sync_state.gsi_observer_slots = obs_slots
            if p_teams:
                self.sync_state.gsi_player_teams = p_teams

            if pose_map and pose_map != prev_poses:
                self.sync_state.gsi_prev_poses = prev_poses
                self.sync_state.gsi_prev_ts = self.sync_state.gsi_last_change_ts
                self.sync_state.gsi_live_poses = pose_map
                self.sync_state.gsi_last_change_ts = now
                self.sync_state.gsi_pos_seq += 1

            bomb_obj = payload.get("bomb")
            parsed_bomb = None
            if isinstance(bomb_obj, dict):
                raw_st = str(bomb_obj.get("state", "")).lower()
                if raw_st in ("carried", "planting"):
                    b_state = "carried"
                elif raw_st == "dropped":
                    b_state = "dropped"
                elif raw_st in ("planted", "defusing"):
                    b_state = "planted"
                else:
                    b_state = "none"
                b_sid = str(bomb_obj.get("player", "") or "")
                if b_state == "dropped" and c4_weapon_sid:
                    b_state = "carried"
                    b_sid = c4_weapon_sid
                elif b_state == "carried" and c4_weapon_sid:
                    b_sid = c4_weapon_sid
                b_pos_str = bomb_obj.get("position")
                if b_state != "none" and b_pos_str:
                    b_parts = str(b_pos_str).split(",")
                    if len(b_parts) >= 2:
                        try:
                            bx = round(float(b_parts[0]), 1)
                            by = round(float(b_parts[1]), 1)
                            bz = round(float(b_parts[2]), 1) if len(b_parts) >= 3 else 0.0
                            parsed_bomb = (b_state, bx, by, bz, b_sid)
                        except ValueError:
                            pass
            elif c4_weapon_sid and c4_weapon_sid in pose_map:
                cx, cy, cz, _ = pose_map[c4_weapon_sid]
                parsed_bomb = ("carried", cx, cy, cz, c4_weapon_sid)
            self.sync_state.gsi_bomb = parsed_bomb
            self.sync_state.gsi_has_weapons = has_weapons_data

            pc = payload.get("phase_countdowns")
            cur_phase = str(pc.get("phase", "")) if isinstance(pc, dict) else ""
            ends_raw = pc.get("phase_ends_in") if isinstance(pc, dict) else None
            if ends_raw is None and isinstance(bomb_obj, dict) and bomb_obj.get("countdown") is not None:
                cur_phase = f"bomb:{bomb_obj.get('state', '')}"
                ends_raw = bomb_obj.get("countdown")
            if ends_raw is not None:
                try:
                    ends_f = float(ends_raw)
                except (TypeError, ValueError):
                    ends_f = None
                if ends_f is not None:
                    prev_phase = self.sync_state.gsi_phase
                    prev_ends = self.sync_state.gsi_phase_ends_in
                    if cur_phase == prev_phase and 0.0 < (prev_ends - ends_f) <= 2.0:
                        self.sync_state.gsi_timer_seq += 1
                        self.sync_state.gsi_game_sec += prev_ends - ends_f
                    self.sync_state.gsi_phase = cur_phase
                    self.sync_state.gsi_phase_ends_in = ends_f
                    self.sync_state.gsi_phase_ts = now

    def log_message(self, format, *args):
        return


def start_gsi_server(sync_state: SyncState, control_callback=None, port: int = GSI_PORT):
    class BoundHandler(GSIHandler):
        pass

    class ExclusiveHTTPServer(http.server.ThreadingHTTPServer):
        allow_reuse_address = False

    BoundHandler.sync_state = sync_state
    BoundHandler.control_callback = staticmethod(control_callback) if control_callback else None
    server = ExclusiveHTTPServer(("127.0.0.1", port), BoundHandler)
    server.daemon_threads = True
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server


class NetconWorker(threading.Thread):
    def __init__(self, sync_state: SyncState, auto_cvars: bool = True):
        super().__init__(daemon=True)
        self.sync_state = sync_state
        self.auto_cvars = auto_cvars
        self.stop_flag = False
        self._sock: socket.socket | None = None
        self._send_lock = threading.Lock()
        self._radar_hidden = False
        self.auto_hide_radar = True
        self.xray = False
        self._voice_modified = False
        self.solid_crosshair = True
        self._xhair_in_demo = False
        self._xhair_apply_pending = False
        self.crosshair = CrosshairSession()
        if self.crosshair.active and not is_cs2_running():
            self.crosshair.restore_config_file()

    def set_solid_crosshair(self, enabled: bool):
        """Прицел на 100% во время демки; выключение сразу возвращает исходные значения, если CS2 на связи."""
        self.solid_crosshair = bool(enabled)
        self._sync_crosshair()

    def set_crosshair_in_demo(self, in_demo: bool):
        """Идёт ли сейчас демка: временный прицел держится только в ней, а в меню возвращаются исходные значения.

        Из меню CS2 обычно и закрывают, и тогда игра сохраняет в конфиг и облако исходные значения, а не временные.
        """
        if bool(in_demo) != self._xhair_in_demo:
            self._xhair_in_demo = bool(in_demo)
            self._sync_crosshair()

    def _sync_crosshair(self):
        if self.solid_crosshair and self._xhair_in_demo:
            self._xhair_apply_pending = not self.crosshair.active
        else:
            self._xhair_apply_pending = False
            if self.crosshair.active and self.send_cmd(self.crosshair.restore_command()):
                self.crosshair.mark_restored()

    def _apply_crosshair(self, sock: socket.socket):
        """Читает текущие значения прицела из игры и ставит временные; вызывается из потока чтения консоли."""
        self.send_cmd("; ".join(QUERY_CVARS))
        text, deadline = "", time.perf_counter() + 1.5
        while time.perf_counter() < deadline and len(parse_console_values(text, QUERY_CVARS)) < len(QUERY_CVARS):
            try:
                chunk = sock.recv(4096)
            except socket.timeout:
                continue
            if not chunk:
                break
            text += chunk.decode("utf-8", "replace")
        cmd = self.crosshair.apply_command(parse_console_values(text, QUERY_CVARS))
        if cmd:
            self.send_cmd(cmd)

    def send_cmd(self, cmd: str) -> bool:
        with self._send_lock:
            if self._sock:
                try:
                    self._sock.sendall((cmd.strip() + "\n").encode("utf-8"))
                    return True
                except OSError:
                    pass
        return False

    def mark_radar_hidden(self):
        with self._send_lock:
            self._radar_hidden = True

    def set_auto_hide_radar(self, enabled: bool):
        with self._send_lock:
            self.auto_hide_radar = bool(enabled)

    def set_xray(self, enabled: bool):
        with self._send_lock:
            self.xray = bool(enabled)

    def hide_radar(self) -> bool:
        sent = self.send_cmd("cl_drawhud_force_radar -1")
        if sent:
            self.mark_radar_hidden()
        return sent

    def sync_radar_cvar(self, hide: bool, in_menu: bool = False) -> bool:
        hide = bool(hide)
        self.set_auto_hide_radar(hide)
        if hide:
            return self.hide_radar() if not in_menu else False
        sent = self.send_cmd("cl_drawhud_force_radar 0")
        if sent:
            with self._send_lock:
                self._radar_hidden = False
        return sent

    def restore_radar(self) -> bool:
        with self._send_lock:
            if self._radar_hidden and self._sock:
                try:
                    self._sock.sendall(b"cl_drawhud_force_radar 0\n")
                    self._radar_hidden = False
                    return True
                except OSError:
                    pass
        return False

    def set_voice_indices(self, lo: int, hi: int) -> bool:
        lo_i = int(lo)
        hi_i = int(hi)
        sent = self.send_cmd(f"tv_listen_voice_indices {lo_i}; tv_listen_voice_indices_h {hi_i}")
        if sent:
            with self._send_lock:
                self._voice_modified = (lo_i != 0 or hi_i != 0)
        return sent

    def restore_voice(self) -> bool:
        with self._send_lock:
            if self._voice_modified and self._sock:
                try:
                    self._sock.sendall(b"tv_listen_voice_indices 0; tv_listen_voice_indices_h 0\n")
                    self._voice_modified = False
                    return True
                except OSError:
                    pass
        return False

    def stop_and_restore(self):
        restored_r = self.restore_radar()
        restored_v = self.restore_voice()
        restored_c = self.crosshair.active and self.send_cmd(self.crosshair.restore_command())
        if restored_c:
            self.crosshair.mark_restored()
        self.stop_flag = True
        if restored_r or restored_v or restored_c:
            time.sleep(0.05)

    def run(self):
        while not self.stop_flag:
            sock = None
            session_open = False
            try:
                sock = socket.create_connection((NETCON_HOST, NETCON_PORT), timeout=1.5)
                session_open = True
                sock.settimeout(0.5)
                with self._send_lock:
                    self._sock = sock
                with self.sync_state.lock:
                    self.sync_state.netcon_connected = True

                if self.auto_cvars:
                    with self._send_lock:
                        hide_r = self.auto_hide_radar
                        xray = self.xray
                    radar_cvar = "cl_drawhud_force_radar -1" if hide_r else "cl_drawhud_force_radar 0"
                    xray_cvars = f"spec_show_xray {1 if xray else 0}; spec_glow_silent_factor 1"
                    if self.send_cmd(f"{radar_cvar}; cl_demo_predict 1; {xray_cvars}; cl_spec_show_bindings 0"):
                        if hide_r:
                            self.mark_radar_hidden()
                    self._sync_crosshair()

                while not self.stop_flag:
                    if self._xhair_apply_pending:
                        self._xhair_apply_pending = False
                        self._apply_crosshair(sock)
                    try:
                        chunk = sock.recv(4096)
                        if not chunk:
                            break
                    except socket.timeout:
                        continue
            except OSError:
                with self.sync_state.lock:
                    self.sync_state.netcon_connected = False
                with self._send_lock:
                    self._sock = None
                time.sleep(1.5)
            finally:
                if sock:
                    try:
                        sock.close()
                    except OSError:
                        pass
                if session_open and not self.stop_flag and self.crosshair.active:
                    self.crosshair.restore_after_exit()


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _wrap_angle(a: float) -> float:
    return (a + 180.0) % 360.0 - 180.0


def lerp_angle(a: float, b: float, t: float) -> float:
    diff = ((b - a + 540.0) % 360.0) - 180.0
    return a + diff * t


def _blind_seconds(raw: float) -> float:
    """Сколько секунд из blind_duration игрок правда не видит игру: в последние почти три белое уже прозрачное."""
    return max(0.0, raw - BLIND_SEE_LEFT_SEC)


def _pose_step(p0: list, p1: list, pose: tuple) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """Сдвиг игрока между двумя кадрами демки и от первого из них до места в пакете: x, y и поворот в единицах длины."""
    gx, gy, _, gyaw = pose
    return (
        (p1[1] - p0[1], p1[2] - p0[2], MATCH_YAW_K * _wrap_angle(p1[4] - p0[4])),
        (gx - p0[1], gy - p0[2], MATCH_YAW_K * _wrap_angle(gyaw - p0[4])),
    )


class DemoClock:
    """Ровные часы демки по пакетам CS2.

    Пакет раз в ~20 мс точно говорит, какой тик рисует игра, но приходит с разбросом 1-2 мс, а раз в несколько секунд пропадают
    четыре подряд. Поэтому тик берётся с прямой через пакеты за последнюю четверть секунды. Дольше тишина - пауза: часы стоят на
    тике последнего пакета.
    """

    SPAN_SEC = 0.25
    SLACK_TICKS = 0.35
    SLACK_SEC = 0.006
    JUMP_TICKS = 4.0
    JUMP_SEC = 0.1
    HOLD_K = 4.8
    MIN_SPEED = 0.01
    MAX_SPEED = 20.0

    def __init__(self, tickrate: float):
        self.tickrate = tickrate
        self.reset(0.0)

    def reset(self, tick: float):
        self.rate = self.tickrate
        self.interval = 0.02
        self.last = (0.0, tick)
        self._tick, self._ts = tick, 0.0
        self._points: list[tuple[float, float]] = []
        self._odd: list[tuple[float, float]] = []

    def at(self, ts: float) -> float:
        return self._tick + (ts - self._ts) * self.rate

    def feed(self, ts: float, tick: float):
        """Новый пакет: когда пришёл и какой тик в нём. Один выбившийся - опоздание, два подряд - сменилась скорость просмотра."""
        gap = abs(tick - self.at(ts)) if self._points else 0.0
        since = ts - self.last[0]
        if 0.004 < since < 0.1:
            self.interval += 0.1 * (min(0.06, max(0.012, since)) - self.interval)
        self.last = (ts, tick)
        if gap > max(self.SLACK_TICKS, self.SLACK_SEC * self.rate):
            self._odd.append((ts, tick))
            before = self._odd[-2] if len(self._odd) > 1 else self._odd[-1]
            passed = ts - before[0]
            speed = (tick - before[1]) / passed if passed > 0.0 else -1.0
            if self.MIN_SPEED * self.tickrate <= speed <= self.MAX_SPEED * self.tickrate:
                self._points = self._odd[-2:]
                if abs(speed - self.rate) * passed > self.SLACK_TICKS:
                    self.rate = speed
            elif gap > self.JUMP_TICKS + self.JUMP_SEC * self.rate:
                self._points = self._odd[-1:]
            else:
                return
        else:
            self._points = [p for p in self._points if ts - p[0] <= self.SPAN_SEC] + [(ts, tick)]
        self._odd = []
        n = len(self._points)
        self._ts, self._tick = sum(t for t, _ in self._points) / n, sum(k for _, k in self._points) / n
        spread = sum((t - self._ts) ** 2 for t, _ in self._points)
        if n > 2 and spread > 0.0:
            slope = sum((t - self._ts) * (k - self._tick) for t, k in self._points) / spread
            self.rate = max(self.MIN_SPEED * self.tickrate, slope)

    def confirm(self, ts: float, tick: float):
        """Игроки стоят, и точного тика в пакете нет, но демка идёт: часы продолжают с ожидаемого, даже если стояли на паузе."""
        if len(self._points) < 2 or abs(self.at(ts) - tick) > self.SLACK_TICKS:
            self._points = [(ts, tick)] * 2
            self._ts, self._tick = ts, tick
        self.last = (ts, tick)

    def tick_at(self, now: float, still: bool = False) -> tuple[float, bool]:
        """Тик на момент now и идёт ли демка. still - в демке никто не двигается, и тишина не значит паузу."""
        fresh = now - self.last[0] <= self.HOLD_K * self.interval
        if still or (fresh and len(self._points) > 1):
            return self.at(now), True
        return self.last[1], fresh


class PoseSmoother:
    """Плавное движение значков игроков по позициям из GSI.

    Пакеты GSI приходят неровно: если тянуть значок от прошлого пакета к новому, ранний пакет даёт прыжок вперёд,
    поздний - остановку. Поэтому каждый отрезок начинается с того места, где значок нарисован сейчас, длится
    чуть дольше среднего интервала между пакетами, а при запоздавшем пакете значок ещё немного идёт по инерции.
    """

    TELEPORT_UNITS = 250.0
    SEGMENT_STRETCH = 1.3
    SEGMENT_OVERSHOOT = 1.3

    def __init__(self):
        self._seq = -1
        self._sample_ts = 0.0
        self._interval = 0.03
        self._tracks: dict[int, tuple[tuple, tuple, float]] = {}

    def reset(self):
        self._seq = -1
        self._tracks = {}

    def poses(self, now: float, seq: int, sample_ts: float, targets: dict[int, tuple]) -> dict[int, tuple]:
        if seq != self._seq:
            if self._sample_ts > 0.0 and 0.003 <= sample_ts - self._sample_ts <= 0.25:
                self._interval = 0.85 * self._interval + 0.15 * (sample_ts - self._sample_ts)
            self._seq, self._sample_ts = seq, sample_ts
            tracks = {}
            for idx, target in targets.items():
                cur = self._at(idx, now)
                if cur is None or (cur[0] - target[0]) ** 2 + (cur[1] - target[1]) ** 2 > self.TELEPORT_UNITS ** 2:
                    cur = target
                tracks[idx] = (cur, target, now)
            self._tracks = tracks
        return {idx: self._at(idx, now) for idx in self._tracks}

    def _at(self, idx: int, now: float) -> tuple | None:
        track = self._tracks.get(idx)
        if track is None:
            return None
        start, target, t0 = track
        t = min(self.SEGMENT_OVERSHOOT, (now - t0) / (self._interval * self.SEGMENT_STRETCH))
        return (
            lerp(start[0], target[0], t),
            lerp(start[1], target[1], t),
            lerp(start[2], target[2], t),
            lerp_angle(start[3], target[3], t),
        )


_RADAR_MIP_SIZES = (1024, 724, 512, 362, 256, 181)


def _build_radar_mipmaps(pixmap: QPixmap | None) -> list[tuple[int, QPixmap]]:
    if pixmap is None or pixmap.isNull():
        return []
    max_dim = max(pixmap.width(), pixmap.height())
    base_img = pixmap.toImage().convertToFormat(QImage.Format_ARGB32_Premultiplied)
    mips: list[tuple[int, QPixmap]] = []
    for sz in reversed(_RADAR_MIP_SIZES):
        if sz < max_dim:
            scaled = base_img.scaled(sz, sz, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            mips.append((sz, QPixmap.fromImage(scaled)))
    mips.append((max_dim, pixmap))
    return mips


def _pick_radar_mipmap(
    mipmaps: list[tuple[int, QPixmap]],
    fallback: QPixmap,
    target_px: float,
) -> QPixmap:
    if not mipmaps:
        return fallback
    threshold = target_px * 0.98
    for sz, pm in mipmaps:
        if sz >= threshold:
            return pm
    return mipmaps[-1][1]


class _HotkeyButton(QPushButton):
    def __init__(self, settings_win: "RadarSettingsWindow", cfg_key: str):
        super().__init__()
        self.settings_win = settings_win
        self.cfg_key = cfg_key
        self._capturing = False
        self.setProperty("class", "keybtn")
        self.setFocusPolicy(Qt.StrongFocus)
        self.clicked.connect(self._begin_capture)

    def _begin_capture(self):
        if self._capturing:
            return
        self._capturing = True
        self.settings_win.overlay._unregister_hotkeys()
        self.setText(tr("Press key..."))
        self.settings_win.activateWindow()
        self.setFocus(Qt.MouseFocusReason)

    def _end_capture(self):
        if not self._capturing:
            return
        self._capturing = False
        self.settings_win.overlay._register_hotkeys()
        self.settings_win.refresh_labels()

    def keyPressEvent(self, event):
        if not self._capturing:
            super().keyPressEvent(event)
            return
        qt_key = event.key()
        if qt_key in (Qt.Key_Control, Qt.Key_Shift, Qt.Key_Alt, Qt.Key_Meta, Qt.Key_AltGr):
            return
        if qt_key == Qt.Key_Escape:
            self._end_capture()
            return
        vk = int(event.nativeVirtualKey()) or _QT_KEY_TO_VK.get(int(qt_key), 0)
        qmods = event.modifiers()
        mods = 0
        if qmods & Qt.ControlModifier:
            mods |= MOD_CONTROL
        if qmods & Qt.AltModifier:
            mods |= MOD_ALT
        if qmods & Qt.ShiftModifier:
            mods |= MOD_SHIFT
        spec = format_hotkey(mods, vk)
        self._capturing = False
        if spec is not None:
            self.settings_win.overlay.set_hotkey(self.cfg_key, spec)
        else:
            self.settings_win.overlay._register_hotkeys()
            self.settings_win.refresh_labels()

    def focusOutEvent(self, event):
        self._end_capture()
        super().focusOutEvent(event)


def _draw_hud_button(painter: QPainter, rect: QRectF, active: bool, hovered: bool) -> None:
    if active:
        fill, border = QColor(51, 93, 138, 235), QColor(92, 146, 204, 240)
    else:
        fill, border = QColor(21, 23, 26, 215 if hovered else 175), QColor(72, 123, 176, 220) if hovered else QColor(54, 60, 71, 200)
    painter.setPen(QPen(border, 1.0))
    painter.setBrush(fill)
    painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 5.0, 5.0)


def _draw_map_toggle_arrows(painter: QPainter, center: QPointF, inward: bool) -> None:
    """Значок кнопки разворота карты: четыре уголка наружу (развернуть) или внутрь (свернуть)."""
    painter.setPen(QPen(QColor("#f0f4f8") if inward else QColor("#c9d0da"), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    a, b = 4.0, 8.5
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        tip = QPointF(center.x() + sx * (a if inward else b), center.y() + sy * (a if inward else b))
        back = 3.5 if inward else -3.5
        painter.drawLine(tip, QPointF(tip.x() + sx * back, tip.y()))
        painter.drawLine(tip, QPointF(tip.x(), tip.y() + sy * back))


class _DraggableHudOverlay(QWidget):
    BASE_W = 240
    BASE_H = 120
    REL_X_KEY = ""
    REL_Y_KEY = ""
    SCALE_KEY = ""
    ENABLED_KEY = ""
    HUD_TITLE = ""

    def __init__(self, overlay: "TruePovOverlay"):
        super().__init__()
        self.overlay = overlay
        self._drag_mode: str | None = None
        self._drag_origin = None
        self._resize_start_pos = None
        self._resize_start_w = self.BASE_W

        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowTransparentForInput
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.apply_scale()

    def is_enabled(self) -> bool:
        return bool(self.overlay.cfg.get(self.ENABLED_KEY, True))

    def _scale(self) -> float:
        return max(0.50, min(1.80, float(self.overlay.cfg.get(self.SCALE_KEY, 1.0))))

    def apply_scale(self):
        s = self._scale()
        w = max(80, int(round(self.BASE_W * s)))
        h = max(40, int(round(self.BASE_H * s)))
        if self.width() != w or self.height() != h:
            self.resize(w, h)

    def _ref_rect(self) -> tuple[int, int, int, int]:
        cs_rect = find_cs2_client_rect()
        if cs_rect:
            return cs_rect[:4]
        sg = QApplication.primaryScreen().availableGeometry()
        return (sg.left(), sg.top(), sg.width(), sg.height())

    def update_placement(self, cs_rect: tuple[int, int, int, int, bool] | None = None):
        cx, cy, cw, ch = cs_rect[:4] if cs_rect else self._ref_rect()
        self.apply_scale()
        px = int(round(cx + cw * float(self.overlay.cfg[self.REL_X_KEY])))
        py = int(round(cy + ch * float(self.overlay.cfg[self.REL_Y_KEY])))
        if self.x() != px or self.y() != py:
            self.move(px, py)

    def sync_calib_mode(self, calib: bool):
        self.setWindowFlag(Qt.WindowTransparentForInput, not calib)
        if not self.is_enabled():
            self.hide()
            return
        if calib:
            self.update_placement(find_cs2_client_rect())
            self.show()
            _apply_win32_overlay_styles(int(self.winId()), click_through=False, no_activate=True)
            self.update()
        elif self.isVisible():
            self.show()
            _apply_win32_overlay_styles(int(self.winId()), click_through=True)
            self.update()

    def _is_in_resize_zone(self, pos: QPointF) -> bool:
        return pos.x() >= self.width() - 24 and pos.y() >= self.height() - 24

    def mousePressEvent(self, event):
        if self.overlay.calib_mode and event.button() == Qt.LeftButton:
            if self._is_in_resize_zone(event.position()):
                self._drag_mode = "resize"
                self._resize_start_pos = event.globalPosition().toPoint()
                self._resize_start_w = self.width()
            else:
                self._drag_mode = "move"
                self._drag_origin = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if not self.overlay.calib_mode:
            return
        if self._drag_mode == "move" and self._drag_origin is not None:
            new_pos = event.globalPosition().toPoint() - self._drag_origin
            self.move(new_pos)
            cx, cy, cw, ch = self._ref_rect()
            self.overlay.cfg[self.REL_X_KEY] = (new_pos.x() - cx) / max(1, cw)
            self.overlay.cfg[self.REL_Y_KEY] = (new_pos.y() - cy) / max(1, ch)
        elif self._drag_mode == "resize" and self._resize_start_pos is not None:
            gp = event.globalPosition().toPoint()
            delta = max(gp.x() - self._resize_start_pos.x(), gp.y() - self._resize_start_pos.y())
            base_w = self._logical_width() if hasattr(self, "_logical_width") else float(self.BASE_W)
            new_scale = max(0.50, min(1.80, round((self._resize_start_w + delta) / max(1.0, base_w), 2)))
            self.overlay.cfg[self.SCALE_KEY] = new_scale
            self.apply_scale()
            self.overlay.settings_win.refresh_labels()
            self.update()
        else:
            self.setCursor(Qt.SizeFDiagCursor if self._is_in_resize_zone(event.position()) else Qt.SizeAllCursor)

    def mouseReleaseEvent(self, event):
        self._drag_mode = None
        self._drag_origin = None
        self._resize_start_pos = None

    def wheelEvent(self, event):
        if not self.overlay.calib_mode:
            return
        delta = 0.08 if event.angleDelta().y() > 0 else -0.08
        new_scale = max(0.50, min(1.80, round(self._scale() + delta, 2)))
        self.overlay.cfg[self.SCALE_KEY] = new_scale
        self.apply_scale()
        self.overlay.settings_win.refresh_labels()
        self.update()

    def _draw_hud_text(
        self,
        painter: QPainter,
        rect: QRectF,
        align: Qt.AlignmentFlag,
        text: str,
        px: float,
        weight: QFont.Weight,
        color: QColor,
        s: float,
        tight_vcenter: bool = False,
    ):
        s = max(0.01, s)
        painter.save()
        painter.scale(1.0 / s, 1.0 / s)
        f = QFont()
        f.setFamilies(HUD_FONT_FAMILIES)
        f.setWeight(weight)
        f.setPixelSize(max(7, int(round(px * s))))
        f.setStyleStrategy(QFont.PreferAntialias)
        s_rect = QRectF(rect.x() * s, rect.y() * s, rect.width() * s, rect.height() * s)
        if tight_vcenter:
            fm = QFontMetricsF(f)
            tb = fm.tightBoundingRect(text)
            v_off = -tb.center().y() - (fm.ascent() - fm.descent()) / 2.0
            s_rect = s_rect.translated(0.0, v_off)
        painter.setFont(f)
        painter.setPen(color)
        painter.drawText(s_rect, align, text)
        painter.restore()

    def _draw_calib_chrome(
        self,
        painter: QPainter,
        s: float,
        title_rect: QRectF | None = None,
        title_align: Qt.AlignmentFlag = Qt.AlignHCenter | Qt.AlignTop,
    ):
        if not self.overlay.calib_mode:
            return
        w = self._logical_width() if hasattr(self, "_logical_width") else float(self.BASE_W)
        h = self._logical_height() if hasattr(self, "_logical_height") else float(self.BASE_H)
        painter.save()
        painter.setPen(QPen(QColor(72, 123, 176, 200), 1.2 / s))
        painter.setBrush(QColor(72, 123, 176, 26))
        painter.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 4.0, 4.0)

        if self.HUD_TITLE:
            t_rect = title_rect if title_rect is not None else QRectF(0.0, 2.0, float(w), 12.0)
            self._draw_hud_text(painter, t_rect, title_align, tr(self.HUD_TITLE), 9.0, QFont.DemiBold, QColor("#b8c6d8"), s)

        grip = QRectF(w - 18.0, h - 18.0, 16.0, 16.0)
        painter.setBrush(QColor(31, 35, 41, 230))
        painter.setPen(QPen(QColor(72, 123, 176, 200), 1.0 / s))
        painter.drawRoundedRect(grip, 4.0, 4.0)
        gf = QFont("Segoe UI", 9, QFont.Bold)
        gf.setPixelSize(10)
        painter.setFont(gf)
        painter.setPen(QColor("#dcdfe4"))
        painter.drawText(grip, Qt.AlignCenter, "↘")
        painter.restore()


class KeystrokeOverlay(_DraggableHudOverlay):
    """Клавиатура и мышь одной плашкой: слева клавиши, справа мышка с ЛКМ/ПКМ и кругом движения внутри корпуса."""

    BASE_W = 286
    BASE_H = 156
    KEYS_Y = 46.0
    MOUSE_BODY = QRectF(174.0, 2.0, 108.0, 152.0)
    MOUSE_SPLIT_Y = 58.0
    PAD_CENTER = QPointF(228.0, 104.0)
    PAD_RADIUS = 42.0
    REL_X_KEY = "keys_rel_x"
    REL_Y_KEY = "keys_rel_y"
    SCALE_KEY = "keys_scale"
    ENABLED_KEY = "keys_enabled"
    HUD_TITLE = "Keys & Mouse"

    def __init__(self, overlay: "TruePovOverlay"):
        self.display_mask = 0
        self.samples: list[tuple[float, float, float, float, float, bool]] = []
        self.now_tick = 0.0
        self.wheel: list[tuple[float, int]] = []
        super().__init__(overlay)

    def _pad_on(self) -> bool:
        cfg = self.overlay.cfg
        return bool(cfg.get("mouse_enabled", True)) and str(cfg.get("mouse_style", "pad")) == "pad"

    def _draw_mouse(self, painter: QPainter, mask: int, bg_alpha: int, hud_alpha: float, s: float):
        """Корпус мышки: кнопки сверху загораются при нажатии, ниже круг, куда вели мышь."""
        body = self.MOUSE_BODY
        cx = body.center().x()
        split_y = self.MOUSE_SPLIT_Y
        shape = QPainterPath()
        shape.addRoundedRect(body, body.width() / 2.0, body.width() / 2.0)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(21, 23, 26, bg_alpha))
        painter.drawPath(shape)

        painter.save()
        painter.setClipPath(shape)
        buttons = (
            (QRectF(body.left(), body.top(), cx - body.left(), split_y - body.top()), KEY_LMB, "LMB"),
            (QRectF(cx, body.top(), body.right() - cx, split_y - body.top()), KEY_RMB, "RMB"),
        )
        for rect, bit, label in buttons:
            pressed = bool(mask & bit)
            if pressed:
                painter.fillRect(rect, QColor(55, 102, 152, 238))
            text_rect = QRectF(rect.left() + (4.0 if bit == KEY_LMB else 10.0), rect.top() + 22.0, rect.width() - 14.0, 20.0)
            self._draw_hud_text(
                painter, text_rect, Qt.AlignCenter, tr(label), 9.5, QFont.DemiBold,
                QColor("#f4f7fb") if pressed else QColor("#b8c2d0"), s,
            )
        painter.setPen(QPen(QColor(70, 78, 92, 220), 1.2))
        painter.drawLine(QPointF(body.left(), split_y), QPointF(body.right(), split_y))
        painter.drawLine(QPointF(cx, body.top()), QPointF(cx, split_y))
        painter.restore()

        self._draw_wheel(painter, QRectF(cx - 5.0, body.top() + 17.0, 10.0, 22.0))

        painter.setPen(QPen(QColor(54, 60, 71, min(230, bg_alpha + 45)), 1.3))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(shape)

        if self._pad_on():
            _paint_mouse_pad(
                painter, self.PAD_CENTER, self.PAD_RADIUS, self.samples, self.now_tick, float(self.overlay.tickrate), hud_alpha
            )

    def _draw_wheel(self, painter: QPainter, rect: QRectF):
        """Колесо мыши: щелчок прокручивает насечки и зажигает с этой стороны жёлтую стрелку.

        Серые стрелки сразу с двух сторон - колесо крутят, но куда, из демки не видно.
        """
        cx, step = rect.center().x(), rect.height() / 5.0
        fresh = [(1.0 - age / WHEEL_FADE_SEC, side) for age, side in self.wheel]
        glow = max((f for f, _ in fresh), default=0.0)
        roll = sum(side * age / WHEEL_NOTCH_SEC for age, side in self.wheel if age < WHEEL_NOTCH_SEC) * step

        painter.setPen(QPen(QColor(90, 98, 112, 230), 1.0))
        painter.setBrush(QColor(44, 49, 58, 240))
        painter.drawRoundedRect(rect, 5.0, 5.0)
        if glow > 0.0:
            painter.setPen(QPen(_mouse_rgba(MOUSE_MOVE_RGB, glow), 1.2))
            painter.setBrush(_mouse_rgba(MOUSE_MOVE_RGB, 0.22 * glow))
            painter.drawRoundedRect(rect, 5.0, 5.0)
        for i in range(5):
            pos = (i + 0.5 - roll / step) % 5.0 / 5.0
            shade = math.sin(math.pi * pos)
            y = rect.top() + pos * rect.height()
            painter.setPen(QPen(QColor(150, 160, 176, int(170 * shade)), 1.1))
            painter.drawLine(QPointF(cx - 3.0 * shade, y), QPointF(cx + 3.0 * shade, y))

        for side in (1, -1):
            lit = [(f, s) for f, s in fresh if s in (side, 0)][-3:]
            for i, (f, s) in enumerate(reversed(lit)):
                y = (rect.top() if side > 0 else rect.bottom()) - side * (3.0 + 4.2 * i)
                col = _mouse_rgba(MOUSE_MOVE_RGB if s else WHEEL_UNSURE_RGB, f)
                painter.setPen(QPen(col, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                painter.setBrush(Qt.NoBrush)
                painter.drawPolyline(QPolygonF([QPointF(cx - 4.0, y), QPointF(cx, y - side * 3.0), QPointF(cx + 4.0, y)]))

    def _draw_keycap(
        self,
        painter: QPainter,
        rect: QRectF,
        label: str,
        active: bool,
        overlap_alert: bool,
        bg_alpha: int,
        font_px: float = 13.0,
        s: float = 1.0,
    ):
        if overlap_alert:
            fill = QColor(178, 72, 74, 235)
            border = QColor(216, 112, 112, 240)
            text_col = QColor("#f4f7fb")
        elif active:
            fill = QColor(55, 102, 152, 238)
            border = QColor(92, 146, 204, 240)
            text_col = QColor("#f4f7fb")
        else:
            fill = QColor(21, 23, 26, bg_alpha)
            border = QColor(54, 60, 71, min(230, bg_alpha + 45))
            text_col = QColor("#b8c2d0")

        painter.setBrush(fill)
        painter.setPen(QPen(border, 1.0))
        painter.drawRoundedRect(rect, 4.0, 4.0)

        if not active and not overlap_alert:
            painter.setPen(QPen(QColor(255, 255, 255, 16), 1.0))
            painter.drawLine(
                QPointF(rect.left() + 3.0, rect.top() + 1.5),
                QPointF(rect.right() - 3.0, rect.top() + 1.5),
            )

        text = tr(label)
        f = QFont()
        f.setFamilies(HUD_FONT_FAMILIES)
        f.setWeight(QFont.DemiBold)
        f.setPixelSize(100)
        text_w = QFontMetricsF(f).horizontalAdvance(text) * font_px / 100.0
        fit_px = min(font_px, font_px * (rect.width() - 7.0) / text_w) if text_w > 0 else font_px
        self._draw_hud_text(painter, rect, Qt.AlignCenter, text, fit_px, QFont.DemiBold, text_col, s, tight_vcenter=True)

    def paintEvent(self, event):
        tab_held = bool(user32.GetAsyncKeyState(VK_TAB) & 0x8000)
        if tab_held and not self.overlay.calib_mode:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        s = self.width() / float(self.BASE_W)
        painter.scale(s, s)

        mask = self.display_mask
        hud_alpha = float(self.overlay.cfg.get("hud_alpha", 0.60))
        bg_alpha = max(30, min(240, int(round(255 * hud_alpha))))
        ad_overlap = bool(self.overlay.cfg.get("strafe_enabled", True)) and (
            (mask & (KEY_A | KEY_D)) == (KEY_A | KEY_D)
        )

        ky = self.KEYS_Y
        self._draw_keycap(painter, QRectF(52.0, ky + 4.0, 34.0, 34.0), "PIST", bool(mask & KEY_PISTOL), False, bg_alpha, 9.5, s)
        self._draw_keycap(painter, QRectF(90.0, ky + 4.0, 34.0, 34.0), "W", bool(mask & KEY_W), False, bg_alpha, 13.0, s)
        self._draw_keycap(painter, QRectF(128.0, ky + 4.0, 34.0, 34.0), "MAIN", bool(mask & KEY_PRIMARY), False, bg_alpha, 9.5, s)
        self._draw_keycap(painter, QRectF(4.0, ky + 42.0, 44.0, 34.0), "WALK", bool(mask & KEY_SHIFT), False, bg_alpha, 9.5, s)
        self._draw_keycap(painter, QRectF(52.0, ky + 42.0, 34.0, 34.0), "A", bool(mask & KEY_A), ad_overlap, bg_alpha, 13.0, s)
        self._draw_keycap(painter, QRectF(90.0, ky + 42.0, 34.0, 34.0), "S", bool(mask & KEY_S), False, bg_alpha, 13.0, s)
        self._draw_keycap(painter, QRectF(128.0, ky + 42.0, 34.0, 34.0), "D", bool(mask & KEY_D), ad_overlap, bg_alpha, 13.0, s)
        self._draw_keycap(painter, QRectF(4.0, ky + 80.0, 44.0, 24.0), "DUCK", bool(mask & KEY_CTRL), False, bg_alpha, 9.5, s)
        self._draw_keycap(painter, QRectF(52.0, ky + 80.0, 34.0, 24.0), "KNIFE", bool(mask & KEY_KNIFE), False, bg_alpha, 8.5, s)
        self._draw_keycap(painter, QRectF(90.0, ky + 80.0, 72.0, 24.0), "JUMP", bool(mask & KEY_SPACE), False, bg_alpha, 9.5, s)

        self._draw_mouse(painter, mask, bg_alpha, hud_alpha, s)

        if self.overlay.calib_mode and not self.overlay.has_keystrokes:
            self._draw_hud_text(painter, QRectF(4.0, 22.0, 120.0, 16.0), Qt.AlignLeft | Qt.AlignVCenter, tr("No key data"), 9.0, QFont.Normal, QColor("#e5a95c"), s)

        self._draw_calib_chrome(painter, s, title_rect=QRectF(6.0, 4.0, 150.0, 14.0), title_align=Qt.AlignLeft | Qt.AlignTop)


def _mouse_rgba(rgb: tuple[int, int, int], alpha: float) -> QColor:
    return QColor(rgb[0], rgb[1], rgb[2], max(0, min(255, int(round(255 * alpha)))))


def _mouse_squash(d: float, radius: float) -> float:
    """Логарифмическое сжатие: мелкие доводки видны, а длинный флик не вылетает за круг."""
    return radius * min(1.0, math.log1p(d / MOUSE_PAD_KNEE) / math.log1p(MOUSE_PAD_FULL / MOUSE_PAD_KNEE))


def _mouse_velocity_points(samples: list, rate: float) -> list[tuple[float, float, float, bool]]:
    """Рывок мыши за последние MOUSE_VEL_SPAN_SEC на момент каждого сэмпла: (тик, dx, dy, ЛКМ).

    Кончик следа показывает движение прямо сейчас и возвращается в центр, как только мышь остановилась.
    """
    if len(samples) < 2:
        return []
    ticks = [smp[0] for smp in samples]
    span = MOUSE_VEL_SPAN_SEC * rate

    def cum_at(t: float) -> tuple[float, float]:
        i = bisect.bisect_right(ticks, t) - 1
        smp = samples[max(0, i)]
        return smp[1], smp[2]

    out = []
    for t, cx, cy, _, _, lmb in samples:
        px, py = cum_at(t - span)
        out.append((t, cx - px, cy - py, lmb))
    return out


def _paint_mouse_pad(
    painter: QPainter, center: QPointF, rim_r: float, samples: list, now_tick: float, rate: float, hud_alpha: float
):
    """Круг мыши как в OBS-оверлее: след рывков за окно mouse_window_sec, обод подсвечивает направление."""
    cx, cy = center.x(), center.y()
    r = rim_r * 0.86
    lw = 1.0
    rate = max(1.0, rate)
    vel = _mouse_velocity_points(samples, rate)

    painter.save()
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(18, 18, 22, max(30, min(235, int(round(255 * hud_alpha * 0.92))))))
    painter.drawEllipse(center, rim_r, rim_r)

    painter.setPen(QPen(QColor(255, 255, 255, 40), lw))
    painter.setBrush(Qt.NoBrush)
    for frac in (1.0 / 3.0, 2.0 / 3.0):
        painter.drawEllipse(center, r * frac, r * frac)
    for i in range(8):
        a = i * math.pi / 4
        inner = 0.08 if i % 2 == 0 else 0.72
        painter.drawLine(
            QPointF(cx + math.cos(a) * r * inner, cy + math.sin(a) * r * inner),
            QPointF(cx + math.cos(a) * r, cy + math.sin(a) * r),
        )

    n = MOUSE_RING_SEGMENTS
    levels = [0.0] * n
    fire = [False] * n
    for t, dx, dy, lmb in vel:
        d = math.hypot(dx, dy)
        age = (now_tick - t) / rate
        if d < 1.0 or age > MOUSE_RING_DECAY_SEC * 4:
            continue
        amount = min(1.0, math.log1p(d / 4.0) / math.log1p(100.0)) * math.exp(-max(0.0, age) / MOUSE_RING_DECAY_SEC)
        pos = (math.atan2(dy, dx) / (2 * math.pi) * n + n) % n
        base = int(round(pos))
        for o in range(-2, 3):
            idx = (base + o) % n
            dist = abs((pos - base) - o)
            levels[idx] = min(1.4, levels[idx] + amount * math.exp(-dist * dist / 1.2))
            fire[idx] = fire[idx] or lmb
    seg_deg = 360.0 / n
    gap_deg = 0.012 * 360.0
    ring_r = rim_r - lw * 3.0
    ring_rect = QRectF(cx - ring_r, cy - ring_r, ring_r * 2, ring_r * 2)
    for i in range(n):
        v = min(1.0, levels[i])
        if v > 0.02:
            pen = QPen(_mouse_rgba(MOUSE_FIRE_RGB if fire[i] else MOUSE_MOVE_RGB, 0.15 + 0.85 * v), lw * (2.5 + 3.5 * v))
        else:
            pen = QPen(QColor(255, 255, 255, 26), lw * 2.5)
        pen.setCapStyle(Qt.FlatCap)
        painter.setPen(pen)
        start_deg = -((i + 0.5) * seg_deg - gap_deg / 2.0)
        painter.drawArc(ring_rect, int(round(start_deg * 16)), int(round((seg_deg - gap_deg) * 16)))

    painter.setPen(QPen(QColor(255, 255, 255, 215), lw * 1.5))
    painter.setBrush(Qt.NoBrush)
    painter.drawEllipse(center, rim_r, rim_r)

    if len(vel) > 1:
        win = max(1.0, now_tick - vel[0][0])
        pts: list[tuple[QPointF, float, bool]] = []
        for t, dx, dy, lmb in vel:
            d = math.hypot(dx, dy)
            k = _mouse_squash(d, r) / d if d > 0 else 0.0
            pts.append((QPointF(cx + dx * k, cy + dy * k), t, lmb))
        for i in range(1, len(pts)):
            a, b = pts[i - 1], pts[i]
            if a[0] == b[0]:
                continue
            fresh = 1.0 - min(1.0, max(0.0, (now_tick - b[1]) / win))
            pen = QPen(_mouse_rgba(MOUSE_FIRE_RGB if b[2] else MOUSE_MOVE_RGB, 0.2 + 0.8 * fresh), lw * (1.2 + 3.0 * fresh))
            pen.setCapStyle(Qt.RoundCap)
            painter.setPen(pen)
            painter.drawLine(a[0], b[0])
        tip, _, tip_lmb = pts[-1]
        if math.hypot(tip.x() - cx, tip.y() - cy) > lw * 2:
            painter.setPen(QPen(QColor(0, 0, 0, 150), lw))
            painter.setBrush(_mouse_rgba(MOUSE_FIRE_RGB if tip_lmb else MOUSE_MOVE_RGB, 1.0))
            painter.drawEllipse(tip, lw * 3.0, lw * 3.0)

    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(255, 255, 255, 215))
    painter.drawEllipse(center, lw * 2.0, lw * 2.0)
    painter.restore()


class AimTrailOverlay(QWidget):
    """След прицела поверх картинки игры: куда смотрел игрок за последние доли секунды относительно текущего взгляда."""

    def __init__(self, overlay: "TruePovOverlay"):
        super().__init__()
        self.overlay = overlay
        self.samples: list[tuple[float, float, float, float, float, bool]] = []
        self.shot_ticks: list[int] = []
        self.cam: tuple[float, float] | None = None
        self.now_tick = 0.0
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowTransparentForInput
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)

    def is_enabled(self) -> bool:
        cfg = self.overlay.cfg
        return bool(cfg.get("mouse_enabled", True)) and str(cfg.get("mouse_style", "pad")) == "screen"

    def update_placement(self, cs_rect: tuple[int, int, int, int, bool] | None = None):
        rect = cs_rect or find_cs2_client_rect()
        if rect:
            x, y, w, h = rect[:4]
        else:
            g = QApplication.primaryScreen().geometry()
            x, y, w, h = g.x(), g.y(), g.width(), g.height()
        if self.x() != x or self.y() != y or self.width() != w or self.height() != h:
            self.setGeometry(x, y, w, h)

    def sync_calib_mode(self, calib: bool):
        if not self.is_enabled():
            self.hide()
            return
        if calib or self.isVisible():
            self.update_placement(find_cs2_client_rect())
            self.show()
            _apply_win32_overlay_styles(int(self.winId()), click_through=True)
            self.update()

    def _projector(self):
        """Перевод углов взгляда в точку экрана для камеры, смотрящей по последнему сэмплу (FOV 90 по 4:3, как в CS2)."""
        w, h = float(self.width()), float(self.height())
        f_y = (h / 2.0) / CS2_VFOV_TAN_HALF
        f_x = w / 2.0 if self.overlay.cfg.get("stretch_43", False) else f_y
        p0 = math.radians(self.cam[0])
        y0 = math.radians(self.cam[1])
        fwd = (math.cos(p0) * math.cos(y0), math.cos(p0) * math.sin(y0), -math.sin(p0))
        right = (math.sin(y0), -math.cos(y0), 0.0)
        up = (math.sin(p0) * math.cos(y0), math.sin(p0) * math.sin(y0), math.cos(p0))

        def project(pitch_deg: float, yaw_deg: float) -> QPointF | None:
            p = math.radians(pitch_deg)
            yw = math.radians(yaw_deg)
            d = (math.cos(p) * math.cos(yw), math.cos(p) * math.sin(yw), -math.sin(p))
            z = d[0] * fwd[0] + d[1] * fwd[1] + d[2] * fwd[2]
            if z < 0.1:
                return None
            sx = (d[0] * right[0] + d[1] * right[1] + d[2] * right[2]) / z
            sy = (d[0] * up[0] + d[1] * up[1] + d[2] * up[2]) / z
            return QPointF(w / 2.0 + f_x * sx, h / 2.0 - f_y * sy)

        return project

    def _angles_at(self, tick: float) -> tuple[float, float] | None:
        s = self.samples
        ticks = [smp[0] for smp in s]
        i = bisect.bisect_right(ticks, tick) - 1
        if i < 0:
            return None
        if i + 1 >= len(s):
            return (s[i][3], s[i][4])
        t0, t1 = s[i][0], s[i + 1][0]
        u = 0.0 if t1 <= t0 else max(0.0, min(1.0, (tick - t0) / (t1 - t0)))
        return (s[i][3] + (s[i + 1][3] - s[i][3]) * u, lerp_angle(s[i][4], s[i + 1][4], u))

    def paintEvent(self, event):
        tab_held = bool(user32.GetAsyncKeyState(VK_TAB) & 0x8000)
        if (tab_held and not self.overlay.calib_mode) or self.cam is None or len(self.samples) < 2:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        project = self._projector()
        win = max(1.0, self.now_tick - self.samples[0][0])

        pts: list[tuple[QPointF | None, float, bool]] = [(project(p, y), t, lmb) for t, _, _, p, y, lmb in self.samples]
        segs: list[tuple[QPointF, QPointF, float, bool]] = []
        for i in range(1, len(pts)):
            a, b = pts[i - 1], pts[i]
            if a[0] is None or b[0] is None or a[0] == b[0]:
                continue
            fresh = 1.0 - min(1.0, max(0.0, (self.now_tick - b[1]) / win))
            segs.append((a[0], b[0], fresh, b[2]))

        for a, b, fresh, _ in segs:
            back = QPen(QColor(0, 0, 0, int(round(70 + 90 * fresh))), 2.0 + 3.0 * fresh + 2.0)
            back.setCapStyle(Qt.RoundCap)
            painter.setPen(back)
            painter.drawLine(a, b)
        for a, b, fresh, lmb in segs:
            pen = QPen(_mouse_rgba(MOUSE_FIRE_RGB if lmb else MOUSE_MOVE_RGB, 0.25 + 0.75 * fresh), 2.0 + 3.0 * fresh)
            pen.setCapStyle(Qt.RoundCap)
            painter.setPen(pen)
            painter.drawLine(a, b)

        for st in self.shot_ticks:
            ang = self._angles_at(float(st))
            pt = project(*ang) if ang else None
            if pt is None:
                continue
            painter.setPen(QPen(QColor(0, 0, 0, 190), 1.2))
            painter.setBrush(_mouse_rgba(MOUSE_FIRE_RGB, 1.0))
            painter.drawEllipse(pt, 3.6, 3.6)


class AimLinesOverlay(AimTrailOverlay):
    """След прицела по миру в перестрелке: флики, доводка и гашение отдачи разным цветом, выстрелы точками.

    Линия - точки мира на расстоянии врага, поэтому стоит на месте, пока игрок идёт, приседает и стреляет. Каждая точка живёт
    aim_trail_sec: хвост истончается и пропадает от начала линии к прицелу. Пока линия видна, слой сам перерисовывается чаще остальных
    виджетов и только там, где она есть: на частых мониторах заметны и лишние 8 мс.
    """

    STEP_MS = 4
    FIX, FLICK, RECOIL = range(3)
    STYLES = {FLICK: (AIM_FLICK_RGB, 2.1), FIX: (AIM_FIX_RGB, 1.7), RECOIL: (AIM_RECOIL_RGB, 1.3)}
    EDGE = QColor(10, 14, 18)
    EDGE_W = 1.2
    DOT_R = 2.3
    DOT_EDGE_W = 0.8
    TAPER_STEPS = 10

    def __init__(self, overlay: "TruePovOverlay"):
        super().__init__(overlay)
        self._shapes: list[dict] = []
        self._legend: tuple[list, float] | None = None
        self._dirty = QRect()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self.refresh)

    def is_enabled(self) -> bool:
        return self.overlay.aimlines_on

    def start(self):
        if not self._timer.isActive():
            self._timer.start(self.STEP_MS)
            self.refresh()

    def refresh(self):
        """Линии на этот миг; когда их нет, стирает прошлые и засыпает."""
        scene = self.overlay.aim_scene() if self.isVisible() and self.is_enabled() else None
        if scene is None:
            self._timer.stop()
        shown = scene is not None and not user32.GetAsyncKeyState(VK_TAB) & 0x8000
        self._shapes = self._build(scene) if shown else []
        area = QRect()
        for shape in self._shapes:
            area = area.united(shape["area"])
        region = QRegion(area.united(self._dirty))
        self._dirty = area

        button, before = self.overlay.aimlines_button, self._legend
        self._legend = None
        if shown and scene["legend"] and button.isVisible():
            rec, alpha = scene["legend"]
            rows = button.legend_rows(rec, scene["tick"])
            self._legend = (rows, alpha) if rows else None
        if self._legend != before:
            spot = button.pos() - self.pos()
            for rows, _ in filter(None, (before, self._legend)):
                region += button.legend_rect(len(rows)).toAlignedRect().translated(spot)
        if not region.isEmpty():
            self.repaint(region)

    @classmethod
    def _style(cls, rec: dict) -> bytes:
        """Чем нарисован кусок пути, который заканчивается на каждом тике; считается один раз на запись."""
        if "style" not in rec:
            start, flicks, bursts = rec["start"], rec["flicks"], rec["bursts"]
            rec["style"] = bytes(
                cls.FLICK if any(f[0] < t <= f[1] for f in flicks) else cls.RECOIL if any(a < t <= b for a, b in bursts) else cls.FIX
                for t in range(start, start + len(rec["path"]) // 3)
            )
        return rec["style"]

    def _build(self, scene: dict) -> list[dict]:
        """Переводит линии в кривые на экране: камера CS2 с углом обзора 90 градусов по 4:3."""
        if not scene["lines"]:
            return []
        w, h, tick = float(self.width()), float(self.height()), scene["tick"]
        k = h / 1080.0
        pitch, yaw = (math.radians(v) for v in scene["look"])
        cp, sp, cy, sy = math.cos(pitch), math.sin(pitch), math.cos(yaw), math.sin(yaw)
        ex, ey, ez = scene["eye"]
        f_y = scene["zoom"] * h / 2.0 / CS2_VFOV_TAN_HALF
        f_x = scene["zoom"] * w / 2.0 if self.overlay.cfg.get("stretch_43", False) else f_y

        def project(x10: float, y10: float, z10: float) -> tuple[float, float] | None:
            dx, dy, dz = x10 / 10.0 - ex, y10 / 10.0 - ey, z10 / 10.0 - ez
            ahead = (dx * cy + dy * sy) * cp - dz * sp
            if ahead <= 0.0 or ahead * ahead < 0.03 * (dx * dx + dy * dy + dz * dz):
                return None
            up = (dx * cy + dy * sy) * sp + dz * cp
            return w / 2.0 + f_x * (dx * sy - dy * cy) / ahead, h / 2.0 - f_y * up / ahead

        tail, taper = tick - scene["life"], AIM_TRAIL_TAPER * scene["life"]

        def size(t: float) -> float:
            """Доля толщины у точки следа: полная у новых, к хвосту сходит на нет."""
            return max(0.0, min(1.0, (t - tail) / taper))

        shapes = []
        for rec in scene["lines"]:
            path, style, start = rec["path"], self._style(rec), rec["start"]
            first, last = max(0.0, tail - start), min(tick - start, len(style) - 1.0)
            pts: list[tuple | None] = []
            for s in (first, *range(int(first) + 1, math.ceil(last)), last) if first < last else ():
                i = min(int(s), len(style) - 2)
                p = project(*(lerp(path[3 * i + axis], path[3 * i + 3 + axis], s - i) for axis in range(3)))
                key = (style[math.ceil(s)], max(1, math.ceil(size(start + s) * self.TAPER_STEPS)))
                prev = pts[-1] if pts else None
                if p and prev and len(pts) > 1 and prev[2] == key and abs(p[0] - prev[0]) + abs(p[1] - prev[1]) < 1.5 * k and s < last:
                    continue
                pts.append((*p, key) if p else None)
            runs = self._curves(pts)
            dots = [(QPointF(*p), group, size(t)) for t, group, *spot in rec["shots"] if tail < t <= tick and (p := project(*spot))]
            box = QRectF()
            for _, curve in runs:
                box = box.united(curve.controlPointRect())
            for spot, *_ in dots:
                box = box.united(QRectF(spot.x() - 1.0, spot.y() - 1.0, 2.0, 2.0))
            pad = (3.0 + 4.0 * self.overlay.cfg["aim_width"]) * k
            area = box.adjusted(-pad, -pad, pad, pad).toAlignedRect().intersected(self.rect()) if runs or dots else QRect()
            shapes.append({"runs": runs, "dots": dots, "area": area})
        return shapes

    @staticmethod
    def _curves(pts: list[tuple | None]) -> list[tuple[tuple[int, int], QPainterPath]]:
        """Гладкие кривые через точки, отдельная на каждый цвет и ступень толщины.

        Рычаги не длиннее 0.4 куска, иначе на резкой остановке линия даёт петлю.
        """

        def lever(x: float, y: float, limit: float) -> tuple[float, float]:
            ln = math.hypot(x, y)
            return (x * limit / ln, y * limit / ln) if ln > limit else (x, y)

        runs: list[tuple[tuple[int, int], QPainterPath]] = []
        joined = False
        for i in range(1, len(pts)):
            a, b = pts[i - 1], pts[i]
            if a is None or b is None:
                joined = False
                continue
            if not joined or runs[-1][0] != b[2]:
                runs.append((b[2], QPainterPath(QPointF(a[0], a[1]))))
            joined = True
            before = pts[i - 2] if i > 1 and pts[i - 2] else a
            after = pts[i + 1] if i + 1 < len(pts) and pts[i + 1] else b
            limit = 0.4 * math.hypot(b[0] - a[0], b[1] - a[1])
            out = lever((b[0] - before[0]) / 6.0, (b[1] - before[1]) / 6.0, limit)
            back = lever((after[0] - a[0]) / 6.0, (after[1] - a[1]) / 6.0, limit)
            runs[-1][1].cubicTo(a[0] + out[0], a[1] + out[1], b[0] - back[0], b[1] - back[1], b[0], b[1])
        return runs

    def paintEvent(self, event):
        k = self.height() / 1080.0 * self.overlay.cfg["aim_width"]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        for shape in self._shapes:
            for edge in (self.EDGE_W, 0.0):
                for (style, step), curve in shape["runs"]:
                    rgb, width = self.STYLES[style]
                    width = (width + edge) * k * step / self.TAPER_STEPS
                    painter.strokePath(curve, QPen(self.EDGE if edge else QColor(*rgb), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            for spot, group, size in shape["dots"]:
                painter.setPen(QPen(self.EDGE, self.DOT_EDGE_W * k * size))
                painter.setBrush(QColor(*_impact_rgb(group)))
                painter.drawEllipse(spot, self.DOT_R * k * size, self.DOT_R * k * size)
        if self._legend is not None:
            button = self.overlay.aimlines_button
            painter.setOpacity(self._legend[1])
            painter.translate(button.pos() - self.pos())
            button.paint_legend(painter, self._legend[0])


class _ClickableHudOverlay(_DraggableHudOverlay):
    """Плашка, которая ловит клики и вне режима перемещения, но не забирает фокус у CS2."""

    def __init__(self, overlay: "TruePovOverlay"):
        super().__init__(overlay)
        self.setWindowFlag(Qt.WindowTransparentForInput, False)
        self.setMouseTracking(True)
        self._hover: QPointF | None = None

    def sync_calib_mode(self, calib: bool):
        if not calib:
            self.unsetCursor()
        if not self.is_enabled():
            self.hide()
            return
        if calib or self.isVisible():
            self.update_placement(find_cs2_client_rect())
            self.show()
            self.make_clickable()
            self.update()

    def make_clickable(self):
        _apply_win32_overlay_styles(int(self.winId()), click_through=False, no_activate=True)

    def leaveEvent(self, event):
        self._hover = None
        self.update()

    def _draw_button(self, painter: QPainter, rect: QRectF, active: bool, s: float) -> None:
        _draw_hud_button(painter, rect, active, self._hover is not None and rect.contains(self._hover))


class PlayerBarOverlay(_ClickableHudOverlay):
    """Невидимые зоны над аватарками в верхней панели CS2: клик по аватарке переключает камеру на игрока.

    Размер задаётся долей окна CS2, а не масштабом: панель игры растёт вместе с разрешением игры.
    Зоны полупрозрачны на 1/255: полностью прозрачные пиксели Windows пропускает насквозь, и клик бы не дошёл.
    """

    REL_X_KEY = "playerbar_rel_x"
    REL_Y_KEY = "playerbar_rel_y"
    SCALE_KEY = "playerbar_scale"
    ENABLED_KEY = "playerbar_enabled"
    HUD_TITLE = "Player avatars"
    LEFT_END = 0.431
    RIGHT_START = 0.566

    def _target_size(self, cs_rect=None) -> tuple[int, int]:
        cw, ch = (cs_rect[2], cs_rect[3]) if cs_rect else self._ref_rect()[2:4]
        return (
            max(120, int(round(cw * float(self.overlay.cfg.get("playerbar_rel_w", 0.378))))),
            max(24, int(round(ch * float(self.overlay.cfg.get("playerbar_rel_h", 0.072))))),
        )

    def apply_scale(self):
        w, h = self._target_size(find_cs2_client_rect())
        if self.width() != w or self.height() != h:
            self.resize(w, h)

    def update_placement(self, cs_rect: tuple[int, int, int, int, bool] | None = None):
        cx, cy, cw, ch = cs_rect[:4] if cs_rect else self._ref_rect()
        w, h = self._target_size(cs_rect)
        if self.width() != w or self.height() != h:
            self.resize(w, h)
        px = int(round(cx + cw * float(self.overlay.cfg[self.REL_X_KEY])))
        py = int(round(cy + ch * float(self.overlay.cfg[self.REL_Y_KEY])))
        if self.x() != px or self.y() != py:
            self.move(px, py)

    def _zones(self) -> list[tuple[QRectF, str]]:
        """Зоны карточек со steamid игрока под каждой: пять слева (CT) и пять справа (T)."""
        w, h = float(self.width()), float(self.height())
        left, right = self.overlay.top_bar_players()
        out = []
        left_w = w * self.LEFT_END / 5.0
        right_w = w * (1.0 - self.RIGHT_START) / 5.0
        for i in range(5):
            out.append((QRectF(i * left_w, 0.0, left_w, h), left[i] if i < len(left) else ""))
        for j in range(5):
            out.append((QRectF(w * self.RIGHT_START + j * right_w, 0.0, right_w, h), right[j] if j < len(right) else ""))
        return out

    def mousePressEvent(self, event):
        if self.overlay.calib_mode:
            pos = event.position()
            if event.button() == Qt.LeftButton and self._is_in_resize_zone(pos):
                self._drag_mode = "resize_rel"
                self._resize_start_pos = event.globalPosition().toPoint()
                self._resize_start_size = (self.width(), self.height())
                return
            super().mousePressEvent(event)
            return
        if event.button() != Qt.LeftButton:
            return
        for zone, sid in self._zones():
            if zone.contains(event.position()):
                if sid:
                    self.overlay.spectate_player(sid)
                return

    def mouseMoveEvent(self, event):
        if self.overlay.calib_mode and self._drag_mode == "resize_rel" and self._resize_start_pos is not None:
            gp = event.globalPosition().toPoint()
            _, _, cw, ch = self._ref_rect()
            new_w = max(120, self._resize_start_size[0] + gp.x() - self._resize_start_pos.x())
            new_h = max(24, self._resize_start_size[1] + gp.y() - self._resize_start_pos.y())
            self.overlay.cfg["playerbar_rel_w"] = new_w / max(1, cw)
            self.overlay.cfg["playerbar_rel_h"] = new_h / max(1, ch)
            self.resize(new_w, new_h)
            self.update()
            return
        if self.overlay.calib_mode:
            super().mouseMoveEvent(event)
            return
        self._hover = event.position()
        self.update()

    def wheelEvent(self, event):
        if not self.overlay.calib_mode:
            return
        k = 1.03 if event.angleDelta().y() > 0 else 1 / 1.03
        for key in ("playerbar_rel_w", "playerbar_rel_h"):
            self.overlay.cfg[key] = float(self.overlay.cfg.get(key, 0.1)) * k
        self.apply_scale()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        calib = self.overlay.calib_mode
        for zone, sid in self._zones():
            painter.fillRect(zone, QColor(0, 0, 0, 1))
            hovered = self._hover is not None and zone.contains(self._hover)
            if calib or hovered:
                painter.setPen(QPen(QColor(120, 175, 235, 230 if hovered else 170), 1.5))
                painter.setBrush(QColor(72, 123, 176, 40 if calib else 25))
                painter.drawRoundedRect(zone.adjusted(2.0, 2.0, -2.0, -2.0), 4.0, 4.0)
            if calib:
                label = self.overlay.player_name(sid) if sid else "?"
                painter.fillRect(QRectF(zone.left() + 3.0, zone.bottom() - 20.0, zone.width() - 6.0, 17.0), QColor(10, 12, 15, 200))
                self._draw_hud_text(
                    painter, QRectF(zone.left() + 4.0, zone.bottom() - 20.0, zone.width() - 8.0, 17.0),
                    Qt.AlignCenter, label, 10.0, QFont.DemiBold, QColor("#dfe9f5"), 1.0,
                )
        if calib:
            painter.setPen(QPen(QColor(72, 123, 176, 220), 1.2))
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0))
            grip = QRectF(self.width() - 18.0, self.height() - 18.0, 16.0, 16.0)
            painter.setBrush(QColor(31, 35, 41, 230))
            painter.drawRoundedRect(grip, 4.0, 4.0)
            self._draw_hud_text(painter, grip, Qt.AlignCenter, "↘", 10.0, QFont.Bold, QColor("#dcdfe4"), 1.0)


class QuickBarOverlay(_ClickableHudOverlay):
    """Две кнопки в углу экрана: перемещение HUD и фиксация на игроке, без большого окна настроек."""

    BASE_W = 466
    BASE_H = 26
    REL_X_KEY = "quickbar_rel_x"
    REL_Y_KEY = "quickbar_rel_y"
    SCALE_KEY = "quickbar_scale"
    ENABLED_KEY = "quickbar_enabled"
    HUD_TITLE = ""
    MOVE_RECT = QRectF(0.0, 0.0, 128.0, 26.0)
    LOCK_RECT = QRectF(134.0, 0.0, 196.0, 26.0)
    SKIP_RECT = QRectF(336.0, 0.0, 130.0, 26.0)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        pos = QPointF(event.position().x() * self.BASE_W / max(1, self.width()), event.position().y() * self.BASE_H / max(1, self.height()))
        if self.MOVE_RECT.contains(pos):
            self.overlay.toggle_edit_mode()
        elif self.LOCK_RECT.contains(pos):
            self.overlay.toggle_quick_lock()
        elif self.SKIP_RECT.contains(pos):
            self.overlay.toggle_auto_skip()

    def mouseMoveEvent(self, event):
        self._hover = QPointF(event.position().x() * self.BASE_W / max(1, self.width()), event.position().y() * self.BASE_H / max(1, self.height()))
        self.update()

    def _draw_padlock(self, painter: QPainter, cx: float, cy: float, opened: bool, color: QColor):
        painter.setPen(QPen(color, 1.6))
        painter.setBrush(Qt.NoBrush)
        shackle = QPainterPath()
        left = cx - 3.6
        shackle.moveTo(left, cy - 1.0)
        shackle.lineTo(left, cy - 4.0)
        shackle.arcTo(QRectF(left, cy - 7.6, 7.2, 7.2), 180.0, -180.0)
        if not opened:
            shackle.lineTo(cx + 3.6, cy - 1.0)
        painter.drawPath(shackle)
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(cx - 5.2, cy - 1.2, 10.4, 7.6), 1.6, 1.6)

    def _draw_crosshair_icon(self, painter: QPainter, cx: float, cy: float, color: QColor):
        painter.setPen(QPen(color, 1.6))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), 4.6, 4.6)
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            painter.drawLine(QPointF(cx + dx * 2.4, cy + dy * 2.4), QPointF(cx + dx * 7.0, cy + dy * 7.0))

    def paintEvent(self, event):
        tab_held = bool(user32.GetAsyncKeyState(VK_TAB) & 0x8000)
        if tab_held and not self.overlay.calib_mode:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        s = self.width() / float(self.BASE_W)
        painter.scale(s, s)

        editing = bool(self.overlay.calib_mode)
        self._draw_button(painter, self.MOVE_RECT, editing, s)
        icon_col = QColor("#f0f4f8") if editing else QColor("#b8c2d0")
        self._draw_padlock(painter, 14.0, 14.0, editing, icon_col)
        move_txt = tr(f"Done  {self.overlay.hotkey_label('key_edit')}" if editing else f"Move HUD  {self.overlay.hotkey_label('key_edit')}")
        self._draw_hud_text(painter, QRectF(26.0, 0.0, 98.0, 26.0), Qt.AlignLeft | Qt.AlignVCenter, move_txt, 11.0, QFont.DemiBold, icon_col, s)

        locked_name = self.overlay.locked_player_name()
        self._draw_button(painter, self.LOCK_RECT, bool(locked_name), s)
        lock_col = QColor("#f0f4f8") if locked_name else QColor("#b8c2d0")
        self._draw_crosshair_icon(painter, self.LOCK_RECT.left() + 14.0, 13.0, lock_col)
        key = self.overlay.hotkey_label("key_lock")
        if locked_name:
            name_w = self.LOCK_RECT.width() - 34.0 - 26.0
            f = QFont()
            f.setFamilies(HUD_FONT_FAMILIES)
            f.setPixelSize(max(7, int(round(11.0 * s))))
            lock_txt = QFontMetricsF(f).elidedText(locked_name, Qt.ElideRight, name_w * s)
        else:
            lock_txt = tr("Lock player")
        self._draw_hud_text(
            painter, QRectF(self.LOCK_RECT.left() + 26.0, 0.0, self.LOCK_RECT.width() - 52.0, 26.0),
            Qt.AlignLeft | Qt.AlignVCenter, lock_txt, 11.0, QFont.DemiBold, lock_col, s,
        )
        self._draw_hud_text(
            painter, QRectF(self.LOCK_RECT.right() - 30.0, 0.0, 26.0, 26.0),
            Qt.AlignRight | Qt.AlignVCenter, key, 10.0, QFont.Normal, QColor("#8a94a2"), s,
        )

        skip_on = bool(self.overlay.cfg.get("lock_auto_skip", True))
        self._draw_button(painter, self.SKIP_RECT, skip_on, s)
        skip_col = QColor("#f0f4f8") if skip_on else QColor("#b8c2d0")
        sx, sy = self.SKIP_RECT.left() + 9.0, 13.0
        painter.setPen(Qt.NoPen)
        painter.setBrush(skip_col)
        for off in (0.0, 5.5):
            painter.drawPolygon(QPolygonF([QPointF(sx + off, sy - 5.0), QPointF(sx + off + 5.5, sy), QPointF(sx + off, sy + 5.0)]))
        painter.drawRect(QRectF(sx + 11.5, sy - 5.0, 1.8, 10.0))
        self._draw_hud_text(
            painter, QRectF(self.SKIP_RECT.left() + 28.0, 0.0, self.SKIP_RECT.width() - 32.0, 26.0),
            Qt.AlignLeft | Qt.AlignVCenter, tr("Skip deaths"), 11.0, QFont.DemiBold, skip_col, s,
        )


class _SwitchButtonOverlay(_ClickableHudOverlay):
    """Кнопка-переключатель поверх игры: клик включает и выключает, в режиме перемещения таскается."""

    BASE_W = 176
    BASE_H = 26
    HUD_TITLE = ""
    LABEL = ""

    def _is_on(self) -> bool:
        raise NotImplementedError

    def _toggle(self):
        raise NotImplementedError

    def _paint_icon(self, painter: QPainter, on: bool):
        raise NotImplementedError

    def _base_pos(self, event) -> QPointF:
        return QPointF(event.position().x() * self.BASE_W / max(1, self.width()), event.position().y() * self.BASE_H / max(1, self.height()))

    def mousePressEvent(self, event):
        if self.overlay.calib_mode:
            super().mousePressEvent(event)
        elif event.button() == Qt.LeftButton:
            self._toggle()

    def mouseMoveEvent(self, event):
        if self.overlay.calib_mode:
            super().mouseMoveEvent(event)
            return
        self._hover = self._base_pos(event)
        self.update()

    def paintEvent(self, event):
        tab_held = bool(user32.GetAsyncKeyState(VK_TAB) & 0x8000)
        if tab_held and not self.overlay.calib_mode:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        s = self.width() / float(self.BASE_W)
        painter.scale(s, s)
        on = self._is_on()
        rect = QRectF(0.0, 0.0, float(self.BASE_W), float(self.BASE_H))
        self._draw_button(painter, rect, on, s)
        col = QColor("#f0f4f8") if on else QColor("#b8c2d0")
        self._paint_icon(painter, on)
        self._draw_hud_text(
            painter, QRectF(28.0, 0.0, 110.0, 26.0), Qt.AlignLeft | Qt.AlignVCenter,
            tr(self.LABEL), 11.0, QFont.DemiBold, col, s,
        )
        state_right = self.BASE_W - (26.0 if self.overlay.calib_mode else 8.0)
        self._draw_hud_text(
            painter, QRectF(state_right - 32.0, 0.0, 32.0, 26.0), Qt.AlignRight | Qt.AlignVCenter,
            tr("ON") if on else tr("OFF"), 10.0, QFont.Bold, QColor("#66d49e") if on else QColor("#8a94a2"), s,
        )
        self._draw_calib_chrome(painter, s)


class ShowImpactsButtonOverlay(_SwitchButtonOverlay):
    """Кнопка родных следов пуль CS2 (sv_showimpacts)."""

    REL_X_KEY = "impbtn_rel_x"
    REL_Y_KEY = "impbtn_rel_y"
    SCALE_KEY = "impbtn_scale"
    ENABLED_KEY = "impbtn_enabled"
    LABEL = "sv_showimpacts"

    def _is_on(self) -> bool:
        return self.overlay.showimpacts_on

    def _toggle(self):
        self.overlay.toggle_showimpacts()

    def _paint_icon(self, painter: QPainter, on: bool):
        painter.setPen(Qt.NoPen)
        for dx, dy, rgb in ((-3.5, 2.5, IMPACT_MISS_RGB), (3.0, -3.5, IMPACT_HEAD_RGB), (3.5, 3.0, IMPACT_BODY_RGB)):
            painter.setBrush(_mouse_rgba(rgb, 1.0 if on else 0.6))
            painter.drawEllipse(QPointF(14.0 + dx, 13.0 + dy), 2.2, 2.2)


class AimLinesButtonOverlay(_SwitchButtonOverlay):
    """Кнопка линий наводки; под ней, пока линия на экране, расшифровка цветов и цифры флика."""

    REL_X_KEY = "aimbtn_rel_x"
    REL_Y_KEY = "aimbtn_rel_y"
    SCALE_KEY = "aimbtn_scale"
    ENABLED_KEY = "aimbtn_enabled"
    LABEL = "Aim Lines"
    LEGEND_W = 246.0
    ROW_H = 16.0

    def _is_on(self) -> bool:
        return self.overlay.aimlines_on

    def _toggle(self):
        self.overlay.toggle_aim_lines()

    def _paint_icon(self, painter: QPainter, on: bool):
        painter.setBrush(Qt.NoBrush)
        flick, fix = QPainterPath(QPointF(6.0, 18.0)), QPainterPath(QPointF(17.0, 11.0))
        flick.lineTo(17.0, 11.0)
        fix.cubicTo(20.0, 9.0, 23.0, 11.0, 20.5, 14.5)
        for path, rgb in ((flick, AIM_FLICK_RGB), (fix, AIM_FIX_RGB)):
            painter.setPen(QPen(_mouse_rgba(rgb, 1.0 if on else 0.6), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPath(path)

    def legend_rows(self, rec: dict, tick: float) -> list[tuple[tuple[int, int, int] | None, str]]:
        """Строки под кнопкой (цвет линии, текст): цифры появляются, когда участок уже пройден. Из фликов первый и последний."""

        def ms(ticks: int) -> int:
            return int(round(ticks * 100.0 / self.overlay.tickrate)) * 10

        start, end, flicks = rec["start"], rec["end"], rec["flicks"]
        rows: list[tuple[tuple[int, int, int] | None, str]] = []
        for t0, t1, size, stop, left in flicks:
            if tick >= t1:
                miss = f"{left / 10.0:.1f}°"
                where = {AIM_ON_HEAD: "on the head", AIM_ON_BODY: "on the body", AIM_SHORT: f"short by {miss}", AIM_PAST: f"past by {miss}"}
                rows.append((AIM_FLICK_RGB, f"{tr(f'Flick {size / 10.0:.1f}°, {ms(t1 - t0)} ms')}, {tr(where[stop])}"))
            elif tick >= t0:
                rows.append((AIM_FLICK_RGB, tr("Flick")))
        if not flicks:
            rows = [(None, tr("No flick"))]
        elif len(rows) > 2:
            rows = [rows[0], rows[-1]]
        flicked = max((f[1] for f in flicks), default=start)
        bursts = [(max(flicked, t0), min(end, t1)) for t0, t1 in rec["bursts"] if t1 > flicked]
        recoil = sum(t1 - t0 for t0, t1 in bursts)
        fix_since = flicks[0][1] if flicks and flicks[0][0] <= start + 1 else start
        for rgb, name, since, ticks in (
            (AIM_FIX_RGB, "Correction", fix_since, end - flicked - recoil),
            (AIM_RECOIL_RGB, "Recoil control", bursts[0][0] if bursts else end, recoil),
        ):
            if ticks > 0 and tick > since:
                rows.append((rgb, tr(name if tick < end else f"{name} {ms(ticks)} ms")))
        return rows

    def legend_rect(self, n_rows: int) -> QRectF:
        s = self.width() / float(self.BASE_W)
        return QRectF(0.0, (self.BASE_H + 3.0) * s, self.LEGEND_W * s, (self.ROW_H * n_rows + 6.0) * s)

    def paint_legend(self, painter: QPainter, rows: list[tuple[tuple[int, int, int] | None, str]]):
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(21, 23, 26, 190))
        s = self.width() / float(self.BASE_W)
        painter.drawRoundedRect(self.legend_rect(len(rows)), 5.0 * s, 5.0 * s)
        painter.scale(s, s)
        for i, (rgb, text) in enumerate(rows):
            y = self.BASE_H + 6.0 + self.ROW_H * i
            if rgb is not None:
                painter.setPen(QPen(QColor(*rgb), 3.0, Qt.SolidLine, Qt.RoundCap))
                painter.drawLine(QPointF(8.0, y + self.ROW_H / 2.0), QPointF(20.0, y + self.ROW_H / 2.0))
            self._draw_hud_text(
                painter, QRectF(28.0, y, self.LEGEND_W - 32.0, self.ROW_H), Qt.AlignLeft | Qt.AlignVCenter,
                text, 11.0, QFont.DemiBold if rgb is not None else QFont.Normal, QColor("#f0f4f8" if rgb is not None else "#c9d0da"), s,
            )


class CameraModeOverlay(_ClickableHudOverlay):
    """Три кнопки камеры демки: от первого лица, от третьего (камера наблюдателя, без дрожи thirdperson), свободный полёт."""

    BASE_W = 246
    BASE_H = 26
    REL_X_KEY = "cammode_rel_x"
    REL_Y_KEY = "cammode_rel_y"
    SCALE_KEY = "cammode_scale"
    ENABLED_KEY = "cammode_enabled"
    HUD_TITLE = ""
    BUTTONS = (("first", "1st person", QRectF(0.0, 0.0, 80.0, 26.0)), ("third", "3rd person", QRectF(83.0, 0.0, 80.0, 26.0)), ("free", "Free cam", QRectF(166.0, 0.0, 80.0, 26.0)))

    def _base_pos(self, event) -> QPointF:
        return QPointF(event.position().x() * self.BASE_W / max(1, self.width()), event.position().y() * self.BASE_H / max(1, self.height()))

    def mousePressEvent(self, event):
        if self.overlay.calib_mode:
            super().mousePressEvent(event)
            return
        if event.button() != Qt.LeftButton:
            return
        pos = self._base_pos(event)
        for mode, _, rect in self.BUTTONS:
            if rect.contains(pos):
                self.overlay.set_cam_mode(mode)
                return

    def mouseMoveEvent(self, event):
        if self.overlay.calib_mode:
            super().mouseMoveEvent(event)
            return
        self._hover = self._base_pos(event)
        self.update()

    def paintEvent(self, event):
        tab_held = bool(user32.GetAsyncKeyState(VK_TAB) & 0x8000)
        if tab_held and not self.overlay.calib_mode:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        s = self.width() / float(self.BASE_W)
        painter.scale(s, s)
        for mode, label, rect in self.BUTTONS:
            active = self.overlay.cam_mode == mode
            self._draw_button(painter, rect, active, s)
            self._draw_hud_text(
                painter, rect, Qt.AlignCenter, tr(label), 11.0, QFont.DemiBold,
                QColor("#f0f4f8") if active else QColor("#b8c2d0"), s,
            )
        self._draw_calib_chrome(painter, s)


class RadarMapButton(_ClickableHudOverlay):
    """Кнопка в углу миникарты: развернуть её на весь экран (режим анализа по карте) и свернуть обратно."""

    BASE_W = 26
    BASE_H = 26
    REL_X_KEY = ""
    REL_Y_KEY = ""
    SCALE_KEY = "radar_btn_scale"
    ENABLED_KEY = "radar_enabled"
    HUD_TITLE = ""

    def apply_scale(self):
        if self.width() != self.BASE_W or self.height() != self.BASE_H:
            self.resize(self.BASE_W, self.BASE_H)

    def place_at_radar(self):
        """В правом верхнем углу самой карты, внутри её рамки; в режиме анализа кнопку рисует само окно карты."""
        ov = self.overlay
        h = float(ov.radar_size())
        x = ov.x() + int(h * 0.94 * ov._x_stretch()) - self.BASE_W - 6
        y = ov.y() + int(h * 0.06) + 6
        if self.x() != x or self.y() != y:
            self.move(x, y)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.overlay.toggle_fullmap()

    def mouseMoveEvent(self, event):
        self._hover = event.position()
        self.update()

    def paintEvent(self, event):
        tab_held = bool(user32.GetAsyncKeyState(VK_TAB) & 0x8000)
        if tab_held:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(0.0, 0.0, float(self.BASE_W), float(self.BASE_H))
        self._draw_button(painter, rect, self.overlay._fullmap, 1.0)
        _draw_map_toggle_arrows(painter, rect.center(), self.overlay._fullmap)


class SprayOverlay(_DraggableHudOverlay):
    """Разбор спрея как у Leetify: как надо тянуть мышь под это оружие (золотая линия) и как тянул игрок (розовая)."""

    BASE_W = 190
    BASE_H = 250
    REL_X_KEY = "spray_rel_x"
    REL_Y_KEY = "spray_rel_y"
    SCALE_KEY = "spray_scale"
    ENABLED_KEY = "spray_enabled"
    HUD_TITLE = "Spray"

    def __init__(self, overlay: "TruePovOverlay"):
        super().__init__(overlay)
        self.spray: dict | None = None

    def paintEvent(self, event):
        tab_held = bool(user32.GetAsyncKeyState(VK_TAB) & 0x8000)
        if tab_held and not self.overlay.calib_mode:
            return
        sp = self.spray
        if sp is None and not self.overlay.calib_mode:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        s = self.width() / float(self.BASE_W)
        painter.scale(s, s)
        w, h = float(self.BASE_W), float(self.BASE_H)
        fade = float(sp["fresh"]) if sp else 1.0
        hud_alpha = float(self.overlay.cfg.get("hud_alpha", 0.60))
        painter.setPen(QPen(QColor(54, 60, 71, int(200 * fade)), 1.0))
        painter.setBrush(QColor(21, 23, 26, int(max(30, min(240, 255 * hud_alpha)) * fade)))
        painter.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 5.0, 5.0)

        plot = QRectF(12.0, 46.0, w - 24.0, h - 54.0)
        if sp is None:
            self._draw_hud_text(painter, plot, Qt.AlignCenter, tr("Shows up while shooting\nrifles, SMGs, LMGs, CZ75"), 10.0, QFont.Normal, QColor("#8a94a2"), s)
            self._draw_calib_chrome(painter, s, title_rect=QRectF(8.0, 4.0, w - 16.0, 14.0), title_align=Qt.AlignLeft | Qt.AlignTop)
            return

        ideal = sp["ideal"]
        player = sp["player"]
        self._draw_hud_text(
            painter, QRectF(10.0, 4.0, w - 60.0, 20.0), Qt.AlignLeft | Qt.AlignVCenter,
            sp["weapon"], 13.0, QFont.DemiBold, QColor(240, 244, 248, int(255 * fade)), s,
        )
        self._draw_hud_text(
            painter, QRectF(w - 50.0, 4.0, 40.0, 20.0), Qt.AlignRight | Qt.AlignVCenter,
            str(len(player)), 15.0, QFont.Bold, _mouse_rgba(SPRAY_PLAYER_RGB, fade), s,
        )
        for i, (label, rgb) in enumerate((("You", SPRAY_PLAYER_RGB), ("Ideal", SPRAY_IDEAL_RGB))):
            lx = 10.0 + i * 56.0
            painter.setPen(QPen(_mouse_rgba(rgb, fade), 1.4))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(QRectF(lx, 30.0, 14.0, 7.0), 2.0, 2.0)
            self._draw_hud_text(painter, QRectF(lx + 18.0, 26.0, 40.0, 14.0), Qt.AlignLeft | Qt.AlignVCenter, tr(label), 9.0, QFont.Normal, QColor(160, 168, 180, int(255 * fade)), s)
        ctrl = sp.get("control")
        if ctrl is not None:
            c_col = QColor("#66d49e") if ctrl >= 70 else (QColor("#ebba56") if ctrl >= 40 else QColor("#e06062"))
            c_col.setAlpha(int(255 * fade))
            self._draw_hud_text(painter, QRectF(w - 80.0, 26.0, 70.0, 14.0), Qt.AlignRight | Qt.AlignVCenter, tr(f"control {ctrl}%"), 9.5, QFont.DemiBold, c_col, s)

        allp = ideal + player
        side = max([abs(x) for x, _ in allp] + [1.0])
        down = max([y for _, y in allp] + [2.0])
        up = max([-y for _, y in allp] + [0.0])
        scale = min((plot.width() / 2.0 - 6.0) / side, (plot.height() - 10.0) / (down + up), 26.0)
        spare = max(0.0, plot.height() - 10.0 - (down + up) * scale)
        origin = QPointF(plot.center().x(), plot.top() + 5.0 + up * scale + spare * 0.4)

        def to_pt(p: tuple[float, float]) -> QPointF:
            return QPointF(origin.x() + p[0] * scale, origin.y() + p[1] * scale)

        for pts, rgb, width, dot in ((ideal, SPRAY_IDEAL_RGB, 1.6, 2.0), (player, SPRAY_PLAYER_RGB, 1.8, 2.4)):
            if len(pts) < 2:
                continue
            path = QPainterPath(to_pt(pts[0]))
            for p in pts[1:]:
                path.lineTo(to_pt(p))
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(_mouse_rgba(rgb, 0.85 * fade), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPath(path)
            painter.setPen(Qt.NoPen)
            painter.setBrush(_mouse_rgba(rgb, fade))
            for p in pts:
                painter.drawEllipse(to_pt(p), dot, dot)
        painter.setBrush(_mouse_rgba(SPRAY_PLAYER_RGB, fade))
        painter.drawEllipse(origin, 3.6, 3.6)
        footer = tr("target tracking removed") if sp.get("tracked") else tr("no target near the crosshair")
        self._draw_hud_text(
            painter, QRectF(10.0, h - 18.0, w - 20.0, 14.0), Qt.AlignLeft | Qt.AlignVCenter,
            footer, 8.5, QFont.Normal, QColor(138, 148, 162, int(255 * fade)), s,
        )
        self._draw_calib_chrome(painter, s, title_rect=QRectF(8.0, 4.0, w - 16.0, 14.0), title_align=Qt.AlignLeft | Qt.AlignTop)


def _target_silhouette_path(eye_h: float, lean: float, width_f: float) -> QPainterPath:
    """Силуэт цели в её осях: x вправо от стрелка, y вверх от ног, в юнитах. Размеры сняты с попаданий из демок.

    lean: взгляд цели в проекции на правую руку стрелка (голова модели вынесена вперёд на ~4 юнита).
    width_f: 1, если цель лицом или спиной к стрелку, около 0.6 боком.
    """
    duck = max(0.0, min(1.0, (CS2_EYE_STAND - eye_h) / (CS2_EYE_STAND - CS2_EYE_CROUCH)))
    drop = IMPACT_CROUCH_BODY_DROP * duck
    top, waist, hip = 56.5 - drop, 40.0 - drop, 34.0 - drop
    sx, wx, lx_top, lx_bot = lean * 1.5, -lean * 1.5, -lean * 3.0, -lean * 2.0
    path = QPainterPath()
    path.setFillRule(Qt.WindingFill)

    def poly(pts: list[tuple[float, float]]):
        path.addPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))
        path.closeSubpath()

    sw = 10.5 * width_f
    poly([
        (sx - sw, top), (sx + sw, top), (sx + sw + 1.2, top - 6.0), (wx + 8.5 * width_f, waist),
        (wx + 7.5 * width_f, hip), (wx - 7.5 * width_f, hip), (wx - 8.5 * width_f, waist), (sx - sw - 1.2, top - 6.0),
    ])
    for side in (-1.0, 1.0):
        poly([
            (lx_top + side * 0.6 * width_f, hip + 1.0), (lx_top + side * 7.3 * width_f, hip + 1.0),
            (lx_bot + side * 6.4 * width_f, 0.0), (lx_bot + side * 2.0 * width_f, 0.0),
        ])
    hx = lean * IMPACT_HEAD_LEAN
    path.addRect(QRectF(sx + (hx - sx) * 0.5 - 2.4, top - 1.0, 4.8, 4.0))
    path.addEllipse(QPointF(hx, 62.5 - IMPACT_CROUCH_HEAD_DROP * duck), 4.4, 5.2)
    return path.simplified()


def _paint_nade_icon(painter: QPainter, kind: str, r: float, alpha: float):
    """Значок гранаты в точке (0, 0) высотой ~2r: силуэт и цвет свои у HE, флешки, смока, молотова, зажигалки, декоя."""
    a = int(255 * max(0.0, min(1.0, alpha)))
    painter.setPen(QPen(QColor(12, 14, 18, int(a * 0.86)), 0.16 * r))

    def fill(rgb: tuple[int, int, int]):
        painter.setBrush(QColor(*rgb, a))

    if kind == "molly":
        fill((116, 146, 92))
        painter.drawRoundedRect(QRectF(-0.55 * r, -0.2 * r, 1.1 * r, 1.15 * r), 0.35 * r, 0.35 * r)
        painter.drawRect(QRectF(-0.2 * r, -0.75 * r, 0.4 * r, 0.6 * r))
        painter.setPen(Qt.NoPen)
        fill((255, 168, 64))
        painter.drawEllipse(QPointF(0.0, -0.92 * r), 0.26 * r, 0.34 * r)
        return
    if kind == "he":
        fill((70, 76, 84))
        painter.drawRect(QRectF(-0.26 * r, -0.95 * r, 0.52 * r, 0.42 * r))
        fill((214, 64, 56))
        painter.drawEllipse(QRectF(-0.66 * r, -0.6 * r, 1.32 * r, 1.5 * r))
        return
    if kind == "decoy":
        fill((90, 96, 104))
        painter.drawRect(QRectF(-0.24 * r, -0.9 * r, 0.48 * r, 0.4 * r))
        fill((160, 140, 110))
        painter.drawEllipse(QRectF(-0.6 * r, -0.55 * r, 1.2 * r, 1.4 * r))
        return
    if kind == "flash":
        star = [
            QPointF(math.cos(math.pi / 8 * i - math.pi / 2) * (r if i % 2 == 0 else 0.42 * r),
                    math.sin(math.pi / 8 * i - math.pi / 2) * (r if i % 2 == 0 else 0.42 * r))
            for i in range(16)
        ]
        fill((255, 214, 72))
        painter.drawPolygon(QPolygonF(star))
        painter.setPen(Qt.NoPen)
        fill((255, 252, 230))
        painter.drawEllipse(QPointF(0.0, 0.0), 0.3 * r, 0.3 * r)
        return
    body, cap, band = {
        "smoke": ((150, 162, 176), (90, 98, 108), (214, 220, 228)),
        "inc": ((226, 112, 52), (90, 98, 108), (255, 214, 120)),
    }.get(kind, ((150, 162, 176), (90, 98, 108), None))
    fill(cap)
    painter.drawRect(QRectF(-0.3 * r, -0.98 * r, 0.6 * r, 0.4 * r))
    fill(body)
    painter.drawRoundedRect(QRectF(-0.5 * r, -0.62 * r, 1.0 * r, 1.58 * r), 0.24 * r, 0.24 * r)
    if band is not None:
        painter.setPen(Qt.NoPen)
        fill(band)
        painter.drawRect(QRectF(-0.42 * r, 0.02 * r, 0.84 * r, 0.26 * r))


def _is_knife(name: str) -> bool:
    low = name.lower()
    return "knife" in low or "bayonet" in low or name in ("Karambit", "Shadow Daggers")


def _weapon_short(name: str) -> str:
    """Короткая подпись оружия под игроком на большой карте: "Deagle", "HE", любой нож - "Knife"."""
    if not name:
        return ""
    if _is_knife(name):
        return "Knife"
    return WEAPON_SHORT_NAMES.get(name, name)


def _hp_color(hp: int) -> QColor:
    """Цвет запаса здоровья: зелёный, с половины жёлтый, ниже 30 красный."""
    if hp > 50:
        return QColor(102, 212, 158)
    if hp >= 30:
        return QColor(240, 196, 72)
    return QColor(240, 86, 76)


def _elide_dots(text: str, fm: QFontMetricsF, max_w: float) -> str:
    """Обрезает текст справа до max_w пикселей, ставя в конце две точки: так ники игроков на карте одной длины."""
    if fm.horizontalAdvance(text) <= max_w:
        return text
    while text and fm.horizontalAdvance(text.rstrip() + "..") > max_w:
        text = text[:-1]
    return text.rstrip() + ".."


class WeaponIconCache:
    """Иконки оружия из CS2, отрисованные под нужную высоту и цвет; пока SVG не выложены в кэш, вместо них текст."""

    def __init__(self):
        self.ready = False
        self._renderers: dict[str, QSvgRenderer | None] = {}
        self._pixmaps: dict[tuple[str, int, int], QPixmap | None] = {}
        threading.Thread(target=self._prepare, daemon=True).start()

    def _prepare(self):
        self.ready = ensure_icons()

    def pixmap(self, weapon: str, height: int, color: QColor) -> QPixmap | None:
        if not self.ready or not weapon:
            return None
        key = (weapon, height, color.rgba())
        if key in self._pixmaps:
            return self._pixmaps[key]
        if weapon not in self._renderers:
            path = icon_path(weapon)
            renderer = QSvgRenderer(str(path)) if path is not None else None
            self._renderers[weapon] = renderer if renderer is not None and renderer.isValid() else None
        renderer = self._renderers[weapon]
        pm = None
        if renderer is not None:
            box = renderer.viewBoxF()
            width = max(1, int(round(height * box.width() / max(1e-6, box.height()))))
            img = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
            img.fill(Qt.transparent)
            p = QPainter(img)
            p.setRenderHint(QPainter.Antialiasing, True)
            renderer.render(p, QRectF(0.0, 0.0, float(width), float(height)))
            p.setCompositionMode(QPainter.CompositionMode_SourceIn)
            p.fillRect(img.rect(), color)
            p.end()
            pm = QPixmap.fromImage(img)
        self._pixmaps[key] = pm
        return pm


def _radar_wall_mask(pixmap: QPixmap | None) -> bytes | None:
    """Непроходимые места радара: байт на клетку WALL_MASK_SIZE x WALL_MASK_SIZE, 1 там, где картинка прозрачна (здания)."""
    if pixmap is None or pixmap.isNull():
        return None
    n = WALL_MASK_SIZE
    img = pixmap.toImage().scaled(n, n, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_ARGB32)
    wall = bytes(1 if a < WALL_ALPHA else 0 for a in range(256))
    return bytes(img.constBits())[3::4].translate(wall)


def _radar_content_box(pixmaps: list[QPixmap]) -> tuple[float, float, float, float]:
    """Рамка непрозрачной части радара в его пикселях 0..1024 с полем RADAR_BOX_PAD: по ней карта вписывается в экран."""
    n = RADAR_BOX_SAMPLE
    opaque = bytes(1 if a > RADAR_BOX_ALPHA else 0 for a in range(256))
    x0 = y0 = n
    x1 = y1 = -1
    for pm in pixmaps:
        img = pm.toImage().scaled(n, n, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_ARGB32)
        alpha = bytes(img.constBits())[3::4].translate(opaque)
        for row in range(n):
            line = alpha[row * n:(row + 1) * n]
            first = line.find(1)
            if first >= 0:
                x0, x1 = min(x0, first), max(x1, line.rfind(1))
                y0, y1 = min(y0, row), max(y1, row)
    if x1 < 0:
        return 0.0, 0.0, 1024.0, 1024.0
    k = 1024.0 / n
    return (
        max(0.0, x0 * k - RADAR_BOX_PAD),
        max(0.0, y0 * k - RADAR_BOX_PAD),
        min(1024.0, (x1 + 1) * k + RADAR_BOX_PAD),
        min(1024.0, (y1 + 1) * k + RADAR_BOX_PAD),
    )


def _impact_rgb(hit_group: int) -> tuple[int, int, int]:
    if hit_group < 0:
        return IMPACT_MISS_RGB
    if hit_group in (1, 8):
        return IMPACT_HEAD_RGB
    if hit_group in (0, 2, 3):
        return IMPACT_BODY_RGB
    return IMPACT_LIMB_RGB


class ImpactOverlay(_DraggableHudOverlay):
    """Куда летят пули наблюдаемого игрока относительно модели врага, по которому он стреляет: замена sv_showimpacts."""

    BASE_W = 190
    BASE_H = 250
    REL_X_KEY = "impacts_rel_x"
    REL_Y_KEY = "impacts_rel_y"
    SCALE_KEY = "impacts_scale"
    ENABLED_KEY = "impacts_enabled"
    HUD_TITLE = "Impacts"

    def __init__(self, overlay: "TruePovOverlay"):
        super().__init__(overlay)
        self.impacts: dict | None = None

    def paintEvent(self, event):
        tab_held = bool(user32.GetAsyncKeyState(VK_TAB) & 0x8000)
        if tab_held and not self.overlay.calib_mode:
            return
        imp = self.impacts
        if imp is None and not self.overlay.calib_mode:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        s = self.width() / float(self.BASE_W)
        painter.scale(s, s)
        w, h = float(self.BASE_W), float(self.BASE_H)
        fade = float(imp["fresh"]) if imp else 1.0
        hud_alpha = float(self.overlay.cfg.get("hud_alpha", 0.60))
        painter.setPen(QPen(QColor(54, 60, 71, int(200 * fade)), 1.0))
        painter.setBrush(QColor(21, 23, 26, int(max(30, min(240, 255 * hud_alpha)) * fade)))
        painter.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 5.0, 5.0)

        plot = QRectF(10.0, 28.0, w - 20.0, h - 52.0)
        if imp is None:
            self._draw_hud_text(painter, plot, Qt.AlignCenter, tr("Shows where the bullets land\non the enemy being shot"), 10.0, QFont.Normal, QColor("#8a94a2"), s)
            self._draw_calib_chrome(painter, s, title_rect=QRectF(8.0, 4.0, w - 16.0, 14.0), title_align=Qt.AlignLeft | Qt.AlignTop)
            return

        self._draw_hud_text(
            painter, QRectF(10.0, 4.0, w - 64.0, 20.0), Qt.AlignLeft | Qt.AlignVCenter,
            imp["target"], 12.0, QFont.DemiBold, QColor(240, 244, 248, int(255 * fade)), s,
        )
        self._draw_hud_text(
            painter, QRectF(w - 60.0, 4.0, 50.0, 20.0), Qt.AlignRight | Qt.AlignVCenter,
            tr(f"{imp['dist_m']} m"), 10.0, QFont.Normal, QColor(160, 168, 180, int(255 * fade)), s,
        )
        painter.setPen(QPen(QColor(54, 60, 71, int(160 * fade)), 1.0))
        painter.setBrush(QColor(10, 12, 14, int(90 * fade)))
        painter.drawRoundedRect(plot, 3.0, 3.0)

        k = min(plot.width() / (2.0 * IMPACT_LAT_HALF), plot.height() / (IMPACT_DZ_HI - IMPACT_DZ_LO))
        ox = plot.center().x()
        oy = plot.top() + (plot.height() - (IMPACT_DZ_HI - IMPACT_DZ_LO) * k) / 2.0 + IMPACT_DZ_HI * k

        painter.setPen(QPen(QColor(90, 98, 110, int(150 * fade)), 1.0, Qt.DashLine))
        painter.drawLine(QPointF(plot.left() + 4.0, oy), QPointF(plot.right() - 4.0, oy))
        painter.save()
        painter.translate(ox, oy)
        painter.scale(k, -k)
        body_pen = QPen(QColor(178, 186, 198, int(200 * fade)), 1.2)
        body_pen.setCosmetic(True)
        painter.setPen(body_pen)
        painter.setBrush(QColor(110, 118, 130, int(120 * fade)))
        painter.drawPath(_target_silhouette_path(imp["eye"], imp["lean"], imp["width_f"]))
        painter.restore()

        inner = plot.adjusted(4.0, 4.0, -4.0, -4.0)
        dots = imp["dots"]
        newest = len(dots) - 1
        for i in sorted(range(len(dots)), key=lambda j: (j == newest, dots[j][2] >= 0)):
            lat, dz, grp = dots[i]
            rgb = _impact_rgb(grp)
            p = QPointF(ox + lat * k, oy - dz * k)
            if not inner.contains(p):
                c = inner.center()
                vx, vy = p.x() - c.x(), p.y() - c.y()
                t = min(
                    (inner.width() / 2.0) / abs(vx) if abs(vx) > 1e-6 else 1e9,
                    (inner.height() / 2.0) / abs(vy) if abs(vy) > 1e-6 else 1e9,
                )
                p = QPointF(c.x() + vx * t, c.y() + vy * t)
                ln = math.hypot(vx, vy) or 1.0
                ux, uy = vx / ln, vy / ln
                tri = QPolygonF([
                    QPointF(p.x() + ux * 4.0, p.y() + uy * 4.0),
                    QPointF(p.x() - ux * 2.5 - uy * 3.2, p.y() - uy * 2.5 + ux * 3.2),
                    QPointF(p.x() - ux * 2.5 + uy * 3.2, p.y() - uy * 2.5 - ux * 3.2),
                ])
                painter.setPen(Qt.NoPen)
                painter.setBrush(_mouse_rgba(rgb, 0.8 * fade))
                painter.drawPolygon(tri)
                continue
            r = 2.9 if grp >= 0 else 2.4
            painter.setPen(QPen(QColor(8, 10, 12, int(210 * fade)), 0.9))
            painter.setBrush(_mouse_rgba(rgb, fade))
            painter.drawEllipse(p, r, r)
            if i == newest:
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(_mouse_rgba(rgb, 0.9 * fade), 1.2))
                painter.drawEllipse(p, r + 2.6, r + 2.6)

        stats = tr(f"hits {imp['hits']}/{len(dots)}") + (tr(f", HS {imp['heads']}") if imp["heads"] else "")
        self._draw_hud_text(
            painter, QRectF(10.0, h - 21.0, 100.0, 16.0), Qt.AlignLeft | Qt.AlignVCenter,
            stats, 9.5, QFont.DemiBold, QColor(220, 226, 234, int(255 * fade)), s,
        )
        self._draw_hud_text(
            painter, QRectF(w - 90.0, h - 21.0, 80.0, 16.0), Qt.AlignRight | Qt.AlignVCenter,
            imp["weapon"], 8.5, QFont.Normal, QColor(138, 148, 162, int(255 * fade)), s,
        )
        self._draw_calib_chrome(painter, s, title_rect=QRectF(8.0, 4.0, w - 16.0, 14.0), title_align=Qt.AlignLeft | Qt.AlignTop)


class ReadyRingOverlay(_DraggableHudOverlay):
    """Кружок вокруг прицела, пока предмет в руках не готов: голубая дуга - доставание, оранжевая - перезарядка,
    белая черта на ней - патроны уже в магазине. Место и размер - в точках экрана высотой 1080 от его центра.
    """

    ENABLED_KEY = "ring_enabled"
    EXAMPLE = (READY_RELOAD, 2.0 / 3.0, 0.443)

    def __init__(self, overlay: "TruePovOverlay"):
        super().__init__(overlay)
        self.ring: tuple[int, float, float] | None = None

    def apply_scale(self):
        self.update_placement()

    def update_placement(self, cs_rect: tuple[int, int, int, int, bool] | None = None):
        cx, cy, cw, ch = cs_rect[:4] if cs_rect else self._ref_rect()
        k = ch / 1080.0
        cfg = self.overlay.cfg
        side = max(8, int(round(cfg["ring_size"] * k))) + 4
        x = cx + cw // 2 + int(round(cfg["ring_x"] * k)) - side // 2
        y = cy + ch // 2 + int(round(cfg["ring_y"] * k)) - side // 2
        if (self.x(), self.y(), self.width(), self.height()) != (x, y, side, side):
            self.setGeometry(x, y, side, side)

    def _is_in_resize_zone(self, pos: QPointF) -> bool:
        return False

    def mouseMoveEvent(self, event):
        if self._drag_mode != "move" or self._drag_origin is None:
            super().mouseMoveEvent(event)
            return
        pos = event.globalPosition().toPoint() - self._drag_origin
        cx, cy, cw, ch = self._ref_rect()
        k = max(0.1, ch / 1080.0)
        self.overlay.cfg["ring_x"] = int(round((pos.x() + self.width() // 2 - cx - cw // 2) / k))
        self.overlay.cfg["ring_y"] = int(round((pos.y() + self.height() // 2 - cy - ch // 2) / k))
        self.update_placement()

    def wheelEvent(self, event):
        if not self.overlay.calib_mode:
            return
        step = 4 if event.angleDelta().y() > 0 else -4
        self.overlay.cfg["ring_size"] = max(RING_SIZE_MIN, min(RING_SIZE_MAX, int(self.overlay.cfg["ring_size"]) + step))
        self.update_placement()
        self.update()

    def paintEvent(self, event):
        calib = self.overlay.calib_mode
        ring = self.EXAMPLE if calib else self.ring
        if ring is None or (not calib and user32.GetAsyncKeyState(VK_TAB) & 0x8000):
            return
        kind, progress, mark = ring
        d = self.width() - 4.0
        t = max(2.0, float(round(d * 0.1)))
        arc = QRectF(2.5 + t / 2.0, 2.5 + t / 2.0, d - t, d - t)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, 153), t + 2.0))
        painter.drawEllipse(arc)
        painter.setPen(QPen(QColor(*RING_RGB[kind]), t, Qt.SolidLine, Qt.FlatCap))
        painter.drawArc(arc, 90 * 16, -int(round(max(0.0, min(1.0, progress)) * 360.0 * 16.0)))
        if 0.0 < mark < 1.0:
            r, half = arc.width() / 2.0, (t + 2.0) / 2.0
            painter.translate(arc.center())
            painter.rotate(mark * 360.0)
            painter.setPen(QPen(QColor(255, 255, 255), max(2.0, t * 0.4), Qt.SolidLine, Qt.FlatCap))
            painter.drawLine(QPointF(0.0, half - r), QPointF(0.0, -half - r))


class StrafeOverlay(_DraggableHudOverlay):
    """Скорость игрока. Шкала идёт до STRAFE_SPEED_TOP: бегут не быстрее 250, а в прыжке со стрейфами разгоняются до 310-320."""

    BASE_W = 248
    BASE_H = 68
    GRAPH_BASE_H = 117
    TIME_SCALE_H = 11.0
    REL_X_KEY = "strafe_rel_x"
    REL_Y_KEY = "strafe_rel_y"
    SCALE_KEY = "strafe_scale"
    ENABLED_KEY = "strafe_enabled"
    HUD_TITLE = "Velocity / Strafe"

    def __init__(self, overlay: "TruePovOverlay"):
        self.display_speed = 0.0
        self.weapon_max_speed = 250
        self.weapon_name = ""
        self.is_airborne = False
        self.spans: list[tuple[float, float, int]] = []
        self.recent_shots: list[tuple[float, int, int, int, int, int, float]] = []
        self.recent_hits: list[float] = []
        self.vel_samples: list[tuple[float, float, int, bool, bool]] = []
        self._resize_start_w_log: float = float(self.BASE_W)
        self._resize_start_right: int = 0
        super().__init__(overlay)
        self.setMouseTracking(True)

    def _is_graph_style(self) -> bool:
        return str(self.overlay.cfg.get("strafe_style", "gauge")) == "graph"

    def _logical_width(self) -> float:
        try:
            raw = int(self.overlay.cfg.get("strafe_width", self.BASE_W))
        except (ValueError, TypeError):
            raw = self.BASE_W
        return float(max(STRAFE_WIDTH_MIN, min(STRAFE_WIDTH_MAX, raw)))

    def _logical_height(self) -> float:
        return float(self.GRAPH_BASE_H if self._is_graph_style() else self.BASE_H)

    def apply_scale(self):
        s = self._scale()
        w = max(80, int(round(self._logical_width() * s)))
        h = max(40, int(round(self._logical_height() * s)))
        if self.width() != w or self.height() != h:
            self.resize(w, h)

    def _is_in_right_width_zone(self, pos: QPointF) -> bool:
        return pos.x() >= self.width() - 12 and not self._is_in_resize_zone(pos)

    def _is_in_left_width_zone(self, pos: QPointF) -> bool:
        return pos.x() <= 12

    def mousePressEvent(self, event):
        if self.overlay.calib_mode and event.button() == Qt.LeftButton:
            pos = event.position()
            if self._is_in_resize_zone(pos):
                super().mousePressEvent(event)
            elif self._is_in_right_width_zone(pos):
                self._drag_mode = "resize_w_right"
                self._resize_start_pos = event.globalPosition().toPoint()
                self._resize_start_w_log = self._logical_width()
            elif self._is_in_left_width_zone(pos):
                self._drag_mode = "resize_w_left"
                self._resize_start_pos = event.globalPosition().toPoint()
                self._resize_start_w_log = self._logical_width()
                self._resize_start_right = self.x() + self.width()
            else:
                super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not self.overlay.calib_mode:
            return
        if self._drag_mode == "resize_w_right" and self._resize_start_pos is not None:
            dx = event.globalPosition().toPoint().x() - self._resize_start_pos.x()
            new_w = max(
                STRAFE_WIDTH_MIN,
                min(STRAFE_WIDTH_MAX, int(round(self._resize_start_w_log + dx / max(0.01, self._scale())))),
            )
            self.overlay.cfg["strafe_width"] = new_w
            self.apply_scale()
            self.overlay.settings_win.refresh_labels()
            self.update()
        elif self._drag_mode == "resize_w_left" and self._resize_start_pos is not None:
            dx = event.globalPosition().toPoint().x() - self._resize_start_pos.x()
            new_w = max(
                STRAFE_WIDTH_MIN,
                min(STRAFE_WIDTH_MAX, int(round(self._resize_start_w_log - dx / max(0.01, self._scale())))),
            )
            self.overlay.cfg["strafe_width"] = new_w
            self.apply_scale()
            new_x = self._resize_start_right - self.width()
            self.move(new_x, self.y())
            cx, _, cw, _ = self._ref_rect()
            self.overlay.cfg[self.REL_X_KEY] = (new_x - cx) / max(1, cw)
            self.overlay.settings_win.refresh_labels()
            self.update()
        elif self._drag_mode is None:
            pos = event.position()
            if self._is_in_resize_zone(pos):
                self.setCursor(Qt.SizeFDiagCursor)
            elif self._is_in_right_width_zone(pos) or self._is_in_left_width_zone(pos):
                self.setCursor(Qt.SizeHorCursor)
            else:
                self.setCursor(Qt.SizeAllCursor)
        else:
            super().mouseMoveEvent(event)

    def _draw_kill_skull(self, painter: QPainter, cx: float, cy: float):
        cranium = QPainterPath()
        cranium.addEllipse(QRectF(cx - 3.1, cy - 3.4, 6.2, 4.8))
        jaw = QPainterPath()
        jaw.addRoundedRect(QRectF(cx - 1.65, cy + 0.5, 3.3, 2.5), 0.8, 0.8)
        skull = cranium.united(jaw)
        painter.setPen(QPen(QColor(14, 16, 19, 235), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.setBrush(QColor(238, 78, 84, 255))
        painter.drawPath(skull)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(18, 20, 24, 245))
        painter.drawEllipse(QPointF(cx - 1.15, cy - 0.95), 0.85, 0.85)
        painter.drawEllipse(QPointF(cx + 1.15, cy - 0.95), 0.85, 0.85)

    def _draw_tagged_triangle(self, painter: QPainter, hx: float, top_y: float, min_x: float, max_x: float):
        hx_c = max(min_x, min(max_x, hx))
        tri = QPolygonF(
            [
                QPointF(hx_c - 3.3, top_y),
                QPointF(hx_c + 3.3, top_y),
                QPointF(hx_c, top_y + 5.2),
            ]
        )
        painter.setPen(QPen(QColor(15, 17, 20, 220), 0.85))
        painter.setBrush(QColor(204, 114, 252, 245))
        painter.drawPolygon(tri)

    def _draw_shot_outcome_icon(
        self,
        painter: QPainter,
        sx: float,
        hit_y: float,
        kill_y: float,
        s_outcome: int,
        min_x: float,
        max_x: float,
    ):
        if s_outcome == 1:
            kx = max(min_x + 3.0, min(max_x - 3.0, sx))
            dr = 2.3
            diamond = QPolygonF(
                [
                    QPointF(kx, hit_y - dr),
                    QPointF(kx + dr, hit_y),
                    QPointF(kx, hit_y + dr),
                    QPointF(kx - dr, hit_y),
                ]
            )
            painter.setPen(QPen(QColor(15, 17, 20, 225), 0.95))
            painter.setBrush(QColor(242, 246, 252, 255))
            painter.drawPolygon(diamond)
        elif s_outcome >= 2:
            kx = max(min_x + 3.6, min(max_x - 3.6, sx))
            self._draw_kill_skull(painter, kx, kill_y)

    @staticmethod
    def _shot_color(s_acc: int, s_air: int, ratio: float, alpha: int) -> QColor:
        """Красный: выстрел на ходу или в воздухе; оранжевый: стоял, но разброс большой (отдача прошлого выстрела); зелёный: точный."""
        if s_air or s_acc < 100:
            return QColor(230, 96, 98, alpha)
        if ratio > SPREAD_CLEAN_RATIO:
            return QColor(*SHOT_SPREAD_RGB, alpha)
        return QColor(110, 210, 160, alpha)

    @staticmethod
    def _draw_shot_dot(painter: QPainter, center: QPointF, col: QColor, ratio: float):
        """Кольцо постоянного размера, заливка внутри растёт с разбросом: точка в центре - разброс как стоя,
        полный круг - в SPREAD_FULL_RATIO раз больше. Без данных о разбросе точка сплошная, как раньше."""
        ring = 3.4
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(14, 16, 19, 235), 2.6))
        painter.drawEllipse(center, ring, ring)
        painter.setPen(QPen(col, 1.2))
        painter.drawEllipse(center, ring, ring)
        frac = 1.0 if ratio <= 0 else max(0.0, min(1.0, math.log(max(1.0, ratio)) / math.log(SPREAD_FULL_RATIO)))
        fill_r = 1.1 + (ring - 1.1) * frac
        painter.setPen(Qt.NoPen)
        painter.setBrush(col)
        painter.drawEllipse(center, fill_r, fill_r)

    @staticmethod
    def _move_key_bands(mask: int) -> list[tuple[int, int, int]]:
        """Цвета полос под зажатые клавиши движения: сверху W/S, снизу A/D; обе клавиши пары сразу красным."""
        bands = []
        for first, second in ((KEY_W, KEY_S), (KEY_A, KEY_D)):
            held = mask & (first | second)
            if held == first | second:
                bands.append(MOVE_CONFLICT_RGB)
            elif held:
                bands.append(MOVE_KEY_RGB[held])
        return bands

    def _paint_key_spans(self, painter: QPainter, rect: QRectF, alpha: int):
        for u0, u1, mask in self.spans:
            bands = self._move_key_bands(mask)
            if not bands:
                continue
            sx = rect.x() + u0 * rect.width()
            sw = max(1.0, (u1 - u0) * rect.width())
            band_h = rect.height() / len(bands)
            for i, rgb in enumerate(bands):
                painter.fillRect(QRectF(sx, rect.y() + i * band_h, sw, band_h), QColor(*rgb, alpha))

    @staticmethod
    def _vel_seg_color(spd: float, max_spd: int, is_air: bool) -> QColor:
        if is_air:
            return QColor(224, 96, 98, 245)
        if spd <= max_spd * ACCURATE_SPEED_RATIO:
            return QColor(102, 212, 158, 245)
        if spd >= max_spd * 0.85:
            return QColor(232, 122, 96, 245)
        return QColor(235, 186, 86, 245)

    def _paint_gauge_body(self, painter: QPainter, w_log: float, thresh_spd: float):
        inner_w = max(80.0, w_log - 16.0)
        bar_x, bar_y, bar_w, bar_h = 8.0, 26.0, inner_w, 4.0
        painter.setBrush(QColor(42, 46, 53, 200))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, bar_h), 2.0, 2.0)

        frac = min(1.0, max(0.0, self.display_speed / STRAFE_SPEED_TOP))
        if frac > 0.005:
            if self.is_airborne:
                bar_col = QColor(194, 82, 84, 215)
            elif self.display_speed <= thresh_spd:
                bar_col = QColor(95, 179, 139, 230)
            else:
                bar_col = QColor(72, 123, 176, 235)
            painter.setBrush(bar_col)
            painter.drawRoundedRect(QRectF(bar_x, bar_y, max(2.0, bar_w * frac), bar_h), 2.0, 2.0)

        ceil_x = bar_x + bar_w * self.weapon_max_speed / STRAFE_SPEED_TOP
        painter.setPen(QPen(QColor(154, 164, 178, 120), 1.0))
        painter.drawLine(QPointF(ceil_x, bar_y), QPointF(ceil_x, bar_y + bar_h))

        thresh_x = bar_x + bar_w * thresh_spd / STRAFE_SPEED_TOP
        painter.setPen(QPen(QColor(224, 230, 238, 210), 1.2))
        painter.drawLine(QPointF(thresh_x, bar_y - 1.5), QPointF(thresh_x, bar_y + bar_h + 1.5))

        tl_x, tl_y, tl_w, tl_h = 8.0, 42.0, inner_w, 14.0
        tl_rect = QRectF(tl_x, tl_y, tl_w, tl_h)
        painter.setBrush(QColor(26, 29, 34, 210))
        painter.setPen(QPen(QColor(46, 51, 60, 180), 1.0))
        painter.drawRoundedRect(tl_rect, 2.0, 2.0)

        if self.spans:
            painter.save()
            clip_tl = QPainterPath()
            clip_tl.addRoundedRect(tl_rect, 2.0, 2.0)
            painter.setClipPath(clip_tl)
            self._paint_key_spans(painter, tl_rect, 228)
            painter.restore()

        for u_h in self.recent_hits:
            hx = tl_x + max(0.0, min(1.0, u_h)) * tl_w
            painter.setPen(QPen(QColor(15, 17, 20, 150), 2.0))
            painter.drawLine(QPointF(hx, tl_y + 0.5), QPointF(hx, tl_y + tl_h - 0.5))
            hit_pen = QPen(QColor(214, 132, 255, 235), 1.2)
            hit_pen.setDashPattern([2.0, 2.0])
            painter.setPen(hit_pen)
            painter.drawLine(QPointF(hx, tl_y + 0.5), QPointF(hx, tl_y + tl_h - 0.5))
            self._draw_tagged_triangle(painter, hx, tl_y + tl_h + 2.0, tl_x + 3.5, tl_x + tl_w - 3.5)

        for u_s, _, _, s_acc, s_air, s_outcome, s_ratio in sorted(self.recent_shots, key=lambda sh: sh[5]):
            sx = tl_x + max(0.0, min(1.0, u_s)) * tl_w
            s_col = self._shot_color(s_acc, s_air, s_ratio, 245)
            painter.setPen(QPen(s_col, 1.8))
            painter.drawLine(QPointF(sx, tl_y - 1.5), QPointF(sx, tl_y + tl_h + 1.5))
            if s_outcome > 0:
                self._draw_shot_outcome_icon(painter, sx, tl_y - 5.2, tl_y - 5.6, s_outcome, tl_x, tl_x + tl_w)

    @staticmethod
    def _time_scale_steps(px_per_ms: float) -> tuple[int, int]:
        """Шаг засечек и шаг подписей в мс: засечки не сливаются, числа не налезают друг на друга."""
        tick = next((v for v in (10, 20, 50, 100, 200, 500) if v * px_per_ms >= 5.0), 1000)
        label = next((v for v in (100, 200, 500, 1000, 2000) if v * px_per_ms >= 34.0), 5000)
        return tick, label

    def _paint_time_scale(self, painter: QPainter, rect: QRectF, s: float):
        """Линейка под графиком: сколько мс назад, справа 0. По ней видны промежутки между выстрелами."""
        win = self.overlay._strafe_window_ticks()
        px_per_ms = rect.width() * self.overlay.tickrate / 1000.0 / win
        tick, label = self._time_scale_steps(px_per_ms)
        painter.setPen(QPen(QColor(120, 131, 146, 150), 0.8))
        painter.drawLine(QPointF(rect.left(), rect.top()), QPointF(rect.right(), rect.top()))
        for i in range(int(rect.width() / (tick * px_per_ms) + 0.001) + 1):
            ms = i * tick
            x = max(rect.left() + 0.6, min(rect.right() - 0.6, rect.right() - ms * px_per_ms))
            major = ms % label == 0
            painter.setPen(QPen(QColor(172, 183, 198, 230 if major else 150), 1.1 if major else 0.8))
            painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.top() + (4.0 if major else 3.0 if ms % 100 == 0 else 2.0)))
            if major and ms:
                box = QRectF(max(rect.left() + 2.0, x - 16.0), rect.top() + 4.0, 32.0, rect.height() - 4.0)
                align = Qt.AlignCenter if box.left() == x - 16.0 else Qt.AlignLeft | Qt.AlignVCenter
                self._draw_hud_text(painter, box, align, str(ms), 7.0, QFont.Normal, QColor(168, 178, 192, 225), s)
        unit = QRectF(rect.right() - 32.0, rect.top() + 4.0, 30.0, rect.height() - 4.0)
        self._draw_hud_text(painter, unit, Qt.AlignRight | Qt.AlignVCenter, tr("0 ms"), 7.0, QFont.Normal, QColor(168, 178, 192, 225), s)

    def _paint_graph_body(self, painter: QPainter, s: float, w_log: float, thresh_spd: float):
        g_x, g_y, g_w, g_h = 8.0, 34.0, max(80.0, w_log - 16.0), 74.0
        g_rect = QRectF(g_x, g_y, g_w, g_h)
        scale_y = g_y + g_h - self.TIME_SCALE_H
        line_bot = scale_y + 4.0
        plot_top = g_y + 3.0
        plot_bot = scale_y - 2.0
        plot_h = plot_bot - plot_top

        def spd_to_y(v: float) -> float:
            return plot_bot - (min(STRAFE_SPEED_TOP, max(0.0, v)) / STRAFE_SPEED_TOP) * plot_h

        painter.setBrush(QColor(17, 19, 23, 225))
        painter.setPen(QPen(QColor(46, 51, 60, 190), 1.0))
        painter.drawRoundedRect(g_rect, 2.5, 2.5)

        painter.save()
        clip_g = QPainterPath()
        clip_g.addRoundedRect(g_rect, 2.5, 2.5)
        painter.setClipPath(clip_g)

        if self.spans:
            self._paint_key_spans(painter, QRectF(g_x, g_y, g_w, scale_y - g_y), 46)
        self._paint_time_scale(painter, QRectF(g_x, scale_y, g_w, self.TIME_SCALE_H), s)

        alive_samples = [smp for smp in self.vel_samples if smp[4]]
        th_pts: list[QPointF] = []
        if alive_samples:
            first_y = spd_to_y(alive_samples[0][2] * ACCURATE_SPEED_RATIO)
            if alive_samples[0][0] > 0.0:
                th_pts.append(QPointF(g_x, first_y))
            for u_v, _, m_v, _, _ in alive_samples:
                th_pts.append(QPointF(g_x + max(0.0, min(1.0, u_v)) * g_w, spd_to_y(m_v * ACCURATE_SPEED_RATIO)))
            last_y = spd_to_y(alive_samples[-1][2] * ACCURATE_SPEED_RATIO)
            if alive_samples[-1][0] < 1.0:
                th_pts.append(QPointF(g_x + g_w, last_y))
        else:
            flat_y = spd_to_y(thresh_spd)
            th_pts = [QPointF(g_x, flat_y), QPointF(g_x + g_w, flat_y)]

        zone_poly = QPolygonF(th_pts + [QPointF(g_x + g_w, plot_bot), QPointF(g_x, plot_bot)])
        min_th_y = min(pt.y() for pt in th_pts)
        zone_grad = QLinearGradient(0.0, min_th_y, 0.0, plot_bot)
        zone_grad.setColorAt(0.0, QColor(95, 179, 139, 58))
        zone_grad.setColorAt(1.0, QColor(95, 179, 139, 16))
        painter.setPen(Qt.NoPen)
        painter.setBrush(zone_grad)
        painter.drawPolygon(zone_poly)

        th_pen = QPen(QColor(156, 224, 188, 180), 1.0)
        th_pen.setDashPattern([3.0, 3.0])
        painter.setPen(th_pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawPolyline(QPolygonF(th_pts))

        ceil_y = spd_to_y(float(self.weapon_max_speed))
        painter.setPen(QPen(QColor(154, 164, 178, 80), 0.8))
        painter.drawLine(QPointF(g_x, ceil_y), QPointF(g_x + g_w, ceil_y))

        if not self.overlay.calib_mode:
            marks = ((thresh_spd, th_pts[-1].y(), QColor(148, 216, 180, 175)), (self.weapon_max_speed, ceil_y, QColor(172, 183, 198, 150)))
            for mark_spd, mark_y, color in marks:
                box = QRectF(g_x + g_w - 30.0, mark_y - 10.5, 27.0, 10.0)
                self._draw_hud_text(painter, box, Qt.AlignRight | Qt.AlignBottom, str(round(mark_spd)), 7.5, QFont.Normal, color, s)

        for u_h in self.recent_hits:
            hx = g_x + max(0.0, min(1.0, u_h)) * g_w
            painter.setPen(QPen(QColor(15, 17, 20, 145), 2.0))
            painter.drawLine(QPointF(hx, g_y + 0.5), QPointF(hx, line_bot))
            hit_pen = QPen(QColor(214, 132, 255, 215), 1.2)
            hit_pen.setDashPattern([2.0, 2.0])
            painter.setPen(hit_pen)
            painter.drawLine(QPointF(hx, g_y + 0.5), QPointF(hx, line_bot))

        chains: list[list[QPointF]] = []
        runs: list[tuple[QColor, list[QPointF]]] = []

        def add_segment(p0: QPointF, p1: QPointF, color: QColor):
            fresh = not chains or chains[-1][-1] != p0
            if fresh:
                chains.append([p0])
            if fresh or runs[-1][0] != color:
                runs.append((color, [p0]))
            chains[-1].append(p1)
            runs[-1][1].append(p1)

        n_vel = len(self.vel_samples)
        for i in range(n_vel - 1):
            u0, s0, m0, air0, al0 = self.vel_samples[i]
            u1, s1, m1, air1, al1 = self.vel_samples[i + 1]
            if not al0 or not al1:
                continue
            du = u1 - u0
            if du <= 0.0 or du > 0.15:
                continue
            p0 = QPointF(g_x + max(0.0, min(1.0, u0)) * g_w, spd_to_y(s0))
            p1 = QPointF(g_x + max(0.0, min(1.0, u1)) * g_w, spd_to_y(s1))
            th0 = m0 * ACCURATE_SPEED_RATIO
            th1 = m1 * ACCURATE_SPEED_RATIO
            if not air0 and not air1 and (s0 <= th0) != (s1 <= th1):
                denom = (s1 - s0) - (th1 - th0)
                if abs(denom) > 1e-6:
                    t_c = max(0.0, min(1.0, (th0 - s0) / denom))
                    if 0.0 < t_c < 1.0:
                        sc = s0 + t_c * (s1 - s0)
                        pm = QPointF(p0.x() + t_c * (p1.x() - p0.x()), spd_to_y(sc))
                        add_segment(p0, pm, self._vel_seg_color(s0, m0, False))
                        add_segment(pm, p1, self._vel_seg_color(s1, m1, False))
                        continue
            add_segment(p0, p1, self._vel_seg_color(0.5 * (s0 + s1), m1, air0 or air1))

        painter.setPen(QPen(QColor(10, 12, 15, 165), 3.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for chain in chains:
            painter.drawPolyline(chain)
        for color, chain in runs:
            painter.setPen(QPen(color, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPolyline(chain)

        if self.vel_samples and self.vel_samples[-1][4] and self.vel_samples[-1][0] >= 0.95:
            lu, ls, lm, lair, _ = self.vel_samples[-1]
            lp = QPointF(g_x + max(0.0, min(1.0, lu)) * g_w, spd_to_y(ls))
            lcol = self._vel_seg_color(ls, lm, lair)
            painter.setPen(QPen(QColor(14, 16, 19, 230), 1.0))
            painter.setBrush(lcol)
            painter.drawEllipse(lp, 2.1, 2.1)

        for u_s, s_spd, _, s_acc, s_air, s_outcome, s_ratio in sorted(self.recent_shots, key=lambda sh: sh[5]):
            sx = g_x + max(0.0, min(1.0, u_s)) * g_w
            sy = spd_to_y(float(s_spd))
            s_col = self._shot_color(s_acc, s_air, s_ratio, 245)
            line_alpha = 190 if s_outcome > 0 else 130
            line_w = 1.35 if s_outcome > 0 else 1.15
            painter.setPen(QPen(QColor(s_col.red(), s_col.green(), s_col.blue(), line_alpha), line_w))
            painter.drawLine(QPointF(sx, g_y), QPointF(sx, line_bot))
            self._draw_shot_dot(painter, QPointF(sx, sy), s_col, s_ratio)

        painter.restore()

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(54, 60, 71, 200), 1.0))
        painter.drawRoundedRect(g_rect, 2.5, 2.5)

        for u_h in self.recent_hits:
            hx = g_x + max(0.0, min(1.0, u_h)) * g_w
            self._draw_tagged_triangle(painter, hx, g_y + g_h + 1.0, g_x + 3.5, g_x + g_w - 3.5)

        for u_s, _, _, _, _, s_outcome, _ in sorted(self.recent_shots, key=lambda sh: sh[5]):
            if s_outcome > 0:
                sx = g_x + max(0.0, min(1.0, u_s)) * g_w
                self._draw_shot_outcome_icon(painter, sx, g_y - 4.8, g_y - 5.2, s_outcome, g_x, g_x + g_w)

    def paintEvent(self, event):
        tab_held = bool(user32.GetAsyncKeyState(VK_TAB) & 0x8000)
        if tab_held and not self.overlay.calib_mode:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        w_log = self._logical_width()
        s = self.width() / max(1.0, w_log)
        painter.scale(s, s)

        hud_alpha = float(self.overlay.cfg.get("hud_alpha", 0.60))
        bg_alpha = max(30, min(240, int(round(255 * hud_alpha))))

        card_h = self._logical_height()
        card = QRectF(1.0, 1.0, w_log - 2.0, card_h - 2.0)
        painter.setBrush(QColor(21, 23, 26, bg_alpha))
        painter.setPen(QPen(QColor(54, 60, 71, min(230, bg_alpha + 45)), 1.0))
        painter.drawRoundedRect(card, 4.0, 4.0)

        thresh_spd = self.weapon_max_speed * ACCURATE_SPEED_RATIO

        speed_int = max(0, int(round(self.display_speed)))
        spd_col = QColor("#f0f4f8") if speed_int > 0 else QColor("#7c8490")

        for i, (label, key) in enumerate((("W", KEY_W), ("A", KEY_A), ("S", KEY_S), ("D", KEY_D))):
            lx = 8.0 + i * 21.0
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(*MOVE_KEY_RGB[key], 225))
            painter.drawRoundedRect(QRectF(lx, 12.0, 6.0, 6.0), 1.5, 1.5)
            self._draw_hud_text(painter, QRectF(lx + 8.0, 7.0, 12.0, 15.0), Qt.AlignLeft | Qt.AlignVCenter, label, 9.5, QFont.Normal, QColor("#9aa4b2"), s)

        if not self.overlay.calib_mode:
            _, is_firearm = get_weapon_max_speed(self.weapon_name)
            weapon_text = tr("Knife") if self.weapon_name.lower().startswith("knife") else self.weapon_name
            self._draw_hud_text(
                painter,
                QRectF(96.0, 7.0, max(40.0, w_log - 150.0), 16.0),
                Qt.AlignLeft | Qt.AlignVCenter,
                weapon_text,
                10.0,
                QFont.Normal,
                QColor("#c9d0da") if is_firearm else QColor("#7c8490"),
                s,
            )

        self._draw_hud_text(
            painter, QRectF(w_log - 52.0, 5.0, 44.0, 19.0), Qt.AlignRight | Qt.AlignVCenter,
            str(speed_int), 15.0, QFont.DemiBold, spd_col, s,
        )

        if self._is_graph_style():
            self._paint_graph_body(painter, s, w_log, thresh_spd)
        else:
            self._paint_gauge_body(painter, w_log, thresh_spd)

        if self.overlay.calib_mode:
            pill_y = (card_h - 18.0) * 0.36
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(138, 178, 224, 190))
            painter.drawRoundedRect(QRectF(1.8, pill_y, 2.4, 16.0), 1.2, 1.2)
            painter.drawRoundedRect(QRectF(w_log - 4.2, pill_y, 2.4, 16.0), 1.2, 1.2)

        self._draw_calib_chrome(
            painter,
            s,
            title_rect=QRectF(max(0.0, (w_log - 96.0) * 0.5), 2.0, 96.0, 12.0),
            title_align=Qt.AlignHCenter | Qt.AlignTop,
        )


class UtilityHitOverlay(_DraggableHudOverlay):
    BASE_W = 192
    BASE_H = 138
    REL_X_KEY = "flash_rel_x"
    REL_Y_KEY = "flash_rel_y"
    SCALE_KEY = "flash_scale"
    ENABLED_KEY = "flash_enabled"
    HUD_TITLE = "Utility Hit"

    def __init__(self, overlay: "TruePovOverlay"):
        super().__init__(overlay)
        self.active_hits: list[tuple[str, int, int, float, float, float, int, bool]] = []

    def _draw_flash_icon(self, painter: QPainter, cx: float, cy: float, alpha: int):
        star = QPolygonF(
            [
                QPointF(cx, cy - 5.4),
                QPointF(cx + 1.5, cy - 1.5),
                QPointF(cx + 5.4, cy),
                QPointF(cx + 1.5, cy + 1.5),
                QPointF(cx, cy + 5.4),
                QPointF(cx - 1.5, cy + 1.5),
                QPointF(cx - 5.4, cy),
                QPointF(cx - 1.5, cy - 1.5),
            ]
        )
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(229, 201, 122, alpha))
        painter.drawPolygon(star)
        painter.setBrush(QColor(255, 244, 198, alpha))
        painter.drawEllipse(QPointF(cx, cy), 1.4, 1.4)

    def _draw_he_icon(self, painter: QPainter, cx: float, cy: float, alpha: int):
        pts: list[QPointF] = []
        for i in range(16):
            ang = -math.pi * 0.5 + i * (math.pi / 8.0)
            r = 5.4 if (i % 2 == 0) else 2.5
            pts.append(QPointF(cx + r * math.cos(ang), cy + r * math.sin(ang)))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(235, 92, 86, alpha))
        painter.drawPolygon(QPolygonF(pts))
        painter.setBrush(QColor(255, 204, 174, alpha))
        painter.drawEllipse(QPointF(cx, cy), 1.6, 1.6)

    def _draw_fire_icon(self, painter: QPainter, cx: float, cy: float, alpha: int):
        outer = QPainterPath()
        outer.moveTo(cx + 0.3, cy - 6.0)
        outer.cubicTo(cx + 4.8, cy - 1.8, cx + 5.4, cy + 2.6, cx + 3.2, cy + 4.7)
        outer.cubicTo(cx + 1.6, cy + 6.0, cx - 1.6, cy + 6.0, cx - 3.2, cy + 4.7)
        outer.cubicTo(cx - 5.3, cy + 2.5, cx - 4.3, cy - 1.4, cx - 1.2, cy - 3.6)
        outer.cubicTo(cx - 0.8, cy - 2.0, cx - 0.3, cy - 1.5, cx + 0.2, cy - 2.6)
        outer.cubicTo(cx + 0.4, cy - 3.8, cx + 0.2, cy - 5.0, cx + 0.3, cy - 6.0)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(240, 152, 62, alpha))
        painter.drawPath(outer)

        inner = QPainterPath()
        inner.moveTo(cx + 0.1, cy - 1.4)
        inner.cubicTo(cx + 2.2, cy + 0.6, cx + 2.4, cy + 3.2, cx + 1.1, cy + 4.3)
        inner.cubicTo(cx + 0.4, cy + 4.9, cx - 0.4, cy + 4.9, cx - 1.1, cy + 4.3)
        inner.cubicTo(cx - 2.4, cy + 3.2, cx - 2.1, cy + 0.6, cx + 0.1, cy - 1.4)
        painter.setBrush(QColor(255, 224, 130, alpha))
        painter.drawPath(inner)

    def _draw_mini_skull(self, painter: QPainter, cx: float, cy: float, alpha: int):
        cranium = QPainterPath()
        cranium.addEllipse(QRectF(cx - 3.2, cy - 3.5, 6.4, 4.9))
        jaw = QPainterPath()
        jaw.addRoundedRect(QRectF(cx - 1.7, cy + 0.5, 3.4, 2.5), 0.8, 0.8)
        skull = cranium.united(jaw)
        painter.setPen(QPen(QColor(14, 16, 19, max(20, int(round(alpha * 0.92)))), 1.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.setBrush(QColor(238, 78, 84, alpha))
        painter.drawPath(skull)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(18, 20, 24, max(20, int(round(alpha * 0.96)))))
        painter.drawEllipse(QPointF(cx - 1.15, cy - 0.95), 0.85, 0.85)
        painter.drawEllipse(QPointF(cx + 1.15, cy - 0.95), 0.85, 0.85)

    def _draw_utility_card(
        self,
        painter: QPainter,
        s: float,
        cy: float,
        card_h: float,
        info: tuple[str, int, int, float, float, float, int, bool],
    ):
        kind, _, count, primary_val, bar_frac, fade_alpha, kills, is_burning = info
        if fade_alpha <= 0.01:
            return

        hud_alpha = float(self.overlay.cfg.get("hud_alpha", 0.60))
        bg_alpha = max(15, min(240, int(round(255 * hud_alpha * fade_alpha))))
        bd_alpha = max(15, min(230, int(round((bg_alpha + 45) * fade_alpha))))
        fg_a = max(20, min(255, int(round(255 * fade_alpha))))

        card = QRectF(1.0, cy, self.BASE_W - 2.0, card_h)
        painter.setBrush(QColor(21, 23, 26, bg_alpha))
        if kind == "fire" and is_burning:
            bd_col = QColor(186, 108, 44, bd_alpha)
        else:
            bd_col = QColor(54, 60, 71, bd_alpha)
        painter.setPen(QPen(bd_col, 1.0))
        painter.drawRoundedRect(card, 4.0, 4.0)

        icon_cx, icon_cy = 14.0, cy + 15.0
        if kind == "flash":
            self._draw_flash_icon(painter, icon_cx, icon_cy, fg_a)
            title = "Flash Hit"
            val_str = f"{primary_val:.1f}s"
        elif kind == "he":
            self._draw_he_icon(painter, icon_cx, icon_cy, fg_a)
            title = "HE Hit"
            val_str = f"-{int(round(primary_val))}"
        else:
            self._draw_fire_icon(painter, icon_cx, icon_cy, fg_a)
            title = "Fire Hit"
            val_str = f"-{int(round(primary_val))}"

        self._draw_hud_text(painter, QRectF(24.0, cy + 5.5, 58.0, 18.0), Qt.AlignLeft | Qt.AlignVCenter, tr(title), 11.0, QFont.DemiBold, QColor(240, 244, 248, fg_a), s)
        self._draw_hud_text(painter, QRectF(82.0, cy + 6.5, 28.0, 16.0), Qt.AlignLeft | Qt.AlignVCenter, f"×{count}", 10.0, QFont.DemiBold, QColor(184, 198, 216, fg_a), s)

        val_right = self.BASE_W - 9.0
        self._draw_hud_text(painter, QRectF(110.0, cy + 5.5, val_right - 110.0, 18.0), Qt.AlignRight | Qt.AlignVCenter, val_str, 11.0, QFont.DemiBold, QColor(244, 247, 250, fg_a), s)

        if kills > 0:
            vf = QFont()
            vf.setFamilies(HUD_FONT_FAMILIES)
            vf.setWeight(QFont.DemiBold)
            vf.setPixelSize(max(7, int(round(11.0 * s))))
            val_w = QFontMetricsF(vf).horizontalAdvance(val_str) / max(0.01, s)
            kill_anchor_x = val_right - val_w - 5.0
            if kills > 1:
                kf = QFont()
                kf.setFamilies(HUD_FONT_FAMILIES)
                kf.setWeight(QFont.DemiBold)
                kf.setPixelSize(max(7, int(round(9.5 * s))))
                k_txt = f"×{kills}"
                kw = QFontMetricsF(kf).horizontalAdvance(k_txt) / max(0.01, s)
                self._draw_hud_text(
                    painter,
                    QRectF(kill_anchor_x - kw - 2.0, cy + 6.5, kw + 2.0, 16.0),
                    Qt.AlignRight | Qt.AlignVCenter,
                    k_txt,
                    9.5,
                    QFont.DemiBold,
                    QColor(238, 108, 112, fg_a),
                    s,
                )
                kill_anchor_x -= kw + 3.0
            self._draw_mini_skull(painter, kill_anchor_x - 3.5, cy + 14.5, fg_a)

        bar_x, bar_y, bar_w, bar_h = 9.0, cy + 28.5, self.BASE_W - 18.0, 3.5
        painter.setBrush(QColor(42, 46, 53, max(15, int(round(200 * fade_alpha)))))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, bar_h), 1.5, 1.5)

        frac = max(0.0, min(1.0, bar_frac))
        if frac > 0.005:
            fill_w = max(2.0, bar_w * frac)
            if kind == "flash":
                painter.setBrush(QColor(224, 197, 120, max(20, int(round(230 * fade_alpha)))))
            elif kind == "he":
                painter.setBrush(QColor(232, 88, 82, max(20, int(round(230 * fade_alpha)))))
            elif is_burning:
                pulse = (
                    0.84 + 0.16 * abs(math.sin(time.perf_counter() * 7.5))
                    if (self.overlay._is_playing and not self.overlay.calib_mode)
                    else 1.0
                )
                bar_a = max(20, min(255, int(round(240 * fade_alpha * pulse))))
                grad = QLinearGradient(bar_x, 0.0, bar_x + fill_w, 0.0)
                grad.setColorAt(0.0, QColor(232, 108, 46, bar_a))
                grad.setColorAt(1.0, QColor(250, 196, 78, bar_a))
                painter.setBrush(grad)
            else:
                painter.setBrush(QColor(236, 146, 58, max(20, int(round(230 * fade_alpha)))))
            painter.drawRoundedRect(QRectF(bar_x, bar_y, fill_w, bar_h), 1.5, 1.5)

    def paintEvent(self, event):
        tab_held = bool(user32.GetAsyncKeyState(VK_TAB) & 0x8000)
        if tab_held and not self.overlay.calib_mode:
            return

        cards = self.active_hits
        if not cards:
            if not self.overlay.calib_mode:
                return
            cards = [
                ("flash", 0, 2, 1.9, 0.68, 1.0, 0, False),
                ("he", 1, 2, 118.0, 0.78, 1.0, 1, False),
                ("fire", 2, 2, 64.0, 1.0, 1.0, 0, True),
            ]

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        s = max(0.01, self.width() / float(self.BASE_W))
        painter.scale(s, s)

        card_h = 38.0
        card_gap = 4.0
        top_y = 14.0
        for idx, card_info in enumerate(cards[:3]):
            cy = top_y + idx * (card_h + card_gap)
            self._draw_utility_card(painter, s, cy, card_h, card_info)

        self._draw_calib_chrome(
            painter,
            s,
            title_rect=QRectF(6.0, 2.0, 110.0, 12.0),
            title_align=Qt.AlignLeft | Qt.AlignTop,
        )


class NextRoundOverlay(_DraggableHudOverlay):
    BASE_W = 184
    BASE_H = 40
    REL_X_KEY = "next_round_rel_x"
    REL_Y_KEY = "next_round_rel_y"
    SCALE_KEY = "next_round_scale"
    ENABLED_KEY = "next_round_enabled"
    HUD_TITLE = ""

    def __init__(self, overlay: "TruePovOverlay"):
        self.active_skip: tuple[int, int, float, float, float] | None = None
        self._hovered: bool = False
        super().__init__(overlay)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)

    def sync_calib_mode(self, calib: bool):
        self.setWindowFlag(Qt.WindowTransparentForInput, False)
        if not self.is_enabled():
            self.hide()
            return
        if calib:
            self.update_placement(find_cs2_client_rect())
            self.show()
            _apply_win32_overlay_styles(int(self.winId()), click_through=False, no_activate=False)
            self.update()
        elif self.active_skip is not None:
            self.show()
            _apply_win32_overlay_styles(int(self.winId()), click_through=False, no_activate=True)
            self.update()
        else:
            self.hide()

    def enterEvent(self, event):
        self._hovered = True
        if not self.overlay.calib_mode:
            self.setCursor(Qt.PointingHandCursor)
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if self.overlay.calib_mode:
            super().mousePressEvent(event)
        elif event.button() == Qt.LeftButton:
            self.overlay.skip_death_wait_now()

    def mouseMoveEvent(self, event):
        if self.overlay.calib_mode:
            super().mouseMoveEvent(event)
        else:
            self.setCursor(Qt.PointingHandCursor)

    def nativeEvent(self, eventType, message):
        if not self.overlay.calib_mode and eventType in (b"windows_generic_MSG", "windows_generic_MSG"):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_MOUSEACTIVATE:
                return (True, MA_NOACTIVATE)
        return super().nativeEvent(eventType, message)

    def paintEvent(self, event):
        tab_held = bool(user32.GetAsyncKeyState(VK_TAB) & 0x8000)
        if tab_held and not self.overlay.calib_mode:
            return

        info = self.active_skip
        if info is None:
            if not self.overlay.calib_mode:
                return
            info = (1, 0, 0.38, 1.9, 3.0)

        _, _, progress, rem_sec, _ = info

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        s = self.width() / float(self.BASE_W)
        painter.scale(s, s)

        hud_alpha = float(self.overlay.cfg.get("hud_alpha", 0.60))
        bg_alpha = max(30, min(240, int(round(255 * hud_alpha))))
        bd_alpha = min(230, bg_alpha + 45)
        hovered = self._hovered and not self.overlay.calib_mode

        card = QRectF(1.0, 1.0, self.BASE_W - 2.0, self.BASE_H - 2.0)

        painter.save()
        clip_card = QPainterPath()
        clip_card.addRoundedRect(card, 4.0, 4.0)
        painter.setClipPath(clip_card)

        unfilled_col = (
            QColor(30, 34, 41, min(245, bg_alpha + 24))
            if hovered
            else QColor(21, 23, 26, bg_alpha)
        )
        painter.fillRect(card, unfilled_col)

        fill_w = card.width() * max(0.0, min(1.0, progress))
        if fill_w > 0.5:
            fill_col = (
                QColor(68, 114, 164, min(240, bg_alpha + 62))
                if hovered
                else QColor(54, 96, 142, min(230, bg_alpha + 52))
            )
            painter.fillRect(
                QRectF(card.x(), card.y(), fill_w, card.height()),
                fill_col,
            )
            if 1.0 < fill_w < card.width() - 1.0:
                ex = card.x() + fill_w
                painter.setPen(QPen(QColor(138, 184, 232, 185), 1.2))
                painter.drawLine(QPointF(ex, card.y()), QPointF(ex, card.y() + card.height()))
        painter.restore()

        painter.setBrush(Qt.NoBrush)
        painter.setPen(
            QPen(QColor(72, 123, 176, 225) if hovered else QColor(54, 60, 71, bd_alpha), 1.0)
        )
        painter.drawRoundedRect(card, 4.0, 4.0)

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(240, 244, 248, 245))
        painter.drawPolygon(
            QPolygonF(
                [
                    QPointF(12.0, 15.2),
                    QPointF(20.5, 20.0),
                    QPointF(12.0, 24.8),
                ]
            )
        )
        self._draw_hud_text(
            painter,
            QRectF(28.0, 1.0, 100.0, 38.0),
            Qt.AlignLeft | Qt.AlignVCenter,
            tr("Next Round"),
            11.5,
            QFont.DemiBold,
            QColor(240, 244, 248, 248),
            s,
        )
        self._draw_hud_text(
            painter,
            QRectF(130.0, 1.0, 44.0, 38.0),
            Qt.AlignRight | Qt.AlignVCenter,
            f"{max(0.0, rem_sec):.1f}s",
            11.0,
            QFont.DemiBold,
            QColor(184, 198, 216, 240),
            s,
        )

        self._draw_calib_chrome(painter, s)


class VoiceOverlay(_DraggableHudOverlay):
    BASE_W = 340
    BASE_H = 132
    REL_X_KEY = "voice_rel_x"
    REL_Y_KEY = "voice_rel_y"
    SCALE_KEY = "voice_scale"
    ENABLED_KEY = "voice_hud_enabled"
    HUD_TITLE = "Voice"

    def __init__(self, overlay: "TruePovOverlay"):
        self.active_speakers: list[tuple[int, str, int, QColor, bool, bool, float, bool, float, str]] = []
        super().__init__(overlay)

    def is_enabled(self) -> bool:
        return bool(self.overlay.cfg.get("voice_hud_enabled", True)) and str(self.overlay.cfg.get("voice_mode", "team")) != "off"

    def _logical_height(self) -> float:
        if self.overlay.calib_mode:
            return float(self.BASE_H)
        rows = min(VOICE_MAX_ROWS, len(self.active_speakers))
        return max(float(self.BASE_H), rows * 24.0 + 12.0)

    def apply_scale(self):
        s = self._scale()
        w = max(80, int(round(self.BASE_W * s)))
        h = max(40, int(round(self._logical_height() * s)))
        if self.width() != w or self.height() != h:
            self.resize(w, h)

    def update_placement(self, cs_rect: tuple[int, int, int, int, bool] | None = None):
        cx, cy, cw, ch = cs_rect[:4] if cs_rect else self._ref_rect()
        s = self._scale()
        base_h = max(40, int(round(self.BASE_H * s)))
        self.apply_scale()
        px = int(round(cx + cw * float(self.overlay.cfg[self.REL_X_KEY])))
        base_py = int(round(cy + ch * float(self.overlay.cfg[self.REL_Y_KEY])))
        py = max(cy, base_py - max(0, self.height() - base_h))
        if self.x() != px or self.y() != py:
            self.move(px, py)

    def _draw_speaker_icon(
        self,
        painter: QPainter,
        x: float,
        y: float,
        size: float,
        color: QColor,
        alpha: float,
        wave_pulse: float = 1.0,
    ):
        u = size / 16.0
        cone = QPolygonF(
            [
                QPointF(x + 1.0 * u, y + 5.4 * u),
                QPointF(x + 4.6 * u, y + 5.4 * u),
                QPointF(x + 8.8 * u, y + 2.0 * u),
                QPointF(x + 8.8 * u, y + 14.0 * u),
                QPointF(x + 4.6 * u, y + 10.6 * u),
                QPointF(x + 1.0 * u, y + 10.6 * u),
            ]
        )
        inner_rect = QRectF(x + 7.2 * u, y + 4.4 * u, 5.2 * u, 7.2 * u)
        outer_rect = QRectF(x + 8.6 * u, y + 2.0 * u, 7.4 * u, 12.0 * u)

        sh_col = QColor(0, 0, 0, max(10, int(195 * alpha)))
        painter.save()
        painter.translate(1.1, 1.1)
        painter.setBrush(sh_col)
        painter.setPen(Qt.NoPen)
        painter.drawPolygon(cone)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(sh_col, 1.5 * u, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(inner_rect, -46 * 16, 92 * 16)
        painter.drawArc(outer_rect, -48 * 16, 96 * 16)
        painter.restore()

        fg_col = QColor(color.red(), color.green(), color.blue(), max(15, int(248 * alpha)))
        outer_col = QColor(color.red(), color.green(), color.blue(), max(15, int(248 * alpha * wave_pulse)))
        painter.setBrush(fg_col)
        painter.setPen(Qt.NoPen)
        painter.drawPolygon(cone)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(fg_col, 1.5 * u, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(inner_rect, -46 * 16, 92 * 16)
        painter.setPen(QPen(outer_col, 1.5 * u, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(outer_rect, -48 * 16, 96 * 16)

    def _draw_alive_avatar(
        self,
        painter: QPainter,
        x: float,
        y: float,
        size: float,
        alpha: float,
        highlighted: bool = False,
    ):
        box = QRectF(x, y, size, size)
        painter.save()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, max(10, int(170 * alpha))))
        painter.drawRect(box.translated(1.0, 1.0))

        painter.setBrush(QColor(38, 45, 54, max(20, int(235 * alpha))) if highlighted else QColor(34, 40, 48, max(20, int(225 * alpha))))
        border_pen = (
            QPen(QColor(240, 245, 252, max(25, int(235 * alpha))), 1.1)
            if highlighted
            else QPen(QColor(82, 92, 106, max(20, int(190 * alpha))), 0.9)
        )
        painter.setPen(border_pen)
        painter.drawRect(box)

        clip = QPainterPath()
        clip.addRect(QRectF(x + 0.5, y + 0.5, size - 1.0, size - 1.0))
        painter.setClipPath(clip)
        sil_col = (
            QColor(214, 222, 232, max(20, int(245 * alpha)))
            if highlighted
            else QColor(186, 196, 208, max(20, int(235 * alpha)))
        )
        painter.setBrush(sil_col)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(x + size * 0.50, y + size * 0.35), size * 0.19, size * 0.19)
        painter.drawEllipse(QPointF(x + size * 0.50, y + size * 0.95), size * 0.36, size * 0.34)
        painter.restore()

    def _draw_dead_skull(self, painter: QPainter, x: float, y: float, size: float, alpha: float):
        cx = x + size * 0.50
        cranium_cy = y + size * 0.42
        jaw_rect = QRectF(x + size * 0.30, y + size * 0.60, size * 0.40, size * 0.24)
        jaw_r = size * 0.07

        sh_col = QColor(0, 0, 0, max(10, int(195 * alpha)))
        painter.save()
        painter.translate(1.0, 1.0)
        painter.setBrush(sh_col)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, cranium_cy), size * 0.35, size * 0.30)
        painter.drawRoundedRect(jaw_rect, jaw_r, jaw_r)
        painter.restore()

        fg_col = QColor(250, 250, 252, max(20, int(248 * alpha)))
        painter.setBrush(fg_col)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, cranium_cy), size * 0.35, size * 0.30)
        painter.drawRoundedRect(jaw_rect, jaw_r, jaw_r)

        feat_col = QColor(24, 26, 30, max(20, int(240 * alpha)))
        painter.setBrush(feat_col)
        eye_r = size * 0.085
        eye_y = y + size * 0.44
        painter.drawEllipse(QPointF(cx - size * 0.14, eye_y), eye_r, eye_r)
        painter.drawEllipse(QPointF(cx + size * 0.14, eye_y), eye_r, eye_r)

        nose = QPolygonF(
            [
                QPointF(cx, y + size * 0.52),
                QPointF(cx - size * 0.055, y + size * 0.61),
                QPointF(cx + size * 0.055, y + size * 0.61),
            ]
        )
        painter.drawPolygon(nose)

        painter.setPen(QPen(feat_col, max(0.8, size * 0.055), Qt.SolidLine, Qt.FlatCap))
        for tx in (cx - size * 0.09, cx + size * 0.09):
            painter.drawLine(QPointF(tx, y + size * 0.72), QPointF(tx, y + size * 0.83))

    def paintEvent(self, event):
        tab_held = bool(user32.GetAsyncKeyState(VK_TAB) & 0x8000)
        if tab_held and not self.overlay.calib_mode:
            return

        speakers = self.active_speakers
        if not speakers:
            if not self.overlay.calib_mode:
                return
            speakers = [
                (0, tr("You"), 3, VOICE_PLAYER_COLORS["blue"], True, True, 1.0, False, 0.0, "Long A"),
                (1, tr("Teammate"), 3, VOICE_PLAYER_COLORS["purple"], False, False, 1.0, False, 0.0, ""),
            ]
            if (
                bool(self.overlay.cfg.get("voice_enemy_reaction", False))
                and str(self.overlay.cfg.get("voice_mode", "team")) == "team"
            ):
                speakers.append(
                    (2, tr("Enemy"), 2, VOICE_PLAYER_COLORS["yellow"], False, False, 1.0, True, 0.68, "")
                )

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        s = max(0.01, self.width() / float(self.BASE_W))
        painter.scale(s, s)

        row_h = 24.0
        base_y = max(float(self.BASE_H), self.height() / s) - 6.0
        now = time.perf_counter()

        font = QFont()
        font.setFamilies(HUD_FONT_FAMILIES)
        font.setWeight(QFont.Bold)
        font.setPixelSize(max(7, int(round(14.0 * s))))
        font.setStyleStrategy(QFont.PreferAntialias)
        fm = QFontMetricsF(font)
        max_text_w_px = (self.BASE_W - 67.0) * s

        badge_font = QFont()
        badge_font.setFamilies(HUD_FONT_FAMILIES)
        badge_font.setWeight(QFont.Bold)
        badge_font.setPixelSize(max(6, int(round(8.5 * s))))
        badge_font.setStyleStrategy(QFont.PreferAntialias)
        badge_fm = QFontMetricsF(badge_font)

        max_rows = 5 if self.overlay.calib_mode else VOICE_MAX_ROWS
        for idx, (p_idx, name, team_num, dot_col, is_alive, is_pov, alpha, is_reaction, reaction_frac, place) in enumerate(speakers[:max_rows]):
            ry = base_y - (idx + 1) * row_h
            team_col = HUD_TEAM_COLORS.get(team_num, QColor(232, 232, 232))
            place_txt = f"@{place}" if (not is_reaction and is_alive and place) else ""
            place_w = fm.horizontalAdvance(place_txt) / s if place_txt else 0.0
            place_gap = 5.0 if place_txt else 0.0
            if is_reaction:
                badge_text = "ENEMY"
                badge_w = badge_fm.horizontalAdvance(badge_text) / s + 9.0
                max_name_w_px = max(24.0, self.BASE_W - 61.0 - badge_w - 14.0) * s
                elided = fm.elidedText(name, Qt.ElideRight, max_name_w_px)
                text_w = fm.horizontalAdvance(elided) / s
                badge_x = 61.0 + text_w + 6.0
                box_w = min(self.BASE_W - 4.0, max(124.0, badge_x + badge_w + 4.0))
                box_rect = QRectF(2.0, ry + 0.5, box_w, row_h - 1.0)
                painter.setBrush(QColor(21, 23, 26, max(15, int(180 * alpha))))
                painter.setPen(QPen(QColor(215, 68, 68, max(18, int(215 * alpha))), 1.1))
                painter.drawRoundedRect(box_rect, 2.0, 2.0)

                bar_track_w = max(0.0, box_rect.right() - 6.0)
                if bar_track_w > 2.0:
                    bar_y = ry + row_h - 2.3
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(QColor(255, 255, 255, max(8, int(24 * alpha))))
                    painter.drawRoundedRect(QRectF(4.0, bar_y, bar_track_w, 1.4), 0.7, 0.7)
                    fill_w = bar_track_w * max(0.0, min(1.0, reaction_frac))
                    if fill_w > 0.5:
                        painter.setBrush(QColor(215, 68, 68, max(20, int(225 * alpha))))
                        painter.drawRoundedRect(QRectF(4.0, bar_y, fill_w, 1.4), 0.7, 0.7)
            else:
                if place_txt:
                    max_name_w_px = max(36.0, self.BASE_W - 67.0 - place_gap - place_w) * s
                else:
                    max_name_w_px = max_text_w_px
                elided = fm.elidedText(name, Qt.ElideRight, max_name_w_px)
                text_w = fm.horizontalAdvance(elided) / s
                if is_pov:
                    suffix_w = (place_gap + place_w) if place_txt else 0.0
                    pill_w = min(self.BASE_W - 4.0, max(110.0, 61.0 + text_w + suffix_w + 10.0))
                    pill_rect = QRectF(2.0, ry + 0.5, pill_w, row_h - 1.0)
                    grad = QLinearGradient(pill_rect.left(), 0.0, pill_rect.right(), 0.0)
                    grad.setColorAt(0.0, QColor(18, 22, 28, max(15, int(155 * alpha))))
                    grad.setColorAt(1.0, QColor(18, 22, 28, max(8, int(40 * alpha))))
                    painter.setBrush(grad)
                    painter.setPen(QPen(QColor(team_col.red(), team_col.green(), team_col.blue(), max(10, int(90 * alpha))), 0.8))
                    painter.drawRoundedRect(pill_rect, 3.5, 3.5)

                    painter.setPen(Qt.NoPen)
                    painter.setBrush(QColor(team_col.red(), team_col.green(), team_col.blue(), max(20, int(240 * alpha))))
                    painter.drawRoundedRect(QRectF(2.0, ry + 2.5, 2.5, row_h - 5.0), 1.2, 1.2)

            wave_pulse = (
                0.70 + 0.30 * abs(math.sin(now * 6.5 + p_idx * 1.3))
                if (self.overlay._is_playing and not self.overlay.calib_mode)
                else 1.0
            )
            spk_col = QColor(225, 86, 86) if is_reaction else QColor(255, 255, 255)
            self._draw_speaker_icon(painter, 6.0, ry + 4.0, 16.0, spk_col, alpha, wave_pulse)

            if is_alive:
                self._draw_alive_avatar(painter, 26.0, ry + 3.0, 18.0, alpha, highlighted=is_pov)
            else:
                self._draw_dead_skull(painter, 26.0, ry + 3.0, 18.0, alpha)

            dot_c = QPointF(53.0, ry + 12.0)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(0, 0, 0, max(10, int(175 * alpha))))
            painter.drawEllipse(QPointF(dot_c.x() + 0.9, dot_c.y() + 0.9), 3.6, 3.6)
            painter.setBrush(QColor(dot_col.red(), dot_col.green(), dot_col.blue(), max(20, int(250 * alpha))))
            painter.setPen(QPen(QColor(0, 0, 0, max(15, int(150 * alpha))), 0.8))
            painter.drawEllipse(dot_c, 3.6, 3.6)

            if is_pov:
                name_col = QColor(
                    min(255, int(round(lerp(team_col.red(), 255, 0.25)))),
                    min(255, int(round(lerp(team_col.green(), 255, 0.25)))),
                    min(255, int(round(lerp(team_col.blue(), 255, 0.25)))),
                    max(20, int(255 * alpha)),
                )
            else:
                name_col = QColor(team_col.red(), team_col.green(), team_col.blue(), max(20, int(252 * alpha)))

            name_rect = QRectF(61.0, ry + (1.0 if is_reaction else 1.5), self.BASE_W - 67.0, 20.0 if is_reaction else 21.0)
            self._draw_hud_text(
                painter,
                name_rect.translated(1.2, 1.2),
                Qt.AlignLeft | Qt.AlignVCenter,
                elided,
                14.0,
                QFont.Bold,
                QColor(0, 0, 0, max(15, int(210 * alpha))),
                s,
            )
            self._draw_hud_text(
                painter,
                name_rect,
                Qt.AlignLeft | Qt.AlignVCenter,
                elided,
                14.0,
                QFont.Bold,
                name_col,
                s,
            )

            if place_txt:
                place_rect = QRectF(61.0 + text_w + place_gap, ry + 1.5, place_w + 6.0, 21.0)
                place_col = QColor(118, 224, 104, max(20, int(252 * alpha)))
                self._draw_hud_text(
                    painter,
                    place_rect.translated(1.2, 1.2),
                    Qt.AlignLeft | Qt.AlignVCenter,
                    place_txt,
                    14.0,
                    QFont.Bold,
                    QColor(0, 0, 0, max(15, int(210 * alpha))),
                    s,
                )
                self._draw_hud_text(
                    painter,
                    place_rect,
                    Qt.AlignLeft | Qt.AlignVCenter,
                    place_txt,
                    14.0,
                    QFont.Bold,
                    place_col,
                    s,
                )

            if is_reaction:
                badge_rect = QRectF(badge_x, ry + 5.0, badge_w, 12.5)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(185, 48, 48, max(20, int(220 * alpha))))
                painter.drawRoundedRect(badge_rect, 2.0, 2.0)
                self._draw_hud_text(
                    painter,
                    badge_rect,
                    Qt.AlignCenter,
                    badge_text,
                    8.5,
                    QFont.Bold,
                    QColor(255, 255, 255, max(20, int(248 * alpha))),
                    s,
                    tight_vcenter=True,
                )

        if self.overlay.calib_mode and not self.overlay.has_voice:
            self._draw_hud_text(
                painter,
                QRectF(self.BASE_W - 108.0, 2.0, 102.0, 14.0),
                Qt.AlignRight | Qt.AlignTop,
                tr("No voice data"),
                9.0,
                QFont.Normal,
                QColor("#e5a95c"),
                s,
            )

        self._draw_calib_chrome(
            painter,
            s,
            title_rect=QRectF(6.0, 2.0, 100.0, 14.0),
            title_align=Qt.AlignLeft | Qt.AlignTop,
        )


class NadeChatOverlay(_DraggableHudOverlay):
    BASE_W = 360
    BASE_H = 148
    REL_X_KEY = "nade_chat_rel_x"
    REL_Y_KEY = "nade_chat_rel_y"
    SCALE_KEY = "nade_chat_scale"
    ENABLED_KEY = "nade_chat_enabled"
    HUD_TITLE = "Utility Chat"

    def __init__(self, overlay: "TruePovOverlay"):
        self.active_messages: list[tuple[int, QColor, str, str, float, str]] = []
        super().__init__(overlay)

    def paintEvent(self, event):
        tab_held = bool(user32.GetAsyncKeyState(VK_TAB) & 0x8000)
        if tab_held and not self.overlay.calib_mode:
            return

        msgs = self.active_messages
        if not msgs:
            if not self.overlay.calib_mode:
                return
            msgs = [
                (3, VOICE_PLAYER_COLORS["blue"], tr("Player"), "inc", 1.0, "Long A"),
                (3, VOICE_PLAYER_COLORS["yellow"], tr("Teammate"), "flash", 1.0, "Under A"),
                (3, VOICE_PLAYER_COLORS["green"], tr("Teammate"), "he", 1.0, "Bombsite B"),
            ]

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        s = max(0.01, self.width() / float(self.BASE_W))
        painter.scale(s, s)

        painter.save()
        painter.scale(1.0 / s, 1.0 / s)

        font = QFont()
        font.setFamilies(HUD_FONT_FAMILIES)
        font.setWeight(QFont.Bold)
        font.setPixelSize(max(7, int(round(12.5 * s))))
        font.setStyleStrategy(QFont.PreferAntialias)
        fm = QFontMetricsF(font)
        painter.setFont(font)

        row_h = 17.5 * s
        base_y = (self.BASE_H - 4.0) * s
        max_right = (self.BASE_W - 4.0) * s
        dot_pad = 4.0 * s
        dot_r = 2.9 * s
        dot_d = 5.8 * s
        colon_txt = ": "
        colon_w = fm.horizontalAdvance(colon_txt)

        n_msgs = min(NADE_CHAT_MAX_ROWS, len(msgs))
        shown = msgs[-n_msgs:]
        for idx, (team_num, dot_col, name, nade_code, alpha, place) in enumerate(reversed(shown)):
            alpha = max(0.0, min(1.0, float(alpha)))
            if alpha <= 0.01:
                continue
            ry = base_y - (idx + 1) * row_h
            a255 = max(5, min(255, int(round(252 * alpha))))
            sh_col = QColor(0, 0, 0, max(5, int(round(215 * alpha))))
            team_tag = "[CT]" if team_num == 3 else "[T]"
            team_col = QColor(154, 194, 236, a255) if team_num == 3 else QColor(232, 196, 118, a255)
            nade_txt, nade_base = NADE_CHAT_STYLES.get(nade_code, ("Grenade!", QColor(220, 224, 230)))
            nade_txt = tr(nade_txt)
            nade_col = QColor(nade_base.red(), nade_base.green(), nade_base.blue(), a255)
            place_txt = f" @{place}" if place else ""
            place_col = QColor(118, 224, 104, a255)
            colon_col = QColor(238, 242, 246, a255)

            tag_w = fm.horizontalAdvance(team_tag)
            place_w = fm.horizontalAdvance(place_txt) if place_txt else 0.0
            nade_w = fm.horizontalAdvance(nade_txt)
            x = 4.0 * s
            avail_name_w = max(20.0 * s, max_right - (x + tag_w + dot_pad + dot_d + dot_pad + place_w + colon_w + nade_w))
            elided_name = fm.elidedText(name, Qt.ElideRight, avail_name_w)
            name_w = fm.horizontalAdvance(elided_name)

            def _draw_txt(tx: float, txt: str, col: QColor):
                r = QRectF(tx, ry, fm.horizontalAdvance(txt) + 4.0 * s, row_h)
                painter.setPen(sh_col)
                painter.drawText(r.translated(1.0 * s, 1.0 * s), Qt.AlignLeft | Qt.AlignVCenter, txt)
                painter.setPen(col)
                painter.drawText(r, Qt.AlignLeft | Qt.AlignVCenter, txt)

            _draw_txt(x, team_tag, team_col)
            x += tag_w + dot_pad

            dot_cx = x + dot_r
            dot_cy = ry + row_h * 0.50
            painter.setPen(Qt.NoPen)
            painter.setBrush(sh_col)
            painter.drawEllipse(QPointF(dot_cx + 0.9 * s, dot_cy + 0.9 * s), dot_r, dot_r)
            painter.setPen(QPen(QColor(0, 0, 0, max(5, int(round(135 * alpha)))), max(0.6, 0.8 * s)))
            painter.setBrush(QColor(dot_col.red(), dot_col.green(), dot_col.blue(), a255))
            painter.drawEllipse(QPointF(dot_cx, dot_cy), dot_r, dot_r)
            x += dot_d + dot_pad

            _draw_txt(x, elided_name, team_col)
            x += name_w
            if place_txt:
                _draw_txt(x, place_txt, place_col)
                x += place_w
            _draw_txt(x, colon_txt, colon_col)
            x += colon_w
            _draw_txt(x, nade_txt, nade_col)

        painter.restore()

        self._draw_calib_chrome(
            painter,
            s,
            title_rect=QRectF(6.0, 2.0, 110.0, 14.0),
            title_align=Qt.AlignLeft | Qt.AlignTop,
        )


class RadarSettingsWindow(QWidget):
    def __init__(self, overlay: "TruePovOverlay"):
        super().__init__()
        self.overlay = overlay
        self._positioned_once = False
        self._drag_origin = None
        self.setObjectName("settingsRoot")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setStyleSheet(
            """
            QWidget#settingsRoot {
                background-color: #15171a;
                border: 1px solid #2c313a;
            }
            QLabel, QCheckBox {
                background: transparent;
                color: #dcdfe4;
                font-family: "Segoe UI", sans-serif;
                font-size: 12px;
            }
            QLabel.title { font-size: 12px; font-weight: 600; color: #e4e8ee; }
            QLabel.sec { font-size: 11px; font-weight: 600; color: #8c96a6; }
            QSlider::groove:horizontal { height: 4px; background: #2a2e35; border-radius: 2px; }
            QSlider::handle:horizontal { width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; background: #cfd5de; }
            QPushButton {
                background: #335d8a; border: 1px solid #487bb0; border-radius: 4px;
                padding: 5px 10px; font-weight: 600; color: #f0f4f8;
            }
            QPushButton:hover { background: #3d6da1; }
            QPushButton[class="keybtn"] {
                background: #1f2329; border: 1px solid #303640; color: #dcdfe4; font-weight: 600;
                padding: 3px 8px; min-width: 82px;
            }
            QPushButton[class="keybtn"]:hover { background: #282d35; border-color: #487bb0; }
            QCheckBox { spacing: 5px; }
            QComboBox {
                background: #1f2329; border: 1px solid #303640; border-radius: 4px;
                color: #dcdfe4; font-family: "Segoe UI", sans-serif; font-size: 12px;
                padding: 3px 8px; min-height: 18px;
            }
            QComboBox:hover { border-color: #487bb0; }
            QComboBox:disabled { background: #181b20; color: #7c8594; border-color: #252932; }
            QComboBox::drop-down { border: none; width: 18px; }
            QComboBox QAbstractItemView {
                background: #1a1d22; border: 1px solid #303640; color: #dcdfe4;
                selection-background-color: #335d8a; selection-color: #f0f4f8; outline: 0;
            }
            QSpinBox {
                background: #1f2329; border: 1px solid #303640; border-radius: 4px;
                color: #dcdfe4; font-family: "Segoe UI", sans-serif; font-size: 12px;
                padding: 2px 6px; min-height: 18px;
                selection-background-color: #335d8a; selection-color: #f0f4f8;
            }
            QSpinBox:hover, QSpinBox:focus { border-color: #487bb0; }
            QSpinBox::up-button, QSpinBox::down-button {
                subcontrol-origin: border; width: 0px; height: 0px; border: none;
            }
            QScrollArea, QWidget#settingsContent { background: transparent; border: none; }
            QScrollBar:vertical { background: #15171a; width: 8px; margin: 0; }
            QScrollBar::handle:vertical { background: #2e343d; border-radius: 3px; min-height: 30px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
            """
        )

        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("settingsContent")
        root = QVBoxLayout(content)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(6)

        hdr = QLabel(f"{APP_NAME} Settings")
        hdr.setProperty("class", "title")
        hdr.setCursor(Qt.SizeAllCursor)
        root.addWidget(hdr)

        self.mode_btn = QPushButton()
        self.mode_btn.clicked.connect(self._toggle_mode)
        root.addWidget(self.mode_btn)

        sec_radar = QLabel("Radar")
        sec_radar.setProperty("class", "sec")
        root.addWidget(sec_radar)

        self.chk_radar = QCheckBox("Show Radar")
        self.chk_radar.setToolTip("Show the overlay radar (when unchecked, restores CS2's default radar).")
        self.chk_rotate = QCheckBox("Rotate")
        self.chk_centered = QCheckBox("Always Centered")
        self.chk_square = QCheckBox("Square")
        self.chk_stretch = QCheckBox("4:3 Stretch")
        self.chk_utility = QCheckBox("Smokes / Fire")
        self.chk_weapon_icons = QCheckBox("Weapon Icons")
        self.chk_weapon_icons.setToolTip("Full screen map: weapon icons from CS2 instead of weapon names.")
        self.chk_hide_game = QCheckBox("Black Behind Map")
        self.chk_hide_game.setToolTip(
            "Full screen map: CS2 stops drawing the world (local demo cheats), so a black background\n"
            "shows under the demo timeline instead of the game. Everything comes back when you leave the full map."
        )

        r_row1 = QHBoxLayout()
        r_row1.addWidget(self.chk_radar, 1)
        r_row1.addWidget(self.chk_rotate, 1)
        root.addLayout(r_row1)

        r_row2 = QHBoxLayout()
        r_row2.addWidget(self.chk_centered, 1)
        r_row2.addWidget(self.chk_square, 1)
        root.addLayout(r_row2)

        r_row3 = QHBoxLayout()
        r_row3.addWidget(self.chk_stretch, 1)
        r_row3.addWidget(self.chk_utility, 1)
        root.addLayout(r_row3)

        r_row4 = QHBoxLayout()
        r_row4.addWidget(self.chk_weapon_icons, 1)
        r_row4.addWidget(self.chk_hide_game, 1)
        root.addLayout(r_row4)

        for chk, key in (
            (self.chk_radar, "radar_enabled"),
            (self.chk_rotate, "rotate"),
            (self.chk_centered, "always_centered"),
            (self.chk_square, "square"),
            (self.chk_stretch, "stretch_43"),
            (self.chk_utility, "radar_utility"),
            (self.chk_weapon_icons, "weapon_icons"),
            (self.chk_hide_game, "fullmap_hide_game"),
        ):
            chk.setChecked(bool(self.overlay.cfg[key]))
            chk.toggled.connect(lambda val, k=key: self._on_toggle(k, bool(val)))

        theme_row = QHBoxLayout()
        lbl_theme = QLabel("HUD Color")
        lbl_theme.setMinimumWidth(78)
        self.cmb_hud_color = QComboBox()
        for cid, label, col in HUD_COLOR_PRESETS:
            self.cmb_hud_color.addItem(_make_hud_swatch_icon(cid, col), label, cid)
        self.cmb_hud_color.currentIndexChanged.connect(self._on_hud_color_changed)
        theme_row.addWidget(lbl_theme)
        theme_row.addWidget(self.cmb_hud_color, 1)
        root.addLayout(theme_row)

        def add_slider(label: str, min_v: int, max_v: int, init_v: int, fmt, on_change):
            row = QHBoxLayout()
            lbl = QLabel(label)
            lbl.setMinimumWidth(78)
            val_lbl = QLabel(fmt(init_v))
            val_lbl.setMinimumWidth(42)
            val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            sld = QSlider(Qt.Horizontal)
            sld.setRange(min_v, max_v)
            sld.setValue(init_v)

            def _changed(v):
                val_lbl.setText(fmt(v))
                on_change(v)

            sld.valueChanged.connect(_changed)
            row.addWidget(lbl)
            row.addWidget(sld, 1)
            row.addWidget(val_lbl)
            root.addLayout(row)
            return sld, val_lbl

        self.sld_zoom, _ = add_slider(
            "Zoom",
            25,
            100,
            int(round(self.overlay.cfg["radar_scale"] * 100)),
            lambda v: f"{v / 100:.2f}",
            lambda v: self._set_cfg("radar_scale", round(v / 100.0, 2)),
        )
        self.sld_icons, _ = add_slider(
            "Icons",
            40,
            140,
            int(round(self.overlay.cfg["icon_scale"] * 100)),
            lambda v: f"{v / 100:.2f}",
            lambda v: self._set_cfg("icon_scale", round(v / 100.0, 2)),
        )
        self.sld_opacity, _ = add_slider(
            "Opacity",
            10,
            95,
            int(round(self.overlay.cfg["bg_alpha"] * 100)),
            lambda v: f"{v}%",
            lambda v: self._set_cfg("bg_alpha", round(v / 100.0, 2)),
        )

        sep = QWidget()
        sep.setFixedHeight(1)
        sep.setStyleSheet("background-color: #2a2f38;")
        root.addWidget(sep)

        sec_hud = QLabel("POV HUD")
        sec_hud.setProperty("class", "sec")
        root.addWidget(sec_hud)

        self.chk_keys = QCheckBox("Keystrokes")
        self.chk_keys.setToolTip(
            "Keys, mouse buttons and the scroll wheel. Yellow arrows: which way the wheel turns.\n"
            "Gray arrows both ways: the wheel turns, but the demo does not tell which way (most wheel jumps)."
        )
        self.chk_strafe = QCheckBox("Velocity / Strafe")
        self.chk_strafe.setToolTip(
            "Speed graph with shots. Shot dot: the fill inside the ring is the real spread from the demo,\n"
            "a small center = as accurate as standing still, a full circle = 6x or more.\n"
            "Red: fired while moving or in the air. Orange: standing, but spread is still high\n"
            "(recoil from the previous shot). Green: clean shot."
        )
        self.chk_flash = QCheckBox("Utility Hit")
        self.chk_flash.setToolTip("Show enemy Flash, HE Grenade, and Molotov/Incendiary hits.")
        self.chk_next_round = QCheckBox("Next Round")
        self.chk_next_round.setToolTip("Show Netflix-style countdown button before Player Lock skips to the next round.")
        self.chk_nade_chat = QCheckBox("Utility Chat")
        self.chk_nade_chat.setToolTip("Simulate CS2 team radio chat (Smoke, Flash, HE, Molotov, Decoy, Planting, Defusing).")
        hud_row = QHBoxLayout()
        hud_row.addWidget(self.chk_keys, 1)
        hud_row.addWidget(self.chk_strafe, 1)
        root.addLayout(hud_row)

        hud_row2 = QHBoxLayout()
        hud_row2.addWidget(self.chk_flash, 1)
        hud_row2.addWidget(self.chk_next_round, 1)
        root.addLayout(hud_row2)

        self.chk_mouse = QCheckBox("Mouse")
        self.chk_mouse.setToolTip("Show how the player moves the mouse: a pad next to the keys or a crosshair trail on screen.")
        hud_row3 = QHBoxLayout()
        hud_row3.addWidget(self.chk_nade_chat, 1)
        hud_row3.addWidget(self.chk_mouse, 1)
        root.addLayout(hud_row3)

        self.chk_spray = QCheckBox("Spray")
        self.chk_spray.setToolTip("After 3+ shots in a row: the ideal mouse pull for this weapon (gold) vs. the player's (pink).")
        self.chk_playerbar = QCheckBox("Avatar Clicks")
        self.chk_playerbar.setToolTip("Click a player's avatar in the top bar to watch him. Align the zones in Move HUD mode.")
        hud_row4 = QHBoxLayout()
        hud_row4.addWidget(self.chk_spray, 1)
        hud_row4.addWidget(self.chk_playerbar, 1)
        root.addLayout(hud_row4)

        self.chk_xray = QCheckBox("X-Ray")
        self.chk_xray.setToolTip(
            "CS2 X-ray in demos: player outlines through walls.\nOff = you see only what the player saw in the match."
        )
        self.chk_impacts = QCheckBox("Impacts")
        self.chk_impacts.setToolTip(
            "Where the player's bullets land on the enemy he shoots at, like sv_showimpacts.\n"
            "Red: head, orange: body, yellow: arms and legs, white: misses. Spread is restored from the demo."
        )
        hud_row5 = QHBoxLayout()
        hud_row5.addWidget(self.chk_xray, 1)
        hud_row5.addWidget(self.chk_impacts, 1)
        root.addLayout(hud_row5)

        self.chk_impbtn = QCheckBox("Impacts Button")
        self.chk_impbtn.setToolTip(
            "On-screen button for CS2's own bullet marks: sv_showimpacts 1 for 1 second, click again to turn off.\n"
            "In demos the game draws server-side impacts of all players."
        )
        self.chk_aimbtn = QCheckBox("Aim Lines Button")
        self.chk_aimbtn.setToolTip(
            "On-screen button for the crosshair path in every gunfight of the player you watch.\n"
            "Blue: flicks to the enemy, yellow: correction, grey: recoil control in a spray, dots: where the bullets were aimed."
        )
        hud_row6 = QHBoxLayout()
        hud_row6.addWidget(self.chk_impbtn, 1)
        hud_row6.addWidget(self.chk_aimbtn, 1)
        root.addLayout(hud_row6)
        self.chk_cammode = QCheckBox("Camera Buttons")
        self.chk_cammode.setToolTip(
            "On-screen buttons for the demo camera: 1st person, 3rd person (smooth spectator chase cam) and free cam."
        )
        self.chk_solid_xhair = QCheckBox("Solid Crosshair")
        self.chk_solid_xhair.setToolTip(
            "While a demo plays: your own crosshair at full opacity, outline too (cl_show_observer_crosshair 0).\n"
            "Your original settings come back in the menu and when the app or CS2 closes."
        )
        self.chk_ring = QCheckBox("Ready Ring")
        self.chk_ring.setToolTip(
            "Circle around the crosshair while the item in hand is not ready: blue = being drawn, orange = reloading,\n"
            "white mark = the ammo is already in the magazine. Move HUD: drag it, scroll to resize."
        )
        hud_row7 = QHBoxLayout()
        hud_row7.addWidget(self.chk_cammode, 1)
        hud_row7.addWidget(self.chk_solid_xhair, 1)
        root.addLayout(hud_row7)
        root.addWidget(self.chk_ring)

        mouse_style_row = QHBoxLayout()
        lbl_mouse_style = QLabel("Mouse Style")
        lbl_mouse_style.setMinimumWidth(78)
        self.cmb_mouse_style = QComboBox()
        self.cmb_mouse_style.addItem("Pad", "pad")
        self.cmb_mouse_style.addItem("Screen Trail", "screen")
        self.cmb_mouse_style.setToolTip(
            "Pad: a circle with the mouse path, like a mousepad cam.\n"
            "Screen Trail: the crosshair path drawn over the game, red dots are shots. Hidden while scoped."
        )
        self.cmb_mouse_style.currentIndexChanged.connect(self._on_mouse_style_changed)
        mouse_style_row.addWidget(lbl_mouse_style)
        mouse_style_row.addWidget(self.cmb_mouse_style, 1)
        root.addLayout(mouse_style_row)

        strafe_style_row = QHBoxLayout()
        lbl_strafe_style = QLabel("Velocity Style")
        lbl_strafe_style.setMinimumWidth(78)
        self.cmb_strafe_style = QComboBox()
        self.cmb_strafe_style.addItem("Gauge", "gauge")
        self.cmb_strafe_style.addItem("Graph", "graph")
        self.cmb_strafe_style.currentIndexChanged.connect(self._on_strafe_style_changed)
        strafe_style_row.addWidget(lbl_strafe_style)
        strafe_style_row.addWidget(self.cmb_strafe_style, 1)
        root.addLayout(strafe_style_row)

        for chk, key in (
            (self.chk_keys, "keys_enabled"),
            (self.chk_strafe, "strafe_enabled"),
            (self.chk_flash, "flash_enabled"),
            (self.chk_next_round, "next_round_enabled"),
            (self.chk_nade_chat, "nade_chat_enabled"),
            (self.chk_mouse, "mouse_enabled"),
            (self.chk_spray, "spray_enabled"),
            (self.chk_playerbar, "playerbar_enabled"),
            (self.chk_xray, "xray"),
            (self.chk_impacts, "impacts_enabled"),
            (self.chk_impbtn, "impbtn_enabled"),
            (self.chk_aimbtn, "aimbtn_enabled"),
            (self.chk_cammode, "cammode_enabled"),
            (self.chk_solid_xhair, "solid_crosshair"),
            (self.chk_ring, "ring_enabled"),
        ):
            chk.setChecked(bool(self.overlay.cfg[key]))
            chk.toggled.connect(lambda val, k=key: self._on_toggle(k, bool(val)))

        self.sld_mouse_window, self.lbl_mouse_window_val = add_slider(
            "Mouse Trail",
            int(round(MOUSE_WINDOW_MIN * 10)),
            int(round(MOUSE_WINDOW_MAX * 10)),
            int(round(self.overlay.cfg["mouse_window_sec"] * 10)),
            lambda v: f"{v / 10:.1f}s",
            lambda v: self._set_hud_cfg("mouse_window_sec", round(v / 10.0, 1)),
        )
        low, _, high = AIM_CFG_LIMITS["aim_trail_sec"]
        self.sld_aim_trail, _ = add_slider(
            "Aim Line Time",
            int(round(low * 10)),
            int(round(high * 10)),
            int(round(self.overlay.cfg["aim_trail_sec"] * 10)),
            lambda v: f"{v / 10:.1f}s",
            lambda v: self._set_hud_cfg("aim_trail_sec", round(v / 10.0, 1)),
        )
        self.sld_aim_trail.setToolTip("How long the aim line stays: its tail gets thinner and disappears after this time.")
        low, _, high = AIM_CFG_LIMITS["aim_width"]
        self.sld_aim_width, _ = add_slider(
            "Aim Line Width",
            int(round(low * 100)),
            int(round(high * 100)),
            int(round(self.overlay.cfg["aim_width"] * 100)),
            lambda v: f"{v}%",
            lambda v: self._set_hud_cfg("aim_width", round(v / 100.0, 2)),
        )
        self.sld_aim_width.setToolTip("Thickness of the aim line and its shot dots.")

        self.sld_hud_alpha, self.lbl_hud_alpha_val = add_slider(
            "HUD Opacity",
            15,
            95,
            int(round(self.overlay.cfg["hud_alpha"] * 100)),
            lambda v: f"{v}%",
            lambda v: self._set_hud_cfg("hud_alpha", round(v / 100.0, 2)),
        )
        self.sld_strafe_time, self.lbl_strafe_time_val = add_slider(
            "Time Window",
            int(round(STRAFE_TIME_MIN * 10)),
            int(round(STRAFE_TIME_MAX * 10)),
            int(round(self.overlay.cfg["strafe_window_sec"] * 10)),
            lambda v: f"{v / 10:.1f}s",
            lambda v: self._set_hud_cfg("strafe_window_sec", round(v / 10.0, 1)),
        )

        self.btn_key_enemies = _HotkeyButton(self, "key_enemies")
        self.btn_key_settings = _HotkeyButton(self, "key_settings")
        self.btn_key_lock = _HotkeyButton(self, "key_lock")
        self.btn_key_edit = _HotkeyButton(self, "key_edit")
        for label_txt, key_btn in (
            ("Enemies Key", self.btn_key_enemies),
            ("Settings Key", self.btn_key_settings),
            ("Lock Player Key", self.btn_key_lock),
            ("Move HUD Key", self.btn_key_edit),
        ):
            k_row = QHBoxLayout()
            k_row.addWidget(QLabel(label_txt), 1)
            k_row.addWidget(key_btn)
            root.addLayout(k_row)

        btn_row = QHBoxLayout()
        self.done_btn = QPushButton()
        self.done_btn.clicked.connect(self.overlay._toggle_calib_mode)
        btn_row.addWidget(self.done_btn, 1)

        quit_btn = QPushButton("Exit")
        quit_btn.setStyleSheet(
            "QPushButton { background: #1f2329; border: 1px solid #303640; color: #dcdfe4; font-weight: normal; }"
            "QPushButton:hover { background: #3a2326; border-color: #64383d; color: #f4d8da; }"
        )
        quit_btn.clicked.connect(self.overlay.quit_overlay)
        btn_row.addWidget(quit_btn)
        root.addLayout(btn_row)

        self._scroll.setWidget(content)
        outer.addWidget(self._scroll)
        self.refresh_labels()
        localize_tree(self)
        self.setFixedWidth(296)

    def showEvent(self, event):
        """Русские подписи длиннее: без этого правый край окна срезает значения ползунков."""
        self.setFixedWidth(max(296, self._scroll.widget().minimumSizeHint().width() + 10))
        super().showEvent(event)

    def sizeHint(self):
        """Высота по содержимому, но не выше экрана: дальше окно прокручивается."""
        content_h = self._scroll.widget().sizeHint().height() + 4
        scr = self.screen() or QApplication.primaryScreen()
        avail_h = scr.availableGeometry().height() if scr is not None else 900
        return QSize(self.minimumWidth(), min(content_h, int(avail_h * 0.9)))

    def adjustSize(self):
        self.resize(self.sizeHint())

    def _toggle_mode(self):
        self.overlay.toggle_show_enemies()
        self.refresh_labels()

    def refresh_labels(self):
        k_enemies = str(self.overlay.cfg.get("key_enemies", "F7"))
        k_settings = str(self.overlay.cfg.get("key_settings", "F8"))
        if self.overlay.pov_mode:
            self.mode_btn.setText(tr(f"Show Enemies: OFF ({k_enemies})"))
            self.mode_btn.setStyleSheet(
                "QPushButton { background: #1f2329; border: 1px solid #303640; color: #dcdfe4; font-weight: normal; }"
                "QPushButton:hover { background: #282d35; }"
            )
        else:
            self.mode_btn.setText(tr(f"Show Enemies: ON ({k_enemies})"))
            self.mode_btn.setStyleSheet(
                "QPushButton { background: #335d8a; border: 1px solid #487bb0; color: #f0f4f8; font-weight: 600; }"
                "QPushButton:hover { background: #3d6da1; }"
            )
        self.done_btn.setText(tr(f"Lock ({k_settings})"))
        if not self.btn_key_enemies._capturing:
            self.btn_key_enemies.setText(k_enemies)
        if not self.btn_key_settings._capturing:
            self.btn_key_settings.setText(k_settings)
        for key_btn in (self.btn_key_lock, self.btn_key_edit):
            if not key_btn._capturing:
                key_btn.setText(self.overlay.hotkey_label(key_btn.cfg_key))

        for chk, key in (
            (self.chk_radar, "radar_enabled"),
            (self.chk_stretch, "stretch_43"),
            (self.chk_utility, "radar_utility"),
            (self.chk_weapon_icons, "weapon_icons"),
            (self.chk_hide_game, "fullmap_hide_game"),
            (self.chk_keys, "keys_enabled"),
            (self.chk_strafe, "strafe_enabled"),
            (self.chk_flash, "flash_enabled"),
            (self.chk_next_round, "next_round_enabled"),
            (self.chk_nade_chat, "nade_chat_enabled"),
            (self.chk_mouse, "mouse_enabled"),
            (self.chk_spray, "spray_enabled"),
            (self.chk_playerbar, "playerbar_enabled"),
            (self.chk_xray, "xray"),
            (self.chk_impacts, "impacts_enabled"),
            (self.chk_impbtn, "impbtn_enabled"),
            (self.chk_aimbtn, "aimbtn_enabled"),
            (self.chk_cammode, "cammode_enabled"),
            (self.chk_solid_xhair, "solid_crosshair"),
            (self.chk_ring, "ring_enabled"),
        ):
            chk.blockSignals(True)
            chk.setChecked(bool(self.overlay.cfg.get(key, False)))
            chk.blockSignals(False)

        m_idx = self.cmb_mouse_style.findData(str(self.overlay.cfg.get("mouse_style", "pad")))
        if m_idx >= 0:
            self.cmb_mouse_style.blockSignals(True)
            self.cmb_mouse_style.setCurrentIndex(m_idx)
            self.cmb_mouse_style.blockSignals(False)
        mw_ds = int(round(float(self.overlay.cfg.get("mouse_window_sec", MOUSE_WINDOW_DEFAULT)) * 10))
        self.sld_mouse_window.blockSignals(True)
        self.sld_mouse_window.setValue(mw_ds)
        self.sld_mouse_window.blockSignals(False)
        self.lbl_mouse_window_val.setText(f"{mw_ds / 10:.1f}s")

        radar_on = bool(self.overlay.cfg.get("radar_enabled", True))
        for w in (
            self.mode_btn,
            self.chk_rotate,
            self.chk_centered,
            self.chk_square,
            self.chk_stretch,
            self.chk_utility,
            self.cmb_hud_color,
            self.sld_zoom,
            self.sld_icons,
            self.sld_opacity,
        ):
            w.setEnabled(radar_on)

        active_cid = self.overlay._active_hud_color_id()
        cmb_idx = self.cmb_hud_color.findData(active_cid)
        if cmb_idx >= 0:
            self.cmb_hud_color.blockSignals(True)
            self.cmb_hud_color.setCurrentIndex(cmb_idx)
            self.cmb_hud_color.blockSignals(False)

        s_style = str(self.overlay.cfg.get("strafe_style", "gauge"))
        st_idx = self.cmb_strafe_style.findData(s_style)
        if st_idx >= 0:
            self.cmb_strafe_style.blockSignals(True)
            self.cmb_strafe_style.setCurrentIndex(st_idx)
            self.cmb_strafe_style.blockSignals(False)

        ha_pct =int(round(float(self.overlay.cfg.get("hud_alpha", 0.60)) * 100))
        self.sld_hud_alpha.blockSignals(True)
        self.sld_hud_alpha.setValue(ha_pct)
        self.sld_hud_alpha.blockSignals(False)
        self.lbl_hud_alpha_val.setText(f"{ha_pct}%")

        st_ds = max(
            int(round(STRAFE_TIME_MIN * 10)),
            min(int(round(STRAFE_TIME_MAX * 10)), int(round(float(self.overlay.cfg.get("strafe_window_sec", STRAFE_TIME_DEFAULT)) * 10))),
        )
        self.sld_strafe_time.blockSignals(True)
        self.sld_strafe_time.setValue(st_ds)
        self.sld_strafe_time.blockSignals(False)
        self.lbl_strafe_time_val.setText(f"{st_ds / 10:.1f}s")

    def _on_toggle(self, key: str, val: bool):
        if key == "radar_enabled":
            self.overlay.set_radar_enabled(val)
            return
        if key == "xray":
            self.overlay.set_xray(val)
            return
        self.overlay.cfg[key] = val
        if key == "solid_crosshair":
            self.overlay.netcon.set_solid_crosshair(val)
        elif key == "fullmap_hide_game":
            self.overlay._sync_game_hidden()
        elif key == "stretch_43":
            self.overlay._resize_by_height(self.overlay.radar_size())
            self.overlay.update()
        elif key == "keys_enabled":
            self.overlay.keystroke_overlay.sync_calib_mode(self.overlay.calib_mode)
        elif key == "strafe_enabled":
            self.overlay.strafe_overlay.sync_calib_mode(self.overlay.calib_mode)
            self.overlay.keystroke_overlay.update()
        elif key == "flash_enabled":
            self.overlay.flash_overlay.sync_calib_mode(self.overlay.calib_mode)
        elif key == "next_round_enabled":
            self.overlay.next_round_overlay.sync_calib_mode(self.overlay.calib_mode)
        elif key == "nade_chat_enabled":
            self.overlay.nade_chat_overlay.sync_calib_mode(self.overlay.calib_mode)
        elif key == "mouse_enabled":
            self._sync_mouse_overlays()
        elif key == "spray_enabled":
            self.overlay.spray_overlay.sync_calib_mode(self.overlay.calib_mode)
        elif key == "impacts_enabled":
            self.overlay.impact_overlay.sync_calib_mode(self.overlay.calib_mode)
        elif key == "impbtn_enabled":
            self.overlay.impacts_button.sync_calib_mode(self.overlay.calib_mode)
        elif key == "aimbtn_enabled":
            self.overlay.aimlines_button.sync_calib_mode(self.overlay.calib_mode)
        elif key == "ring_enabled":
            self.overlay.ready_ring.sync_calib_mode(self.overlay.calib_mode)
        elif key == "cammode_enabled":
            self.overlay.cam_buttons.sync_calib_mode(self.overlay.calib_mode)
        elif key == "playerbar_enabled":
            self.overlay.player_bar.sync_calib_mode(self.overlay.calib_mode)
        else:
            self.overlay.update()

    def _sync_mouse_overlays(self):
        ov = self.overlay
        if ov.aim_trail_overlay.is_enabled():
            ov.aim_trail_overlay.sync_calib_mode(ov.calib_mode)
        else:
            ov.aim_trail_overlay.hide()
        ov.keystroke_overlay.apply_scale()
        ov.keystroke_overlay.update()
        ov._refresh_hud_overlays()

    def _on_mouse_style_changed(self, idx: int):
        style = self.cmb_mouse_style.itemData(idx)
        if style in MOUSE_STYLES:
            self.overlay.cfg["mouse_style"] = str(style)
            self._sync_mouse_overlays()

    def _on_hud_color_changed(self, idx: int):
        cid = self.cmb_hud_color.itemData(idx)
        if cid is not None:
            self.overlay.cfg["hud_color"] = int(cid)
            self.overlay.update()

    def _on_strafe_style_changed(self, idx: int):
        style = self.cmb_strafe_style.itemData(idx)
        if style in STRAFE_STYLES:
            self.overlay.cfg["strafe_style"] = str(style)
            self.overlay.strafe_overlay.apply_scale()
            self.overlay._refresh_hud_overlays()
            self.overlay.strafe_overlay.update()

    def _set_cfg(self, key: str, val):
        self.overlay.cfg[key] = val
        self.overlay.update()

    def _set_hud_cfg(self, key: str, val):
        self.overlay.cfg[key] = val
        self.overlay._refresh_hud_overlays()

    def position_center(self):
        screen = QApplication.primaryScreen().availableGeometry()
        self.adjustSize()
        x = screen.left() + (screen.width() - self.width()) // 2
        y = screen.top() + (screen.height() - self.height()) // 2
        self.move(x, y)
        self._positioned_once = True

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_origin = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_origin is not None and (event.buttons() & Qt.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_origin)

    def mouseReleaseEvent(self, event):
        self._drag_origin = None


class DemoRemoteWindow(QWidget):
    def __init__(self, overlay: "TruePovOverlay"):
        super().__init__()
        self.overlay = overlay
        self._positioned_once = False
        self._drag_origin = None
        self._last_info_text: str | None = None
        self._feedback_text = ""
        self._feedback_until = 0.0
        self._mixer_rows: dict[int, tuple[QLabel, QLabel, str, QPushButton, QPushButton]] = {}
        self._last_voice_ui_sig: tuple | None = None

        self.setObjectName("remoteRoot")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setStyleSheet(
            """
            QWidget#remoteRoot {
                background-color: #15171a;
                border: 1px solid #2c313a;
            }
            QLabel, QCheckBox {
                background: transparent;
                color: #dcdfe4;
                font-family: "Segoe UI", sans-serif;
                font-size: 12px;
            }
            QLabel.title { font-size: 12px; font-weight: 600; color: #e4e8ee; }
            QLabel.sec { font-size: 11px; font-weight: 600; color: #8c96a6; }
            QPushButton {
                background: #1f2329; border: 1px solid #303640; border-radius: 4px;
                padding: 5px 10px; color: #dcdfe4; font-family: "Segoe UI", sans-serif; font-size: 12px;
            }
            QPushButton:hover { background: #282d35; border-color: #487bb0; }
            QPushButton:disabled { background: #181b20; color: #5b626e; border-color: #252932; }
            QCheckBox { spacing: 5px; }
            QComboBox {
                background: #1f2329; border: 1px solid #303640; border-radius: 4px;
                color: #dcdfe4; font-family: "Segoe UI", sans-serif; font-size: 12px;
                padding: 3px 8px; min-height: 18px;
            }
            QComboBox:hover { border-color: #487bb0; }
            QComboBox:disabled { background: #181b20; color: #7c8594; border-color: #252932; }
            QComboBox::drop-down { border: none; width: 18px; }
            QComboBox QAbstractItemView {
                background: #1a1d22; border: 1px solid #303640; color: #dcdfe4;
                selection-background-color: #335d8a; selection-color: #f0f4f8; outline: 0;
            }
            QSpinBox {
                background: #1f2329; border: 1px solid #303640; border-radius: 4px;
                color: #dcdfe4; font-family: "Segoe UI", sans-serif; font-size: 12px;
                padding: 2px 6px; min-height: 18px;
                selection-background-color: #335d8a; selection-color: #f0f4f8;
            }
            QSpinBox:hover, QSpinBox:focus { border-color: #487bb0; }
            QSpinBox::up-button, QSpinBox::down-button {
                subcontrol-origin: border; width: 0px; height: 0px; border: none;
            }
            QScrollArea#voiceMixerScroll, QWidget#voiceMixerBody {
                background: transparent;
                border: none;
            }
            QScrollBar:vertical {
                background: #15171a;
                width: 6px;
                margin: 0px;
            }
            QScrollBar::handle:vertical {
                background: #303640;
                border-radius: 3px;
                min-height: 18px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(6)

        hdr = QLabel("Demo Remote")
        hdr.setProperty("class", "title")
        hdr.setCursor(Qt.SizeAllCursor)
        root.addWidget(hdr)

        lock_row = QHBoxLayout()
        self.chk_player_lock = QCheckBox("Player Lock")
        self.chk_player_lock.setToolTip("Lock to selected player and skip to next round after death.")
        self.chk_player_lock.toggled.connect(self._on_player_lock_changed)
        lock_row.addWidget(self.chk_player_lock)
        lock_row.addStretch(1)
        root.addLayout(lock_row)

        self.cmb_lock_player = QComboBox()
        self.cmb_lock_player.currentIndexChanged.connect(self._on_player_lock_changed)
        root.addWidget(self.cmb_lock_player)

        death_delay_row = QHBoxLayout()
        lbl_delay = QLabel("Death Wait")
        lbl_delay.setStyleSheet("color: #8c96a6; font-size: 11px;")
        death_delay_row.addWidget(lbl_delay)
        death_delay_row.addStretch(1)

        self.cmb_lock_delay = QComboBox()
        self.cmb_lock_delay.setFixedWidth(116)
        self.cmb_lock_delay.setToolTip("Seconds to wait after the locked player dies before skipping to the next round.")
        for sec in range(PLAYER_LOCK_DEATH_DELAY_MIN, PLAYER_LOCK_DEATH_DELAY_MAX + 1):
            label = "0s (Instant)" if sec == 0 else f"{sec}s"
            self.cmb_lock_delay.addItem(label, sec)
        d_idx = self.cmb_lock_delay.findData(
            int(self.overlay.cfg.get("player_lock_delay", PLAYER_LOCK_DEATH_DELAY_DEFAULT))
        )
        if d_idx >= 0:
            self.cmb_lock_delay.setCurrentIndex(d_idx)
        self.cmb_lock_delay.currentIndexChanged.connect(self._on_player_lock_changed)
        death_delay_row.addWidget(self.cmb_lock_delay)
        root.addLayout(death_delay_row)

        round_lead_row = QHBoxLayout()
        lbl_round_lead = QLabel("Round Start")
        lbl_round_lead.setStyleSheet("color: #8c96a6; font-size: 11px;")
        round_lead_row.addWidget(lbl_round_lead)
        round_lead_row.addStretch(1)

        self.cmb_round_lead = QComboBox()
        self.cmb_round_lead.setFixedWidth(116)
        self.cmb_round_lead.addItem("Auto", PLAYER_LOCK_ROUND_LEAD_AUTO)
        self.cmb_round_lead.setItemData(0, PLAYER_LOCK_ROUND_LEAD_AUTO_TOOLTIP, Qt.ToolTipRole)
        for sec in range(PLAYER_LOCK_ROUND_LEAD_MIN, PLAYER_LOCK_ROUND_LEAD_MAX + 1):
            if sec == 0:
                label = "0s (Instant)"
            elif sec == PLAYER_LOCK_ROUND_LEAD_MAX:
                label = f"{sec}s (No skip)"
            else:
                label = f"{sec}s"
            self.cmb_round_lead.addItem(label, sec)
        rl_idx = self.cmb_round_lead.findData(
            _normalize_round_lead(self.overlay.cfg.get("player_lock_round_lead", PLAYER_LOCK_ROUND_LEAD_DEFAULT))
        )
        if rl_idx >= 0:
            self.cmb_round_lead.setCurrentIndex(rl_idx)
        self._update_round_lead_tooltip()
        self.cmb_round_lead.currentIndexChanged.connect(self._on_player_lock_changed)
        round_lead_row.addWidget(self.cmb_round_lead)
        root.addLayout(round_lead_row)

        round_row = QHBoxLayout()
        self.btn_prev_round = QPushButton("◀ Round")
        self.btn_prev_round.clicked.connect(lambda: self._on_remote_round(-1))
        round_row.addWidget(self.btn_prev_round, 1)

        self.btn_next_round = QPushButton("Round ▶")
        self.btn_next_round.clicked.connect(lambda: self._on_remote_round(1))
        round_row.addWidget(self.btn_next_round, 1)
        root.addLayout(round_row)

        kill_row = QHBoxLayout()
        self.btn_prev_kill = QPushButton("◀ Kill")
        self.btn_prev_kill.setToolTip("Jump to previous kill of locked player")
        self.btn_prev_kill.clicked.connect(lambda: self._on_remote_kill(-1))
        kill_row.addWidget(self.btn_prev_kill, 1)

        self.btn_next_kill = QPushButton("Kill ▶")
        self.btn_next_kill.setToolTip("Jump to next kill of locked player")
        self.btn_next_kill.clicked.connect(lambda: self._on_remote_kill(1))
        kill_row.addWidget(self.btn_next_kill, 1)
        root.addLayout(kill_row)

        self.info_lbl = QLabel("")
        self.info_lbl.setAlignment(Qt.AlignCenter)
        self.info_lbl.setMinimumHeight(16)
        self.info_lbl.setStyleSheet("color: #9aa4b2; font-size: 11px;")
        root.addWidget(self.info_lbl)

        sep_voice = QWidget()
        sep_voice.setFixedHeight(1)
        sep_voice.setStyleSheet("background-color: #2a2f38;")
        root.addWidget(sep_voice)

        voice_hdr_row = QHBoxLayout()
        voice_hdr_row.setSpacing(6)
        sec_voice = QLabel("Voice")
        sec_voice.setProperty("class", "sec")
        voice_hdr_row.addWidget(sec_voice)
        self.voice_status_lbl = QLabel("")
        self.voice_status_lbl.setStyleSheet("color: #8c96a6; font-size: 11px;")
        voice_hdr_row.addWidget(self.voice_status_lbl, 1)
        self.btn_voice_reset = QPushButton("Reset")
        self.btn_voice_reset.setToolTip("Clear all Mute / Solo overrides")
        self.btn_voice_reset.setCursor(Qt.PointingHandCursor)
        self.btn_voice_reset.setStyleSheet(
            "QPushButton { background: #1f2329; border: 1px solid #303640; color: #b8c2d0; padding: 2px 7px; font-size: 11px; }"
            "QPushButton:hover { background: #282d35; border-color: #487bb0; color: #f0f4f8; }"
            "QPushButton:disabled { background: #181b20; color: #4c535e; border-color: #22262e; }"
        )
        self.btn_voice_reset.clicked.connect(self.overlay.clear_voice_mixer)
        voice_hdr_row.addWidget(self.btn_voice_reset)
        root.addLayout(voice_hdr_row)

        voice_row = QHBoxLayout()
        voice_row.setSpacing(4)
        lbl_comms = QLabel("Comms")
        lbl_comms.setMinimumWidth(48)
        voice_row.addWidget(lbl_comms)
        self._voice_mode_btns: dict[str, QPushButton] = {}
        for v_mode, v_label, v_tip in (
            ("off", "Off", "Disable demo voice chat"),
            ("team", "Team", "Listen to current POV player and teammates only"),
            ("all", "All", "Listen to all players on both teams"),
        ):
            btn = QPushButton(v_label)
            btn.setToolTip(v_tip)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, m=v_mode: self.overlay.set_voice_mode(m))
            self._voice_mode_btns[v_mode] = btn
            voice_row.addWidget(btn, 1)
        root.addLayout(voice_row)

        self.chk_voice_hud = QCheckBox("Speaker HUD")
        self.chk_voice_hud.setToolTip("Show bottom-left speaker indicator (drag or scroll in Settings to move/resize).")
        self.chk_voice_hud.setChecked(bool(self.overlay.cfg.get("voice_hud_enabled", True)))
        self.chk_voice_hud.toggled.connect(lambda val: self.overlay.set_voice_hud_enabled(bool(val)))
        root.addWidget(self.chk_voice_hud)

        reaction_row = QHBoxLayout()
        reaction_row.setSpacing(6)
        self.chk_voice_reaction = QCheckBox("Enemy Reaction")
        self.chk_voice_reaction.setToolTip(
            "Briefly unmute enemies you kill in Team mode to hear their reaction."
        )
        self.chk_voice_reaction.setChecked(bool(self.overlay.cfg.get("voice_enemy_reaction", False)))
        self.chk_voice_reaction.toggled.connect(lambda val: self.overlay.set_voice_enemy_reaction(bool(val)))
        reaction_row.addWidget(self.chk_voice_reaction, 1)

        self.cmb_voice_reaction_sec = QComboBox()
        self.cmb_voice_reaction_sec.setFixedWidth(68)
        self.cmb_voice_reaction_sec.setToolTip("Duration to unmute a killed enemy.")
        for sec in range(VOICE_REACTION_SEC_MIN, VOICE_REACTION_SEC_MAX + 1):
            self.cmb_voice_reaction_sec.addItem(f"{sec}s", sec)
        r_idx = self.cmb_voice_reaction_sec.findData(
            int(self.overlay.cfg.get("voice_enemy_reaction_sec", VOICE_REACTION_SEC_DEFAULT))
        )
        if r_idx >= 0:
            self.cmb_voice_reaction_sec.setCurrentIndex(r_idx)
        self.cmb_voice_reaction_sec.currentIndexChanged.connect(self._on_voice_reaction_sec_changed)
        reaction_row.addWidget(self.cmb_voice_reaction_sec)
        root.addLayout(reaction_row)

        self.voice_scroll = QScrollArea()
        self.voice_scroll.setObjectName("voiceMixerScroll")
        self.voice_scroll.setWidgetResizable(True)
        self.voice_scroll.setFrameShape(QFrame.NoFrame)
        self.voice_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.voice_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._mixer_body = QWidget()
        self._mixer_body.setObjectName("voiceMixerBody")
        self._mixer_layout = QVBoxLayout(self._mixer_body)
        self._mixer_layout.setContentsMargins(0, 2, 2, 2)
        self._mixer_layout.setSpacing(2)
        self.voice_scroll.setWidget(self._mixer_body)
        root.addWidget(self.voice_scroll)

        self.setFixedWidth(284)
        self.populate_players(self.overlay.players)
        localize_tree(self)

    def _rebuild_voice_mixer(self, players: list[dict]):
        while self._mixer_layout.count():
            item = self._mixer_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self._mixer_rows.clear()
        self._last_voice_ui_sig = None

        if not players:
            empty_lbl = QLabel(tr("No players found"))
            empty_lbl.setStyleSheet("color: #6b7380; font-size: 11px; padding: 4px 2px;")
            self._mixer_layout.addWidget(empty_lbl)
            self.voice_scroll.setFixedHeight(28)
            return

        ct_list = sorted((p for p in players if int(p.get("init_team", 0)) == 3), key=lambda p: str(p.get("name", "")).lower())
        t_list = sorted((p for p in players if int(p.get("init_team", 0)) == 2), key=lambda p: str(p.get("name", "")).lower())
        other_list = sorted((p for p in players if int(p.get("init_team", 0)) not in (2, 3)), key=lambda p: str(p.get("name", "")).lower())
        groups = [g for g in (ct_list, t_list, other_list) if g]

        row_count = 0
        gap_count = max(0, len(groups) - 1)
        for g_idx, grp in enumerate(groups):
            if g_idx > 0:
                spacer = QWidget()
                spacer.setFixedHeight(4)
                spacer.setStyleSheet("background: transparent;")
                self._mixer_layout.addWidget(spacer)
            for p in grp:
                p_idx = int(p.get("idx", 0))
                raw_name = str(p.get("name", "Player"))
                row_w = QWidget()
                row_l = QHBoxLayout(row_w)
                row_l.setContentsMargins(2, 1, 2, 1)
                row_l.setSpacing(5)

                dot_lbl = QLabel()
                dot_lbl.setFixedSize(8, 8)
                dot_lbl.setStyleSheet("background: #9aa4b2; border-radius: 4px;")
                row_l.addWidget(dot_lbl)

                name_lbl = QLabel()
                name_lbl.setMinimumWidth(0)
                name_font = name_lbl.font()
                name_font.setPixelSize(11)
                name_font.setWeight(QFont.DemiBold)
                name_lbl.setFont(name_font)
                elided_name = QFontMetrics(name_font).elidedText(raw_name, Qt.ElideRight, 180)
                name_lbl.setText(elided_name)
                if elided_name != raw_name:
                    name_lbl.setToolTip(raw_name)
                row_l.addWidget(name_lbl, 1)

                btn_m = QPushButton("M")
                btn_m.setFixedSize(22, 19)
                btn_m.setCursor(Qt.PointingHandCursor)
                btn_m.setToolTip(tr("Mute player"))
                btn_m.clicked.connect(lambda _=False, pid=p_idx: self.overlay.toggle_voice_mute(pid))
                row_l.addWidget(btn_m)

                btn_s = QPushButton("S")
                btn_s.setFixedSize(22, 19)
                btn_s.setCursor(Qt.PointingHandCursor)
                btn_s.setToolTip(tr("Solo player (hear soloed players only)"))
                btn_s.clicked.connect(lambda _=False, pid=p_idx: self.overlay.toggle_voice_solo(pid))
                row_l.addWidget(btn_s)

                self._mixer_layout.addWidget(row_w)
                self._mixer_rows[p_idx] = (dot_lbl, name_lbl, elided_name, btn_m, btn_s)
                row_count += 1

        content_h = row_count * 23 + gap_count * 6 + 6
        self.voice_scroll.setFixedHeight(min(252, max(28, content_h)))

    def _on_voice_reaction_sec_changed(self):
        val = self.cmb_voice_reaction_sec.currentData()
        if val is not None:
            self.overlay.set_voice_enemy_reaction_sec(int(val))

    def refresh_voice_ui(self):
        vmode = str(self.overlay.cfg.get("voice_mode", "team"))
        hud_on = bool(self.overlay.cfg.get("voice_hud_enabled", True))
        reaction_on = bool(self.overlay.cfg.get("voice_enemy_reaction", False))
        reaction_sec = max(
            VOICE_REACTION_SEC_MIN,
            min(
                VOICE_REACTION_SEC_MAX,
                int(self.overlay.cfg.get("voice_enemy_reaction_sec", VOICE_REACTION_SEC_DEFAULT)),
            ),
        )
        muted = frozenset(self.overlay._voice_muted)
        solo = frozenset(self.overlay._voice_solo)
        allowed, use_all = self.overlay._effective_voice_pidxs()
        reaction_map = self.overlay._active_enemy_reaction_map()
        meta = self.overlay._get_player_frame_meta()
        meta_sig = tuple(sorted((pid, meta[pid][0], meta[pid][2]) for pid in meta))
        sig = (
            vmode,
            hud_on,
            reaction_on,
            reaction_sec,
            muted,
            solo,
            frozenset(allowed),
            frozenset(reaction_map.keys()),
            use_all,
            meta_sig,
        )
        if sig == self._last_voice_ui_sig:
            return
        self._last_voice_ui_sig = sig

        for m_key, btn in self._voice_mode_btns.items():
            if m_key == vmode and not (solo and m_key != "off"):
                btn.setStyleSheet(
                    "QPushButton { background: #335d8a; border: 1px solid #487bb0; color: #f0f4f8; font-weight: 600; padding: 3px 6px; }"
                    "QPushButton:hover { background: #3d6da1; }"
                )
            elif m_key == vmode:
                btn.setStyleSheet(
                    "QPushButton { background: #26394d; border: 1px solid #3c5b7c; color: #c8d6e5; font-weight: 600; padding: 3px 6px; }"
                    "QPushButton:hover { background: #2f465e; }"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton { background: #1f2329; border: 1px solid #303640; color: #b8c2d0; font-weight: normal; padding: 3px 6px; }"
                    "QPushButton:hover { background: #282d35; border-color: #487bb0; }"
                )

        self.chk_voice_hud.blockSignals(True)
        self.chk_voice_hud.setChecked(hud_on)
        self.chk_voice_hud.blockSignals(False)

        self.chk_voice_reaction.blockSignals(True)
        self.chk_voice_reaction.setChecked(reaction_on)
        self.chk_voice_reaction.blockSignals(False)

        r_idx = self.cmb_voice_reaction_sec.findData(reaction_sec)
        if r_idx >= 0 and self.cmb_voice_reaction_sec.currentIndex() != r_idx:
            self.cmb_voice_reaction_sec.blockSignals(True)
            self.cmb_voice_reaction_sec.setCurrentIndex(r_idx)
            self.cmb_voice_reaction_sec.blockSignals(False)
        self.cmb_voice_reaction_sec.setEnabled(reaction_on)

        self.btn_voice_reset.setEnabled(bool(muted or solo))
        status_parts: list[str] = []
        if solo:
            status_parts.append(tr(f"Solo: {len(solo)}"))
        if muted:
            status_parts.append(tr(f"Muted: {len(muted)}"))
        if reaction_map:
            status_parts.append(tr(f"Reaction: {len(reaction_map)}"))
        self.voice_status_lbl.setText(" · ".join(status_parts))

        m_off_css = (
            "QPushButton { background: #1f2329; border: 1px solid #303640; border-radius: 3px; "
            "color: #7c8594; font-size: 10px; font-weight: 600; padding: 0px; }"
            "QPushButton:hover { background: #282d35; border-color: #487bb0; color: #dcdfe4; }"
        )
        m_on_css = (
            "QPushButton { background: #9e343b; border: 1px solid #d45b63; border-radius: 3px; "
            "color: #ffffff; font-size: 10px; font-weight: 700; padding: 0px; }"
            "QPushButton:hover { background: #b43c44; }"
        )
        s_off_css = m_off_css
        s_on_css = (
            "QPushButton { background: #a87b22; border: 1px solid #e0b048; border-radius: 3px; "
            "color: #ffffff; font-size: 10px; font-weight: 700; padding: 0px; }"
            "QPushButton:hover { background: #bf8d28; }"
        )

        init_teams = {int(p["idx"]): int(p.get("init_team", 0)) for p in self.overlay.players}
        for p_idx, (dot_lbl, name_lbl, _, btn_m, btn_s) in self._mixer_rows.items():
            if p_idx in meta:
                p_team, _, p_color = meta[p_idx]
            else:
                p_team = init_teams.get(p_idx, 0)
                p_color = "gray"

            dot_col = VOICE_PLAYER_COLORS.get(p_color, VOICE_PLAYER_COLORS["gray"])
            audible = vmode != "off" and (use_all or p_idx in allowed)
            dot_a = 240 if audible else 85
            dot_lbl.setStyleSheet(
                f"background: rgba({dot_col.red()},{dot_col.green()},{dot_col.blue()},{dot_a}); border-radius: 4px;"
            )

            if p_idx in reaction_map:
                name_lbl.setStyleSheet(
                    "color: #ff747c; font-size: 11px; font-weight: 600;"
                )
            elif audible:
                t_col = HUD_TEAM_COLORS.get(p_team, QColor(220, 224, 232))
                name_lbl.setStyleSheet(
                    f"color: rgb({t_col.red()},{t_col.green()},{t_col.blue()}); font-size: 11px; font-weight: 600;"
                )
            elif p_idx in muted:
                name_lbl.setStyleSheet(
                    "color: #5d6572; font-size: 11px; font-weight: 600; text-decoration: line-through;"
                )
            else:
                name_lbl.setStyleSheet("color: #5d6572; font-size: 11px; font-weight: 600;")

            btn_m.setStyleSheet(m_on_css if p_idx in muted else m_off_css)
            btn_s.setStyleSheet(s_on_css if p_idx in solo else s_off_css)

    def populate_players(self, players: list[dict]):
        prev_sid = str(self.cmb_lock_player.currentData() or "")
        self.cmb_lock_player.blockSignals(True)
        self.chk_player_lock.blockSignals(True)
        self.cmb_lock_player.clear()

        if not players:
            self.cmb_lock_player.addItem(tr("No players found"), "")
            self.cmb_lock_player.setEnabled(False)
            self.chk_player_lock.setChecked(False)
            self.chk_player_lock.setEnabled(False)
        else:
            ordered = sorted(players, key=lambda p: str(p.get("name", "")).lower())
            for p in ordered:
                self.cmb_lock_player.addItem(str(p.get("name", "Player")), str(p.get("steamid", "")))
            idx = self.cmb_lock_player.findData(prev_sid) if prev_sid else -1
            if idx >= 0:
                self.cmb_lock_player.setCurrentIndex(idx)
            else:
                self.chk_player_lock.setChecked(False)
                pov_pl = next((p for p in ordered if p.get("idx") == self.overlay.pov_idx), None)
                if pov_pl is not None:
                    pov_idx = self.cmb_lock_player.findData(str(pov_pl.get("steamid", "")))
                    if pov_idx >= 0:
                        self.cmb_lock_player.setCurrentIndex(pov_idx)
            self.cmb_lock_player.setEnabled(True)
            self.chk_player_lock.setEnabled(True)

        self.cmb_lock_player.blockSignals(False)
        self.chk_player_lock.blockSignals(False)
        self._rebuild_voice_mixer(players)
        self._sync_player_lock()
        self.refresh_voice_ui()

    def _update_round_lead_tooltip(self):
        if self.cmb_round_lead.currentData() == PLAYER_LOCK_ROUND_LEAD_AUTO:
            self.cmb_round_lead.setToolTip(tr(f"Auto: {PLAYER_LOCK_ROUND_LEAD_AUTO_TOOLTIP}"))
        else:
            self.cmb_round_lead.setToolTip(tr(
                "Freezetime seconds remaining when jumping into a round (Auto = 1s before first voice comm, 0s = instant start, 20s = don't skip freezetime)."
            ))

    def _sync_player_lock(self):
        enabled = self.chk_player_lock.isChecked()
        sid = str(self.cmb_lock_player.currentData() or "")
        delay_raw = self.cmb_lock_delay.currentData()
        delay_sec = PLAYER_LOCK_DEATH_DELAY_DEFAULT if delay_raw is None else int(delay_raw)
        round_lead = _normalize_round_lead(self.cmb_round_lead.currentData())
        self.overlay.set_player_lock(enabled and bool(sid), sid, float(delay_sec), round_lead)
        self._update_buttons()
        self.refresh_info()
        self.refresh_voice_ui()

    def _on_player_lock_changed(self):
        changed = False
        delay_val = self.cmb_lock_delay.currentData()
        if delay_val is not None:
            clamped_delay = max(PLAYER_LOCK_DEATH_DELAY_MIN, min(PLAYER_LOCK_DEATH_DELAY_MAX, int(delay_val)))
            if int(self.overlay.cfg.get("player_lock_delay", PLAYER_LOCK_DEATH_DELAY_DEFAULT)) != clamped_delay:
                self.overlay.cfg["player_lock_delay"] = clamped_delay
                changed = True
        lead_val = self.cmb_round_lead.currentData()
        if lead_val is not None:
            norm_lead = _normalize_round_lead(lead_val)
            if self.overlay.cfg.get("player_lock_round_lead") != norm_lead:
                self.overlay.cfg["player_lock_round_lead"] = norm_lead
                changed = True
        self._update_round_lead_tooltip()
        if changed:
            self.overlay._save_cfg()
        self._feedback_text = ""
        self._feedback_until = 0.0
        self._sync_player_lock()

    def _update_buttons(self):
        has_rounds = bool(self.overlay.rounds)
        self.btn_prev_round.setEnabled(has_rounds)
        self.btn_next_round.setEnabled(has_rounds)
        lock_active = bool(self.chk_player_lock.isChecked() and self.cmb_lock_player.currentData())
        has_kills = lock_active and self.overlay.locked_kill_count() > 0
        self.btn_prev_kill.setEnabled(has_kills)
        self.btn_next_kill.setEnabled(has_kills)

    def _set_feedback(self, text: str, duration: float = 1.8):
        self._feedback_text = text
        self._feedback_until = time.perf_counter() + duration
        self.refresh_info()

    def refresh_info(self):
        now = time.perf_counter()
        if self._feedback_text and now < self._feedback_until:
            text = self._feedback_text
        else:
            self._feedback_text = ""
            self._feedback_until = 0.0
            parts: list[str] = []
            round_info = self.overlay.current_round_info()
            if round_info is not None:
                parts.append(tr(f"Round {round_info[0]} / {round_info[1]}"))
            kill_info = self.overlay.current_locked_kill_info()
            if kill_info is not None:
                parts.append(tr(f"Kill {kill_info[0]} / {kill_info[1]}"))
            text = "  ·  ".join(parts)
        if text != self._last_info_text:
            self._last_info_text = text
            self.info_lbl.setText(text)

    def refresh_state(self):
        delay_sec = max(
            PLAYER_LOCK_DEATH_DELAY_MIN,
            min(
                PLAYER_LOCK_DEATH_DELAY_MAX,
                int(self.overlay.cfg.get("player_lock_delay", PLAYER_LOCK_DEATH_DELAY_DEFAULT)),
            ),
        )
        d_idx = self.cmb_lock_delay.findData(delay_sec)
        if d_idx >= 0 and self.cmb_lock_delay.currentIndex() != d_idx:
            self.cmb_lock_delay.blockSignals(True)
            self.cmb_lock_delay.setCurrentIndex(d_idx)
            self.cmb_lock_delay.blockSignals(False)

        round_lead = _normalize_round_lead(
            self.overlay.cfg.get("player_lock_round_lead", PLAYER_LOCK_ROUND_LEAD_DEFAULT)
        )
        rl_idx = self.cmb_round_lead.findData(round_lead)
        if rl_idx >= 0 and self.cmb_round_lead.currentIndex() != rl_idx:
            self.cmb_round_lead.blockSignals(True)
            self.cmb_round_lead.setCurrentIndex(rl_idx)
            self.cmb_round_lead.blockSignals(False)
        self._update_round_lead_tooltip()

        self._update_buttons()
        self.refresh_info()
        self.refresh_voice_ui()

    def _on_remote_round(self, delta: int):
        self._feedback_text = ""
        self._feedback_until = 0.0
        self.overlay.jump_locked_round(delta)
        self.refresh_info()

    def _on_remote_kill(self, delta: int):
        res = self.overlay.jump_locked_kill(delta)
        if res is not None:
            self._feedback_text = ""
            self._feedback_until = 0.0
            self.refresh_info()
        else:
            self._set_feedback(tr("No next kill") if delta > 0 else tr("No previous kill"))

    def position_beside(self, settings_win: RadarSettingsWindow):
        screen = QApplication.primaryScreen().availableGeometry()
        self.adjustSize()
        x = settings_win.x() + settings_win.width() + 12
        if x + self.width() > screen.right() + 1:
            x = max(screen.left(), settings_win.x() - self.width() - 12)
        y = max(screen.top(), min(settings_win.y(), screen.bottom() + 1 - self.height()))
        self.move(x, y)
        self._positioned_once = True

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_origin = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_origin is not None and (event.buttons() & Qt.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_origin)

    def mouseReleaseEvent(self, event):
        self._drag_origin = None


class TruePovOverlay(QWidget):
    def __init__(self, data: dict, radar_pixmap: QPixmap, lower_pixmap: QPixmap | None, sync_state: SyncState, netcon: NetconWorker):
        super().__init__()
        self.sync_state = sync_state
        self.netcon = netcon

        self.cfg = {
            "rel_x": -0.0161,
            "rel_y": 0.0056,
            "rel_size": 0.6139,
            "radar_scale": 0.50,
            "icon_scale": 1.10,
            "radar_enabled": True,
            "rotate": True,
            "always_centered": True,
            "square": True,
            "stretch_43": False,
            "bg_alpha": 0.55,
            "key_enemies": "F7",
            "key_settings": "F8",
            "key_lock": "F1",
            "key_edit": "F2",
            "show_enemies": True,
            "xray": True,
            "solid_crosshair": True,
            "showimpacts": True,
            "lock_auto_skip": True,
            "spray_enabled": False,
            "spray_rel_x": 0.5807,
            "spray_rel_y": 0.5454,
            "spray_scale": 1.00,
            "impacts_enabled": False,
            "impacts_rel_x": 0.6844,
            "impacts_rel_y": 0.5454,
            "impacts_scale": 1.00,
            "impbtn_enabled": True,
            "impbtn_rel_x": 0.8318,
            "impbtn_rel_y": 0.4509,
            "impbtn_scale": 1.00,
            "cammode_enabled": True,
            "cammode_rel_x": 0.8318,
            "cammode_rel_y": 0.4148,
            "cammode_scale": 1.00,
            "aimlines": False,
            "aimbtn_enabled": True,
            "aimbtn_rel_x": 0.8318,
            "aimbtn_rel_y": 0.4870,
            "aimbtn_scale": 1.00,
            **{key: default for key, (_, default, _) in AIM_CFG_LIMITS.items()},
            "ring_enabled": True,
            **RING_DEFAULTS,
            "playerbar_enabled": True,
            "playerbar_rel_x": 0.311,
            "playerbar_rel_y": 0.053,
            "playerbar_rel_w": 0.378,
            "playerbar_rel_h": 0.072,
            "quickbar_enabled": True,
            "quickbar_rel_x": 0.004,
            "quickbar_rel_y": 0.004,
            "quickbar_scale": 1.00,
            "keys_enabled": True,
            "keys_rel_x": 0.4276,
            "keys_rel_y": 0.6028,
            "keys_scale": 1.00,
            "mouse_enabled": True,
            "mouse_style": "pad",
            "mouse_window_sec": MOUSE_WINDOW_DEFAULT,
            "strafe_enabled": True,
            "strafe_rel_x": 0.0042,
            "strafe_rel_y": 0.5852,
            "strafe_scale": 1.62,
            "strafe_style": "graph",
            "strafe_width": STRAFE_WIDTH_DEFAULT,
            "hud_alpha": 0.60,
            "strafe_window_sec": STRAFE_TIME_DEFAULT,
            "radar_utility": True,
            "weapon_icons": True,
            "fullmap_hide_game": True,
            "flash_enabled": True,
            "flash_rel_x": 0.3229,
            "flash_rel_y": 0.6481,
            "flash_scale": 1.00,
            "next_round_enabled": True,
            "next_round_rel_x": 0.25,
            "next_round_rel_y": 0.0009,
            "next_round_scale": 1.00,
            "nade_chat_enabled": True,
            "nade_chat_rel_x": 0.0042,
            "nade_chat_rel_y": 0.7204,
            "nade_chat_scale": 1.39,
            "voice_mode": "all",
            "voice_hud_enabled": True,
            "voice_rel_x": 0.0042,
            "voice_rel_y": 0.7861,
            "voice_scale": 1.00,
            "voice_enemy_reaction": False,
            "voice_enemy_reaction_sec": VOICE_REACTION_SEC_DEFAULT,
            "hud_color": 1,
            "player_lock_delay": PLAYER_LOCK_DEATH_DELAY_DEFAULT,
            "player_lock_round_lead": PLAYER_LOCK_ROUND_LEAD_DEFAULT,
        }
        if CONFIG_PATH.exists():
            try:
                loaded = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                self.cfg.update({k: v for k, v in loaded.items() if k in self.cfg})
            except Exception:
                pass
        try:
            self.cfg["player_lock_delay"] = max(
                PLAYER_LOCK_DEATH_DELAY_MIN,
                min(PLAYER_LOCK_DEATH_DELAY_MAX, int(self.cfg.get("player_lock_delay", PLAYER_LOCK_DEATH_DELAY_DEFAULT))),
            )
        except (ValueError, TypeError):
            self.cfg["player_lock_delay"] = PLAYER_LOCK_DEATH_DELAY_DEFAULT
        self.cfg["player_lock_round_lead"] = _normalize_round_lead(
            self.cfg.get("player_lock_round_lead", PLAYER_LOCK_ROUND_LEAD_DEFAULT)
        )
        if self.cfg.get("voice_mode") not in VOICE_MODES:
            self.cfg["voice_mode"] = "all"
        if self.cfg.get("strafe_style") not in STRAFE_STYLES:
            self.cfg["strafe_style"] = "gauge"
        if self.cfg.get("mouse_style") not in MOUSE_STYLES:
            self.cfg["mouse_style"] = "pad"
        try:
            self.cfg["mouse_window_sec"] = max(
                MOUSE_WINDOW_MIN,
                min(MOUSE_WINDOW_MAX, round(float(self.cfg.get("mouse_window_sec", MOUSE_WINDOW_DEFAULT)), 1)),
            )
        except (ValueError, TypeError):
            self.cfg["mouse_window_sec"] = MOUSE_WINDOW_DEFAULT
        try:
            self.cfg["strafe_width"] = max(
                STRAFE_WIDTH_MIN,
                min(STRAFE_WIDTH_MAX, int(round(float(self.cfg.get("strafe_width", STRAFE_WIDTH_DEFAULT))))),
            )
        except (ValueError, TypeError):
            self.cfg["strafe_width"] = STRAFE_WIDTH_DEFAULT
        try:
            self.cfg["strafe_window_sec"] = max(
                STRAFE_TIME_MIN,
                min(STRAFE_TIME_MAX, round(float(self.cfg.get("strafe_window_sec", STRAFE_TIME_DEFAULT)), 1)),
            )
        except (ValueError, TypeError):
            self.cfg["strafe_window_sec"] = STRAFE_TIME_DEFAULT
        for key, default in RING_DEFAULTS.items():
            try:
                self.cfg[key] = int(round(float(self.cfg.get(key, default))))
            except (ValueError, TypeError):
                self.cfg[key] = default
        self.cfg["ring_size"] = max(RING_SIZE_MIN, min(RING_SIZE_MAX, self.cfg["ring_size"]))
        for key, (low, default, high) in AIM_CFG_LIMITS.items():
            try:
                self.cfg[key] = max(low, min(high, float(self.cfg[key])))
            except (ValueError, TypeError):
                self.cfg[key] = default
        self.cfg["voice_enemy_reaction"] = bool(self.cfg.get("voice_enemy_reaction", False))
        self.cfg["next_round_enabled"] = bool(self.cfg.get("next_round_enabled", True))
        self.cfg["nade_chat_enabled"] = bool(self.cfg.get("nade_chat_enabled", True))
        try:
            self.cfg["voice_enemy_reaction_sec"] = max(
                VOICE_REACTION_SEC_MIN,
                min(
                    VOICE_REACTION_SEC_MAX,
                    int(self.cfg.get("voice_enemy_reaction_sec", VOICE_REACTION_SEC_DEFAULT)),
                ),
            )
        except (ValueError, TypeError):
            self.cfg["voice_enemy_reaction_sec"] = VOICE_REACTION_SEC_DEFAULT
        self.netcon.set_auto_hide_radar(bool(self.cfg.get("radar_enabled", True)))
        self.netcon.set_xray(bool(self.cfg.get("xray", False)))
        self.netcon.set_solid_crosshair(bool(self.cfg.get("solid_crosshair", True)))

        self.pov_mode = not bool(self.cfg.get("show_enemies", True))
        self.calib_mode = False
        self.demo_loading = False
        self._calib_windows = False
        self.showimpacts_on = bool(self.cfg.get("showimpacts", True))
        self.aimlines_on = bool(self.cfg.get("aimlines", False))
        self._showimpacts_pending = True
        self._xray_tick = 0.0
        self._xray_due: list[float] = []
        self.cam_mode = "first"
        self._free_view = False
        self._fullmap = False
        self._game_hidden = False
        self._fm_zoom = 1.0
        self._fm_center: tuple[float, float] | None = None
        self._fm_drag: tuple[QPointF, tuple[float, float]] | None = None
        self._radar_box = (0.0, 0.0, 1024.0, 1024.0)
        self.weapon_icons = WeaponIconCache()
        self._hide_player_hud = False
        self.drag_mode = None
        self.drag_origin = None
        self.resize_start_pos = None
        self.resize_start_size = 0
        self.last_seen: dict[int, dict] = {}
        self.last_seen_c4: dict | None = None
        self.was_spotted_before_death: set[int] = set()
        self.death_ticks: dict[int, int] = {}
        self._last_frame_floor = -1
        self._last_pos_seq = -1
        self._menu_clear_streak = 0
        self._render_live_poses: dict[int, tuple[float, float, float, float]] = {}
        self._pose_smoother = PoseSmoother()
        self._live_bomb: tuple[str, float, float, float, str] | None = None
        self._glyph_path_cache: dict[tuple[str, int], QPainterPath] = {}
        self._lock_enabled: bool = False
        self._lock_target_sid: str = ""
        self._lock_target_idx: int | None = None
        self._spec_request: tuple[str, float, int, int | None] | None = None
        self._lock_death_delay: float = float(self.cfg["player_lock_delay"])
        init_round_lead = self.cfg["player_lock_round_lead"]
        self._lock_round_lead_auto: bool = init_round_lead == PLAYER_LOCK_ROUND_LEAD_AUTO
        self._lock_round_lead: float = (
            float(PLAYER_LOCK_ROUND_LEAD_FALLBACK_SEC)
            if self._lock_round_lead_auto
            else float(init_round_lead)
        )
        self._round_entry_cache_key: tuple | None = None
        self._round_entry_cache: list[int] = []
        self._round_next_starts: list[int | None] = []
        self._round_start_ticks: list[int] = []
        self._lock_rounds: list[tuple[int, int, int | None, bool, int | None]] = []
        self._lock_kills: list[int] = []
        self._lock_last_kill_idx: int | None = None
        self._lock_jump_cooldown_until: float = 0.0
        self._lock_pending_target_tick: int | None = None
        self._lock_jump_sent_ts: float = 0.0
        self._lock_auto_jumped_target: int | None = None
        self._lock_auto_jumped_ts: float = 0.0
        self._lock_auto_jump_retries: int = 0
        self._lock_last_enforce_ts: float = 0.0
        self._lock_last_mode_ts: float = 0.0
        self._lock_prev_tick: int | None = None
        self._lock_seen_on_target: bool = False
        self._lock_spec_cmd_ts: float = 0.0
        self._lock_retarget_quiet: bool = False
        self._lock_spec_attempt: int = 0
        self._last_voice_mask: tuple[int, int] | None = None
        self._last_voice_netcon: bool = False
        self._last_voice_in_menu: bool = True
        self._voice_muted: set[int] = set()
        self._voice_solo: set[int] = set()
        self._voice_spectating_player: bool = True
        self._radar_size: int = 350

        self._init_demo_state(data, radar_pixmap, lower_pixmap)

        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowTransparentForInput
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)

        self.move(20, 20)
        self._resize_by_height(350)
        self.keystroke_overlay = KeystrokeOverlay(self)
        self.aim_trail_overlay = AimTrailOverlay(self)
        self.strafe_overlay = StrafeOverlay(self)
        self.flash_overlay = UtilityHitOverlay(self)
        self.voice_overlay = VoiceOverlay(self)
        self.next_round_overlay = NextRoundOverlay(self)
        self.nade_chat_overlay = NadeChatOverlay(self)
        self.player_bar = PlayerBarOverlay(self)
        self.spray_overlay = SprayOverlay(self)
        self.impact_overlay = ImpactOverlay(self)
        self.ready_ring = ReadyRingOverlay(self)
        self.impacts_button = ShowImpactsButtonOverlay(self)
        self.aimlines_button = AimLinesButtonOverlay(self)
        self.aim_lines_overlay = AimLinesOverlay(self)
        self.cam_buttons = CameraModeOverlay(self)
        self.map_button = RadarMapButton(self)
        self.quick_bar = QuickBarOverlay(self)
        self.settings_win = RadarSettingsWindow(self)
        self.remote_win = DemoRemoteWindow(self)
        int(self.winId())
        if self.cfg.get("radar_enabled", True):
            self.show()
            self._apply_win32_styles(click_through=True)
        else:
            self.hide()
        self._register_hotkeys()

        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._on_tick)
        self.timer.start(8)

    def _x_stretch(self) -> float:
        return 1.33 if (self.cfg.get("stretch_43", False) and not self._fullmap) else 1.0

    def _square_view(self) -> bool:
        return self._fullmap or bool(self.cfg.get("square", False))

    def toggle_fullmap(self):
        """Режим анализа: миникарта на весь экран поверх игры, снизу остаётся панель демки CS2.

        В этом режиме окно ловит мышь (колёсико приближает, перетаскивание двигает карту), но фокус у CS2 не забирает.
        """
        self._fullmap = not self._fullmap
        self._fm_zoom, self._fm_center, self._fm_drag = 1.0, None, None
        self._sync_game_hidden()
        if not self.calib_mode:
            self.setWindowFlag(Qt.WindowTransparentForInput, not self._fullmap)
            if self._fullmap or self.cfg.get("radar_enabled", True):
                self.show()
                _apply_win32_overlay_styles(int(self.winId()), click_through=not self._fullmap, no_activate=True)
        self.map_button.update()
        self._on_tick()
        for ov in (self.quick_bar, self.voice_overlay, self.nade_chat_overlay, self.next_round_overlay, self.map_button):
            if ov.isVisible():
                ov.raise_()

    def _fullmap_view(self) -> tuple[float, float, float, QRectF]:
        """Вид режима анализа: (масштаб, центр вида в пикселях радара по x и y, область карты между боковыми панелями).

        Непрозрачная часть радара вписывается по высоте окна, а если тогда не остаётся FULLMAP_MIN_SIDE под панели,
        то по ширине; колёсико увеличивает масштаб в _fm_zoom раз, и центр не уводит вид за края карты.
        """
        w, h = float(self.width()), float(self.height())
        x0, y0, x1, y1 = self._radar_box
        bw, bh = max(1.0, x1 - x0), max(1.0, y1 - y0)
        base = min(h / bh, w * (1.0 - 2.0 * FULLMAP_MIN_SIDE) / bw)
        area_w = min(w, bw * base)
        area = QRectF((w - area_w) / 2.0, 0.0, area_w, h)
        zoom = base * self._fm_zoom
        cx, cy = self._fm_center or ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
        half_w, half_h = area_w / 2.0 / zoom, h / 2.0 / zoom
        cx = (x0 + x1) / 2.0 if 2.0 * half_w >= bw else max(x0 + half_w, min(x1 - half_w, cx))
        cy = (y0 + y1) / 2.0 if 2.0 * half_h >= bh else max(y0 + half_h, min(y1 - half_h, cy))
        return zoom, cx, cy, area

    def _sync_game_hidden(self):
        """В режиме анализа CS2 не рисует мир: под полупрозрачной панелью демки чёрный фон, а не мельтешащая игра.

        Это читерские переменные (в демке читы локальные): в конфиг они не сохраняются и сбрасываются перезапуском игры.
        """
        hide = self._fullmap and not self.calib_mode and bool(self.cfg.get("fullmap_hide_game", True))
        if hide == self._game_hidden:
            return
        value = "0" if hide else "1"
        cmd = ("sv_cheats 1; " if hide else "") + "; ".join(f"{name} {value}" for name in FULLMAP_HIDE_CVARS)
        if self.netcon.send_cmd(cmd) or not hide:
            self._game_hidden = hide

    @staticmethod
    def _fullmap_exit_rect(area: QRectF) -> QRectF:
        """Кнопка выхода из режима анализа: в правом верхнем углу области карты, рисует её само окно карты."""
        return QRectF(area.right() - RadarMapButton.BASE_W - 8.0, 8.0, float(RadarMapButton.BASE_W), float(RadarMapButton.BASE_H))

    def _zoom_fullmap(self, pos: QPointF, steps: float):
        """Колёсико в режиме анализа: точка карты под курсором остаётся под курсором."""
        zoom, cx, cy, _ = self._fullmap_view()
        new_mul = max(1.0, min(FULLMAP_MAX_ZOOM, self._fm_zoom * FULLMAP_ZOOM_STEP ** steps))
        if new_mul == self._fm_zoom:
            return
        dx, dy = pos.x() - self.width() / 2.0, pos.y() - self.height() / 2.0
        new_zoom = zoom * new_mul / self._fm_zoom
        self._fm_center = (cx + dx / zoom - dx / new_zoom, cy + dy / zoom - dy / new_zoom)
        self._fm_zoom = new_mul
        if new_mul == 1.0:
            self._fm_center = None
        _, cx, cy, _ = self._fullmap_view()
        if self._fm_center is not None:
            self._fm_center = (cx, cy)
        self.update()

    def _active_hud_color_id(self) -> int:
        cid = int(self.cfg.get("hud_color", 1))
        return cid if cid in HUD_COLOR_BY_ID else 1

    def _resolve_hud_color(self, pov_team: int, pov_color: str) -> tuple[QColor, bool]:
        cid = self._active_hud_color_id()
        if cid == 0:
            return (HUD_TEAM_COLORS.get(pov_team, QColor(232, 232, 232)), False)
        if cid == 12:
            return (HUD_PLAYER_COLORS.get(pov_color, HUD_TEAM_COLORS.get(pov_team, QColor(232, 232, 232))), False)
        col = HUD_COLOR_BY_ID.get(cid) or QColor(232, 232, 232)
        return (col, cid in (1, 2))

    @staticmethod
    def _radar_extra_h(base_h: int) -> int:
        return max(24, int(round(base_h * 0.098)))

    def radar_size(self) -> int:
        return int(self._radar_size)

    def _resize_by_height(self, base_h: int):
        h = max(160, min(720, int(base_h)))
        self._radar_size = h
        w = int(round(h * self._x_stretch()))
        self.resize(w, h + self._radar_extra_h(h))

    @staticmethod
    def _sanitize_spec_name(name: str) -> str:
        return name.replace('"', "").replace(";", "").replace("\r", "").replace("\n", "").strip()

    def _rebuild_lock_schedule(self):
        self._lock_rounds = []
        self._lock_kills = []
        self._lock_last_kill_idx = None
        self._lock_jump_cooldown_until = 0.0
        self._lock_pending_target_tick = None
        self._lock_jump_sent_ts = 0.0
        self._lock_auto_jumped_target = None
        self._lock_auto_jumped_ts = 0.0
        self._lock_auto_jump_retries = 0
        self._lock_spec_attempt = 0
        self._lock_target_idx = self.sid_to_idx.get(self._lock_target_sid) if self._lock_target_sid else None
        if self._lock_target_idx is None:
            return

        t_idx = self._lock_target_idx
        if 0 <= t_idx < len(self.kills):
            self._lock_kills = list(self.kills[t_idx])
        for ri, r in enumerate(self.rounds):
            r_start = int(r["start_tick"])
            r_end = int(r["end_tick"])
            next_rs = self._round_next_starts[ri] if ri < len(self._round_next_starts) else None
            scan_end = max(r_start, next_rs - 1) if next_rs is not None else r_end
            i0 = bisect.bisect_left(self._frame_ticks, r_start)
            i1 = bisect.bisect_right(self._frame_ticks, scan_end)
            prev_alive: int | None = None
            death_tick: int | None = None
            ever_alive = False
            for fi in range(i0, min(i1, len(self.frames))):
                tk = int(self.frames[fi][0])
                pst = next((p for p in self.frames[fi][2] if p[0] == t_idx), None)
                al = int(pst[6]) if pst else 0
                if al == 1:
                    ever_alive = True
                if prev_alive == 1 and al == 0 and death_tick is None:
                    death_tick = tk
                prev_alive = al
            self._lock_rounds.append((r_start, r_end, death_tick, ever_alive, next_rs))

    def _infer_next_round_start_tick(self, ri: int) -> int | None:
        if ri < 0 or ri + 1 >= len(self.rounds):
            return None
        r = self.rounds[ri]
        next_r = self.rounds[ri + 1]
        raw_end = max(int(r["start_tick"]), int(r["end_tick"]) - 128)
        next_fe = int(next_r.get("freeze_end_tick", int(next_r["start_tick"]) + 192))
        if r.get("next_round_start_tick") is not None:
            nrs = int(r["next_round_start_tick"])
            if raw_end < nrs <= next_fe:
                return nrs

        i0 = bisect.bisect_left(self._frame_ticks, raw_end)
        i1 = bisect.bisect_right(self._frame_ticks, next_fe)
        prev_map: dict[int, tuple[float, float, int]] | None = None
        for fi in range(i0, min(i1, len(self.frames))):
            cur_map = {p[0]: (p[1], p[2], int(p[6])) for p in self.frames[fi][2]}
            if prev_map is not None:
                revives = 0
                teleports = 0
                for pid, (x, y, a) in cur_map.items():
                    pm = prev_map.get(pid)
                    if pm is None:
                        continue
                    px, py, pa = pm
                    if pa == 0 and a == 1:
                        revives += 1
                    elif a == 1 and pa == 1 and (x - px) ** 2 + (y - py) ** 2 > 250.0 * 250.0:
                        teleports += 1
                if revives >= 1 or teleports >= 2:
                    return int(self.frames[fi][0])
            prev_map = cur_map
        return next_fe

    def _current_round_start_tick(self, tick: int) -> int:
        if not self._round_start_ticks:
            return 0
        pos = bisect.bisect_right(self._round_start_ticks, tick) - 1
        return self._round_start_ticks[pos] if pos >= 0 else 0

    def _skip_freezetime_enabled(self) -> bool:
        return self._lock_round_lead_auto or self._lock_round_lead < float(PLAYER_LOCK_ROUND_LEAD_MAX)

    def _round_freeze_window(self, ri: int) -> tuple[int, int]:
        r = self.rounds[ri]
        freeze_end = int(r.get("freeze_end_tick", int(r["start_tick"]) + 192))
        max_lead = int(round(PLAYER_LOCK_ROUND_LEAD_MAX * self.tickrate))
        freeze_start = max(1, freeze_end - max_lead)
        if ri > 0:
            prev_nrs = self._round_next_starts[ri - 1] if (ri - 1) < len(self._round_next_starts) else None
            if prev_nrs is not None and prev_nrs < freeze_end:
                freeze_start = max(freeze_start, prev_nrs)
            else:
                freeze_start = max(freeze_start, int(self.rounds[ri - 1]["end_tick"]) + 32)
        return (freeze_start, freeze_end)

    def _round_auto_voice_pidxs(self, ri: int, freeze_end: int) -> set[int]:
        mode = str(self.cfg.get("voice_mode", "team"))
        if mode == "off":
            return set()
        if self._voice_solo:
            return set(self._voice_solo)
        if mode == "all":
            return {int(p["idx"]) for p in self.players} - self._voice_muted
        ref_idx = self._lock_target_idx if (self._lock_enabled and self._lock_target_idx is not None) else self.pov_idx
        team_pidxs: set[int] = set()
        if self.frames and self._frame_ticks:
            fi = min(bisect.bisect_left(self._frame_ticks, freeze_end), len(self.frames) - 1)
            p_states = self.frames[fi][2]
            ref_st = next((p for p in p_states if int(p[0]) == ref_idx), None)
            if ref_st is not None:
                ref_team = int(ref_st[5])
                team_pidxs = {int(p[0]) for p in p_states if int(p[5]) == ref_team}
        if not team_pidxs:
            ref_pl = next((p for p in self.players if int(p.get("idx", -1)) == ref_idx), None)
            ref_team = int(ref_pl.get("init_team", 0)) if ref_pl else 0
            if ref_team in (2, 3):
                team_pidxs = {int(p["idx"]) for p in self.players if int(p.get("init_team", 0)) == ref_team}
        team_pidxs.add(ref_idx)
        return team_pidxs - self._voice_muted

    def _compute_round_entry_tick(self, ri: int) -> int:
        freeze_start, freeze_end = self._round_freeze_window(ri)
        if not self._lock_round_lead_auto:
            lead = int(round(self._lock_round_lead * self.tickrate))
            return max(freeze_start, freeze_end - lead)
        fallback_lead = int(round(PLAYER_LOCK_ROUND_LEAD_FALLBACK_SEC * self.tickrate))
        fallback_entry = max(freeze_start, freeze_end - fallback_lead)
        if not self.has_voice or not self.voice_intervals or freeze_start >= freeze_end:
            return fallback_entry
        eligible = self._round_auto_voice_pidxs(ri, freeze_end)
        if not eligible:
            return fallback_entry
        carry_min_ticks = int(round(0.5 * self.tickrate))
        first_voice: int | None = None
        for p_idx in eligible:
            if not (0 <= p_idx < len(self.voice_intervals)) or p_idx >= len(self._voice_starts):
                continue
            starts = self._voice_starts[p_idx]
            if not starts:
                continue
            p_ivs = self.voice_intervals[p_idx]
            pos = bisect.bisect_left(starts, freeze_start)
            if pos > 0 and int(p_ivs[pos - 1][1]) >= freeze_start + carry_min_ticks:
                return freeze_start
            if pos < len(starts):
                v_start = int(starts[pos])
                if v_start < freeze_end and (first_voice is None or v_start < first_voice):
                    first_voice = v_start
        if first_voice is None:
            return fallback_entry
        pre_ticks = int(round(PLAYER_LOCK_ROUND_LEAD_VOICE_PRE_SEC * self.tickrate))
        return max(freeze_start, first_voice - pre_ticks)

    def _round_entry_tick(self, ri: int) -> int:
        if ri < 0 or ri >= len(self.rounds):
            return 1
        if self._lock_round_lead_auto:
            ref_idx = self._lock_target_idx if (self._lock_enabled and self._lock_target_idx is not None) else self.pov_idx
            cache_key: tuple = (
                True,
                ref_idx,
                str(self.cfg.get("voice_mode", "team")),
                frozenset(self._voice_muted),
                frozenset(self._voice_solo),
                len(self.rounds),
            )
        else:
            cache_key = (False, self._lock_round_lead, len(self.rounds))
        if self._round_entry_cache_key != cache_key or len(self._round_entry_cache) != len(self.rounds):
            self._round_entry_cache = [self._compute_round_entry_tick(i) for i in range(len(self.rounds))]
            self._round_entry_cache_key = cache_key
        return self._round_entry_cache[ri]

    def _round_lead_sec(self, ri: int) -> float:
        if not self._lock_round_lead_auto:
            return self._lock_round_lead
        if ri < 0 or ri >= len(self.rounds):
            return float(PLAYER_LOCK_ROUND_LEAD_FALLBACK_SEC)
        freeze_end = int(self.rounds[ri].get("freeze_end_tick", int(self.rounds[ri]["start_tick"]) + 192))
        return max(0.0, (freeze_end - self._round_entry_tick(ri)) / self.tickrate)

    def _jump_locked_to(self, target_tick: int, now: float | None = None, sid: str = ""):
        """Перемотка на тик с камерой на игроке sid, а без него - на том, за кем закреплена фиксация."""
        if now is None:
            now = time.perf_counter()
        cmds = [f"demo_gototick {target_tick}", "demo_resume"]
        if not sid and self._lock_enabled and self._lock_target_idx is not None and not self._free_view:
            sid = self._lock_target_sid
        if sid:
            cmds.append(self._spectate_cmd(sid))
        self.netcon.send_cmd("; ".join(cmds))
        self._lock_spec_cmd_ts = now
        self._lock_spec_attempt = 0
        self._lock_seen_on_target = False
        self._lock_pending_target_tick = target_tick
        self._lock_jump_sent_ts = now
        self._lock_jump_cooldown_until = now + 3.0
        self._lock_last_enforce_ts = 0.0

    def locked_kill_count(self) -> int:
        return len(self._lock_kills) if (self._lock_enabled and self._lock_target_idx is not None) else 0

    def _effective_display_tick(self, now: float | None = None) -> int:
        if now is None:
            now = time.perf_counter()
        cur_tick = int(round(self._exact_tick))
        pending = self._lock_pending_target_tick
        if pending is not None and now < self._lock_jump_cooldown_until:
            arrived = self._pos_match_ts > self._lock_jump_sent_ts and (pending - 96) <= cur_tick <= (pending + 450)
            if not arrived:
                return pending
        return cur_tick

    def current_round_info(self) -> tuple[int, int] | None:
        if not self.rounds:
            return None
        n_rounds = len(self.rounds)
        base_tick = self._effective_display_tick()
        post_round_ticks = int(round(5.0 * self.tickrate))
        cur_ri = 0
        for i in range(1, n_rounds):
            prev_end = int(self.rounds[i - 1]["end_tick"])
            entry_i = self._round_entry_tick(i)
            next_rs = self._round_next_starts[i - 1] if (i - 1) < len(self._round_next_starts) else None
            if next_rs is not None:
                boundary = min(entry_i, next_rs)
            else:
                boundary = max(prev_end + 1, min(entry_i - 64, prev_end + post_round_ticks))
            if base_tick >= boundary:
                cur_ri = i
            else:
                break
        return (cur_ri + 1, n_rounds)

    def current_locked_kill_info(self) -> tuple[int, int] | None:
        if not self._lock_enabled or self._lock_target_idx is None:
            return None
        kills = self._lock_kills
        total = len(kills)
        if total == 0:
            return (0, 0)
        now = time.perf_counter()
        base_tick = self._effective_display_tick(now)
        lead_ticks = int(round(PLAYER_LOCK_KILL_LEAD_SEC * self.tickrate))
        ki = self._lock_last_kill_idx
        ki_in_lead = (
            ki is not None
            and 0 <= ki < total
            and base_tick < kills[ki]
            and (
                (self._lock_pending_target_tick is not None and now < self._lock_jump_cooldown_until)
                or (kills[ki] - lead_ticks - 96 <= base_tick)
            )
        )
        if ki_in_lead:
            return (ki + 1, total)
        return (bisect.bisect_right(kills, base_tick), total)

    def jump_locked_round(self, delta: int) -> tuple[int, int] | None:
        if not self.rounds:
            return None
        n_rounds = len(self.rounds)
        now = time.perf_counter()
        if self._lock_pending_target_tick is not None and now < self._lock_jump_cooldown_until:
            base_tick = self._lock_pending_target_tick
        else:
            base_tick = int(round(self._exact_tick))
        if base_tick < self._round_entry_tick(0) - 32:
            cur_ri = -1
        else:
            cur_ri = 0
            for i in range(n_rounds):
                if self._round_entry_tick(i) <= base_tick + 32:
                    cur_ri = i
                else:
                    break
        target_ri = min(n_rounds - 1, cur_ri + 1) if delta > 0 else max(0, cur_ri - 1)
        target_tick = self._round_entry_tick(target_ri)
        self._lock_last_kill_idx = None
        self._lock_auto_jumped_target = None
        self._lock_auto_jump_retries = 0
        self._jump_locked_to(target_tick, now)
        return (target_ri + 1, n_rounds)

    def jump_locked_kill(self, delta: int) -> tuple[int, int] | None:
        if not self._lock_enabled or self._lock_target_idx is None or not self._lock_kills:
            return None
        now = time.perf_counter()
        kills = self._lock_kills
        lead_ticks = int(round(PLAYER_LOCK_KILL_LEAD_SEC * self.tickrate))
        cur_tick = int(round(self._exact_tick))
        ki = self._lock_last_kill_idx
        ki_active = (
            ki is not None
            and 0 <= ki < len(kills)
            and (
                (self._lock_pending_target_tick is not None and now < self._lock_jump_cooldown_until)
                or (kills[ki] - lead_ticks - 96 <= cur_tick <= kills[ki] + 64)
            )
        )
        if ki_active:
            target_ki = ki + (1 if delta > 0 else -1)
            if target_ki < 0 or target_ki >= len(kills):
                return None
        elif delta > 0:
            pos = bisect.bisect_right(kills, cur_tick + 32)
            if pos >= len(kills):
                return None
            target_ki = pos
        else:
            pos = bisect.bisect_left(kills, cur_tick - 32) - 1
            if pos < 0:
                return None
            target_ki = pos

        k_tick = kills[target_ki]
        target_tick = max(1, k_tick - lead_ticks)
        for ri, r in enumerate(self.rounds):
            nrs = self._round_next_starts[ri] if ri < len(self._round_next_starts) else None
            upper = max(int(r["end_tick"]) + 192, nrs - 1) if nrs is not None else int(r["end_tick"]) + 192
            if int(r["start_tick"]) - 320 <= k_tick <= upper:
                if ri > 0:
                    target_tick = max(target_tick, int(self.rounds[ri - 1]["end_tick"]) + 32)
                break
        self._lock_last_kill_idx = target_ki
        self._lock_auto_jumped_target = None
        self._lock_auto_jump_retries = 0
        self._jump_locked_to(target_tick, now)
        return (target_ki + 1, len(kills))

    def set_player_lock(
        self,
        enabled: bool,
        target_sid: str = "",
        death_delay_sec: float = PLAYER_LOCK_DEATH_DELAY_DEFAULT,
        round_lead: str | int | float = PLAYER_LOCK_ROUND_LEAD_DEFAULT,
    ):
        self._lock_enabled = bool(enabled)
        self._lock_target_sid = str(target_sid or "")
        self._lock_death_delay = max(
            float(PLAYER_LOCK_DEATH_DELAY_MIN),
            min(float(PLAYER_LOCK_DEATH_DELAY_MAX), float(death_delay_sec)),
        )
        norm_lead = _normalize_round_lead(round_lead)
        self._lock_round_lead_auto = norm_lead == PLAYER_LOCK_ROUND_LEAD_AUTO
        self._lock_round_lead = (
            float(PLAYER_LOCK_ROUND_LEAD_FALLBACK_SEC)
            if self._lock_round_lead_auto
            else float(norm_lead)
        )
        self._round_entry_cache_key = None
        self._rebuild_lock_schedule()
        self._lock_last_enforce_ts = 0.0
        self._lock_last_mode_ts = 0.0
        if self._lock_enabled and self._lock_target_idx is not None:
            self.pov_idx = self._lock_target_idx
            self._last_frame_floor = -1
            if self.frames:
                cur_floor = max(0, min(len(self.frames) - 1, int(self.exact_frame)))
                self._update_last_seen_and_deaths(cur_floor)
            self._sync_voice_cvars(in_menu=self._last_voice_in_menu)
            self._refresh_hud_overlays()
            self.update()
            self._lock_spec_attempt = 0
            if self._lock_retarget_quiet:
                self._lock_seen_on_target = True
                return
            if self.cam_mode == "free":
                self.cam_mode = "first"
                self.cam_buttons.update()
            self.netcon.send_cmd(self._spectate_cmd(self._lock_target_sid))
            self._lock_spec_cmd_ts = time.perf_counter()
            self._lock_seen_on_target = False

    def _retarget_lock(self, sid: str):
        """Перенос фиксации на игрока, на которого камеру уже переключили вручную.

        Команд в игру не шлёт: запоздавший spec_player вернул бы камеру, если успели переключить ещё раз.
        """
        rw = self.remote_win
        p_i = rw.cmb_lock_player.findData(sid)
        if p_i < 0:
            return
        rw.cmb_lock_player.blockSignals(True)
        rw.cmb_lock_player.setCurrentIndex(p_i)
        rw.cmb_lock_player.blockSignals(False)
        self._lock_retarget_quiet = True
        try:
            rw._on_player_lock_changed()
        finally:
            self._lock_retarget_quiet = False
        self.quick_bar.update()

    def toggle_auto_skip(self):
        self.cfg["lock_auto_skip"] = not bool(self.cfg.get("lock_auto_skip", True))
        self._save_cfg()
        self.quick_bar.update()

    def _spectate_cmd(self, sid: str, attempt: int = 0) -> str:
        """Команда камеры на игрока: по номеру слота, а если не сработало (нечётная попытка) - по нику.

        spec_player N выбирает слот N - 1, слот игрока - его user_id в демке. Начинать с ника нельзя: с "<" в имени игрок не
        находился, а имя с цифры игра читает как номер слота.
        """
        pl = next((p for p in self.players if str(p.get("steamid")) == sid), {})
        name = self._sanitize_spec_name(str(pl.get("name", "")))
        slot = int(pl.get("voice_slot", -1))
        by_name = f'spec_player "{name}"' if name and not name[0].isdigit() else ""
        by_slot = f"spec_player {slot + 1}" if slot >= 0 else ""
        spec = (by_name or by_slot) if attempt % 2 else (by_slot or by_name)
        return "; ".join(cmd for cmd in ("spec_autodirector 0", spec, self._follow_spec_mode()) if cmd)

    def _update_player_lock(
        self,
        now: float,
        gsi_ok: bool,
        activity: str,
        obs_sid: str,
        gsi_phase: str = "",
        gsi_phase_ends_in: float = -1.0,
        gsi_phase_fresh: bool = False,
    ):
        if not self._lock_enabled or self._lock_target_idx is None or not gsi_ok or activity == "menu" or not self.frames:
            return
        fi = max(0, min(len(self.frames) - 1, int(self.exact_frame)))
        pst = next((p for p in self.frames[fi][2] if p[0] == self._lock_target_idx), None)
        target_alive_now = bool(pst and pst[6] == 1)
        if not target_alive_now:
            self._lock_seen_on_target = False

        cur_tick = int(round(self._exact_tick))
        prev_tick = self._lock_prev_tick
        self._lock_prev_tick = cur_tick
        if prev_tick is not None and abs(cur_tick - prev_tick) > 320:
            self._lock_spec_cmd_ts = now
            self._lock_seen_on_target = False
            self._lock_spec_attempt = 0
        if prev_tick is not None and cur_tick < prev_tick - 32:
            self._lock_auto_jumped_target = None
            self._lock_auto_jump_retries = 0
            self._lock_pending_target_tick = None
            self._lock_jump_cooldown_until = 0.0

        if target_alive_now and not self.calib_mode and not self._free_view and obs_sid != self._lock_target_sid:
            obs_idx = self.sid_to_idx.get(obs_sid)
            obs_st = next((p for p in self.frames[fi][2] if p[0] == obs_idx), None) if obs_idx is not None else None
            obs_alive = obs_st is not None and obs_st[6] == 1
            if self._lock_seen_on_target:
                if obs_alive:
                    self._retarget_lock(obs_sid)
                    return
            elif self._lock_spec_attempt < LOCK_SPEC_MAX_ATTEMPTS:
                if now - self._lock_last_enforce_ts >= 0.3:
                    self.netcon.send_cmd(self._spectate_cmd(self._lock_target_sid, self._lock_spec_attempt))
                    self._lock_last_enforce_ts = now
                    self._lock_spec_attempt += 1
            elif obs_alive and now - self._lock_spec_cmd_ts > LOCK_MANUAL_SWITCH_GRACE_SEC:
                self._retarget_lock(obs_sid)
                return
        elif obs_sid == self._lock_target_sid:
            self._lock_seen_on_target = True
            self._lock_spec_attempt = 0

        if not self._is_playing or self.calib_mode or not self._lock_rounds or not self.cfg.get("lock_auto_skip", True):
            return

        if self._lock_pending_target_tick is not None:
            pending = self._lock_pending_target_tick
            if (pending - 96) <= cur_tick <= (pending + 450):
                self._lock_pending_target_tick = None
                self._lock_last_enforce_ts = 0.0
            elif now < self._lock_jump_cooldown_until + 2.5:
                return
            else:
                self._lock_pending_target_tick = None

        if self._lock_auto_jumped_target is not None:
            if cur_tick >= self._lock_auto_jumped_target + 128 or cur_tick < self._lock_auto_jumped_target - 5000:
                self._lock_auto_jumped_target = None
                self._lock_auto_jump_retries = 0

        if now < self._lock_jump_cooldown_until:
            return

        skip_freezetime = self._skip_freezetime_enabled()

        def _in_freeze_lead(target_ri: int, pad: float = 1.5) -> bool:
            return (
                gsi_phase_fresh
                and gsi_phase == "freezetime"
                and 0.0 <= gsi_phase_ends_in <= (self._round_lead_sec(target_ri) + pad)
            )

        jump_target: int | None = None
        jump_target_ri: int | None = None
        first_entry = self._round_entry_tick(0)
        if skip_freezetime and cur_tick < first_entry - 192:
            if not _in_freeze_lead(0, 1.5):
                jump_target = first_entry
                jump_target_ri = 0
        else:
            ri = 0
            for idx_r, item in enumerate(self._lock_rounds):
                round_floor = min(item[0], self._round_entry_tick(idx_r)) - 64
                if round_floor <= cur_tick:
                    ri = idx_r
                else:
                    break
            r_start, r_end, death_tick, ever_alive, next_round_start = self._lock_rounds[ri]
            if ri + 1 < len(self._lock_rounds):
                next_ri = ri + 1
                next_entry = self._round_entry_tick(next_ri)
                in_next_freeze_lead = _in_freeze_lead(next_ri, 1.5)
                delay_ticks = int(round(self._lock_death_delay * self.tickrate))
                if not ever_alive and cur_tick >= r_start + 64:
                    jump_target = next_entry
                    jump_target_ri = next_ri
                elif (
                    not in_next_freeze_lead
                    and death_tick is not None
                    and cur_tick >= death_tick + delay_ticks
                    and (next_entry - cur_tick) > 128
                ):
                    jump_target = next_entry
                    jump_target_ri = next_ri
                elif (
                    skip_freezetime
                    and not in_next_freeze_lead
                    and next_round_start is not None
                    and cur_tick >= next_round_start + 16
                    and (next_entry - cur_tick) > 160
                ):
                    jump_target = next_entry
                    jump_target_ri = next_ri

        if jump_target is not None:
            if jump_target == self._lock_auto_jumped_target:
                if (
                    self._lock_auto_jump_retries >= 1
                    or (now - self._lock_auto_jumped_ts) < max(5.0, self._lock_death_delay + 2.0)
                    or (jump_target_ri is not None and _in_freeze_lead(jump_target_ri, 2.0))
                ):
                    return
                self._lock_auto_jump_retries += 1
            else:
                self._lock_auto_jumped_target = jump_target
                self._lock_auto_jump_retries = 0
            self._lock_auto_jumped_ts = now
            self._lock_last_kill_idx = None
            self._jump_locked_to(jump_target, now)

    def _get_active_death_skip(self) -> tuple[int, int, float, float, float] | None:
        if (
            not self._lock_enabled
            or self._lock_target_idx is None
            or not self._lock_rounds
            or not self.frames
            or self._lock_death_delay <= 0.0
            or not self.cfg.get("lock_auto_skip", True)
        ):
            return None
        if self._lock_pending_target_tick is not None:
            return None
        cur_tick = int(round(self._exact_tick))
        ri = 0
        for idx_r, item in enumerate(self._lock_rounds):
            round_floor = min(item[0], self._round_entry_tick(idx_r)) - 64
            if round_floor <= cur_tick:
                ri = idx_r
            else:
                break
        if ri + 1 >= len(self._lock_rounds):
            return None
        _, _, death_tick, ever_alive, _ = self._lock_rounds[ri]
        if not ever_alive or death_tick is None:
            return None
        next_ri = ri + 1
        next_entry = self._round_entry_tick(next_ri)
        if self._lock_auto_jumped_target == next_entry:
            return None
        total_ticks = max(1.0, self._lock_death_delay * self.tickrate)
        elapsed_ticks = self._exact_tick - float(death_tick)
        if elapsed_ticks < 0.0 or elapsed_ticks >= total_ticks or (next_entry - cur_tick) <= 128:
            return None
        progress = max(0.0, min(1.0, elapsed_ticks / total_ticks))
        rem_sec = max(0.0, (total_ticks - elapsed_ticks) / max(1.0, self.tickrate))
        return (next_ri, next_entry, progress, rem_sec, float(self._lock_death_delay))

    def skip_death_wait_now(self):
        info = self.next_round_overlay.active_skip or self._get_active_death_skip()
        if info is None:
            return
        self._skip_to_respawn(info[1])

    def _skip_to_respawn(self, tick: int, sid: str = ""):
        """Перемотка мёртвого игрока на его респ раньше срока: пауза после смерти второй раз туда же не перемотает."""
        now = time.perf_counter()
        self._lock_auto_jumped_target = tick
        self._lock_auto_jumped_ts = now
        self._lock_auto_jump_retries = 0
        self._lock_last_kill_idx = None
        self._jump_locked_to(tick, now, sid)
        self.next_round_overlay.active_skip = None
        if not self.calib_mode and self.next_round_overlay.isVisible():
            self.next_round_overlay.hide()

    def _next_respawn_tick(self, sid: str) -> int | None:
        """Вход в ближайший раунд, где игрок жив, если сейчас он мёртв; None - он жив или таких раундов больше нет."""
        idx = self.sid_to_idx.get(sid)
        if idx is None or self._is_alive_now(idx):
            return None
        cur_tick = int(round(self._exact_tick))
        for ri in range(len(self.rounds)):
            entry = self._round_entry_tick(ri)
            fi = min(bisect.bisect_left(self._frame_ticks, self._round_freeze_window(ri)[1]), len(self.frames) - 1)
            if entry > cur_tick + 32 and any(p[0] == idx and p[6] == 1 for p in self.frames[fi][2]):
                return entry
        return None

    def _check_spec_request(self, now: float, obs_sid: str):
        """Дошла ли камера до игрока, на чью аватарку нажали: нет - пробует снова. При фиксации за этим следит она сама."""
        if self._spec_request is None:
            return
        sid, sent, attempt, wait_tick = self._spec_request
        if self._lock_enabled or attempt >= SPEC_RETRY_MAX or now - sent > 10.0:
            self._spec_request = None
        elif wait_tick is not None:
            if self._pos_match_ts > sent and wait_tick - 96 <= self._exact_tick <= wait_tick + 450:
                self._spec_request = (sid, now, attempt, None)
        elif obs_sid == sid:
            self._spec_request = None
        elif now - sent >= SPEC_RETRY_SEC:
            self.netcon.send_cmd(self._spectate_cmd(sid, attempt))
            self._spec_request = (sid, now, attempt + 1, None)

    def _init_demo_state(self, data: dict, radar_pixmap: QPixmap, lower_pixmap: QPixmap | None):
        self.radar_pixmap = radar_pixmap
        self.lower_pixmap = lower_pixmap
        self._radar_mipmaps = _build_radar_mipmaps(radar_pixmap)
        self._lower_mipmaps = _build_radar_mipmaps(lower_pixmap)
        self._radar_box = _radar_content_box([pm for pm in (radar_pixmap, lower_pixmap) if pm is not None])
        self._wall_masks = (_radar_wall_mask(radar_pixmap), _radar_wall_mask(lower_pixmap))
        self._tracer_lens: dict[tuple[int, int], float] = {}
        self._fm_zoom, self._fm_center = 1.0, None
        self.frames = data["frames"]
        self.weapon_names: list[str] = [str(w) for w in (data.get("weapon_names") or [""])]
        self.tickrate = float(data.get("tickrate", 64))
        self.overview = dict(data["overview"])
        self.players = data["players"]
        self.sid_to_idx = {str(p["steamid"]): p["idx"] for p in self.players}
        self.bomb_events = data.get("bomb_events", [])
        self.rounds = data.get("rounds", [])
        self.decoys: list[list] = data.get("decoys") or []
        self.gear: list[list[list]] = data.get("gear") or []
        self._gear_ticks = [[entry[0] for entry in track] for track in self.gear]
        self.kill_feed: list[list] = sorted(data.get("kill_feed") or [], key=lambda e: e[0])
        self._kill_feed_ticks = [e[0] for e in self.kill_feed]

        map_meta_path = MAPS_DIR / f"{self.overview.get('map_name', '')}.json"
        if map_meta_path.exists():
            try:
                m_meta = json.loads(map_meta_path.read_text(encoding="utf-8"))
                for k in ("bombs", "lower_max_z", "lower_image"):
                    if not self.overview.get(k) and m_meta.get(k) is not None:
                        self.overview[k] = m_meta[k]
            except Exception:
                pass

        self.pov_idx = int(data.get("default_pov_idx", 0))
        self.keystrokes = data.get("keystrokes") or []
        self.has_keystrokes = bool(data.get("has_keystrokes", False))
        self.mouse_tracks: list[dict] = data.get("mouse_tracks") or []
        self.bullets: list[list[list[int]]] = data.get("bullets") or []
        self._bullet_ticks = [[b[0] for b in p_b] for p_b in self.bullets]
        self.impacts: list[list[list[int]]] = data.get("impacts") or []
        self._impact_ticks = [[r[0] for r in p_imp] for p_imp in self.impacts]
        self.blinds: list[list[list[int]]] = data.get("blinds") or []
        self._blind_ticks = [[b[0] for b in p_b] for p_b in self.blinds]
        self.ready_spans: list[list[list]] = data.get("ready_spans") or []
        self._ready_ticks = [[span[0] for span in p_spans] for p_spans in self.ready_spans]
        self.wheel_notches = self._build_wheel_notches(data.get("wheel") or [], data.get("pings") or [])
        self._wheel_ticks = [[t for t, _ in p_wheel] for p_wheel in self.wheel_notches]
        self._spray_patterns = self._build_spray_patterns()
        self._spray_track_cache: tuple[tuple | None, list | None] = (None, None)
        self._spray_bullet_memo: dict[tuple[int, int], tuple[int | None, tuple[float, float, float] | None]] = {}
        self.shots = data.get("shots") or []
        self._shot_ticks = [[s[0] for s in p_shots] for p_shots in self.shots]
        self.aim_lines = [sorted(p_lines, key=lambda r: (r["start"], r["end"])) for p_lines in data.get("aim_lines") or []]
        self._aim_line_starts = [[r["start"] for r in p_lines] for p_lines in self.aim_lines]
        self._base_spread = self._build_base_spread()
        self.bullet_hits = [
            [int(h[0]) if isinstance(h, (list, tuple)) else int(h) for h in p_hits]
            for p_hits in (data.get("bullet_hits") or [])
        ]
        self.footsteps = data.get("footsteps") or []
        self.smokes = data.get("smokes") or []
        self.fires = data.get("fires") or []
        self.he_blasts: list[list[float]] = data.get("he_blasts") or []
        self._he_blast_ticks = [b[0] for b in self.he_blasts]
        self.flash_pops: list[list[float]] = data.get("flash_pops") or []
        self._flash_pop_ticks = [b[0] for b in self.flash_pops]
        self.bomb_actions: list[list] = data.get("bomb_actions") or []
        self._impact_by_tick = [{r[0]: r for r in p_imp} for p_imp in self.impacts]
        self.nade_paths: list[list] = data.get("nade_paths") or []
        self._nade_path_starts = [p[3] for p in self.nade_paths]
        self.flash_hits = [
            [(t, victim, sec) for t, victim, raw in p_hits if (sec := _blind_seconds(raw)) >= BLIND_MIN_SEC]
            for p_hits in data.get("flash_hits") or []
        ]
        self._flash_hit_ticks = [[t for t, _, _ in p_hits] for p_hits in self.flash_hits]
        raw_util_dmg = data.get("util_damage") or []
        self._he_hits: list[list[tuple[int, int, int, int]]] = [[] for _ in range(len(self.players))]
        self._fire_hits: list[list[tuple[int, int, int, int]]] = [[] for _ in range(len(self.players))]
        for p_idx_u, p_uds in enumerate(raw_util_dmg):
            if p_idx_u >= len(self._he_hits):
                break
            for ev in p_uds:
                if not isinstance(ev, (list, tuple)) or len(ev) < 5:
                    continue
                tup = (int(ev[0]), int(ev[2]), int(ev[3]), int(ev[4]))
                if ev[1] == "he":
                    self._he_hits[p_idx_u].append(tup)
                elif ev[1] == "fire":
                    self._fire_hits[p_idx_u].append(tup)
        self._he_hit_ticks: list[list[int]] = [[ev[0] for ev in p_evs] for p_evs in self._he_hits]
        self._fire_hit_ticks: list[list[int]] = [[ev[0] for ev in p_evs] for p_evs in self._fire_hits]
        self.nade_throws = data.get("nade_throws") or []
        self._nade_throw_ticks = [int(ev[0]) for ev in self.nade_throws]
        self.kills = data.get("kills") or []
        raw_kill_events = data.get("kill_events") or []
        self.kill_events: list[list[tuple[int, int]]] = [
            [(int(ev[0]), int(ev[1])) for ev in p_evs if isinstance(ev, (list, tuple)) and len(ev) >= 2]
            for p_evs in raw_kill_events
        ]
        self._kill_event_ticks: list[list[int]] = [[ev[0] for ev in p_evs] for p_evs in self.kill_events]
        self.voice_intervals = data.get("voice_intervals") or []
        self.has_voice = bool(data.get("has_voice", False))
        self._voice_starts = [[int(iv[0]) for iv in p_ivs] for p_ivs in self.voice_intervals]
        self.places: list[str] = [str(p) for p in (data.get("places") or [""])]
        self.player_places: list[list[list[int]]] = data.get("player_places") or []
        self._player_place_ticks: list[list[int]] = [[int(ev[0]) for ev in p_evs] for p_evs in self.player_places]
        self._player_names = {int(p["idx"]): str(p.get("name", "Player")) for p in self.players}
        self._player_voice_slots = {
            int(p["idx"]): int(p["voice_slot"])
            for p in self.players
            if isinstance(p.get("voice_slot"), int) and 0 <= int(p["voice_slot"]) < 64
        }
        self._voice_muted.clear()
        self._voice_solo.clear()
        self._voice_spectating_player = True
        self._last_voice_mask = None
        self._noise_circle: tuple[float, float] | None = None
        self.exact_frame = 0.0
        self._frame_ticks = [f[0] for f in self.frames]
        self._round_wins = self._collect_round_wins()
        init_tick = float(self.frames[0][0]) if self.frames else 0.0
        self._exact_tick = self._pov_tick = init_tick
        self._clock = DemoClock(self.tickrate)
        self._clock.reset(init_tick)
        self._clock_still = False
        self._leads: dict[int, float] = {}
        self._lead_odd = 0
        self._pos_match_ts = 0.0
        self._timer_alive_ts = 0.0
        self._timer_base: tuple[float, float, float] | None = None
        self._is_playing = False
        self.last_seen.clear()
        self.last_seen_c4 = None
        self.was_spotted_before_death.clear()
        self.death_ticks.clear()
        self._last_frame_floor = -1
        self._last_pos_seq = -1
        self._last_timer_seq = -1
        self._render_live_poses = {}
        self._pose_smoother.reset()
        self._live_bomb = None
        self._live_has_weapons = False
        self._round_next_starts = [self._infer_next_round_start_tick(ri) for ri in range(len(self.rounds))]
        self._round_start_ticks = sorted({t for t in self._round_next_starts if t is not None})
        self._round_entry_cache_key = None
        self._round_entry_cache = []
        self._build_c4_timeline(data.get("c4_timeline"))
        self._rebuild_lock_schedule()
        if hasattr(self, "keystroke_overlay"):
            self._refresh_hud_overlays()

    def _build_c4_timeline(self, c4_timeline: list | None = None):
        self.c4_per_frame: list[tuple[str, float, float, float, int, tuple[int, ...]] | None] = [None] * len(self.frames)
        if c4_timeline:
            c4_ticks = [int(ev[0]) for ev in c4_timeline]
            for fi, (t, _, p_states) in enumerate(self.frames):
                pos = bisect.bisect_right(c4_ticks, t) - 1
                if pos < 0:
                    continue
                ev_tick, st, bx, by, bz, c_idx, sp_idxs = c4_timeline[pos]
                if int(ev_tick) < self._current_round_start_tick(t):
                    continue
                if st == "none":
                    continue
                if st == "carried" and c_idx >= 0:
                    cp = next((p for p in p_states if p[0] == c_idx and p[6] == 1), None)
                    if cp is not None:
                        bx, by, bz = cp[1], cp[2], cp[3]
                self.c4_per_frame[fi] = (st, float(bx), float(by), float(bz), int(c_idx), tuple(int(s) for s in sp_idxs))
            return

        plant_ticks = {e["tick"]: e["user_sid"] for e in self.bomb_events if e["type"] == "bomb_planted"}
        last_xyz: tuple[float, float, float] | None = None
        last_state = "none"
        last_carrier = -1
        prev_round_id = -1
        prev_round_start = 0
        r_idx = 0
        n_rounds = len(self.rounds)

        for fi, f in enumerate(self.frames):
            t, is_planted, p_states = f
            cur_round_start = self._current_round_start_tick(t)
            if cur_round_start != prev_round_start:
                last_xyz = None
                last_state = "none"
                last_carrier = -1
                prev_round_start = cur_round_start
            while r_idx < n_rounds and t > self.rounds[r_idx]["end_tick"]:
                r_idx += 1
            rid = self.rounds[r_idx]["id"] if (r_idx < n_rounds and self.rounds[r_idx]["start_tick"] <= t) else -1
            if rid != prev_round_id and rid != -1:
                last_xyz = None
                last_state = "none"
                last_carrier = -1
                prev_round_id = rid

            carrier = next((p for p in p_states if p[8] == 1 and p[6] == 1), None)
            if carrier is not None:
                last_xyz = (carrier[1], carrier[2], carrier[3])
                last_state = "carried"
                last_carrier = carrier[0]
            elif is_planted:
                if last_state != "planted":
                    nearest = min(plant_ticks.keys(), key=lambda pt: abs(pt - t), default=None)
                    if nearest is not None and abs(nearest - t) <= 128:
                        p_idx = self.sid_to_idx.get(plant_ticks[nearest], -1)
                        pl = next((p for p in p_states if p[0] == p_idx), None)
                        if pl:
                            last_xyz = (pl[1], pl[2], pl[3])
                    last_state = "planted"
                    last_carrier = -1
            elif last_state == "carried":
                last_state = "dropped"
                last_carrier = -1

            if last_xyz is not None and last_state != "none":
                self.c4_per_frame[fi] = (last_state, last_xyz[0], last_xyz[1], last_xyz[2], last_carrier, ())

    def _register_hotkeys(self):
        self._unregister_hotkeys()
        hwnd = int(self.winId())
        for hk_id, cfg_key, default_spec in HOTKEY_CFG:
            parsed = parse_hotkey(str(self.cfg.get(cfg_key, ""))) or parse_hotkey(default_spec)
            if parsed is None:
                continue
            mods, vk = parsed
            if not user32.RegisterHotKey(hwnd, hk_id, mods | MOD_NOREPEAT, vk):
                user32.RegisterHotKey(hwnd, hk_id, mods, vk)

    def _unregister_hotkeys(self):
        hwnd = int(self.winId())
        for hk_id, _, _ in HOTKEY_CFG:
            user32.UnregisterHotKey(hwnd, hk_id)

    def set_hotkey(self, cfg_key: str, new_spec: str):
        """Назначает клавишу; если она уже занята другим действием, тому достаётся прежняя клавиша этого."""
        if parse_hotkey(new_spec) is None:
            return
        defaults = {key: spec for _, key, spec in HOTKEY_CFG}
        old_spec = str(self.cfg.get(cfg_key, defaults.get(cfg_key, "")))
        for _, other_key, other_default in HOTKEY_CFG:
            if other_key != cfg_key and str(self.cfg.get(other_key, other_default)).lower() == new_spec.lower():
                self.cfg[other_key] = old_spec
        self.cfg[cfg_key] = new_spec
        self._save_cfg()
        self._register_hotkeys()
        self.settings_win.refresh_labels()
        self.quick_bar.update()

    def hotkey_label(self, cfg_key: str) -> str:
        defaults = {key: spec for _, key, spec in HOTKEY_CFG}
        return str(self.cfg.get(cfg_key, defaults.get(cfg_key, "")))

    def toggle_edit_mode(self):
        """Режим перемещения HUD без окон настроек: плашки тянутся мышью, CS2 не теряет фокус."""
        self._toggle_calib_mode(show_windows=False)

    def toggle_quick_lock(self):
        """Фиксация на игроке, которого сейчас показывает демка, или снятие фиксации, через пульт."""
        rw = self.remote_win
        if self._lock_enabled:
            rw.chk_player_lock.setChecked(False)
        else:
            with self.sync_state.lock:
                sid = str(self.sync_state.observed_steamid or "")
            if sid not in self.sid_to_idx and 0 <= self.pov_idx < len(self.players):
                sid = str(self.players[self.pov_idx]["steamid"])
            p_i = rw.cmb_lock_player.findData(sid)
            if p_i < 0:
                return
            rw.cmb_lock_player.blockSignals(True)
            rw.cmb_lock_player.setCurrentIndex(p_i)
            rw.cmb_lock_player.blockSignals(False)
            rw.chk_player_lock.blockSignals(True)
            rw.chk_player_lock.setChecked(True)
            rw.chk_player_lock.blockSignals(False)
            rw._on_player_lock_changed()
        self.quick_bar.update()

    def locked_player_name(self) -> str:
        if not self._lock_enabled or self._lock_target_idx is None:
            return ""
        return str(self.players[self._lock_target_idx].get("name", "")) if self._lock_target_idx < len(self.players) else ""

    def top_bar_players(self) -> tuple[list[str], list[str]]:
        """Игроки в порядке карточек верхней панели CS2: слева CT, справа T, внутри команды по слоту наблюдателя.

        Слот закрепляется за игроком на весь матч, поэтому после смены сторон слоты 1-5 могут оказаться справа.
        """
        with self.sync_state.lock:
            obs_slots = dict(self.sync_state.gsi_observer_slots)
            teams = dict(self.sync_state.gsi_player_teams)
        if not teams and self.frames:
            fi = max(0, min(len(self.frames) - 1, int(self.exact_frame)))
            idx_team = {p[0]: p[5] for p in self.frames[fi][2]}
            for pl in self.players:
                t = idx_team.get(pl["idx"])
                if t in (2, 3):
                    teams[str(pl["steamid"])] = "CT" if t == 3 else "T"

        def ordered(team: str) -> list[str]:
            sids = [s for s, t in teams.items() if t == team]
            return sorted(sids, key=lambda s: (obs_slots.get(s, 99), s))

        return ordered("CT"), ordered("T")

    def spectate_player(self, sid: str):
        """Камера на выбранного игрока, включённая фиксация переезжает на него. Мёртвого - сразу на его следующем респе."""
        if self._lock_enabled:
            self._retarget_lock(sid)
            self._lock_seen_on_target = False
            self._lock_spec_attempt = 0
            self._lock_spec_cmd_ts = time.perf_counter()
        if self.cam_mode == "free":
            self.cam_mode = "first"
            self.cam_buttons.update()
        respawn = self._next_respawn_tick(sid)
        if respawn is not None:
            self._skip_to_respawn(respawn, sid)
        else:
            self.netcon.send_cmd(self._spectate_cmd(sid))
        self._spec_request = (sid, time.perf_counter(), 1 if respawn is None else 0, respawn)

    def _follow_spec_mode(self) -> str:
        """Режим камеры при переходе на игрока: вид от третьего лица сохраняется, иначе от первого."""
        return "spec_mode 3" if self.cam_mode == "third" else "spec_mode 2"

    def set_cam_mode(self, mode: str):
        """Камера демки: first, third или free (свободный полёт). firstperson снимает thirdperson, если он был включён."""
        if self.netcon.send_cmd(f"firstperson; spec_mode {CAM_SPEC_MODES[mode]}"):
            self.cam_mode = mode
        self.cam_buttons.update()

    def player_name(self, sid: str) -> str:
        return next((str(p["name"]) for p in self.players if str(p["steamid"]) == sid), "")

    def _refresh_xray(self, now: float):
        """Раздаёт контуры рентгена заново после перемотки: CS2 делает это только по событиям, и часть игроков остаётся без них.

        Двойное переключение не меняет настройку: рентген, выключенный в панели демки, так и остаётся выключенным.
        """
        back, ahead = XRAY_JUMP_TICKS
        if not -back < self._exact_tick - self._xray_tick < ahead:
            self._xray_due = [now + delay for delay in XRAY_REFRESH_SEC]
        self._xray_tick = self._exact_tick
        if self._xray_due and now >= self._xray_due[0] and self.netcon.send_cmd(XRAY_REFRESH_CMD):
            self._xray_due.pop(0)

    def _showimpacts_cmd(self) -> str:
        return "sv_showimpacts 1; sv_showimpacts_time 1" if self.showimpacts_on else "sv_showimpacts 0"

    def toggle_showimpacts(self):
        """Родные следы пуль CS2 на 1 с. Выбор запоминается и ставится при каждом входе в демку, если консоль игры на связи."""
        self.showimpacts_on = not self.showimpacts_on
        self.cfg["showimpacts"] = self.showimpacts_on
        self._save_cfg()
        self._showimpacts_pending = not self.netcon.send_cmd(self._showimpacts_cmd())
        self.impacts_button.update()

    def toggle_aim_lines(self):
        """Линии наводки в перестрелках наблюдаемого игрока; выбор запоминается."""
        self.aimlines_on = not self.aimlines_on
        self.cfg["aimlines"] = self.aimlines_on
        self._save_cfg()
        if not self.aimlines_on:
            self.aim_lines_overlay.hide()
        self.aimlines_button.update()

    def quit_overlay(self):
        if self.showimpacts_on:
            self.netcon.send_cmd("sv_showimpacts 0")
        self._fullmap = False
        self._sync_game_hidden()
        self._save_cfg()
        self._unregister_hotkeys()
        self.netcon.stop_and_restore()
        self.settings_win.close()
        self.remote_win.close()
        self.keystroke_overlay.close()
        self.aim_trail_overlay.close()
        self.strafe_overlay.close()
        self.flash_overlay.close()
        self.voice_overlay.close()
        self.next_round_overlay.close()
        self.nade_chat_overlay.close()
        self.player_bar.close()
        self.spray_overlay.close()
        self.impact_overlay.close()
        self.ready_ring.close()
        self.impacts_button.close()
        self.aimlines_button.close()
        self.aim_lines_overlay.close()
        self.cam_buttons.close()
        self.map_button.close()
        self.quick_bar.close()
        self.close()
        QApplication.quit()

    def _position_calib_windows(self):
        cs_rect = find_cs2_client_rect()
        if cs_rect:
            rx, ry, rw, rh, _ = cs_rect
        else:
            sg = QApplication.primaryScreen().availableGeometry()
            rx, ry, rw, rh = sg.left(), sg.top(), sg.width(), sg.height()
        self.settings_win.adjustSize()
        self.remote_win.adjustSize()
        gap = 12
        total_w = self.settings_win.width() + gap + self.remote_win.width()
        sx = rx + max(0, (rw - total_w) // 2)
        sy = ry + max(0, (rh - self.settings_win.height()) // 2)
        self.settings_win.move(sx, sy)
        self.remote_win.move(sx + self.settings_win.width() + gap, sy)
        self.settings_win._positioned_once = True
        self.remote_win._positioned_once = True

    def set_radar_enabled(self, enabled: bool):
        enabled = bool(enabled)
        self.cfg["radar_enabled"] = enabled
        self._save_cfg()
        self.netcon.sync_radar_cvar(enabled, in_menu=self._last_voice_in_menu)
        if enabled:
            if self.calib_mode:
                self.setWindowFlag(Qt.WindowTransparentForInput, False)
                self.show()
                self._apply_win32_styles(click_through=False)
                self._register_hotkeys()
                self.update()
        elif self.isVisible():
            self.hide()
        self.settings_win.refresh_labels()

    def _show_calib_windows(self):
        self.settings_win.refresh_labels()
        self.remote_win.refresh_state()
        if not self.settings_win._positioned_once and not self.remote_win._positioned_once:
            self._position_calib_windows()
        else:
            if not self.settings_win._positioned_once:
                self.settings_win.position_center()
            if not self.remote_win._positioned_once:
                self.remote_win.position_beside(self.settings_win)
        self.settings_win.show()
        self.settings_win.raise_()
        self.remote_win.show()
        self.remote_win.raise_()
        if bool(self.cfg.get("radar_enabled", True)):
            self.activateWindow()
        else:
            self.settings_win.activateWindow()

    def _toggle_calib_mode(self, show_windows: bool = True):
        self.calib_mode = not self.calib_mode
        self._calib_windows = self.calib_mode and show_windows
        self.drag_mode = None
        if self.calib_mode and self._fullmap:
            self._fullmap = False
            self._sync_game_hidden()
            cs = find_cs2_client_rect()
            if cs:
                self._resize_by_height(max(160, int(round(cs[3] * self.cfg["rel_size"]))))
                self.move(int(cs[0] + cs[2] * self.cfg["rel_x"]), int(cs[1] + cs[3] * self.cfg["rel_y"]))
        radar_on = bool(self.cfg.get("radar_enabled", True))
        if radar_on:
            self.setWindowFlag(Qt.WindowTransparentForInput, not self.calib_mode)
            self.show()
            _apply_win32_overlay_styles(
                int(self.winId()), click_through=not self.calib_mode, no_activate=not self._calib_windows
            )
        elif self.isVisible():
            self.hide()
        self._register_hotkeys()
        for child in self._hud_children():
            child.sync_calib_mode(self.calib_mode)
        if self._calib_windows:
            self._show_calib_windows()
        elif self.calib_mode:
            self.settings_win.hide()
            self.remote_win.hide()
        else:
            self.settings_win.hide()
            self.remote_win.hide()
            self._save_cfg()
        self._refresh_hud_overlays()
        if not self.calib_mode and not self.flash_overlay.active_hits and self.flash_overlay.isVisible():
            self.flash_overlay.hide()
        if not self.calib_mode and (not self.voice_overlay.is_enabled() or not self.voice_overlay.active_speakers) and self.voice_overlay.isVisible():
            self.voice_overlay.hide()
        if not self.calib_mode and self.next_round_overlay.active_skip is None and self.next_round_overlay.isVisible():
            self.next_round_overlay.hide()
        if not self.calib_mode and (not self.cfg.get("nade_chat_enabled", True) or not self.nade_chat_overlay.active_messages) and self.nade_chat_overlay.isVisible():
            self.nade_chat_overlay.hide()
        if not self.calib_mode and self.spray_overlay.spray is None and self.spray_overlay.isVisible():
            self.spray_overlay.hide()
        if not self.calib_mode and self.impact_overlay.impacts is None and self.impact_overlay.isVisible():
            self.impact_overlay.hide()
        if not self.calib_mode and self.ready_ring.ring is None and self.ready_ring.isVisible():
            self.ready_ring.hide()
        self.quick_bar.update()
        self.update()

    def _hud_children(self) -> tuple:
        return (
            self.keystroke_overlay,
            self.aim_trail_overlay,
            self.strafe_overlay,
            self.flash_overlay,
            self.voice_overlay,
            self.next_round_overlay,
            self.nade_chat_overlay,
            self.player_bar,
            self.spray_overlay,
            self.impact_overlay,
            self.ready_ring,
            self.aim_lines_overlay,
            self.impacts_button,
            self.aimlines_button,
            self.cam_buttons,
            self.quick_bar,
        )

    def nativeEvent(self, eventType, message):
        if eventType in (b"windows_generic_MSG", "windows_generic_MSG"):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY:
                hk_id = msg.wParam
                if hk_id == HOTKEY_SETTINGS:
                    if self.calib_mode and not self._calib_windows:
                        self._calib_windows = True
                        self._show_calib_windows()
                    else:
                        self._toggle_calib_mode()
                elif hk_id == HOTKEY_LOCK:
                    self.toggle_quick_lock()
                elif hk_id == HOTKEY_EDIT:
                    self.toggle_edit_mode()
                elif hk_id == HOTKEY_ENEMIES:
                    self.toggle_show_enemies()
                    if self.calib_mode:
                        self.settings_win.refresh_labels()
        return super().nativeEvent(eventType, message)

    def set_xray(self, enabled: bool):
        """Рентген CS2 в демке (игроки сквозь стены); выключен по умолчанию, чтобы видеть как игрок."""
        self.cfg["xray"] = bool(enabled)
        self.netcon.set_xray(enabled)
        self.netcon.send_cmd(f"spec_show_xray {1 if enabled else 0}")
        self._save_cfg()

    def toggle_show_enemies(self):
        """Враги на радаре: выбор запоминается в конфиге, чтобы не включать заново в каждой демке."""
        self.pov_mode = not self.pov_mode
        self.cfg["show_enemies"] = not self.pov_mode
        self._save_cfg()
        self.update()

    def _apply_win32_styles(self, click_through: bool):
        _apply_win32_overlay_styles(int(self.winId()), click_through)

    def _save_cfg(self):
        CONFIG_PATH.write_text(json.dumps(self.cfg, indent=2), encoding="utf-8")

    def reload_demo(self, data: dict, radar_pixmap: QPixmap, lower_pixmap: QPixmap | None):
        self._init_demo_state(data, radar_pixmap, lower_pixmap)
        self.remote_win.populate_players(self.players)
        self.remote_win.refresh_state()
        self.update()

    def _match_tick_from_gsi(
        self,
        targets_map: dict[int, tuple[float, float, float, float]],
        around: float,
        gsi_phase: str = "",
        gsi_phase_ends_in: float = -1.0,
        gsi_phase_fresh: bool = False,
    ) -> tuple[float | None, bool]:
        """Дробный кадр демки, где игроки стоят так же, как в пакете, ближайший к тику around, и точный ли он.

        По неподвижным игрокам тик не определить: подойдёт любой кадр, пока они стоят.
        """
        req_match = max(1, min(3, len(targets_map)))
        cur = int(self._tick_to_frame(around))
        n_frames = len(self.frames)

        def frame_raw_err(fi: int) -> float | None:
            if fi < 0 or fi >= n_frames:
                return None
            err = 0.0
            matched = 0
            for p in self.frames[fi][2]:
                if not p[6]:
                    continue
                tgt = targets_map.get(p[0])
                if tgt is not None:
                    gx, gy, _, gyaw = tgt
                    ang_diff = abs(((p[4] - gyaw + 540.0) % 360.0) - 180.0)
                    err += abs(p[1] - gx) + abs(p[2] - gy) + ang_diff * 0.25
                    matched += 1
            return (err / matched) if matched >= req_match else None

        def frame_xy_err(fi: int) -> float | None:
            if fi < 0 or fi >= n_frames:
                return None
            err = 0.0
            matched = 0
            for p in self.frames[fi][2]:
                if not p[6]:
                    continue
                tgt = targets_map.get(p[0])
                if tgt is not None:
                    gx, gy, _, _ = tgt
                    err += abs(p[1] - gx) + abs(p[2] - gy)
                    matched += 1
            return (err / matched) if matched >= req_match else None

        def best_in_range(
            start_i: int,
            end_i: int,
            step: int = 1,
            tiebreak: bool = False,
            ref_f: int | None = None,
        ) -> tuple[int, float]:
            best_i = start_i
            best_score = 1e18
            best_raw_err = 1e18
            ref = cur if ref_f is None else ref_f
            for fi in range(start_i, end_i, step):
                avg_err = frame_raw_err(fi)
                if avg_err is not None:
                    score = avg_err + (abs(fi - ref) * 0.01 if tiebreak else 0.0)
                    if score < best_score:
                        best_score = score
                        best_raw_err = avg_err
                        best_i = fi
            return best_i, best_raw_err

        def refine_freezetime_match(cand_i: int, cand_err: float) -> tuple[int, float]:
            if not (gsi_phase_fresh and gsi_phase == "freezetime" and 0.0 <= gsi_phase_ends_in <= 30.0 and self.rounds):
                return cand_i, cand_err
            cand_tick = self.frames[cand_i][0]
            for ri, r in enumerate(self.rounds):
                fe = int(r.get("freeze_end_tick", int(r["start_tick"]) + 192))
                fs = (
                    int(self._round_next_starts[ri - 1])
                    if (ri > 0 and (ri - 1) < len(self._round_next_starts) and self._round_next_starts[ri - 1] is not None)
                    else max(1, fe - int(round(30.0 * self.tickrate)))
                )
                if fs - 32 <= cand_tick <= fe + 32:
                    expected_tick = fe - gsi_phase_ends_in * self.tickrate
                    if fs - 32 <= expected_tick <= fe + 32:
                        exp_f = int(round(self._tick_to_frame(expected_tick)))
                        xy_err = frame_xy_err(exp_f)
                        if xy_err is not None and xy_err < 20.0:
                            ft_i, ft_err = best_in_range(
                                max(0, exp_f - 24),
                                min(n_frames, exp_f + 25),
                                1,
                                tiebreak=True,
                                ref_f=exp_f,
                            )
                            if ft_err < 40.0:
                                return ft_i, ft_err
                    break
            return cand_i, cand_err

        def refine_subframe(best_i: int) -> tuple[float, bool]:
            """Точное место между кадрами. Если рядом есть кадры, где все уже стоят так же, место не точное: шаг кончился раньше."""
            found = []
            for i0 in (best_i - 1, best_i):
                if i0 < 0 or i0 + 1 >= n_frames:
                    continue
                p0_map = {p[0]: p for p in self.frames[i0][2] if p[6]}
                p1_map = {p[0]: p for p in self.frames[i0 + 1][2] if p[6]}
                steps = [
                    _pose_step(p0_map[pid], p1_map[pid], pose) for pid, pose in targets_map.items() if pid in p0_map and pid in p1_map
                ]
                if len(steps) < req_match:
                    continue
                moved = sum(m * m for step, _ in steps for m in step)
                u = sum(m * g for step, gone in steps for m, g in zip(step, gone)) / moved if moved > 1e-4 else 0.0
                u = max(0.0, min(1.0, u))
                err = sum(math.hypot(*(g - m * u for m, g in zip(step, gone))) for step, gone in steps) / len(steps)
                found.append((err, i0 + u, moved))
            err, frame, moved = min(found, default=(0.0, float(best_i), 0.0))
            sure = moved >= MATCH_MIN_MOVE and all(m >= MATCH_MIN_MOVE or e > err + 0.1 for e, _, m in found)
            return (frame if sure else float(best_i)), sure

        if self._lock_pending_target_tick is not None:
            tgt_f = int(round(self._tick_to_frame(float(self._lock_pending_target_tick))))
            t_i, t_err = best_in_range(
                max(0, tgt_f - 32),
                min(n_frames, tgt_f + 192),
                1,
                tiebreak=True,
                ref_f=tgt_f,
            )
            if t_err < 25.0:
                t_i, t_err = refine_freezetime_match(t_i, t_err)
                if gsi_phase_fresh and gsi_phase == "freezetime":
                    return refine_subframe(t_i)
                _, c_err0 = best_in_range(max(0, cur - 12), min(n_frames, cur + 24), 1, tiebreak=True)
                if t_err < 12.0 and t_err + 1.0 < c_err0:
                    return refine_subframe(t_i)

        best_i, best_err = best_in_range(max(0, cur - 3), min(n_frames, cur + 5), 1, tiebreak=True)
        if best_err >= 5.0 or best_i in (cur - 3, cur + 4):
            best_i, best_err = best_in_range(max(0, cur - 12), min(n_frames, cur + 24), 1, tiebreak=True)
        if best_err < 12.0:
            best_i, best_err = refine_freezetime_match(best_i, best_err)
            return refine_subframe(best_i)

        best_i, best_err = best_in_range(max(0, cur - 160), min(n_frames, cur + 160), 1, tiebreak=True)
        if best_err > 55.0:
            c_i, _ = best_in_range(0, n_frames, 4, tiebreak=False)
            best_i, best_err = best_in_range(max(0, c_i - 8), min(n_frames, c_i + 9), 1, tiebreak=False)
        if best_err < 250.0:
            best_i, best_err = refine_freezetime_match(best_i, best_err)
            return refine_subframe(best_i)
        return None, False

    def _own_tick(self, idx: int, pose: tuple[float, float, float, float], around: float) -> float | None:
        """Тик, на котором сейчас наблюдаемый игрок: TrueView рисует его впереди остального мира. None - он стоит и не крутит мышь."""
        middle = self._tick_to_frame(around)
        best = None
        for i0 in range(max(0, int(middle) - 5), min(len(self.frames) - 1, int(middle) + 9)):
            p0, p1 = (next((p for p in self.frames[i][2] if p[0] == idx and p[6] == 1), None) for i in (i0, i0 + 1))
            if p0 is None or p1 is None:
                continue
            step, gone = _pose_step(p0, p1, pose)
            moved = sum(m * m for m in step)
            u = max(0.0, min(1.0, sum(m * g for m, g in zip(step, gone)) / moved)) if moved > 1e-4 else 0.0
            err = math.hypot(*(g - m * u for m, g in zip(step, gone)))
            score = err + 0.02 * abs(i0 + u - middle)
            if best is None or score < best[0]:
                best = (score, err, moved, i0 + u)
        if best is None or best[1] > 1.0 or best[2] < MATCH_MIN_MOVE:
            return None
        return self._frame_to_tick(best[3])

    def _feed_lead(self, idx: int, sample: float):
        """Опережение игрока меняется плавно, поэтому усредняем; скачок принимаем после трёх пакетов подряд."""
        lead = self._leads.get(idx)
        if lead is not None and abs(sample - lead) <= 1.0:
            self._leads[idx], self._lead_odd = lead + 0.15 * (sample - lead), 0
            return
        self._lead_odd += 1
        if lead is None or self._lead_odd >= 3:
            self._leads[idx], self._lead_odd = sample, 0

    def _nobody_moves(self, tick: float, own: int) -> bool:
        """В демке на этом тике все стоят и не крутят головой (own - на своём опережённом): новых мест в пакетах ждать не стоит."""
        for ahead, watched in ((0.0, False), (self._leads.get(own, POV_LEAD_TICKS), True)):
            i0 = int(self._tick_to_frame(tick + ahead))
            if i0 + 1 >= len(self.frames):
                continue
            after = {p[0]: p for p in self.frames[i0 + 1][2] if p[6]}
            for p in self.frames[i0][2]:
                if (p[0] == own) == watched and p[6] and p[0] in after:
                    if any(abs(m) > 0.1 for m in _pose_step(p, after[p[0]], (p[1], p[2], p[3], p[4]))[0]):
                        return False
        return True

    def _frame_to_tick(self, f_idx: float) -> float:
        if not self.frames:
            return 0.0
        n = len(self.frames)
        clamped = max(0.0, min(float(n - 1), f_idx))
        i0 = int(clamped)
        i1 = min(n - 1, i0 + 1)
        u = clamped - i0
        return lerp(float(self.frames[i0][0]), float(self.frames[i1][0]), u)

    def _tick_to_frame(self, tick: float) -> float:
        if not self._frame_ticks:
            return 0.0
        n = len(self._frame_ticks)
        if n == 1 or tick <= self._frame_ticks[0]:
            return 0.0
        if tick >= self._frame_ticks[-1]:
            return float(n - 1)
        i0 = max(0, min(n - 2, bisect.bisect_right(self._frame_ticks, tick) - 1))
        t0 = float(self._frame_ticks[i0])
        t1 = float(self._frame_ticks[i0 + 1])
        if t1 <= t0:
            return float(i0)
        u = max(0.0, min(1.0, (tick - t0) / (t1 - t0)))
        return i0 + u

    def _get_key_mask_at(self, p_idx: int, tick: int) -> int:
        if p_idx < 0 or p_idx >= len(self.keystrokes):
            return 0
        ticks_list, masks_list = self.keystrokes[p_idx]
        if not ticks_list:
            return 0
        pos = bisect.bisect_right(ticks_list, tick) - 1
        return masks_list[pos] if pos >= 0 else 0

    def _get_pov_weapon_state(self) -> tuple[float, int, bool]:
        if not self.frames:
            return (0.0, 250, False)
        n = len(self.frames)
        clamped = max(0.0, min(float(n - 1), self._tick_to_frame(self._pov_tick)))
        i0 = int(clamped)
        i1 = min(n - 1, i0 + 1)
        u = clamped - i0
        p0 = next((p for p in self.frames[i0][2] if p[0] == self.pov_idx), None)
        if p0 is None or p0[6] != 1:
            return (0.0, 250, False)
        s0 = float(p0[10]) if len(p0) > 10 else 0.0
        max_spd = int(p0[11]) if len(p0) > 11 else 250
        is_air = bool(p0[12]) if len(p0) > 12 else False
        if i1 == i0:
            return (s0, max_spd, is_air)
        p1 = next((p for p in self.frames[i1][2] if p[0] == self.pov_idx), None)
        if p1 is None or p1[6] != 1:
            return (s0, max_spd, is_air)
        s1 = float(p1[10]) if len(p1) > 10 else s0
        return (lerp(s0, s1, u), max_spd, is_air)

    def _get_mouse_samples(self, p_idx: int, exact_tick: float) -> tuple[list[tuple[float, float, float, float, float, bool]], bool]:
        """След мыши за окно mouse_window_sec: (тик, накопленные dx, dy, pitch, yaw, ЛКМ) и прицел ли сейчас.

        Последний сэмпл догоняет дробный тик, чтобы след двигался плавно между тиками демки.
        """
        if p_idx < 0 or p_idx >= len(self.mouse_tracks):
            return [], False
        tr = self.mouse_tracks[p_idx]
        t_l = tr["t"]
        cur_i = int(math.floor(exact_tick))
        hi = bisect.bisect_right(t_l, cur_i)
        if hi == 0:
            return [], False
        dx_l, dy_l, p_l, y_l, f_l = tr["dx"], tr["dy"], tr["p"], tr["y"], tr["f"]
        win = max(8.0, float(self.cfg.get("mouse_window_sec", MOUSE_WINDOW_DEFAULT)) * self.tickrate)
        t_start = exact_tick - win
        lo = bisect.bisect_left(t_l, t_start)

        start = lo
        for i in range(hi - 1, lo - 1, -1):
            if f_l[i] & MOUSE_FLAG_NEW_LIFE:
                start = i
                break

        def lmb_at(t: float) -> bool:
            return bool(self._get_key_mask_at(p_idx, int(t)) & KEY_LMB)

        out: list[tuple[float, float, float, float, float, bool]] = []
        if start == lo and lo > 0 and not (lo < hi and f_l[lo] & MOUSE_FLAG_NEW_LIFE):
            out.append((t_start, 0.0, 0.0, p_l[lo - 1] / 100.0, y_l[lo - 1] / 100.0, lmb_at(t_start)))
        cum_x = cum_y = 0.0
        for i in range(start, hi):
            cum_x += dx_l[i]
            cum_y += dy_l[i]
            out.append((float(t_l[i]), cum_x, cum_y, p_l[i] / 100.0, y_l[i] / 100.0, lmb_at(t_l[i])))
        if not out:
            return [], False

        frac = exact_tick - cur_i
        last = out[-1]
        if hi < len(t_l) and t_l[hi] == cur_i + 1 and frac > 0.0 and not (f_l[hi] & MOUSE_FLAG_NEW_LIFE):
            out.append(
                (
                    exact_tick,
                    cum_x + dx_l[hi] * frac,
                    cum_y + dy_l[hi] * frac,
                    last[3] + (p_l[hi] / 100.0 - last[3]) * frac,
                    lerp_angle(last[4], y_l[hi] / 100.0, frac),
                    lmb_at(exact_tick),
                )
            )
        elif last[0] < exact_tick:
            out.append((exact_tick, last[1], last[2], last[3], last[4], lmb_at(exact_tick)))
        return out, bool(f_l[hi - 1] & MOUSE_FLAG_SCOPED)

    def _build_base_spread(self) -> dict[int, float]:
        """Разброс стоя на месте для каждого оружия: медиана первых пуль без движения и не в воздухе по всем игрокам демки.

        От него считается, во сколько раз разброс выстрела больше лучшего возможного (точка на графике скорости).
        """
        acc: dict[int, list[int]] = {}
        for p_idx, p_b in enumerate(self.bullets):
            by_tick = {s[0]: s for s in self.shots[p_idx]} if p_idx < len(self.shots) else {}
            for b in p_b:
                if len(b) < 8 or b[6] > 1 or b[7] <= 0:
                    continue
                shot = by_tick.get(b[0])
                if shot is not None and not shot[4] and shot[1] <= shot[2] * 0.1:
                    acc.setdefault(int(b[5]), []).append(int(b[7]))
        return {def_idx: float(statistics.median(vals)) for def_idx, vals in acc.items() if len(vals) >= 3}

    def _shot_spread_ratio(self, p_idx: int, tick: int) -> float:
        """Во сколько раз разброс выстрела на тике больше разброса стоя этого оружия; 0, если сравнить не с чем."""
        if p_idx < 0 or p_idx >= len(self.bullets):
            return 0.0
        i = bisect.bisect_left(self._bullet_ticks[p_idx], tick)
        if i >= len(self._bullet_ticks[p_idx]) or self._bullet_ticks[p_idx][i] != tick:
            return 0.0
        b = self.bullets[p_idx][i]
        base = self._base_spread.get(int(b[5])) if len(b) >= 8 else None
        return b[7] / base if base else 0.0

    def _build_spray_patterns(self) -> dict[int, list[tuple[float, float]]]:
        """Эталон отдачи под каждое оружие по всем очередям демки: медиана (pitch, yaw) отдачи на N-ю пулю очереди."""
        acc: dict[int, dict[int, tuple[list[float], list[float]]]] = {}
        for p_b in self.bullets:
            for b in p_b:
                if len(b) < 7:
                    continue
                ri = b[6] / 100.0
                k = int(round(ri))
                if abs(ri - k) > 0.08 or k >= SPRAY_PATTERN_MAX_BULLETS:
                    continue
                pair = acc.setdefault(int(b[5]), {}).setdefault(k, ([], []))
                pair[0].append((b[1] - b[3]) / 100.0)
                pair[1].append(_wrap_angle((b[2] - b[4]) / 100.0))
        out: dict[int, list[tuple[float, float]]] = {}
        for def_idx, by_k in acc.items():
            pts: list[tuple[float, float]] = []
            for k in range(SPRAY_PATTERN_MAX_BULLETS):
                if k not in by_k:
                    break
                pts.append((statistics.median(by_k[k][0]), statistics.median(by_k[k][1])))
            if len(pts) >= 3:
                out[def_idx] = pts
        return out

    def _get_spray(self, p_idx: int, now: float) -> dict | None:
        """Текущая или последняя очередь в осях мыши: вправо +x, на себя +y, в градусах. Растёт с первой пули.

        Эталон: куда должен уходить прицел, чтобы гасить отдачу этого оружия; игрок: куда он уходил на самом деле.
        Очередь из 1-2 пуль (тап) гаснет быстро, чтобы плашка не висела после каждого одиночного выстрела.
        """
        if p_idx < 0 or p_idx >= len(self.bullets):
            return None
        b_ticks = self._bullet_ticks[p_idx]
        last = bisect.bisect_right(b_ticks, now) - 1
        if last < 0:
            return None
        age = (now - b_ticks[last]) / self.tickrate
        if age > SPRAY_HOLD_SEC + SPRAY_FADE_SEC:
            return None
        first = last
        while first > 0 and b_ticks[first] - b_ticks[first - 1] <= SPRAY_GAP_TICKS:
            first -= 1
        is_spray = last - first + 1 >= 3
        hold, fade = (SPRAY_HOLD_SEC, SPRAY_FADE_SEC) if is_spray else (SPRAY_TAP_HOLD_SEC, SPRAY_TAP_FADE_SEC)
        if age > hold + fade:
            return None
        shots = self.bullets[p_idx][first:last + 1]
        if len(shots[0]) > 5 and int(shots[0][5]) not in SPRAY_WEAPON_DEFS:
            return None
        e0p, e0y = shots[0][3] / 100.0, shots[0][4] / 100.0
        targets = self._spray_target_dirs(p_idx, shots)
        if targets:
            t0p, t0y = targets[0]
            player = [
                (
                    -(_wrap_angle(b[4] / 100.0 - e0y) - _wrap_angle(ty - t0y)),
                    (b[3] / 100.0 - e0p) - (tp - t0p),
                )
                for b, (tp, ty) in zip(shots, targets)
            ]
        else:
            player = [(-_wrap_angle(b[4] / 100.0 - e0y), b[3] / 100.0 - e0p) for b in shots]
        own_recoil = [((b[1] - b[3]) / 100.0, _wrap_angle((b[2] - b[4]) / 100.0)) for b in shots]
        k0 = int(round(shots[0][6] / 100.0)) if len(shots[0]) > 6 else 0
        pattern = self._spray_patterns.get(int(shots[0][5]), []) if len(shots[0]) > 5 else []
        recoil = pattern[k0:] if len(pattern) - k0 >= len(shots) else own_recoil
        base_p, base_y = recoil[0]
        ideal = [(ry - base_y, -(rp - base_p)) for rp, ry in recoil]

        control = None
        pairs = list(zip(player[1:], ideal[1:len(player)]))
        ref = [math.hypot(ix, iy) for _, (ix, iy) in pairs]
        if len(pairs) >= 3 and sum(ref) / len(ref) >= 1.0:
            err = [math.hypot(px - ix, py - iy) for (px, py), (ix, iy) in pairs]
            control = int(round(100 * max(0.0, min(1.0, 1.0 - (sum(err) / len(err)) / (sum(ref) / len(ref))))))
        fresh = 1.0 if age <= hold else max(0.0, 1.0 - (age - hold) / fade)
        return {
            "weapon": self._get_pov_weapon_name() or "Spray",
            "ideal": ideal,
            "player": player,
            "fresh": fresh,
            "control": control,
            "tracked": bool(targets),
        }

    def _get_impacts(self, p_idx: int, now: float) -> dict | None:
        """Пули последней перестрелки игрока по одной цели в осях её модели и поза цели на момент последней пули.

        Перестрелка: выстрелы с паузами не дольше IMPACT_GAP_TICKS; пули по другим врагам в ней пропускаются.
        """
        if p_idx < 0 or p_idx >= len(self.impacts):
            return None
        ticks = self._impact_ticks[p_idx]
        last = bisect.bisect_right(ticks, now) - 1
        if last < 0:
            return None
        age = (now - ticks[last]) / self.tickrate
        if age > IMPACT_HOLD_SEC + IMPACT_FADE_SEC:
            return None
        rows = self.impacts[p_idx]
        target = rows[last][1]
        picked = [rows[last]]
        i = last
        while i > 0 and ticks[i] - ticks[i - 1] <= IMPACT_GAP_TICKS and len(picked) < IMPACT_MAX_DOTS:
            i -= 1
            if rows[i][1] == target:
                picked.append(rows[i])
        picked.reverse()
        t_last = ticks[last]
        lean, width_f = 0.0, 1.0
        shooter = self._player_state_at(p_idx, t_last)
        victim = self._player_state_at(target, t_last)
        victim_frame = self._frame_player(target, t_last)
        yaw = None if victim_frame is None else float(victim_frame[4])
        shooter_frame = self._frame_player(p_idx, t_last)
        w_id = int(shooter_frame[14]) if shooter_frame is not None and len(shooter_frame) > 14 else 0
        if shooter and victim and yaw is not None:
            hx, hy = victim[0] - shooter[0], victim[1] - shooter[1]
            ln = math.hypot(hx, hy)
            if ln > 1.0:
                nx, ny = hx / ln, hy / ln
                fx, fy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
                lean = fx * ny - fy * nx
                width_f = 0.62 + 0.38 * abs(fx * nx + fy * ny)
        return {
            "target": self._player_names.get(target, "Enemy"),
            "dots": [(r[2] / 10.0, r[3] / 10.0, int(r[4])) for r in picked],
            "hits": sum(1 for r in picked if r[4] >= 0),
            "heads": sum(1 for r in picked if r[4] in (1, 8)),
            "dist_m": int(round(rows[last][5] * 0.0254)),
            "eye": self._eye_height(target, t_last),
            "lean": lean,
            "width_f": width_f,
            "weapon": self.weapon_names[w_id] if 0 < w_id < len(self.weapon_names) else "",
            "fresh": 1.0 if age <= IMPACT_HOLD_SEC else max(0.0, 1.0 - (age - IMPACT_HOLD_SEC) / IMPACT_FADE_SEC),
        }

    def _frame_player(self, p_idx: int, tick: float) -> list | None:
        if not self._frame_ticks:
            return None
        fi = min(len(self._frame_ticks) - 1, bisect.bisect_left(self._frame_ticks, tick))
        return next((p for p in self.frames[fi][2] if p[0] == p_idx), None)

    def _player_state_at(self, p_idx: int, tick: float) -> tuple[float, float, float, int, bool] | None:
        """(x, y, z, команда, жив) игрока на дробном тике: позиция линейно между сохранёнными кадрами."""
        if not self._frame_ticks:
            return None
        n = len(self._frame_ticks)
        i1 = min(n - 1, bisect.bisect_left(self._frame_ticks, tick))
        i0 = max(0, i1 - 1)
        p0 = next((p for p in self.frames[i0][2] if p[0] == p_idx), None)
        p1 = next((p for p in self.frames[i1][2] if p[0] == p_idx), None)
        p0 = p0 or p1
        p1 = p1 or p0
        if p0 is None:
            return None
        t0, t1 = self._frame_ticks[i0], self._frame_ticks[i1]
        u = 0.0 if t1 <= t0 else max(0.0, min(1.0, (tick - t0) / (t1 - t0)))
        return (lerp(p0[1], p1[1], u), lerp(p0[2], p1[2], u), lerp(p0[3], p1[3], u), int(p1[5]), p1[6] == 1)

    def _eye_height(self, p_idx: int, tick: float) -> float:
        """Высота глаз над ногами: при нажатии и отпускании CTRL меняется плавно за CS2_DUCK_SEC, как в игре."""
        if p_idx < 0 or p_idx >= len(self.keystrokes):
            return CS2_EYE_STAND
        ticks_list, masks_list = self.keystrokes[p_idx]
        pos = bisect.bisect_right(ticks_list, tick) - 1
        if pos < 0:
            return CS2_EYE_STAND
        ducked = bool(masks_list[pos] & KEY_CTRL)
        j = pos
        while j > 0 and pos - j < 64 and bool(masks_list[j - 1] & KEY_CTRL) == ducked:
            j -= 1
        frac = min(1.0, max(0.0, (tick - ticks_list[j]) / (CS2_DUCK_SEC * self.tickrate))) if j > 0 else 1.0
        duck = frac if ducked else 1.0 - frac
        return CS2_EYE_STAND - (CS2_EYE_STAND - CS2_EYE_CROUCH) * duck

    def _spray_target_dirs(self, p_idx: int, shots: list) -> list[tuple[float, float]] | None:
        """Угол (pitch, yaw) от глаз стрелка на голову цели для каждой пули очереди, или None, если целей нет.

        Цель каждой пули: живой враг ближе всех к направлению пули (до SPRAY_TARGET_MAX_DEG). Вычитание этого угла
        убирает из пути мыши доводку за двигающейся целью и перевод на другого врага, остаётся компенсация отдачи.
        """
        key = (p_idx, shots[0][0], shots[-1][0])
        if self._spray_track_cache[0] == key:
            return self._spray_track_cache[1]

        def direction(ex: float, ey: float, ez: float, tx: float, ty: float, tz: float) -> tuple[float, float]:
            dx, dy, dz = tx - ex, ty - ey, tz - ez
            return (-math.degrees(math.atan2(dz, math.hypot(dx, dy))), math.degrees(math.atan2(dy, dx)))

        chosen: list[int | None] = []
        eyes: list[tuple[float, float, float] | None] = []
        for b in shots:
            memo_key = (p_idx, b[0])
            if memo_key not in self._spray_bullet_memo:
                me = self._player_state_at(p_idx, b[0])
                best = None
                eye = None
                if me is not None:
                    eye = (me[0], me[1], me[2] + self._eye_height(p_idx, b[0]))
                    best_d = SPRAY_TARGET_MAX_DEG
                    for pl in self.players:
                        o = pl["idx"]
                        if o == p_idx:
                            continue
                        st = self._player_state_at(o, b[0])
                        if st is None or not st[4] or st[3] == me[3] or st[3] not in (2, 3):
                            continue
                        tp, ty = direction(*eye, st[0], st[1], st[2] + self._eye_height(o, b[0]))
                        d = math.hypot(tp - b[1] / 100.0, _wrap_angle(ty - b[2] / 100.0))
                        if d < best_d:
                            best, best_d = o, d
                self._spray_bullet_memo[memo_key] = (best, eye)
            best, eye = self._spray_bullet_memo[memo_key]
            chosen.append(best)
            eyes.append(eye)

        result: list[tuple[float, float]] | None = None
        if any(c is not None for c in chosen) and all(e is not None for e in eyes):
            first_known = next(c for c in chosen if c is not None)
            filled: list[int] = []
            for c in chosen:
                filled.append(c if c is not None else (filled[-1] if filled else first_known))
            result = []
            for b, eye, o in zip(shots, eyes, filled):
                st = self._player_state_at(o, b[0])
                if st is None:
                    result = None
                    break
                result.append(direction(*eye, st[0], st[1], st[2] + self._eye_height(o, b[0])))
        self._spray_track_cache = (key, result)
        return result

    def _get_pov_weapon_name(self) -> str:
        if not self.frames:
            return ""
        fi = max(0, min(len(self.frames) - 1, int(self._tick_to_frame(self._pov_tick))))
        pst = next((p for p in self.frames[fi][2] if p[0] == self.pov_idx), None)
        if pst is None or pst[6] != 1 or len(pst) <= 14:
            return ""
        w_id = int(pst[14])
        return self.weapon_names[w_id] if 0 <= w_id < len(self.weapon_names) else ""

    def _build_wheel_notches(self, wheel: list[list[list[int]]], pings: list[list[int]]) -> list[list[tuple[int, int]]]:
        """Щелчки колеса по игрокам: (тик, сторона), 1 - вверх, -1 - вниз, 0 - из демки не видно.

        Свои привязки известны. Остальные листают оружие как в стандартных настройках CS2, следующее - вниз; а кто листает его
        только в одну сторону, тот прыгает прокруткой в другую.
        """
        binds = local_wheel_binds()
        sids = {p["idx"]: str(p["steamid"]) for p in self.players}
        out = []
        for idx, events in enumerate(wheel):
            if sids.get(idx) in binds:
                up, down = binds[sids[idx]]
                events = events + [[t, WHEEL_PING] for t in pings[idx]]
                sides = {kind: (cmd in up) - (cmd in down) for kind, cmd in WHEEL_CMDS.items() if cmd in up | down}
            else:
                turns = [kind for _, kind in events if kind != WHEEL_JUMP]
                share = turns.count(WHEEL_NEXT) / len(turns) if len(turns) >= WHEEL_ONE_WAY_MIN else 0.5
                sides = {WHEEL_NEXT: -1, WHEEL_PREV: 1, WHEEL_JUMP: (share >= 0.9) - (share <= 0.1)}
            out.append(sorted((int(t), sides[kind]) for t, kind in events if kind in sides))
        return out

    def _get_wheel(self, p_idx: int, tick: float) -> list[tuple[float, int]]:
        """Щелчки колеса за WHEEL_FADE_SEC: сколько секунд назад и в какую сторону."""
        if not (0 <= p_idx < len(self.wheel_notches)):
            return []
        lo = bisect.bisect_left(self._wheel_ticks[p_idx], tick - WHEEL_FADE_SEC * self.tickrate)
        hi = bisect.bisect_right(self._wheel_ticks[p_idx], tick)
        return [((tick - t) / self.tickrate, side) for t, side in self.wheel_notches[p_idx][lo:hi]]

    def _get_ready_ring(self, p_idx: int, tick: float) -> tuple[int, float, float] | None:
        """READY_*, пройденная доля и доля до зачисления патронов, пока предмет в руках живого игрока не готов; иначе None."""
        if not (0 <= p_idx < len(self.ready_spans)) or not self._is_alive_now(p_idx):
            return None
        i = bisect.bisect_right(self._ready_ticks[p_idx], tick) - 1
        if i < 0:
            return None
        start, end, kind, mark = self.ready_spans[p_idx][i]
        return (int(kind), (tick - start) / max(1.0, end - start), mark / 1000.0) if tick < end else None

    def _aim_lines_at(self, tick: float) -> tuple[list[dict], tuple[dict, float] | None]:
        """Перестрелки, след которых ещё на экране (новая последней), и последняя с прозрачностью подписи: цифры держатся дольше линии."""
        p_idx = self.pov_idx
        if self.cam_mode != "first" or not (0 <= p_idx < len(self.aim_lines)) or not self._is_alive_now(p_idx):
            return [], None
        i = bisect.bisect_right(self._aim_line_starts[p_idx], tick)
        recent = self.aim_lines[p_idx][max(0, i - 8):i]
        alpha = min(1.0, (recent[-1]["end"] + AIM_HOLD_TICKS - tick) / (AIM_LEGEND_FADE_SEC * self.tickrate)) if recent else 0.0
        lines = [rec for rec in recent if rec["end"] > tick - self.cfg["aim_trail_sec"] * self.tickrate]
        return lines, (recent[-1], alpha) if alpha > 0.0 else None

    def _view_angles(self, p_idx: int, tick: float) -> tuple[float, float] | None:
        """Куда смотрел игрок на дробном тике: (вверх-вниз, поворот) в градусах."""
        track = self.mouse_tracks[p_idx]
        whole = math.floor(tick)
        i = bisect.bisect_right(track["t"], whole)
        if i == 0:
            return None
        pitch, yaw = track["p"][i - 1] / 100.0, track["y"][i - 1] / 100.0
        if i < len(track["t"]) and track["t"][i] == whole + 1 and not track["f"][i] & MOUSE_FLAG_NEW_LIFE:
            u = tick - whole
            return lerp(pitch, track["p"][i] / 100.0, u), lerp_angle(yaw, track["y"][i] / 100.0, u)
        return pitch, yaw

    def aim_scene(self) -> dict | None:
        """Что рисовать слою линий прямо сейчас: линии, тик и камера CS2 (место, взгляд с толчком от выстрелов, приближение)."""
        tick = self._pov_tick_at(time.perf_counter(), AIM_LINES_AHEAD_SEC)
        lines, legend = self._aim_lines_at(tick)
        look = self._view_angles(self.pov_idx, tick) if lines and self.mouse_tracks else None
        if look is None:
            return {"lines": [], "legend": legend, "tick": tick} if legend else None

        def at(values: list[int], pos: float, rest: float, axis: int = 0, axes: int = 1) -> float:
            k = max(0, int(pos))
            a, b = (values[j * axes + axis] if j * axes < len(values) else rest for j in (k, k + 1))
            return a + (b - a) * max(0.0, pos - k)

        rec = lines[-1]
        pos = tick - rec["start"]
        shift = [at(axis, pos, 0) / 100.0 for axis in rec["sway"]]
        kick = next((k for k in reversed(rec["kicks"]) if k[0] <= 100.0 * tick), None)
        if kick is not None:
            fade = math.exp(-CAM_KICK_DECAY * (tick - kick[0] / 100.0) / self.tickrate)
            shift = [s + v * fade / 100.0 for s, v in zip(shift, kick[1:])]
        fov = at(rec["fov"], pos, rec["fov"][-1] if rec["fov"] else 900) / 10.0
        return {
            "lines": lines,
            "legend": legend,
            "tick": tick,
            "life": self.cfg["aim_trail_sec"] * self.tickrate,
            "eye": [at(rec["eye"], pos, rec["eye"][axis - 3], axis, 3) / 10.0 for axis in range(3)],
            "look": (look[0] + shift[0], look[1] + shift[1]),
            "zoom": 1.0 / math.tan(math.radians(fov / 2.0)),
        }

    def _is_alive_now(self, p_idx: int) -> bool:
        if not self.frames:
            return False
        fi = max(0, min(len(self.frames) - 1, int(self.exact_frame)))
        return any(p[0] == p_idx and p[6] == 1 for p in self.frames[fi][2])

    def _strafe_window_ticks(self) -> int:
        sec = max(STRAFE_TIME_MIN, min(STRAFE_TIME_MAX, float(self.cfg.get("strafe_window_sec", STRAFE_TIME_DEFAULT))))
        return max(16, int(round(sec * self.tickrate)))

    def _get_recent_shots(self, p_idx: int, cur_tick: int) -> list[tuple[float, int, int, int, int, int, float]]:
        if p_idx < 0 or p_idx >= len(self.shots):
            return []
        p_shots = self.shots[p_idx]
        p_ticks = self._shot_ticks[p_idx]
        if not p_shots:
            return []
        win_ticks = self._strafe_window_ticks()
        tl_start = cur_tick - win_ticks
        lo = bisect.bisect_left(p_ticks, tl_start)
        hi = bisect.bisect_right(p_ticks, cur_tick)
        out: list[tuple[float, int, int, int, int, int, float]] = []
        for idx in range(lo, hi):
            shot = p_shots[idx]
            st, s_spd, s_max, s_acc, s_air = shot[:5]
            s_outcome = int(shot[5]) if len(shot) >= 6 else 0
            u = max(0.0, min(1.0, (st - tl_start) / float(win_ticks)))
            out.append((u, s_spd, s_max, s_acc, s_air, s_outcome, self._shot_spread_ratio(p_idx, st)))
        return out

    def _get_recent_bullet_hits(self, p_idx: int, cur_tick: int) -> list[float]:
        if p_idx < 0 or p_idx >= len(self.bullet_hits):
            return []
        p_hits = self.bullet_hits[p_idx]
        if not p_hits:
            return []
        win_ticks = self._strafe_window_ticks()
        tl_start = cur_tick - win_ticks
        lo = bisect.bisect_left(p_hits, tl_start)
        hi = bisect.bisect_right(p_hits, cur_tick)
        return [
            max(0.0, min(1.0, (ht - tl_start) / float(win_ticks)))
            for ht in p_hits[lo:hi]
        ]

    def _get_velocity_samples(self, p_idx: int, cur_tick: int) -> list[tuple[float, float, int, bool, bool]]:
        if not self.frames:
            return []
        win_ticks = self._strafe_window_ticks()
        tl_start = cur_tick - win_ticks
        lo = max(0, bisect.bisect_left(self._frame_ticks, tl_start) - 1)
        hi = bisect.bisect_right(self._frame_ticks, cur_tick)
        out: list[tuple[float, float, int, bool, bool]] = []
        for fi in range(lo, hi):
            ft, _, p_states = self.frames[fi]
            pst = next((p for p in p_states if p[0] == p_idx), None)
            if pst is None:
                continue
            u = max(0.0, min(1.0, (ft - tl_start) / float(win_ticks)))
            is_alive = bool(pst[6] == 1)
            spd = float(pst[10]) if (is_alive and len(pst) > 10) else 0.0
            max_spd = int(pst[11]) if len(pst) > 11 else 250
            is_air = bool(pst[12]) if (is_alive and len(pst) > 12) else False
            out.append((u, spd, max_spd, is_air, is_alive))
        if out and out[-1][4] and out[-1][0] < 0.999 and p_idx == self.pov_idx:
            live_spd, live_max_spd, live_is_air = self._get_pov_weapon_state()
            out.append((1.0, live_spd, live_max_spd, live_is_air, True))
        return out

    def _get_strafe_spans(self, p_idx: int, cur_tick: int) -> list[tuple[float, float, int]]:
        if p_idx < 0 or p_idx >= len(self.keystrokes):
            return []
        ticks_list, masks_list = self.keystrokes[p_idx]
        if not ticks_list:
            return []

        win_ticks = self._strafe_window_ticks()
        tl_start = cur_tick - win_ticks
        tl_end = cur_tick + 1
        idx0 = max(0, bisect.bisect_right(ticks_list, tl_start) - 1)
        idx1 = bisect.bisect_right(ticks_list, cur_tick) - 1
        if idx1 < 0:
            return []

        merged: list[list[int]] = []
        n_rle = len(ticks_list)
        for i in range(idx0, idx1 + 1):
            s = max(tl_start, ticks_list[i])
            e = min(tl_end, ticks_list[i + 1]) if (i + 1) < n_rle else tl_end
            if e <= s:
                continue
            move = masks_list[i] & (KEY_W | KEY_A | KEY_S | KEY_D)
            if merged and merged[-1][2] == move and merged[-1][1] == s:
                merged[-1][1] = e
            else:
                merged.append([s, e, move])

        return [
            (max(0.0, (s - tl_start) / float(win_ticks)), min(1.0, (e - tl_start) / float(win_ticks)), move)
            for s, e, move in merged
            if e > s
        ]

    def _get_active_flash_card(
        self, p_idx: int, cur_tick: int
    ) -> tuple[str, int, int, float, float, float, int, bool] | None:
        """Кого и на сколько секунд ослепил игрок: то же, что показывают белые кольца на миникарте."""
        if not 0 <= p_idx < len(self.flash_hits):
            return None
        tr = max(1.0, self.tickrate)
        ticks = self._flash_hit_ticks[p_idx]
        first = bisect.bisect_left(ticks, cur_tick - int(round(16.0 * tr)))
        events = self.flash_hits[p_idx][first : bisect.bisect_right(ticks, cur_tick)]
        if not events:
            return None

        cur_sec = cur_tick / tr
        fade_sec = 0.5
        bursts: list[tuple[int, list[tuple[int, int, float]], float, float, float]] = []
        cur_start = events[0][0]
        cur_evs: list[tuple[int, int, float]] = [events[0]]
        cur_max_end = events[0][0] / tr + events[0][2]

        for ev in events[1:]:
            ev_sec = ev[0] / tr
            if ev_sec <= cur_max_end + 0.1:
                cur_evs.append(ev)
                ev_end = ev_sec + ev[2]
                if ev_end > cur_max_end:
                    cur_max_end = ev_end
            else:
                vis_end = max(cur_max_end, cur_start / tr + 1.8)
                bursts.append((cur_start, cur_evs, cur_max_end, vis_end, vis_end + fade_sec))
                cur_start = ev[0]
                cur_evs = [ev]
                cur_max_end = ev_sec + ev[2]
        vis_end = max(cur_max_end, cur_start / tr + 1.8)
        bursts.append((cur_start, cur_evs, cur_max_end, vis_end, vis_end + fade_sec))

        live = [b for b in bursts if cur_sec <= b[4]]
        if not live:
            return None

        blinding_bursts = [b for b in live if b[2] > cur_sec]
        if blinding_bursts:
            burst_start, burst_evs, _, vis_end, _ = max(blinding_bursts, key=lambda b: (b[2], b[0]))
        else:
            burst_start, burst_evs, _, vis_end, _ = max(live, key=lambda b: (b[3], b[0]))

        count = len({ev[1] for ev in burst_evs})
        blinding_evs = [ev for ev in burst_evs if (ev[0] / tr + ev[2]) > cur_sec]
        if blinding_evs:
            gov = max(blinding_evs, key=lambda e: (e[0] / tr + e[2], e[2]))
            display_dur = float(gov[2])
            rem_sec = max(0.0, (gov[0] / tr + gov[2]) - cur_sec)
            bar_frac = max(0.0, min(1.0, rem_sec / max(0.1, display_dur)))
        else:
            gov = max(burst_evs, key=lambda e: (e[0] / tr + e[2], e[2]))
            display_dur = float(gov[2])
            bar_frac = 0.0
        fade_alpha = 1.0 if cur_sec <= vis_end else max(0.0, 1.0 - (cur_sec - vis_end) / fade_sec)
        if fade_alpha <= 0.01:
            return None
        return ("flash", burst_start, count, display_dur, bar_frac, fade_alpha, 0, False)

    def _get_active_he_card(
        self, p_idx: int, cur_tick: int
    ) -> tuple[str, int, int, float, float, float, int, bool] | None:
        if p_idx < 0 or p_idx >= len(self._he_hits):
            return None
        evs = self._he_hits[p_idx]
        ticks = self._he_hit_ticks[p_idx]
        if not evs:
            return None
        pos = bisect.bisect_right(ticks, cur_tick) - 1
        if pos < 0:
            return None

        tr = max(1.0, self.tickrate)
        hold_sec = 2.6
        fade_sec = 0.5
        last_tick = ticks[pos]
        age_last = (cur_tick - last_tick) / tr
        if age_last < 0.0 or age_last > hold_sec + fade_sec:
            return None

        merge_gap_ticks = int(round(0.6 * tr))
        start_idx = pos
        while start_idx > 0 and (ticks[start_idx] - ticks[start_idx - 1]) <= merge_gap_ticks:
            start_idx -= 1

        start_tick = ticks[start_idx]
        victims: set[int] = set()
        killed_victims: set[int] = set()
        total_dmg = 0
        for tk, v_idx, dmg, killed in evs[start_idx : pos + 1]:
            victims.add(v_idx)
            total_dmg += dmg
            if killed:
                killed_victims.add(v_idx)

        bar_frac = max(0.0, min(1.0, 1.0 - age_last / hold_sec))
        fade_alpha = 1.0 if age_last <= hold_sec else max(0.0, 1.0 - (age_last - hold_sec) / fade_sec)
        if fade_alpha <= 0.01:
            return None
        return ("he", start_tick, len(victims), float(total_dmg), bar_frac, fade_alpha, len(killed_victims), False)

    def _get_active_fire_card(
        self, p_idx: int, cur_tick: int
    ) -> tuple[str, int, int, float, float, float, int, bool] | None:
        if p_idx < 0 or p_idx >= len(self._fire_hits):
            return None
        evs = self._fire_hits[p_idx]
        ticks = self._fire_hit_ticks[p_idx]
        if not evs:
            return None
        pos = bisect.bisect_right(ticks, cur_tick) - 1
        if pos < 0:
            return None

        tr = max(1.0, self.tickrate)
        session_gap_ticks = int(round(2.2 * tr))
        max_span_ticks = int(round(10.0 * tr))
        burning_win_sec = 0.45
        hold_sec = 2.2
        fade_sec = 0.5

        last_tick = ticks[pos]
        age_last = (cur_tick - last_tick) / tr
        if age_last < 0.0 or age_last > hold_sec + fade_sec:
            return None

        start_idx = pos
        while start_idx > 0:
            prev_tick = ticks[start_idx - 1]
            if (ticks[start_idx] - prev_tick) > session_gap_ticks:
                break
            if (last_tick - prev_tick) > max_span_ticks:
                break
            start_idx -= 1

        start_tick = ticks[start_idx]
        victims: set[int] = set()
        killed_victims: set[int] = set()
        total_dmg = 0
        for tk, v_idx, dmg, killed in evs[start_idx : pos + 1]:
            victims.add(v_idx)
            total_dmg += dmg
            if killed:
                killed_victims.add(v_idx)

        is_burning = age_last <= burning_win_sec
        if is_burning:
            bar_frac = 1.0
        else:
            bar_frac = max(0.0, min(1.0, 1.0 - (age_last - burning_win_sec) / max(0.1, hold_sec - burning_win_sec)))
        fade_alpha = 1.0 if age_last <= hold_sec else max(0.0, 1.0 - (age_last - hold_sec) / fade_sec)
        if fade_alpha <= 0.01:
            return None
        return ("fire", start_tick, len(victims), float(total_dmg), bar_frac, fade_alpha, len(killed_victims), is_burning)

    def _get_active_utility_hits(
        self, p_idx: int, cur_tick: int
    ) -> list[tuple[str, int, int, float, float, float, int, bool]]:
        cards: list[tuple[str, int, int, float, float, float, int, bool]] = []
        for fn in (self._get_active_flash_card, self._get_active_he_card, self._get_active_fire_card):
            card = fn(p_idx, cur_tick)
            if card is not None:
                cards.append(card)
        kind_order = {"flash": 0, "he": 1, "fire": 2}
        cards.sort(key=lambda c: (c[1], kind_order.get(c[0], 9)))
        return cards

    def _compute_noise_circle(self, display_tick: int) -> tuple[float, float] | None:
        pov_alive = False
        if self.frames:
            fi = max(0, min(len(self.frames) - 1, int(self.exact_frame)))
            pov_st = next((p for p in self.frames[fi][2] if p[0] == self.pov_idx), None)
            pov_alive = bool(pov_st and pov_st[6] == 1)

        if not pov_alive or not (0 <= self.pov_idx < len(self.footsteps)):
            return None

        fs_ticks = self.footsteps[self.pov_idx]
        if not fs_ticks:
            return None
        fpos = bisect.bisect_right(fs_ticks, display_tick) - 1
        if fpos < 0:
            return None
        fs_age = (display_tick - fs_ticks[fpos]) / max(1.0, self.tickrate)
        if 0.0 <= fs_age <= 0.35:
            return (1100.0, 1.0)
        if 0.35 < fs_age <= 0.60:
            alpha = max(0.0, 1.0 - (fs_age - 0.35) / 0.25)
            if alpha > 0.02:
                return (1100.0, alpha)
        return None

    def _refresh_hud_overlays(self):
        """Данные виджетов: действия наблюдаемого игрока на его тике (_pov_tick), как в картинке CS2, остальное на тике мира."""
        display_tick = int(round(self._exact_tick))
        pov_tick, pov_display_tick = self._pov_tick, int(round(self._pov_tick))
        mask = self._get_key_mask_at(self.pov_idx, pov_display_tick)
        spd, max_spd, is_air = self._get_pov_weapon_state()
        self._noise_circle = self._compute_noise_circle(pov_display_tick)

        if self.cfg.get("keys_enabled", True):
            self.keystroke_overlay.display_mask = mask
            self.keystroke_overlay.wheel = self._get_wheel(self.pov_idx, pov_tick)
            if self.keystroke_overlay.isVisible():
                self.keystroke_overlay.update()
        if self.cfg.get("mouse_enabled", True):
            pov_alive = False
            if self.frames:
                fi = max(0, min(len(self.frames) - 1, int(self.exact_frame)))
                pov_st = next((p for p in self.frames[fi][2] if p[0] == self.pov_idx), None)
                pov_alive = bool(pov_st and pov_st[6] == 1)
            samples, scoped = self._get_mouse_samples(self.pov_idx, pov_tick) if pov_alive else ([], False)
            for mouse_ov in (self.keystroke_overlay, self.aim_trail_overlay):
                mouse_ov.samples = samples
                mouse_ov.now_tick = pov_tick
            self.aim_trail_overlay.cam = (samples[-1][3], samples[-1][4]) if samples and not scoped else None
            if scoped:
                self.aim_trail_overlay.samples = []
            if samples and 0 <= self.pov_idx < len(self._shot_ticks):
                p_shots = self._shot_ticks[self.pov_idx]
                lo = bisect.bisect_left(p_shots, samples[0][0])
                hi = bisect.bisect_right(p_shots, pov_tick)
                self.aim_trail_overlay.shot_ticks = p_shots[lo:hi]
            else:
                self.aim_trail_overlay.shot_ticks = []
            for mouse_ov in (self.keystroke_overlay, self.aim_trail_overlay):
                if mouse_ov.isVisible():
                    mouse_ov.update()
        if self.cfg.get("spray_enabled", True):
            self.spray_overlay.spray = self._get_spray(self.pov_idx, pov_tick)
            if self.spray_overlay.isVisible():
                self.spray_overlay.update()
        else:
            self.spray_overlay.spray = None
        if self.cfg.get("impacts_enabled", True):
            self.impact_overlay.impacts = self._get_impacts(self.pov_idx, pov_tick)
            if self.impact_overlay.isVisible():
                self.impact_overlay.update()
        else:
            self.impact_overlay.impacts = None
        if self.aimlines_on and self.aim_lines_overlay.isVisible() and any(self._aim_lines_at(pov_tick)):
            self.aim_lines_overlay.start()
        self.ready_ring.ring = self._get_ready_ring(self.pov_idx, pov_tick) if self.ready_ring.is_enabled() else None
        if self.ready_ring.isVisible():
            self.ready_ring.update()
        if self.quick_bar.isVisible():
            self.quick_bar.update()
        if self.calib_mode and self.player_bar.isVisible():
            self.player_bar.update()
        if self.cfg.get("strafe_enabled", True):
            self.strafe_overlay.display_speed = spd
            self.strafe_overlay.weapon_max_speed = max_spd
            self.strafe_overlay.weapon_name = self._get_pov_weapon_name()
            self.strafe_overlay.is_airborne = is_air
            self.strafe_overlay.spans = self._get_strafe_spans(self.pov_idx, pov_display_tick)
            self.strafe_overlay.recent_shots = self._get_recent_shots(self.pov_idx, pov_display_tick)
            self.strafe_overlay.recent_hits = self._get_recent_bullet_hits(self.pov_idx, pov_display_tick)
            if self.strafe_overlay._is_graph_style():
                self.strafe_overlay.vel_samples = self._get_velocity_samples(self.pov_idx, pov_display_tick)
            else:
                self.strafe_overlay.vel_samples = []
            if self.strafe_overlay.isVisible():
                self.strafe_overlay.update()
        if self.cfg.get("flash_enabled", True):
            self.flash_overlay.active_hits = self._get_active_utility_hits(self.pov_idx, display_tick)
            if self.flash_overlay.isVisible():
                self.flash_overlay.update()
        else:
            self.flash_overlay.active_hits = []

        if self.voice_overlay.is_enabled():
            self.voice_overlay.active_speakers = self._get_active_speakers(display_tick)
            if self.voice_overlay.isVisible():
                self.voice_overlay.update()
        else:
            self.voice_overlay.active_speakers = []

        if self.cfg.get("next_round_enabled", True):
            self.next_round_overlay.active_skip = self._get_active_death_skip()
            if self.next_round_overlay.isVisible():
                self.next_round_overlay.update()
        else:
            self.next_round_overlay.active_skip = None

        if self.cfg.get("nade_chat_enabled", True):
            self.nade_chat_overlay.active_messages = self._get_active_nade_chat(display_tick)
            if self.nade_chat_overlay.isVisible():
                self.nade_chat_overlay.update()
        else:
            self.nade_chat_overlay.active_messages = []

    def _get_player_frame_meta(self) -> dict[int, tuple[int, bool, str]]:
        if not self.frames:
            return {}
        fi = max(0, min(len(self.frames) - 1, int(self.exact_frame)))
        return {int(p[0]): (int(p[5]), bool(p[6]), str(p[7])) for p in self.frames[fi][2]}

    def _pov_team_pidxs(self, meta: dict[int, tuple[int, bool, str]] | None = None) -> tuple[int, set[int]]:
        if meta is None:
            meta = self._get_player_frame_meta()
        if self.pov_idx in meta:
            pov_team = meta[self.pov_idx][0]
            team_pidxs = {pid for pid, (tm, _, _) in meta.items() if tm == pov_team}
        else:
            pov_pl = next((p for p in self.players if int(p.get("idx", -1)) == self.pov_idx), None)
            pov_team = int(pov_pl.get("init_team", 0)) if pov_pl else 0
            if pov_team in (2, 3):
                team_pidxs = {int(p["idx"]) for p in self.players if int(p.get("init_team", 0)) == pov_team}
            else:
                team_pidxs = {self.pov_idx}
        team_pidxs.add(self.pov_idx)
        return (pov_team, team_pidxs)

    def _get_place_at(self, p_idx: int, tick: int) -> str:
        if not (0 <= p_idx < len(self.player_places)):
            return ""
        ticks = self._player_place_ticks[p_idx]
        if not ticks:
            return ""
        pos = bisect.bisect_right(ticks, tick) - 1
        if pos < 0:
            return ""
        pid = int(self.player_places[p_idx][pos][1])
        if 0 <= pid < len(self.places):
            return self.places[pid]
        return ""

    def _get_active_nade_chat(self, cur_tick: int) -> list[tuple[int, QColor, str, str, float, str]]:
        if not self.nade_throws or not self.frames:
            return []
        meta = self._get_player_frame_meta()
        pov_team, _ = self._pov_team_pidxs(meta)
        if pov_team not in (2, 3):
            return []
        rate = max(1.0, self.tickrate)
        max_age_ticks = int(math.ceil(NADE_CHAT_FADE_OUT_END_SEC * rate))
        lo = bisect.bisect_left(self._nade_throw_ticks, cur_tick - max_age_ticks)
        hi = bisect.bisect_right(self._nade_throw_ticks, cur_tick)
        active: list[tuple[int, QColor, str, str, float, str]] = []
        for ev in self.nade_throws[lo:hi]:
            ev_tick, p_idx, nade_code, ev_team = int(ev[0]), int(ev[1]), str(ev[2]), int(ev[3])
            if ev_team != pov_team:
                continue
            age_sec = (self._exact_tick - float(ev_tick)) / rate
            if age_sec < 0.0 or age_sec > NADE_CHAT_FADE_OUT_END_SEC:
                continue
            if age_sec < NADE_CHAT_FADE_IN_SEC:
                alpha = max(0.0, age_sec / NADE_CHAT_FADE_IN_SEC)
            elif age_sec <= NADE_CHAT_HOLD_SEC:
                alpha = 1.0
            else:
                alpha = max(
                    0.0,
                    1.0 - (age_sec - NADE_CHAT_HOLD_SEC) / max(0.01, NADE_CHAT_FADE_OUT_END_SEC - NADE_CHAT_HOLD_SEC),
                )
            if alpha <= 0.01:
                continue
            name = self._player_names.get(p_idx, "Player")
            p_color = meta[p_idx][2] if p_idx in meta else "gray"
            dot_col = VOICE_PLAYER_COLORS.get(p_color, VOICE_PLAYER_COLORS["gray"])
            place = self._get_place_at(p_idx, ev_tick)
            active.append((ev_team, dot_col, name, nade_code, alpha, place))
        return active[-NADE_CHAT_MAX_ROWS:]

    def _active_enemy_reaction_map(
        self,
        cur_tick: int | None = None,
        team_pidxs: set[int] | None = None,
    ) -> dict[int, float]:
        if not bool(self.cfg.get("voice_enemy_reaction", False)):
            return {}
        if str(self.cfg.get("voice_mode", "team")) != "team":
            return {}
        if self._voice_solo or not self._voice_spectating_player:
            return {}
        if not (0 <= self.pov_idx < len(self.kill_events)):
            return {}
        p_kills = self.kill_events[self.pov_idx]
        if not p_kills:
            return {}

        tick = int(round(self._exact_tick)) if cur_tick is None else int(cur_tick)
        dur_sec = max(
            VOICE_REACTION_SEC_MIN,
            min(VOICE_REACTION_SEC_MAX, int(self.cfg.get("voice_enemy_reaction_sec", VOICE_REACTION_SEC_DEFAULT))),
        )
        dur_ticks = max(1, int(round(dur_sec * self.tickrate)))

        starts = self._kill_event_ticks[self.pov_idx]
        lo = bisect.bisect_left(starts, tick - dur_ticks)
        hi = bisect.bisect_right(starts, tick)
        if lo >= hi:
            return {}

        if team_pidxs is None:
            _, team_pidxs = self._pov_team_pidxs()

        result: dict[int, float] = {}
        for k_tick, v_idx in p_kills[lo:hi]:
            if v_idx == self.pov_idx or v_idx in self._voice_muted or v_idx in team_pidxs:
                continue
            end_tick = k_tick + dur_ticks
            if tick >= end_tick:
                continue
            rem = max(0.0, min(1.0, (end_tick - tick) / float(dur_ticks)))
            if v_idx not in result or rem > result[v_idx]:
                result[v_idx] = rem
        return result

    def _effective_voice_pidxs(self, cur_tick: int | None = None) -> tuple[set[int], bool]:
        mode = str(self.cfg.get("voice_mode", "team"))
        if mode == "off":
            return (set(), False)
        if self._voice_solo:
            return (set(self._voice_solo), False)
        if mode == "all":
            all_idxs = {int(p["idx"]) for p in self.players}
            if not self._voice_muted:
                return (all_idxs, True)
            return (all_idxs - self._voice_muted, False)

        _, team_pidxs = self._pov_team_pidxs()
        reaction_map = self._active_enemy_reaction_map(cur_tick=cur_tick, team_pidxs=team_pidxs)
        return ((team_pidxs | set(reaction_map.keys())) - self._voice_muted, False)

    def _compute_voice_mask(self) -> tuple[int, int]:
        allowed, use_all = self._effective_voice_pidxs()
        if use_all:
            return (-1, -1)
        if not allowed:
            return (0, 0)

        mask = 0
        for p_idx in allowed:
            slot = self._player_voice_slots.get(p_idx)
            if slot is not None and 0 <= slot < 64:
                mask |= 1 << slot
        return (_u32_to_i32(mask & 0xFFFFFFFF), _u32_to_i32((mask >> 32) & 0xFFFFFFFF))

    def _sync_voice_cvars(self, force: bool = False, netcon_ok: bool | None = None, in_menu: bool = False):
        if netcon_ok is None:
            with self.sync_state.lock:
                netcon_ok = self.sync_state.netcon_connected
        if not netcon_ok or in_menu:
            self._last_voice_mask = None
            return
        mask = self._compute_voice_mask()
        if force or mask != self._last_voice_mask:
            if self.netcon.set_voice_indices(mask[0], mask[1]):
                self._last_voice_mask = mask

    def _apply_voice_change(self, sync_calib: bool = False):
        self._sync_voice_cvars(force=True, in_menu=self._last_voice_in_menu)
        if sync_calib:
            self.voice_overlay.sync_calib_mode(self.calib_mode)
        self._refresh_hud_overlays()
        if hasattr(self, "remote_win"):
            self.remote_win.refresh_voice_ui()

    def set_voice_mode(self, mode: str):
        if mode not in VOICE_MODES:
            return
        self.cfg["voice_mode"] = mode
        if mode in ("team", "all"):
            self._voice_solo.clear()
        self._save_cfg()
        self._apply_voice_change(sync_calib=True)

    def set_voice_hud_enabled(self, enabled: bool):
        self.cfg["voice_hud_enabled"] = bool(enabled)
        self._save_cfg()
        self.voice_overlay.sync_calib_mode(self.calib_mode)
        self._refresh_hud_overlays()
        if hasattr(self, "remote_win"):
            self.remote_win.refresh_voice_ui()

    def set_voice_enemy_reaction(self, enabled: bool):
        self.cfg["voice_enemy_reaction"] = bool(enabled)
        self._save_cfg()
        self._apply_voice_change()
        if self.calib_mode:
            self.voice_overlay.update()

    def set_voice_enemy_reaction_sec(self, sec: int):
        clamped = max(VOICE_REACTION_SEC_MIN, min(VOICE_REACTION_SEC_MAX, int(sec)))
        self.cfg["voice_enemy_reaction_sec"] = clamped
        self._save_cfg()
        self._apply_voice_change()

    def toggle_voice_mute(self, p_idx: int):
        p_idx = int(p_idx)
        if p_idx in self._voice_muted:
            self._voice_muted.discard(p_idx)
        else:
            self._voice_muted.add(p_idx)
            self._voice_solo.discard(p_idx)
        self._apply_voice_change()

    def toggle_voice_solo(self, p_idx: int):
        p_idx = int(p_idx)
        sync_calib = False
        if p_idx in self._voice_solo:
            self._voice_solo.discard(p_idx)
        else:
            self._voice_solo.add(p_idx)
            self._voice_muted.discard(p_idx)
            if str(self.cfg.get("voice_mode", "team")) == "off":
                self.cfg["voice_mode"] = "team"
                self._save_cfg()
                sync_calib = True
        self._apply_voice_change(sync_calib=sync_calib)

    def clear_voice_mixer(self):
        self._voice_muted.clear()
        self._voice_solo.clear()
        self._apply_voice_change()

    def _get_active_speakers(self, cur_tick: int) -> list[tuple[int, str, int, QColor, bool, bool, float, bool, float, str]]:
        allowed, use_all = self._effective_voice_pidxs(cur_tick=cur_tick)
        if (not use_all and not allowed) or not self.voice_intervals or not self.frames:
            return []

        state_by_idx = self._get_player_frame_meta()
        pov_team, team_pidxs = self._pov_team_pidxs(state_by_idx)
        reaction_map = self._active_enemy_reaction_map(cur_tick=cur_tick, team_pidxs=team_pidxs)

        hold_ticks = int(round(VOICE_HOLD_SEC * self.tickrate))
        fade_ticks = max(1, int(round(VOICE_FADE_SEC * self.tickrate)))

        active: list[tuple[int, int, str, int, QColor, bool, bool, bool, float, bool, float, str]] = []
        for p_idx, p_ivs in enumerate(self.voice_intervals):
            if not p_ivs or p_idx >= len(self._voice_starts):
                continue
            if not use_all and p_idx not in allowed:
                continue
            if p_idx in state_by_idx:
                p_team, is_alive, p_color = state_by_idx[p_idx]
            else:
                pl = next((p for p in self.players if int(p.get("idx", -1)) == p_idx), None)
                p_team = int(pl.get("init_team", 0)) if pl else 0
                is_alive = False
                p_color = "gray"
            is_enemy = pov_team in (2, 3) and p_team in (2, 3) and p_team != pov_team
            is_pov = bool(self._voice_spectating_player and p_idx == self.pov_idx)
            is_reaction = p_idx in reaction_map
            reaction_frac = reaction_map.get(p_idx, 0.0)

            starts = self._voice_starts[p_idx]
            pos = bisect.bisect_right(starts, cur_tick) - 1
            if pos < 0:
                continue
            iv_start, iv_end = p_ivs[pos]
            if cur_tick < iv_start or cur_tick > iv_end + hold_ticks + fade_ticks:
                continue
            if cur_tick <= iv_end + hold_ticks:
                alpha = 1.0
            else:
                alpha = max(0.0, 1.0 - (cur_tick - (iv_end + hold_ticks)) / float(fade_ticks))
            if alpha <= 0.02:
                continue
            dot_col = VOICE_PLAYER_COLORS.get(p_color, VOICE_PLAYER_COLORS["gray"])
            name = self._player_names.get(p_idx, "Player")
            place = self._get_place_at(p_idx, cur_tick) if (is_alive and not is_reaction) else ""
            active.append(
                (int(iv_start), p_idx, name, p_team, dot_col, is_alive, is_pov, is_enemy, alpha, is_reaction, reaction_frac, place)
            )

        active.sort(key=lambda item: (item[0], item[1]))
        if len(active) > VOICE_MAX_ROWS:
            active.sort(key=lambda item: (0 if (item[9] or item[6]) else (2 if item[7] else 1), item[0], item[1]))
            active = active[:VOICE_MAX_ROWS]
            active.sort(key=lambda item: (item[0], item[1]))
        return [
            (p_idx, name, p_team, dot_col, is_alive, is_pov, alpha, is_reaction, reaction_frac, place)
            for _, p_idx, name, p_team, dot_col, is_alive, is_pov, _, alpha, is_reaction, reaction_frac, place in active
        ]

    def _update_last_seen_and_deaths(self, f_idx: int):
        cur_tick = self.frames[f_idx][0]
        round_start_tick = self._current_round_start_tick(cur_tick)
        max_win = int(max(Q_DECAY_SEC, DEATH_X_DECAY_SEC) * self.tickrate)
        self.last_seen.clear()
        self.last_seen_c4 = None
        self.was_spotted_before_death.clear()
        self.death_ticks.clear()

        start_i = f_idx
        while (
            start_i > 0
            and cur_tick - self.frames[start_i - 1][0] <= max_win
            and self.frames[start_i - 1][0] >= round_start_tick
        ):
            start_i -= 1

        prev_alive: dict[int, int] = {}
        for i in range(start_i, f_idx + 1):
            t, _, p_states = self.frames[i]
            pov_st = next((p for p in p_states if p[0] == self.pov_idx), None)
            if not pov_st:
                continue
            pov_team = pov_st[5]
            teammates = {p[0] for p in p_states if p[5] == pov_team}
            for p in p_states:
                p_id, px, py, _, _, p_team, p_alive, _, _, spot_idxs = p[:10]
                was_alive = prev_alive.get(p_id, p_alive)
                if was_alive == 1 and p_alive == 0:
                    self.death_ticks[p_id] = t
                    if p_team != pov_team:
                        spotted_at_death = any(s in teammates for s in spot_idxs)
                        if not spotted_at_death and self.c4_per_frame and i < len(self.c4_per_frame):
                            c4_f = self.c4_per_frame[i]
                            if c4_f is not None and c4_f[0] == "carried" and c4_f[4] == p_id:
                                spotted_at_death = any(s in teammates for s in c4_f[5])
                        if spotted_at_death:
                            self.was_spotted_before_death.add(p_id)
                        else:
                            self.was_spotted_before_death.discard(p_id)
                elif was_alive == 0 and p_alive == 1:
                    self.death_ticks.pop(p_id, None)
                    self.was_spotted_before_death.discard(p_id)
                prev_alive[p_id] = p_alive

                if p_team == pov_team:
                    continue

                if not p_alive:
                    self.last_seen.pop(p_id, None)
                    continue

                spotted = any(s in teammates for s in spot_idxs)
                if spotted and (cur_tick - t) <= max_win:
                    self.last_seen[p_id] = {"x": px, "y": py, "tick": t, "active": i == f_idx}
                elif p_id in self.last_seen and i == f_idx:
                    self.last_seen[p_id]["active"] = False

        cur_p_states = self.frames[f_idx][2]
        pov_st_now = next((p for p in cur_p_states if p[0] == self.pov_idx), None)
        if pov_st_now is not None and pov_st_now[5] == 3 and self.c4_per_frame:
            c4_win = int(C4_DECAY_SEC * self.tickrate)
            for i in range(f_idx, -1, -1):
                t_i, _, p_states_i = self.frames[i]
                if t_i < round_start_tick or cur_tick - t_i > c4_win:
                    break
                c4_f = self.c4_per_frame[i]
                if c4_f is None:
                    break
                st_i, bx_i, by_i, bz_i, carrier_i, spot_idxs_i = c4_f
                ct_ids = {p[0] for p in p_states_i if p[5] == 3}
                if st_i == "carried" and carrier_i >= 0:
                    cp = next((p for p in p_states_i if p[0] == carrier_i), None)
                    if cp is not None and cp[6] == 1 and cp[5] != 3:
                        if any(s in ct_ids for s in cp[9]) or any(s in ct_ids for s in spot_idxs_i):
                            self.last_seen_c4 = {
                                "x": cp[1],
                                "y": cp[2],
                                "z": cp[3],
                                "tick": t_i,
                                "style": "carried_enemy",
                                "carrier_id": carrier_i,
                                "active": (i == f_idx),
                            }
                            break
                elif st_i in ("dropped", "planted"):
                    if any(s in ct_ids for s in spot_idxs_i):
                        self.last_seen_c4 = {
                            "x": bx_i,
                            "y": by_i,
                            "z": bz_i,
                            "tick": t_i,
                            "style": "planted" if st_i == "planted" else "dropped_ct",
                            "carrier_id": -1,
                            "active": (i == f_idx),
                        }
                        break

    def _sync_tick_from_gsi(
        self,
        now: float,
        gsi_live: dict,
        pos_seq: int,
        pos_ts: float,
        timer_seq: int,
        game_sec: float,
        obs_sid: str = "",
        gsi_phase: str = "",
        gsi_phase_ends_in: float = -1.0,
        gsi_phase_fresh: bool = False,
    ):
        """Тик мира сейчас: по местам всех, кроме наблюдаемого, - его TrueView рисует впереди, и это опережение меряется отдельно.

        Когда все стоят, часы ведёт обратный отсчёт раунда: game_sec - сколько секунд игры он уже отсчитал.
        """
        clock = self._clock
        if pos_seq != self._last_pos_seq:
            self._last_pos_seq = pos_seq
            poses = {self.sid_to_idx[sid]: pose for sid, pose in gsi_live.items() if sid in self.sid_to_idx}
            own = self.sid_to_idx.get(obs_sid, -1)
            own_pose = poses.pop(own, None)
            lead = self._leads.get(own, POV_LEAD_TICKS) if own_pose is not None else 0.0
            alone = not poses and own_pose is not None
            guess, ahead = self._tick_at(pos_ts)[0], lead if alone else 0.0
            matched, sure = None, False
            if poses or alone:
                matched, sure = self._match_tick_from_gsi(
                    poses or {own: own_pose}, guess + ahead, gsi_phase, gsi_phase_ends_in, gsi_phase_fresh
                )
            if matched is not None:
                self._pos_match_ts = now
                tick = self._frame_to_tick(matched) - ahead
                own_tick = self._own_tick(own, own_pose, (tick if sure else guess) + lead) if own_pose is not None and not alone else None
                if own_tick is not None and sure:
                    self._feed_lead(own, own_tick - tick)
                elif own_tick is not None and abs(own_tick - lead - guess) < MATCH_RESYNC_TICKS:
                    tick, sure = own_tick - lead, True
                if sure or abs(tick - guess) > MATCH_RESYNC_TICKS:
                    clock.feed(pos_ts, tick)
                    self._timer_base = (game_sec, tick, now)
                else:
                    clock.confirm(pos_ts, guess)

        if timer_seq != self._last_timer_seq:
            self._last_timer_seq = timer_seq
            self._timer_alive_ts = now
            if self._timer_base is None:
                self._timer_base = (game_sec, self._tick_at(now)[0], now)
            base_sec, base_tick, base_ts = self._timer_base
            if now - base_ts > TIMER_ONLY_SEC:
                counted, running = base_tick + (game_sec - base_sec) * self.tickrate, clock.at(now)
                clock.confirm(now, running if abs(running - counted) <= TIMER_SLACK_TICKS else counted)
        soon = range(2, 2 + max(2, min(16, int(clock.rate * clock.HOLD_K * clock.interval))), 2)
        own = self.sid_to_idx.get(obs_sid, -1)
        still = now - clock.last[0] > 2.0 * clock.interval and all(self._nobody_moves(clock.last[1] + d, own) for d in soon)
        self._clock_still = still and now - self._timer_alive_ts < max(0.32, 0.22 * self.tickrate / max(0.25 * self.tickrate, clock.rate))
        self._exact_tick, self._is_playing = self._tick_at(now)
        self.exact_frame = self._tick_to_frame(self._exact_tick)
        self._pov_tick = self._pov_tick_at(now)

    def _tick_at(self, now: float) -> tuple[float, bool]:
        tick, playing = self._clock.tick_at(now, self._clock_still)
        return (min(float(self._frame_ticks[-1]), tick) if self._frame_ticks else tick), playing

    def _pov_tick_at(self, now: float, ahead_sec: float = 0.0) -> float:
        """Тик, на котором CS2 рисует взгляд и действия наблюдаемого игрока; ahead_sec - на сколько позже кадр дойдёт до экрана."""
        tick, playing = self._tick_at(now)
        return tick + self._leads.get(self.pov_idx, POV_LEAD_TICKS) + (ahead_sec * self._clock.rate if playing else 0.0)

    def _on_tick(self):
        now = time.perf_counter()

        with self.sync_state.lock:
            gsi_ok = self.sync_state.gsi_connected and (now - self.sync_state.gsi_last_ts < 5.0)
            activity = self.sync_state.activity
            obs_sid = self.sync_state.observed_steamid
            gsi_no_player = gsi_ok and self.sync_state.gsi_map_live and not self.sync_state.gsi_has_player
            gsi_live = self.sync_state.gsi_live_poses
            curr_ts = self.sync_state.gsi_last_change_ts
            pos_seq = self.sync_state.gsi_pos_seq
            timer_seq, game_sec = self.sync_state.gsi_timer_seq, self.sync_state.gsi_game_sec
            gsi_phase = self.sync_state.gsi_phase
            gsi_phase_ends_in = self.sync_state.gsi_phase_ends_in
            gsi_phase_ts = self.sync_state.gsi_phase_ts
            self._live_bomb = self.sync_state.gsi_bomb if gsi_ok else None
            self._live_has_weapons = self.sync_state.gsi_has_weapons if gsi_ok else False
            netcon_ok = self.sync_state.netcon_connected
        gsi_phase_fresh = bool(gsi_ok and gsi_phase_ts > 0.0 and (now - gsi_phase_ts) < 1.5)
        in_menu = gsi_ok and (activity == "menu")
        self.netcon.set_crosshair_in_demo(gsi_ok and not in_menu)
        just_connected = netcon_ok and not self._last_voice_netcon
        just_entered_demo = (gsi_ok and not in_menu) and self._last_voice_in_menu
        self._last_voice_netcon = netcon_ok
        self._last_voice_in_menu = in_menu or not gsi_ok
        self._voice_spectating_player = bool(self._lock_enabled or not gsi_ok or (obs_sid and obs_sid in self.sid_to_idx))
        if just_connected or just_entered_demo:
            self._showimpacts_pending = True
        if netcon_ok and gsi_ok and not in_menu:
            if self._showimpacts_pending:
                self._showimpacts_pending = not self.netcon.send_cmd(self._showimpacts_cmd())
            self._refresh_xray(now)

        cs_rect = find_cs2_client_rect()

        self._free_view = self.cam_mode == "free" or gsi_no_player
        self._hide_player_hud = self._free_view or self._fullmap
        if not self.calib_mode:
            hud_allowed = not self.demo_loading and (activity not in ("menu", "") or gsi_no_player)
            if in_menu or not hud_allowed:
                self._menu_clear_streak = 0
            else:
                self._menu_clear_streak = min(10, self._menu_clear_streak + 1)

            should_show = bool(cs_rect and cs_rect[4] and hud_allowed and not in_menu and self._menu_clear_streak >= 2)
            if not should_show:
                if self.isVisible():
                    self.hide()
                if self.keystroke_overlay.isVisible():
                    self.keystroke_overlay.hide()
                if self.aim_trail_overlay.isVisible():
                    self.aim_trail_overlay.hide()
                if self.strafe_overlay.isVisible():
                    self.strafe_overlay.hide()
                if self.flash_overlay.isVisible():
                    self.flash_overlay.hide()
                if self.voice_overlay.isVisible():
                    self.voice_overlay.hide()
                if self.next_round_overlay.isVisible():
                    self.next_round_overlay.hide()
                if self.nade_chat_overlay.isVisible():
                    self.nade_chat_overlay.hide()
                for extra_ov in (
                    self.player_bar, self.spray_overlay, self.impact_overlay, self.impacts_button, self.cam_buttons, self.quick_bar,
                    self.map_button, self.ready_ring, self.aimlines_button, self.aim_lines_overlay,
                ):
                    if extra_ov.isVisible():
                        extra_ov.hide()
                if gsi_ok and not in_menu:
                    if self._lock_enabled and self._lock_target_idx is not None:
                        if self.pov_idx != self._lock_target_idx:
                            self.pov_idx = self._lock_target_idx
                            self._last_frame_floor = -1
                    elif obs_sid and obs_sid in self.sid_to_idx:
                        new_pov = self.sid_to_idx[obs_sid]
                        if new_pov != self.pov_idx:
                            self.pov_idx = new_pov
                            self._last_frame_floor = -1
                    if gsi_live:
                        self._sync_tick_from_gsi(
                            now, gsi_live, pos_seq, curr_ts, timer_seq, game_sec, obs_sid, gsi_phase, gsi_phase_ends_in, gsi_phase_fresh
                        )
                    self._sync_voice_cvars(force=just_connected or just_entered_demo, netcon_ok=netcon_ok, in_menu=in_menu)
                else:
                    self._sync_voice_cvars(netcon_ok=netcon_ok, in_menu=True)
                return

            if self.cfg.get("radar_enabled", True) or self._fullmap:
                cx, cy, cw, ch, _ = cs_rect
                if self._fullmap:
                    px, py, pw = cx, cy, cw
                    ph = max(160, ch - int(round(ch * DEMO_BAR_PX_1080 / 1080.0)))
                    psize = ph
                else:
                    px = int(cx + cw * self.cfg["rel_x"])
                    py = int(cy + ch * self.cfg["rel_y"])
                    psize = max(160, int(round(ch * self.cfg["rel_size"])))
                    pw = int(round(psize * self._x_stretch()))
                    ph = psize + self._radar_extra_h(psize)
                self._radar_size = psize
                if self.x() != px or self.y() != py or self.width() != pw or self.height() != ph:
                    self.setGeometry(px, py, pw, ph)
                if not self.isVisible():
                    self.show()
                    if self._fullmap:
                        _apply_win32_overlay_styles(int(self.winId()), click_through=False, no_activate=True)
                    else:
                        self._apply_win32_styles(click_through=True)
                if self._fullmap:
                    if self.map_button.isVisible():
                        self.map_button.hide()
                else:
                    self.map_button.place_at_radar()
                    if not self.map_button.isVisible():
                        self.map_button.show()
                        self.map_button.make_clickable()
                        self.map_button.raise_()
            else:
                if self.isVisible():
                    self.hide()
                if self.map_button.isVisible():
                    self.map_button.hide()

            if self.cfg.get("keys_enabled", True) and self.has_keystrokes and not self._hide_player_hud:
                self.keystroke_overlay.update_placement(cs_rect)
                if not self.keystroke_overlay.isVisible():
                    self.keystroke_overlay.show()
                    _apply_win32_overlay_styles(int(self.keystroke_overlay.winId()), click_through=True)
            elif self.keystroke_overlay.isVisible():
                self.keystroke_overlay.hide()

            for trail_ov in (self.aim_trail_overlay, self.aim_lines_overlay):
                if trail_ov.is_enabled() and self.mouse_tracks and not self._hide_player_hud:
                    trail_ov.update_placement(cs_rect)
                    if not trail_ov.isVisible():
                        trail_ov.show()
                        _apply_win32_overlay_styles(int(trail_ov.winId()), click_through=True)
                elif trail_ov.isVisible():
                    trail_ov.hide()

            for click_ov in (self.player_bar, self.quick_bar, self.impacts_button, self.aimlines_button, self.cam_buttons):
                if click_ov.is_enabled() and not (self._fullmap and click_ov is not self.quick_bar):
                    click_ov.update_placement(cs_rect)
                    if not click_ov.isVisible():
                        click_ov.show()
                        click_ov.make_clickable()
                elif click_ov.isVisible():
                    click_ov.hide()

            if self.cfg.get("strafe_enabled", True) and not self._hide_player_hud:
                self.strafe_overlay.update_placement(cs_rect)
                if not self.strafe_overlay.isVisible():
                    self.strafe_overlay.show()
                    _apply_win32_overlay_styles(int(self.strafe_overlay.winId()), click_through=True)
            elif self.strafe_overlay.isVisible():
                self.strafe_overlay.hide()
        else:
            if not self.cfg.get("radar_enabled", True) and self.isVisible():
                self.hide()
            if self.map_button.isVisible():
                self.map_button.hide()
            for child in self._hud_children():
                if child.is_enabled() and not child.isVisible():
                    child.sync_calib_mode(True)
                elif not child.is_enabled() and child.isVisible():
                    child.hide()

        if self._lock_enabled and self._lock_target_idx is not None:
            if self.pov_idx != self._lock_target_idx:
                self.pov_idx = self._lock_target_idx
                self._last_frame_floor = -1
        elif obs_sid and obs_sid in self.sid_to_idx:
            new_pov = self.sid_to_idx[obs_sid]
            if new_pov != self.pov_idx:
                self.pov_idx = new_pov
                self._last_frame_floor = -1

        if gsi_ok and gsi_live:
            self._sync_tick_from_gsi(
                now, gsi_live, pos_seq, curr_ts, timer_seq, game_sec, obs_sid, gsi_phase, gsi_phase_ends_in, gsi_phase_fresh
            )

            targets = {idx: pose for sid, pose in gsi_live.items() if (idx := self.sid_to_idx.get(sid)) is not None}
            self._render_live_poses = self._pose_smoother.poses(now, pos_seq, curr_ts, targets)
        else:
            self._render_live_poses = {}
            self._pose_smoother.reset()

        cur_floor = int(self.exact_frame)
        if cur_floor != self._last_frame_floor:
            self._last_frame_floor = cur_floor
            self._update_last_seen_and_deaths(cur_floor)

        self._refresh_hud_overlays()
        self._sync_voice_cvars(force=just_connected or just_entered_demo, netcon_ok=netcon_ok, in_menu=in_menu)
        self._update_player_lock(
            now,
            gsi_ok,
            activity,
            obs_sid,
            gsi_phase,
            gsi_phase_ends_in,
            gsi_phase_fresh,
        )
        self._check_spec_request(now, obs_sid)
        if self.calib_mode:
            self.remote_win.refresh_info()
            self.remote_win.refresh_voice_ui()
        if not self.calib_mode and cs_rect:
            if self.cfg.get("flash_enabled", True) and self.flash_overlay.active_hits and not self._hide_player_hud:
                self.flash_overlay.update_placement(cs_rect)
                if not self.flash_overlay.isVisible():
                    self.flash_overlay.show()
                    _apply_win32_overlay_styles(int(self.flash_overlay.winId()), click_through=True)
            elif self.flash_overlay.isVisible():
                self.flash_overlay.hide()
            if self.spray_overlay.is_enabled() and self.spray_overlay.spray is not None and not self._hide_player_hud:
                self.spray_overlay.update_placement(cs_rect)
                if not self.spray_overlay.isVisible():
                    self.spray_overlay.show()
                    _apply_win32_overlay_styles(int(self.spray_overlay.winId()), click_through=True)
            elif self.spray_overlay.isVisible():
                self.spray_overlay.hide()
            if self.impact_overlay.is_enabled() and self.impact_overlay.impacts is not None and not self._hide_player_hud:
                self.impact_overlay.update_placement(cs_rect)
                if not self.impact_overlay.isVisible():
                    self.impact_overlay.show()
                    _apply_win32_overlay_styles(int(self.impact_overlay.winId()), click_through=True)
            elif self.impact_overlay.isVisible():
                self.impact_overlay.hide()
            if self.ready_ring.ring is not None and not self._hide_player_hud:
                self.ready_ring.update_placement(cs_rect)
                if not self.ready_ring.isVisible():
                    self.ready_ring.show()
                    _apply_win32_overlay_styles(int(self.ready_ring.winId()), click_through=True)
            elif self.ready_ring.isVisible():
                self.ready_ring.hide()
            if self.voice_overlay.is_enabled() and self.voice_overlay.active_speakers:
                self.voice_overlay.update_placement(cs_rect)
                if not self.voice_overlay.isVisible():
                    self.voice_overlay.show()
                    _apply_win32_overlay_styles(int(self.voice_overlay.winId()), click_through=True)
            elif self.voice_overlay.isVisible():
                self.voice_overlay.hide()
            if self.cfg.get("next_round_enabled", True) and self.next_round_overlay.active_skip is not None:
                self.next_round_overlay.update_placement(cs_rect)
                if not self.next_round_overlay.isVisible():
                    self.next_round_overlay.show()
                    _apply_win32_overlay_styles(
                        int(self.next_round_overlay.winId()), click_through=False, no_activate=True
                    )
            elif self.next_round_overlay.isVisible():
                self.next_round_overlay.hide()
            if self.cfg.get("nade_chat_enabled", True) and self.nade_chat_overlay.active_messages:
                self.nade_chat_overlay.update_placement(cs_rect)
                if not self.nade_chat_overlay.isVisible():
                    self.nade_chat_overlay.show()
                    _apply_win32_overlay_styles(int(self.nade_chat_overlay.winId()), click_through=True)
            elif self.nade_chat_overlay.isVisible():
                self.nade_chat_overlay.hide()
        self.update()

    def _grip_rect(self) -> QRectF:
        """Уголок растягивания у края самой карты, а не у края окна: под картой в окне ещё строка с названием места."""
        sx = self._x_stretch()
        h = float(self.radar_size())
        if self.cfg.get("square", False):
            cx, cy = h * 0.94 * sx - 12.0, h * 0.94 - 12.0
        else:
            edge = h * 0.44 * 0.7071
            cx, cy = (h / 2.0 + edge) * sx, h / 2.0 + edge
        return QRectF(cx - 11.0, cy - 11.0, 22.0, 22.0)

    def _is_in_resize_zone(self, pos: QPointF) -> bool:
        w = float(self.width())
        rh = float(self.radar_size())
        in_corner = self._grip_rect().adjusted(-8.0, -8.0, 8.0, 8.0).contains(pos)
        dx = (pos.x() - w / 2.0) / self._x_stretch()
        dy = pos.y() - rh / 2.0
        dist_center = math.hypot(dx, dy)
        near_rim = abs(dist_center - rh * 0.44) <= 14
        return in_corner or near_rim

    def mousePressEvent(self, event):
        if self._fullmap and not self.calib_mode:
            if event.button() == Qt.LeftButton and self._fullmap_exit_rect(self._fullmap_view()[3]).contains(event.position()):
                QTimer.singleShot(0, self.toggle_fullmap)
            elif event.button() == Qt.LeftButton and self._fm_zoom > 1.0:
                _, cx, cy, _ = self._fullmap_view()
                self._fm_drag = (event.position(), (cx, cy))
                self.setCursor(Qt.ClosedHandCursor)
            return
        if self.calib_mode and event.button() == Qt.LeftButton:
            pos = event.position()
            if self._is_in_resize_zone(pos):
                self.drag_mode = "resize"
                self.resize_start_pos = event.globalPosition().toPoint()
                self.resize_start_size = self.radar_size()
            else:
                self.drag_mode = "move"
                self.drag_origin = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._fullmap and not self.calib_mode:
            if self._fm_drag is not None:
                start, (cx, cy) = self._fm_drag
                zoom = self._fullmap_view()[0]
                delta = event.position() - start
                self._fm_center = (cx - delta.x() / zoom, cy - delta.y() / zoom)
                self.update()
            return
        if not self.calib_mode:
            return
        if self.drag_mode == "move" and self.drag_origin is not None:
            new_pos = event.globalPosition().toPoint() - self.drag_origin
            self.move(new_pos)
            cs_rect = find_cs2_client_rect()
            if cs_rect:
                cx, cy, cw, ch, _ = cs_rect
                self.cfg["rel_x"] = (new_pos.x() - cx) / max(1, cw)
                self.cfg["rel_y"] = (new_pos.y() - cy) / max(1, ch)
        elif self.drag_mode == "resize" and self.resize_start_pos is not None:
            gp = event.globalPosition().toPoint()
            delta = max(gp.x() - self.resize_start_pos.x(), gp.y() - self.resize_start_pos.y())
            new_h = max(160, min(720, self.resize_start_size + delta))
            self._resize_by_height(new_h)
            self.settings_win.refresh_labels()
            cs_rect = find_cs2_client_rect()
            if cs_rect:
                _, _, _, ch, _ = cs_rect
                self.cfg["rel_size"] = new_h / max(1, ch)
        else:
            self.setCursor(Qt.SizeFDiagCursor if self._is_in_resize_zone(event.position()) else Qt.SizeAllCursor)

    def mouseReleaseEvent(self, event):
        self.drag_mode = None
        self.drag_origin = None
        self.resize_start_pos = None
        if self._fm_drag is not None:
            self._fm_drag = None
            _, cx, cy, _ = self._fullmap_view()
            self._fm_center = (cx, cy)
            self.unsetCursor()

    def mouseDoubleClickEvent(self, event):
        if self._fullmap and not self.calib_mode:
            self._fm_zoom, self._fm_center, self._fm_drag = 1.0, None, None
            self.unsetCursor()
            self.update()

    def wheelEvent(self, event):
        if self._fullmap and not self.calib_mode:
            self._zoom_fullmap(event.position(), event.angleDelta().y() / 120.0)
            return
        if not self.calib_mode:
            return
        delta = 16 if event.angleDelta().y() > 0 else -16
        new_h = max(160, min(720, self.radar_size() + delta))
        self._resize_by_height(new_h)
        self.settings_win.refresh_labels()
        cs_rect = find_cs2_client_rect()
        if cs_rect:
            _, _, _, ch, _ = cs_rect
            self.cfg["rel_size"] = new_h / max(1, ch)
        self.update()

    def _get_interp_frame(self):
        i0 = max(0, min(len(self.frames) - 1, int(self.exact_frame)))
        f0 = self.frames[i0]
        if not self._render_live_poses:
            return float(f0[0]), f0[2]
        out = []
        for p in f0[2]:
            if p[6] == 1 and p[0] in self._render_live_poses:
                gx, gy, gz, gyaw = self._render_live_poses[p[0]]
                row = list(p)
                row[1], row[2], row[3], row[4] = gx, gy, gz, gyaw
                out.append(row)
            else:
                out.append(p)
        return float(f0[0]), out

    def _world_to_map_px(self, x: float, y: float) -> tuple[float, float]:
        pos_x = self.overview["pos_x"]
        pos_y = self.overview["pos_y"]
        scale = self.overview["scale"]
        return (x - pos_x) / scale, (pos_y - y) / scale

    def _blind_state(self, p_id: int, tick: float) -> tuple[float, float, float]:
        """(сила ослепления, сколько секунд игрок ещё не видит игру, сколько всего длится это ослепление) по player_blind.

        blind_duration в демке длится до полного исчезновения белого, а последние секунды экран уже почти прозрачный.
        Белизна: полная, пока до конца больше BLIND_FULL_LEFT_SEC, дальше (осталось / BLIND_FULL_LEFT_SEC)^2.
        Ослеплённым считаем, пока белизна выше BLIND_SEE_ALPHA: ниже игрок уже различает врагов и может стрелять.
        """
        if p_id < 0 or p_id >= len(self.blinds):
            return 0.0, 0.0, 0.0
        b_ticks = self._blind_ticks[p_id]
        i = bisect.bisect_right(b_ticks, tick) - 1
        raw_left = raw_total = 0.0
        while i >= 0 and tick - b_ticks[i] <= BLIND_MAX_SEC * self.tickrate:
            dur = self.blinds[p_id][i][1] / 100.0 * self.tickrate
            left_i = (b_ticks[i] + dur - tick) / self.tickrate
            if dur > 0 and left_i > raw_left:
                raw_left, raw_total = left_i, dur / self.tickrate
            i -= 1
        white = min(1.0, (raw_left / BLIND_FULL_LEFT_SEC) ** 2)
        level = max(0.0, min(1.0, (white - BLIND_SEE_ALPHA) / (1.0 - BLIND_SEE_ALPHA)))
        return level, _blind_seconds(raw_left), _blind_seconds(raw_total)

    @staticmethod
    def _blind_tint(color: QColor, left: float) -> QColor:
        """Цвет значка ослеплённого игрока: белый, в последние BLIND_FADE_SEC возвращается к своему цвету."""
        k = max(0.0, min(1.0, left / BLIND_FADE_SEC))
        if k <= 0.0:
            return color
        return QColor(
            int(round(color.red() + (255 - color.red()) * k)),
            int(round(color.green() + (255 - color.green()) * k)),
            int(round(color.blue() + (255 - color.blue()) * k)),
            color.alpha(),
        )

    def _draw_blind_glow(self, painter: QPainter, x: float, y: float, r: float, level: float, left: float, diamond_rot: float | None):
        """Небольшое белое свечение по форме значка: ромб у врага (diamond_rot = поворот радара), круг у союзника."""
        k = max(0.0, min(1.0, left / BLIND_FADE_SEC)) * (0.55 + 0.45 * level)
        if k <= 0.02:
            return
        glow_r = r * BLIND_GLOW_K
        grad = QRadialGradient(0.0, 0.0, glow_r)
        grad.setColorAt(0.0, QColor(255, 255, 255, int(230 * k)))
        grad.setColorAt(r / glow_r, QColor(255, 255, 255, int(200 * k)))
        grad.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.save()
        painter.translate(x, y)
        painter.setPen(Qt.NoPen)
        painter.setBrush(grad)
        if diamond_rot is None:
            painter.drawEllipse(QPointF(0.0, 0.0), glow_r, glow_r)
        else:
            painter.rotate(-diamond_rot)
            painter.drawPolygon(QPolygonF([QPointF(0, -glow_r), QPointF(glow_r, 0), QPointF(0, glow_r), QPointF(-glow_r, 0)]))
        painter.restore()

    def _draw_map_labels(
        self, painter: QPainter, labels: list, w: float, h: float, cam_mx: float, cam_my: float, zoom: float, area: QRectF
    ):
        """Большая карта без поворота: над значком игрока одна плашка - ник, оружие (иконка CS2 или название) и полоска HP.

        top_r - верх значка над центром (у носителя бомбы это значок C4); подписи игроков, ушедших за край
        приближенной карты (вне area), не рисуются поверх боковых панелей.
        """
        name_font = QFont()
        name_font.setFamilies(HUD_FONT_FAMILIES)
        name_font.setPixelSize(max(10, int(round(h * 0.0135))))
        name_font.setWeight(QFont.DemiBold)
        weapon_font = QFont(name_font)
        weapon_font.setPixelSize(max(9, int(round(h * 0.0115))))
        weapon_font.setWeight(QFont.Normal)
        name_fm, weapon_fm = QFontMetricsF(name_font), QFontMetricsF(weapon_font)
        name_max_w = name_font.pixelSize() * MAP_NAME_MAX_EM
        icon_h = max(9, int(round(h * 0.0125)))
        use_icons = bool(self.cfg.get("weapon_icons", True))
        gap, pad, bar_h = 5.0, 4.0, 3.0

        for mx, my, top_r, name, weapon, hp in labels:
            sx = w / 2.0 + (mx - cam_mx) * zoom
            sy = h / 2.0 + (my - cam_my) * zoom
            if not area.isNull() and not area.contains(QPointF(sx, sy)):
                continue
            pm = self.weapon_icons.pixmap(weapon, icon_h, QColor(226, 232, 240)) if use_icons and weapon else None
            w_text = _weapon_short(weapon) if weapon and pm is None else ""
            name = _elide_dots(name, name_fm, name_max_w) if name else ""
            name_w = name_fm.horizontalAdvance(name) if name else 0.0
            weapon_w = pm.width() if pm is not None else weapon_fm.horizontalAdvance(w_text) if w_text else 0.0
            if not name_w and not weapon_w:
                continue
            line_h = max(name_fm.height(), float(pm.height()) if pm is not None else weapon_fm.height())
            inner_w = name_w + (gap if name_w and weapon_w else 0.0) + weapon_w
            plate_h = line_h + 2.0 + (bar_h + 2.0 if hp is not None else 0.0)
            box = QRectF(sx - inner_w / 2.0 - pad, sy - top_r * zoom - 4.0 - plate_h, inner_w + 2.0 * pad, plate_h)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(10, 12, 15, 175))
            painter.drawRoundedRect(box, 3.0, 3.0)
            line = QRectF(box.left() + pad, box.top() + 1.0, inner_w, line_h)
            if name_w:
                painter.setFont(name_font)
                painter.setPen(QColor(236, 240, 245))
                painter.drawText(QRectF(line.left(), line.top(), name_w + 1.0, line_h), Qt.AlignLeft | Qt.AlignVCenter, name)
            wx = line.left() + name_w + (gap if name_w else 0.0)
            if pm is not None:
                painter.drawPixmap(QPointF(wx, line.center().y() - pm.height() / 2.0), pm)
            elif w_text:
                painter.setFont(weapon_font)
                painter.setPen(QColor(186, 194, 206))
                painter.drawText(QRectF(wx, line.top(), weapon_w + 1.0, line_h), Qt.AlignLeft | Qt.AlignVCenter, w_text)
            if hp is not None:
                bar = QRectF(box.left() + 3.0, box.bottom() - 2.0 - bar_h, box.width() - 6.0, bar_h)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(255, 255, 255, 40))
                painter.drawRect(bar)
                painter.setBrush(_hp_color(hp))
                painter.drawRect(QRectF(bar.left(), bar.top(), bar.width() * hp / 100.0, bar_h))

    def _draw_weapon_items(
        self, painter: QPainter, rect: QRectF, weapons: list[str], font: QFont, color: QColor, active: str = ""
    ):
        """Снаряжение игрока в строку: иконки CS2 или короткие названия, если иконки выключены или не нашлись.

        То, что сейчас в руках (active), ярче остального; что не влезло в строку, не рисуется.
        """
        use_icons = bool(self.cfg.get("weapon_icons", True))
        icon_h = max(8, int(round(rect.height() * 0.9)))
        gap = rect.height() * 0.35
        fm = QFontMetricsF(font)
        painter.setFont(font)
        x = rect.left()
        for weapon in weapons:
            held = weapon == active or not active
            tint = QColor(240, 244, 248) if held else QColor(140, 148, 160)
            pm = self.weapon_icons.pixmap(weapon, icon_h, tint) if use_icons else None
            if pm is not None:
                if x + pm.width() > rect.right():
                    break
                painter.drawPixmap(QPointF(x, rect.center().y() - pm.height() / 2.0), pm)
                x += pm.width() + gap
                continue
            text = _weapon_short(weapon)
            painter.setPen(tint if active else color)
            painter.drawText(QRectF(x, rect.top(), max(0.0, rect.right() - x), rect.height()), Qt.AlignLeft | Qt.AlignVCenter, text)
            x += fm.horizontalAdvance(text) + gap

    @staticmethod
    def _draw_ring_timer(painter: QPainter, x: float, y: float, r: float, frac: float, color: QColor, width: float):
        """Кольцевой таймер: дуга от верха по часовой стрелке, её длина - доля оставшегося времени."""
        frac = max(0.0, min(1.0, frac))
        if frac <= 0.0:
            return
        rect = QRectF(x - r, y - r, 2.0 * r, 2.0 * r)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(12, 14, 18, int(170 * color.alphaF())), width * 1.9, Qt.SolidLine, Qt.FlatCap))
        painter.drawArc(rect, 90 * 16, -int(frac * 360 * 16))
        painter.setPen(QPen(color, width, Qt.SolidLine, Qt.FlatCap))
        painter.drawArc(rect, 90 * 16, -int(frac * 360 * 16))

    def _draw_decoy(self, painter: QPainter, x: float, y: float, dot_r: float, frac: float, zoom: float):
        """Работающая фейковая граната: маленький значок шума (точка и волны звука) и тонкий кольцевой таймер.

        Меньше смока и бледнее: она почти не влияет на бой и не должна занимать место на карте.
        """
        col = QColor(*NADE_PATH_RGB["decoy"], 230)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(20, 22, 26, 170))
        painter.drawEllipse(QPointF(x, y), dot_r * 1.05, dot_r * 1.05)
        painter.setBrush(col)
        painter.drawEllipse(QPointF(x, y), dot_r * 0.22, dot_r * 0.22)
        painter.setBrush(Qt.NoBrush)
        for k, w in ((0.48, 1.3), (0.78, 1.1)):
            painter.setPen(QPen(col, w / max(0.01, zoom), Qt.SolidLine, Qt.RoundCap))
            rect = QRectF(x - dot_r * k, y - dot_r * k, 2.0 * dot_r * k, 2.0 * dot_r * k)
            painter.drawArc(rect, -40 * 16, 80 * 16)
            painter.drawArc(rect, 140 * 16, 80 * 16)
        self._draw_ring_timer(painter, x, y, dot_r * 1.05, frac, col, 1.5 / max(0.01, zoom))

    def _draw_blind_ring(self, painter: QPainter, x: float, y: float, r: float, left: float, total: float, zoom: float):
        """Ослепление: белое кольцо вокруг значка, убывает до момента, когда игрок снова видит игру."""
        if left < BLIND_MIN_SEC or total <= 0.0:
            return
        self._draw_ring_timer(painter, x, y, r * BLIND_RING_K, left / total, QColor(255, 255, 255, 240), 1.8 / max(0.01, zoom))

    def _draw_bomb_actions(
        self, painter: QPainter, now: float, p_states: list, pov_team: int, dot_r: float, rot_deg: float, zoom: float
    ):
        """Полоска закладки (красная) или разминирования (синяя) под значком игрока, пока он это делает."""
        pos = {p[0]: p for p in p_states}
        for kind, p_idx, t0, t_end, full in self.bomb_actions:
            if not (t0 <= now < t_end) or full <= 0:
                continue
            pst = pos.get(p_idx)
            if pst is None or (self.pov_mode and pst[5] != pov_team):
                continue
            mx, my = self._world_to_map_px(pst[1], pst[2])
            w, h = dot_r * 3.6, dot_r * 0.62
            painter.save()
            painter.translate(mx, my)
            painter.rotate(-rot_deg)
            bar = QRectF(-w / 2.0, dot_r * 1.6, w, h)
            painter.setPen(QPen(QColor(12, 14, 18, 220), 1.0 / max(0.01, zoom)))
            painter.setBrush(QColor(30, 34, 40, 230))
            painter.drawRoundedRect(bar, h / 2.0, h / 2.0)
            frac = max(0.0, min(1.0, (now - t0) / full))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(236, 84, 70) if kind == "plant" else QColor(84, 164, 240))
            painter.drawRoundedRect(QRectF(bar.left(), bar.top(), max(h, w * frac), h), h / 2.0, h / 2.0)
            painter.restore()

    def _tracer_length(self, p_idx: int, tick: int, x: float, y: float, z: float, yaw: float) -> float:
        """Докуда летит пуля мимо цели: до первой стены на картинке радара, но не дальше TRACER_MAX_LEN.

        Стены берутся по прозрачным местам радара, поэтому ящики, прострелы и высота не учитываются. Стена считается
        только после того, как линия прошла по полу: иначе стрелок у края здания обрывал бы её сразу.
        """
        key = (p_idx, tick)
        cached = self._tracer_lens.get(key)
        if cached is not None:
            return cached
        lower_z = self.overview.get("lower_max_z")
        use_lower = self._wall_masks[1] is not None and lower_z is not None and z < float(lower_z)
        mask = self._wall_masks[1] if use_lower else self._wall_masks[0]
        length = TRACER_MAX_LEN
        if mask is not None:
            n = WALL_MASK_SIZE
            cell = 1024.0 / n
            step = cell * max(0.1, float(self.overview.get("scale", 5.5)))
            mx, my = self._world_to_map_px(x, y)
            cx, cy = mx / cell, my / cell
            ux, uy = math.cos(yaw), -math.sin(yaw)
            on_floor = False
            for i in range(1, int(TRACER_MAX_LEN / step) + 1):
                ix, iy = int(cx + ux * i), int(cy + uy * i)
                if not (0 <= ix < n and 0 <= iy < n):
                    length = i * step
                    break
                if not mask[iy * n + ix]:
                    on_floor = True
                elif on_floor:
                    length = i * step
                    break
        self._tracer_lens[key] = length
        return length

    def _draw_shot_tracers(self, painter: QPainter, world_now: float, p_states: list, pov_team: int, zoom: float):
        """Линии выстрелов на долю секунды: от стрелка по направлению пули до цели, а мимо - до стены (_tracer_length)."""
        alive = {p[0]: p for p in p_states if p[6] == 1}
        for p_idx, ticks in enumerate(self._bullet_ticks):
            shooter = alive.get(p_idx)
            if shooter is None or (self.pov_mode and shooter[5] != pov_team):
                continue
            now = self._pov_tick if p_idx == self.pov_idx else world_now
            lo = bisect.bisect_left(ticks, now - TRACER_SEC * self.tickrate)
            hi = bisect.bisect_right(ticks, now)
            for b in self.bullets[p_idx][lo:hi]:
                st = self._player_state_at(p_idx, b[0])
                if st is None:
                    continue
                imp = self._impact_by_tick[p_idx].get(b[0]) if p_idx < len(self._impact_by_tick) else None
                yaw = math.radians(b[2] / 100.0)
                length = float(imp[5]) if imp else self._tracer_length(p_idx, b[0], st[0], st[1], st[2], yaw)
                x1, y1 = st[0] + math.cos(yaw) * length, st[1] + math.sin(yaw) * length
                a = max(0.0, 1.0 - (now - b[0]) / (TRACER_SEC * self.tickrate))
                hit = imp is not None and imp[4] >= 0
                col = QColor(255, 214, 110, int(235 * a)) if hit else QColor(255, 244, 214, int(150 * a))
                sx0, sy0 = self._world_to_map_px(st[0], st[1])
                sx1, sy1 = self._world_to_map_px(x1, y1)
                painter.setPen(QPen(col, (1.6 if hit else 1.1) / max(0.01, zoom), Qt.SolidLine, Qt.RoundCap))
                painter.drawLine(QPointF(sx0, sy0), QPointF(sx1, sy1))

    def _round_timer_text(self, tick: float) -> tuple[str, QColor] | None:
        """Таймер раунда как в игре: заморозка, потом ROUND_TIME_SEC, после закладки BOMB_TIMER_SEC до взрыва (красный)."""
        rnd = next((r for r in self.rounds if r["start_tick"] <= tick <= r["end_tick"]), None)
        if rnd is None:
            return None
        freeze_end = int(rnd.get("freeze_end_tick") or rnd["start_tick"])
        planted = next(
            (e["tick"] for e in self.bomb_events if e.get("type") == "bomb_planted" and freeze_end <= e["tick"] <= rnd["end_tick"]),
            None,
        )
        if tick < freeze_end:
            left, color = (freeze_end - tick) / self.tickrate, QColor(170, 178, 190)
        elif planted is not None and tick >= planted:
            left, color = self._bomb_left(tick) or 0.0, QColor(240, 86, 76)
        else:
            left, color = ROUND_TIME_SEC - (tick - freeze_end) / self.tickrate, QColor(102, 212, 158)
        left = max(0.0, left)
        return f"{int(left) // 60}:{int(left) % 60:02d}", color

    def _equipment(self, p: list, tick: float) -> list[str]:
        """Снаряжение игрока на тике по порядку, как в игре: броня, основное оружие, пистолет, зевс, гранаты, C4, дефуз.

        Ножи не показываются: он есть у всех. Без записи о снаряжении (старый кэш) - только оружие в руках и C4.
        """
        p_idx = int(p[0])
        ticks = self._gear_ticks[p_idx] if p_idx < len(self._gear_ticks) else []
        i = bisect.bisect_right(ticks, tick) - 1
        if i < 0:
            w_id = int(p[14]) if len(p) > 14 else 0
            items = [self.weapon_names[w_id]] if 0 < w_id < len(self.weapon_names) else []
            return items + (["C4 Explosive"] if p[8] and "C4 Explosive" not in items else [])
        _, armor, helmet, defuser, ids = self.gear[p_idx][i]
        names = [self.weapon_names[w] for w in ids if 0 < w < len(self.weapon_names)]
        out = (["armor_helmet" if helmet else "armor"] if armor > 0 else [])
        out += [n for n in names if n not in PISTOLS and n not in GRENADE_ORDER and n not in ("C4 Explosive", "Zeus x27") and not _is_knife(n)]
        out += [n for n in names if n in PISTOLS]
        out += [n for n in names if n == "Zeus x27"]
        out += sorted((n for n in names if n in GRENADE_ORDER), key=GRENADE_ORDER.index)
        out += [n for n in names if n == "C4 Explosive"]
        return out + (["defuser"] if defuser else [])

    def _collect_round_wins(self) -> list[tuple[int, frozenset[int]]]:
        """(тик конца раунда, игроки победившей стороны) по раундам: по составу счёт не путается после смены сторон.

        end_tick раунда стоит на 2 с позже события round_end, а счёт в игре меняется в момент события.
        """
        wins = []
        for r in self.rounds:
            side = int(r.get("winner") or 0)
            if side not in (2, 3) or not self.frames:
                continue
            end = int(r["end_tick"]) - 128
            fi = max(0, min(len(self.frames) - 1, bisect.bisect_right(self._frame_ticks, end) - 1))
            wins.append((end, frozenset(p[0] for p in self.frames[fi][2] if int(p[5]) == side)))
        return wins

    def _score_at(self, tick: float, p_states: list) -> tuple[int, int]:
        """Счёт (CT, T) на тике, как его показывает игра: победы раундов засчитываются тем, кто сейчас на этой стороне."""
        ct = {p[0] for p in p_states if int(p[5]) == 3}
        t = {p[0] for p in p_states if int(p[5]) == 2}
        ct_score = t_score = 0
        for end, winners in self._round_wins:
            if end > tick:
                break
            on_ct, on_t = len(winners & ct), len(winners & t)
            ct_score += on_ct > on_t
            t_score += on_t > on_ct
        return ct_score, t_score

    def _bomb_left(self, tick: float) -> float | None:
        """Секунды до взрыва заложенной бомбы; None, если её не закладывали, она взорвалась или её разминировали.

        Бомба тикает и после конца раунда, до взрыва или начала следующего раунда. Разминирование засчитано,
        если игрок держал его всю нужную длительность и закончил раньше взрыва.
        """
        planted = max((e["tick"] for e in self.bomb_events if e.get("type") == "bomb_planted" and e["tick"] <= tick), default=None)
        if planted is None or any(planted < r["start_tick"] <= tick for r in self.rounds):
            return None
        boom = planted + BOMB_TIMER_SEC * self.tickrate
        defused = next(
            (a[3] for a in self.bomb_actions if a[0] == "defuse" and planted < a[3] < boom and a[3] - a[2] >= a[4] - 4),
            None,
        )
        if defused is not None and tick >= defused:
            return None
        left = (boom - tick) / self.tickrate
        return left if left > 0.0 else None


    def _paint_fullmap_panels(self, painter: QPainter, tick: float, p_states: list, area: QRectF):
        """Боковые панели режима анализа: слева CT, справа таймер раунда, T и под ними киллфид.

        У игрока цвет, ник, HP, оружие, смерть и ослепление. Слева сверху стоят кнопки быстрой панели, поэтому таймер
        справа. Панели занимают место по бокам от области карты и ужимаются вместе с ним: карта важнее списков.
        """
        side_w = area.left()
        if side_w < 110.0:
            return

        def font(px: float, weight: QFont.Weight = QFont.Normal) -> QFont:
            f = QFont()
            f.setFamilies(HUD_FONT_FAMILIES)
            f.setPixelSize(max(9, int(round(px))))
            f.setWeight(weight)
            return f

        k = max(0.6, min(1.6, self.height() / 900.0, side_w / 300.0))
        top_font = font(28 * k, QFont.Bold)
        top_fm = QFontMetricsF(top_font)
        painter.setFont(top_font)
        t_rect = QRectF(area.right() + 18.0 * k, 12.0 * k, side_w - 36.0 * k, 36 * k)
        x_right = t_rect.right()
        timer = self._round_timer_text(tick)
        if timer is not None:
            text, color = timer
            painter.setPen(QColor(0, 0, 0, 200))
            painter.drawText(t_rect.translated(1.5, 1.5), Qt.AlignRight | Qt.AlignVCenter, text)
            painter.setPen(color)
            painter.drawText(t_rect, Qt.AlignRight | Qt.AlignVCenter, text)
            x_right -= top_fm.horizontalAdvance(text) + 22.0 * k
        ct_score, t_score = self._score_at(tick, p_states)
        for part, color in ((str(t_score), HUD_TEAM_COLORS.get(2)), (" : ", QColor(150, 160, 172)), (str(ct_score), HUD_TEAM_COLORS.get(3))):
            part_w = top_fm.horizontalAdvance(part)
            painter.setPen(color)
            painter.drawText(QRectF(x_right - part_w, t_rect.top(), part_w + 1.0, t_rect.height()), Qt.AlignLeft | Qt.AlignVCenter, part)
            x_right -= part_w
        teams: dict[int, list] = {3: [], 2: []}
        for p in p_states:
            if int(p[5]) in teams:
                teams[int(p[5])].append(p)
        for team, x0 in ((3, 0.0), (2, area.right())):
            left, width = x0 + 18.0 * k, side_w - 36.0 * k
            y = 56.0 * k
            members = sorted(teams[team], key=lambda q: q[0])
            alive = sum(1 for q in members if q[6] == 1)
            painter.setFont(font(22 * k, QFont.Bold))
            painter.setPen(HUD_TEAM_COLORS.get(team, QColor(220, 220, 220)))
            painter.drawText(QRectF(left, y, width, 28 * k), Qt.AlignLeft | Qt.AlignVCenter, "CT" if team == 3 else "T")
            painter.setFont(font(14 * k))
            painter.setPen(QColor(150, 160, 172))
            label = tr(f"{alive} of {len(members)} alive")
            painter.drawText(QRectF(left + 44 * k, y, width - 44 * k, 28 * k), Qt.AlignLeft | Qt.AlignVCenter, label)
            y += 40 * k
            for p in members:
                row = QRectF(left, y, width, 46 * k)
                is_alive = p[6] == 1
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(255, 255, 255, 14 if is_alive else 6))
                painter.drawRoundedRect(row, 6.0, 6.0)
                col = HUD_PLAYER_COLORS.get(str(p[7]), HUD_TEAM_COLORS.get(team, QColor(200, 200, 200)))
                if not is_alive:
                    col = QColor(col.red(), col.green(), col.blue(), 90)
                painter.setBrush(col)
                painter.drawEllipse(QPointF(row.left() + 16 * k, row.center().y()), 7 * k, 7 * k)
                name = self._player_names.get(int(p[0]), "Player")
                name_rect = QRectF(row.left() + 32 * k, row.top() + 3 * k, row.width() - 40 * k, 22 * k)
                hp = int(p[15]) if is_alive and len(p) > 15 else None
                if hp is not None:
                    hp_rect = QRectF(row.right() - 48 * k, name_rect.top(), 40 * k, name_rect.height())
                    name_rect.setRight(hp_rect.left() - 4 * k)
                    painter.setFont(font(15 * k, QFont.Bold))
                    painter.setPen(_hp_color(hp))
                    painter.drawText(hp_rect, Qt.AlignRight | Qt.AlignVCenter, str(hp))
                    bar = QRectF(row.left() + 6 * k, row.bottom() - 4 * k, row.width() - 12 * k, max(2.0, 2.5 * k))
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(QColor(255, 255, 255, 26))
                    painter.drawRect(bar)
                    painter.setBrush(_hp_color(hp))
                    painter.drawRect(QRectF(bar.left(), bar.top(), bar.width() * hp / 100.0, bar.height()))
                b_left = self._blind_state(int(p[0]), tick)[1] if is_alive else 0.0
                if b_left > 0.0:
                    painter.setFont(font(14 * k, QFont.Bold))
                    painter.setPen(QColor(255, 248, 210))
                    blind_txt = tr(f"blind {b_left:.1f}")
                    painter.drawText(name_rect, Qt.AlignRight | Qt.AlignVCenter, blind_txt)
                    name_rect.setRight(name_rect.right() - QFontMetricsF(painter.font()).horizontalAdvance(blind_txt) - 8 * k)
                painter.setFont(font(16 * k, QFont.DemiBold))
                painter.setPen(QColor(236, 240, 245) if is_alive else QColor(110, 118, 128))
                painter.drawText(name_rect, Qt.AlignLeft | Qt.AlignVCenter, QFontMetrics(painter.font()).elidedText(name, Qt.ElideRight, int(name_rect.width())))
                info_rect = QRectF(row.left() + 32 * k, row.top() + 23 * k, row.width() - 40 * k, 20 * k)
                money = int(p[16]) if len(p) > 16 and int(p[16]) >= 0 else None
                money_w = 0.0
                if money is not None:
                    painter.setFont(font(14 * k, QFont.DemiBold))
                    money_txt = f"${money}"
                    money_w = QFontMetricsF(painter.font()).horizontalAdvance(money_txt) + 8 * k
                    painter.setPen(QColor(134, 204, 112) if is_alive else QColor(94, 128, 86))
                    painter.drawText(info_rect, Qt.AlignRight | Qt.AlignVCenter, money_txt)
                items_rect = QRectF(info_rect.left(), info_rect.top(), info_rect.width() - money_w, info_rect.height())
                if is_alive:
                    w_id = int(p[14]) if len(p) > 14 else 0
                    active = self.weapon_names[w_id] if 0 < w_id < len(self.weapon_names) else ""
                    self._draw_weapon_items(painter, items_rect, self._equipment(p, tick), font(13 * k), QColor(150, 160, 172), active)
                else:
                    painter.setFont(font(13 * k))
                    painter.setPen(QColor(100, 108, 118))
                    painter.drawText(items_rect, Qt.AlignLeft | Qt.AlignVCenter, tr("dead"))
                y += 52 * k
        feed_top = y + 24.0 * k
        self._paint_kill_feed(painter, tick, QRectF(area.right() + 18.0 * k, feed_top, side_w - 36.0 * k, self.height() - feed_top - 8.0), k, font)

    def _paint_kill_feed(self, painter: QPainter, tick: float, rect: QRectF, k: float, font: Callable[..., QFont]):
        """Киллфид как в игре: кто кого и чем убил за последние KILL_FEED_SEC, новые снизу, строки POV-игрока подсвечены.

        Между ником убийцы и жертвы: помощник (со значком флешки, если ослепил), слепота и прыжок убийцы, оружие,
        без прицела, через смок, прострел и хедшот; значки те же, что в игре, а без иконок - короткие подписи.
        """
        if not self.kill_feed or rect.height() < 20.0 or rect.width() < 60.0:
            return
        lo = bisect.bisect_left(self._kill_feed_ticks, tick - KILL_FEED_SEC * self.tickrate)
        hi = bisect.bisect_right(self._kill_feed_ticks, tick)
        s = k * KILL_FEED_SCALE
        name_font = font(13 * s, QFont.DemiBold)
        fm = QFontMetricsF(name_font)
        row_h, gap, pad = 26.0 * s, 5.0 * s, 7.0 * s
        icon_h, flag_h = max(10, int(round(16 * s))), max(9, int(round(14 * s)))
        use_icons = bool(self.cfg.get("weapon_icons", True))
        white = QColor(235, 238, 242)
        y = rect.top()
        for t_ev, a_idx, a_team, v_idx, v_team, as_idx, as_team, weapon, flags in self.kill_feed[max(lo, hi - KILL_FEED_MAX):hi]:
            if y + row_h > rect.bottom():
                break
            items: list[tuple[str, object, QColor]] = []
            if 0 <= a_idx != v_idx:
                items.append(("name", self._player_names.get(a_idx, "?"), HUD_TEAM_COLORS.get(a_team, white)))
                if as_idx >= 0:
                    items.append(("text", "+", QColor(190, 196, 204)))
                    if flags & 32:
                        items.append(("flag", "flashbang_assist", white))
                    items.append(("name", self._player_names.get(as_idx, "?"), HUD_TEAM_COLORS.get(as_team, white)))
            for bit, icon in KILL_FEED_FLAG_ICONS:
                if bit is None:
                    items.append(("weapon", weapon or "icon_suicide", white))
                elif flags & bit:
                    items.append(("flag", icon, white))
            items.append(("name", self._player_names.get(v_idx, "?"), HUD_TEAM_COLORS.get(v_team, white)))
            for i, (kind, value, color) in enumerate(items):
                if kind in ("weapon", "flag"):
                    pm = self.weapon_icons.pixmap(str(value), icon_h if kind == "weapon" else flag_h, color) if use_icons else None
                    items[i] = ("pixmap", pm, color) if pm is not None else ("text", KILL_FEED_TEXT.get(str(value), str(value)), color)
            names = sum(1 for kind, _, _ in items if kind == "name")
            fixed = sum(
                value.width() if kind == "pixmap" else fm.horizontalAdvance(str(value)) for kind, value, _ in items if kind != "name"
            ) + gap * (len(items) - 1) + 2.0 * pad
            name_max = max(24.0, min(name_font.pixelSize() * MAP_NAME_MAX_EM, (rect.width() - fixed) / max(1, names)))
            items = [(kind, _elide_dots(str(value), fm, name_max), color) if kind == "name" else (kind, value, color) for kind, value, color in items]
            widths = [value.width() if kind == "pixmap" else fm.horizontalAdvance(str(value)) for kind, value, _ in items]
            total = sum(widths) + gap * (len(items) - 1) + 2.0 * pad
            box = QRectF(max(rect.left(), rect.right() - total), y, min(total, rect.width()), row_h - 3.0 * s)
            age = (tick - t_ev) / self.tickrate
            painter.save()
            painter.setOpacity(max(0.0, min(1.0, (KILL_FEED_SEC - age) / KILL_FEED_FADE_SEC)))
            pov_victim, pov_killer = v_idx == self.pov_idx, a_idx == self.pov_idx and a_idx != v_idx
            painter.setPen(QPen(QColor(225, 64, 64), 1.5) if pov_killer else Qt.NoPen)
            painter.setBrush(QColor(110, 24, 24, 175) if pov_victim else QColor(0, 0, 0, 160))
            painter.drawRoundedRect(box, 4.0, 4.0)
            painter.setFont(name_font)
            x = box.left() + pad
            for (kind, value, color), w in zip(items, widths):
                if kind == "pixmap":
                    painter.drawPixmap(QPointF(x, box.center().y() - value.height() / 2.0), value)
                else:
                    painter.setPen(color)
                    painter.drawText(QRectF(x, box.top(), w + 1.0, box.height()), Qt.AlignLeft | Qt.AlignVCenter, str(value))
                x += w + gap
            painter.restore()
            y += row_h

    def _draw_detonations(
        self, painter: QPainter, events: list, ticks: list[int], now: float, pov_z: float, map_scale: float, zoom: float,
        life_sec: float, grow_sec: float, radius: float, fill_rgb: tuple[int, int, int], edge_rgb: tuple[int, int, int], glow: bool,
    ):
        """Круг на месте взрыва гранаты: за grow_sec раздувается до radius, за life_sec гаснет; glow - яркий центр, как вспышка.

        Флешки чаще рвутся в воздухе, поэтому вспышку не приглушаем по высоте, как взрыв на другом этаже.
        """
        lo = bisect.bisect_left(ticks, now - life_sec * self.tickrate)
        hi = bisect.bisect_right(ticks, now)
        for t_ev, ex, ey, ez in events[lo:hi]:
            age = (now - t_ev) / self.tickrate
            a = max(0.0, 1.0 - age / life_sec)
            if not glow and abs(ez - pov_z) > ELEV_ARROW_THRESHOLD:
                a *= 0.35
            ux, uy = self._world_to_map_px(ex, ey)
            r_u = radius / map_scale * (0.55 + 0.45 * min(1.0, age / grow_sec))
            if glow:
                grad = QRadialGradient(ux, uy, r_u)
                grad.setColorAt(0.0, QColor(255, 255, 255, int(235 * a)))
                grad.setColorAt(0.45, QColor(*fill_rgb, int(150 * a)))
                grad.setColorAt(1.0, QColor(*fill_rgb, int(40 * a)))
                painter.setBrush(grad)
            else:
                painter.setBrush(QColor(*fill_rgb, int(125 * a)))
            painter.setPen(QPen(QColor(*edge_rgb, int(210 * a)), 1.2 / zoom))
            painter.drawEllipse(QPointF(ux, uy), r_u, r_u)

    def _draw_nade_paths(self, painter: QPainter, now: float, pov_team: int, zoom: float, dot_r: float, rot_deg: float):
        """Полёт гранат: пройденный путь сплошной линией, оставшийся до места падения пунктиром, на снаряде значок.

        После взрыва или остановки линия гаснет за NADE_PATH_FADE_SEC. Без врагов на радаре видны только свои гранаты.
        """
        lo = bisect.bisect_left(self._nade_path_starts, now - NADE_PATH_MAX_TICKS)
        hi = bisect.bisect_right(self._nade_path_starts, now)
        for kind, _, team, t0, t_end, pts in self.nade_paths[lo:hi]:
            if self.pov_mode and team != pov_team:
                continue
            gone = (now - t_end) / self.tickrate
            if gone > NADE_PATH_FADE_SEC or len(pts) < 2:
                continue
            fade = 1.0 if gone <= 0.0 else 1.0 - gone / NADE_PATH_FADE_SEC
            rel = now - t0
            map_pts = [QPointF(*self._world_to_map_px(x, y)) for _, x, y in pts]
            i = max(0, bisect.bisect_right([p[0] for p in pts], rel) - 1)
            if i >= len(pts) - 1:
                pos = map_pts[-1]
            else:
                u = max(0.0, min(1.0, (rel - pts[i][0]) / max(1e-6, pts[i + 1][0] - pts[i][0])))
                pos = QPointF(lerp(map_pts[i].x(), map_pts[i + 1].x(), u), lerp(map_pts[i].y(), map_pts[i + 1].y(), u))
            rgb = NADE_PATH_RGB.get(kind, (200, 200, 200))
            painter.setBrush(Qt.NoBrush)
            if i < len(pts) - 1:
                ahead = QPen(QColor(*rgb, int(110 * fade)), 1.1 / zoom, Qt.DashLine, Qt.RoundCap)
                painter.setPen(ahead)
                painter.drawPolyline(QPolygonF([pos] + map_pts[i + 1:]))
            painter.setPen(QPen(QColor(*rgb, int(215 * fade)), 1.5 / zoom, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPolyline(QPolygonF(map_pts[: i + 1] + [pos]))
            if now <= t_end:
                painter.save()
                painter.translate(pos)
                painter.rotate(-rot_deg)
                _paint_nade_icon(painter, kind, dot_r * 0.95, 1.0)
                painter.restore()

    @staticmethod
    def _diamond_chevron_dist(dr: float, rel_deg: float, size: float) -> float:
        """Отступ стрелки взгляда от центра ромба: до грани ромба в сторону стрелки, а не до вершины, как у круга.

        rel_deg: угол стрелки относительно оси ромба. Основание стрелки стоит на dist - 0.28 size, то есть
        чуть утоплено в грань: зазора нет, и стрелка видна целиком при любом повороте.
        """
        c, s = math.cos(math.radians(rel_deg)), math.sin(math.radians(rel_deg))
        return dr / (abs(c) + abs(s)) + 0.15 * size

    def _draw_chevron(
        self, painter: QPainter, x: float, y: float, yaw: float, dist: float, size: float, color: QColor, bold_edge: bool = False
    ):
        painter.save()
        painter.translate(x, y)
        painter.rotate(-yaw)
        poly = QPolygonF(
            [
                QPointF(dist + size * 1.14, 0.0),
                QPointF(dist - size * 0.28, -size * 0.78),
                QPointF(dist - size * 0.28, size * 0.78),
            ]
        )
        painter.setBrush(color)
        painter.setPen(QPen(QColor(15, 18, 22, 230), size * 0.16) if bold_edge else QPen(QColor(15, 18, 22, 120), size * 0.08))
        painter.drawPolygon(poly)
        painter.restore()

    def _draw_c4_pack(
        self,
        painter: QPainter,
        x: float,
        y: float,
        size: float,
        style: str,
        tick: float,
        carrier_color: QColor | None = None,
        alpha: float = 1.0,
        show_pulse: bool = True,
    ):
        alpha = max(0.0, min(1.0, float(alpha)))
        if alpha <= 0.005:
            return
        painter.save()
        if alpha < 0.999:
            painter.setOpacity(painter.opacity() * alpha)
        painter.translate(x, y)

        period = max(1.0, 0.75 * self.tickrate)
        phase = (tick % period) / period
        flash = (1.0 - phase) ** 2.2
        if style == "planted":
            glow_r = size * (1.45 + 0.55 * flash)
            glow_grad = QRadialGradient(0.0, 0.0, glow_r)
            glow_grad.setColorAt(0.0, QColor(255, 36, 28, int(195 * (0.25 + 0.75 * flash))))
            glow_grad.setColorAt(0.55, QColor(255, 24, 20, int(95 * (0.20 + 0.80 * flash))))
            glow_grad.setColorAt(1.0, QColor(255, 20, 20, 0))
            painter.setBrush(glow_grad)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(0.0, 0.0), glow_r, glow_r)
            if show_pulse:
                for off in (0.0, 0.35):
                    rp = (phase - off) % 1.0
                    pulse_r = size * (0.90 + rp * 2.05)
                    pulse_a = int(185 * ((1.0 - rp) ** 1.35))
                    if pulse_a > 2:
                        painter.setBrush(Qt.NoBrush)
                        painter.setPen(QPen(QColor(255, 78, 68, pulse_a), size * 0.11))
                        painter.drawEllipse(QPointF(0, 0), pulse_r, pulse_r)
        elif show_pulse and style in ("dropped_t", "dropped_ct"):
            pulse_r = size * (0.85 + phase * 1.60)
            pulse_a = int(155 * (1.0 - phase))
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(235, 95, 85, pulse_a), size * 0.11))
            painter.drawEllipse(QPointF(0, 0), pulse_r, pulse_r)

        if style == "dropped_t":
            fill = QColor(248, 248, 248)
            detail = QColor(120, 124, 130)
        elif style == "carried_t":
            fill = carrier_color if carrier_color is not None else QColor(236, 134, 38)
            detail = QColor(28, 28, 32, 200)
        elif style == "planted":
            fill = QColor(int(205 + 50 * flash), int(24 + 24 * flash), int(22 + 18 * flash))
            detail = QColor(int(78 + 52 * flash), int(12 + 10 * flash), int(12 + 10 * flash))
        else:
            fill = QColor(232, 52, 42)
            detail = QColor(78, 16, 14)

        w, h = size * 1.68, size * 1.12
        painter.setBrush(fill)
        painter.setPen(QPen(QColor(18, 20, 22, 210), size * 0.10))
        painter.drawRoundedRect(QRectF(-w / 2, -h / 2, w, h), size * 0.14, size * 0.14)
        if style == "planted" and flash > 0.05:
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(255, 85, 72, int(170 * flash)), size * 0.10))
            painter.drawRoundedRect(QRectF(-w / 2, -h / 2, w, h), size * 0.14, size * 0.14)

        painter.save()
        painter.scale(h / 24.0, h / 24.0)
        wn = w * (24.0 / h)
        f = QFont("Segoe UI", 10, QFont.Bold)
        f.setPixelSize(11)
        painter.setFont(f)
        painter.setPen(detail)
        painter.drawText(QRectF(-wn * 0.48, -11.0, wn * 0.50, 22.0), Qt.AlignCenter, "C4")
        painter.restore()

        painter.setBrush(detail)
        painter.setPen(Qt.NoPen)
        painter.drawRect(QRectF(w * 0.05, -h * 0.34, w * 0.34, h * 0.34))
        dot_s = w * 0.08
        for dx in (w * 0.07, w * 0.18, w * 0.29):
            painter.drawRect(QRectF(dx, h * 0.14, dot_s, dot_s))
        painter.restore()

    def _get_glyph_path(self, text: str, pt_size: int) -> QPainterPath:
        key = (text, pt_size)
        cached = self._glyph_path_cache.get(key)
        if cached is not None:
            return cached
        f = QFont("Segoe UI", pt_size, QFont.Bold)
        f.setHintingPreference(QFont.PreferNoHinting)
        path = QPainterPath()
        path.addText(0.0, 0.0, f, text)
        br = path.boundingRect()
        if not br.isEmpty():
            path.translate(-br.center().x(), -br.center().y())
        self._glyph_path_cache[key] = path
        return path

    def _draw_site_label(self, painter: QPainter, x: float, y: float, label: str, pt_size: int, clamped: bool):
        path = self._get_glyph_path(label, pt_size)
        painter.save()
        painter.translate(x, y)
        painter.setPen(Qt.NoPen)
        painter.save()
        painter.translate(1.2, 1.2)
        painter.fillPath(path, QColor(0, 0, 0, 185))
        painter.restore()
        painter.fillPath(path, QColor(204, 166, 98, 225))
        painter.restore()

    def paintEvent(self, event):
        if not self.cfg.get("radar_enabled", True):
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        tab_held = bool(user32.GetAsyncKeyState(VK_TAB) & 0x8000)
        if tab_held and not self.calib_mode:
            return

        sx = self._x_stretch()
        H = float(self.radar_size())
        W = H
        radius = H * 0.44
        fullmap = self._fullmap and not self.calib_mode
        square = self._square_view()
        map_labels: list[tuple[float, float, float, str, str, int | None]] = []
        fm_area = QRectF()
        if fullmap:
            painter.fillRect(self.rect(), QColor(11, 13, 16))
            W = float(self.width())
            fm_zoom, fm_cx, fm_cy, fm_area = self._fullmap_view()

        painter.save()
        if sx != 1.0:
            painter.scale(sx, 1.0)

        clip = QPainterPath()
        if fullmap:
            clip.addRect(fm_area)
        elif square:
            clip.addRoundedRect(QRectF(W * 0.06, H * 0.06, W * 0.88, H * 0.88), 8, 8)
        else:
            clip.addEllipse(QPointF(W / 2, H / 2), radius, radius)
        painter.setClipPath(clip)

        alpha_val = 255 if fullmap else int(255 * self.cfg["bg_alpha"])
        bg_grad = QRadialGradient(W / 2, H / 2, radius * 1.05)
        bg_grad.setColorAt(0.0, QColor(16, 19, 23, alpha_val))
        bg_grad.setColorAt(0.70, QColor(11, 14, 18, alpha_val))
        bg_grad.setColorAt(1.0, QColor(6, 8, 11, min(255, alpha_val + 25)))
        painter.fillRect(QRectF(0, 0, W, H), bg_grad)

        tick, p_states = self._get_interp_frame()
        if not p_states:
            painter.restore()
            return
        pov_st = next((p for p in p_states if p[0] == self.pov_idx), p_states[0])
        pov_id, pov_x, pov_y, pov_z, pov_yaw, pov_team = pov_st[:6]

        pov_mx, pov_my = self._world_to_map_px(pov_x, pov_y)
        if fullmap:
            zoom, rot_deg, cam_mx, cam_my = fm_zoom, 0.0, fm_cx, fm_cy
        elif square:
            zoom = (min(W, H) * 0.88) / 1024.0
            rot_deg = 0.0
            cam_mx, cam_my = 512.0, 512.0
        else:
            zoom = self.cfg["radar_scale"] * ((radius * 2.0) / 1024.0) * 2.15
            rot_deg = (pov_yaw - 90.0) if self.cfg["rotate"] else 0.0
            cam_mx, cam_my = pov_mx, pov_my
            if not self.cfg["always_centered"]:
                half_view = radius / max(0.01, zoom)
                if half_view >= 460:
                    cam_mx, cam_my = 512.0, 512.0
                else:
                    cam_mx = max(half_view, min(1024.0 - half_view, pov_mx))
                    cam_my = max(half_view, min(1024.0 - half_view, pov_my))

        active_pixmap = self.radar_pixmap
        active_mipmaps = self._radar_mipmaps
        lower_max_z = self.overview.get("lower_max_z")
        if self.lower_pixmap is not None and lower_max_z is not None and pov_z < float(lower_max_z):
            active_pixmap = self.lower_pixmap
            active_mipmaps = self._lower_mipmaps

        dpr = max(1.0, float(self.devicePixelRatioF()))
        target_px = 1024.0 * zoom * dpr * min(1.0, sx)
        active_pixmap = _pick_radar_mipmap(active_mipmaps, active_pixmap, target_px)

        painter.save()
        painter.translate(W / 2, H / 2)
        painter.rotate(rot_deg)
        painter.scale(zoom, zoom)
        painter.translate(-cam_mx, -cam_my)
        painter.drawPixmap(
            QRectF(0.0, 0.0, 1024.0, 1024.0),
            active_pixmap,
            QRectF(0.0, 0.0, float(active_pixmap.width()), float(active_pixmap.height())),
        )
        painter.restore()

        rot_rad = math.radians(rot_deg)
        cos_r, sin_r = math.cos(rot_rad), math.sin(rot_rad)

        clamped_sites: list[tuple[str, float, float]] = []
        bombs = self.overview.get("bombs") or {}
        ui_h = H * FULLMAP_ICON_SCALE if fullmap else H
        base_pt = max(9, int(round(16 * (ui_h / 368.0))))
        out_pt = max(11, int(round(base_pt * 1.20)))
        if bombs:
            for site_label, norm_xy in bombs.items():
                bx, by = norm_xy[0] * 1024.0, norm_xy[1] * 1024.0
                dx_m = (bx - cam_mx) * zoom
                dy_m = (by - cam_my) * zoom
                sx_b = dx_m * cos_r - dy_m * sin_r
                sy_b = dx_m * sin_r + dy_m * cos_r
                clamped = False
                if not square:
                    dist_b = math.hypot(sx_b, sy_b)
                    max_r = radius * 0.96
                    if dist_b > max_r:
                        sx_b *= max_r / dist_b
                        sy_b *= max_r / dist_b
                        clamped = True
                elif fullmap:
                    half_w, half_h = fm_area.width() / 2.0 - base_pt, H / 2.0 - base_pt
                    sx_b = max(-half_w, min(half_w, sx_b))
                    sy_b = max(-half_h, min(half_h, sy_b))
                else:
                    sx_b = max(-W * 0.42, min(W * 0.42, sx_b))
                    sy_b = max(-H * 0.42, min(H * 0.42, sy_b))
                if clamped:
                    clamped_sites.append((site_label, W / 2 + sx_b, H / 2 + sy_b))
                else:
                    self._draw_site_label(painter, W / 2 + sx_b, H / 2 + sy_b, site_label, base_pt, False)

        painter.save()
        painter.translate(W / 2, H / 2)
        painter.rotate(rot_deg)
        painter.scale(zoom, zoom)
        painter.translate(-cam_mx, -cam_my)

        ui_scale = ui_h / 372.0
        icon_ref_zoom = max(1e-6, zoom) / max(1e-6, ui_scale)
        icon_mul = self.cfg["icon_scale"]
        dot_r = (RADAR_DOT_R * icon_mul) / icon_ref_zoom

        teammates = {p[0] for p in p_states if p[5] == pov_team}
        dead_clamps: list[tuple[float, float, QColor]] = []
        fading_clamps: list[tuple[float, float, QColor]] = []
        player_clamps: list[tuple[float, float, QColor]] = []
        c4_clamps: list[tuple[float, float, str, QColor | None, float, bool]] = []

        def is_outside_circle(mx_v: float, my_v: float) -> tuple[bool, float, float]:
            if square:
                return False, 0.0, 0.0
            dx_m = (mx_v - cam_mx) * zoom
            dy_m = (my_v - cam_my) * zoom
            sx_c = dx_m * cos_r - dy_m * sin_r
            sy_c = dx_m * sin_r + dy_m * cos_r
            return math.hypot(sx_c, sy_c) > radius, sx_c, sy_c

        cur_fi = max(0, min(len(self.c4_per_frame) - 1, int(self.exact_frame))) if self.c4_per_frame else -1
        demo_c4 = self.c4_per_frame[cur_fi] if cur_fi >= 0 else None
        c4_spot_idxs = demo_c4[5] if demo_c4 is not None else ()

        if self._live_bomb is not None:
            b_state, b_x, b_y, b_z, b_sid = self._live_bomb
            c4_state = b_state
            c4_carrier_id = self.sid_to_idx.get(b_sid, -1) if b_state == "carried" else -1
            if (c4_state == "dropped" and not self._live_has_weapons) or (c4_state == "carried" and c4_carrier_id == -1):
                demo_carrier = next(
                    (
                        p
                        for p in p_states
                        if p[8] == 1
                        and p[6] == 1
                        and (p[1] - b_x) ** 2 + (p[2] - b_y) ** 2 <= 48.0 * 48.0
                        and abs(p[3] - b_z) <= 80.0
                    ),
                    None,
                )
                if demo_carrier is not None:
                    c4_state = "carried"
                    c4_carrier_id = demo_carrier[0]
            c4_info = (c4_state, b_x, b_y, b_z, c4_carrier_id)
        else:
            c4_info = demo_c4[:5] if demo_c4 is not None else None
            c4_state = c4_info[0] if c4_info is not None else "none"
            c4_carrier_id = c4_info[4] if c4_info is not None else -1

        fade_tick = self._exact_tick if self._exact_tick > 0 else tick
        fade_round_start = self._current_round_start_tick(int(fade_tick))
        ground_c4_visible_now = False
        enemy_carrier_spotted_now = False
        if c4_info is not None and self.pov_mode and pov_team == 3:
            if c4_state in ("dropped", "planted"):
                ground_c4_visible_now = any(s in teammates for s in c4_spot_idxs)
            elif c4_state == "carried" and c4_carrier_id >= 0:
                cp = next((p for p in p_states if p[0] == c4_carrier_id), None)
                if cp is not None and cp[6] == 1 and cp[5] != pov_team:
                    enemy_carrier_spotted_now = any(s in teammates for s in cp[9]) or any(
                        s in teammates for s in c4_spot_idxs
                    )

        fading_c4: tuple[dict, float] | None = None
        if (
            self.pov_mode
            and pov_team == 3
            and c4_info is not None
            and not ground_c4_visible_now
            and not enemy_carrier_spotted_now
            and self.last_seen_c4 is not None
            and self.last_seen_c4["tick"] >= fade_round_start
            and self.last_seen_c4["tick"] <= fade_tick + 4.0
        ):
            age_c4 = max(0.0, (fade_tick - self.last_seen_c4["tick"]) / self.tickrate)
            if age_c4 < C4_DECAY_SEC:
                c4_alpha = max(0.0, 1.0 - age_c4 / C4_DECAY_SEC)
                if c4_alpha > 0.01:
                    fading_c4 = (self.last_seen_c4, c4_alpha)

        dead_list: list[tuple[float, float, QColor, int]] = []
        unspotted_q_list: list[tuple[float, float, int]] = []
        teammate_list: list[tuple[int, float, float, float, float, QColor]] = []
        pov_draw: tuple[int, float, float, float, float, QColor] | None = None
        enemy_list: list[tuple[int, float, float, float, float, QColor]] = []
        carried_c4_player: tuple[bool, int, float, float, float, float, QColor] | None = None

        for p in p_states:
            p_id, px, py, pz, pyaw, p_team, p_alive, p_color, has_c4, spot_idxs = p[:10]
            is_teammate = p_team == pov_team
            is_carrier = c4_state == "carried" and p_id == c4_carrier_id
            is_spotted = any(s in teammates for s in spot_idxs) or (
                is_carrier and any(s in teammates for s in c4_spot_idxs)
            )
            mx, my = self._world_to_map_px(px, py)
            color = CS_COLORS.get(p_color, CS_COLORS["gray"]) if is_teammate else QColor(242, 48, 48)

            if not p_alive:
                life_state = p[13] if len(p) > 13 else None
                if life_state is not None and life_state != 1:
                    continue
                dtick = self.death_ticks.get(p_id)
                if dtick is None or dtick < fade_round_start:
                    continue
                if not is_teammate and self.pov_mode and p_id not in self.was_spotted_before_death:
                    continue
                age_s = max(0.0, (fade_tick - dtick) / self.tickrate)
                if life_state is not None:
                    if age_s > max(Q_DECAY_SEC, DEATH_X_DECAY_SEC):
                        continue
                    x_alpha = int(240 * max(0.35, 1.0 - age_s / DEATH_X_DYING_FADE_SEC))
                else:
                    if age_s > DEATH_X_DECAY_SEC:
                        continue
                    x_alpha = int(240 * max(0.0, 1.0 - age_s / DEATH_X_DECAY_SEC))
                if x_alpha <= 0:
                    continue
                outside, sx_c, sy_c = is_outside_circle(mx, my)
                if outside:
                    dead_clamps.append((sx_c, sy_c, QColor(color.red(), color.green(), color.blue(), x_alpha)))
                else:
                    dead_list.append((mx, my, color, x_alpha))
                continue

            if not is_teammate and self.pov_mode and not is_spotted:
                info = self.last_seen.get(p_id)
                if info is not None and not info["active"] and info["tick"] >= fade_round_start:
                    if (
                        fading_c4 is not None
                        and fading_c4[0].get("carrier_id") == p_id
                        and abs(fading_c4[0]["tick"] - info["tick"]) <= 4.0
                    ):
                        continue
                    age = max(0.0, (fade_tick - info["tick"]) / self.tickrate)
                    if age < Q_DECAY_SEC:
                        alpha = int(255 * max(0.0, 1.0 - age / Q_DECAY_SEC))
                        if alpha > 0:
                            ex, ey = self._world_to_map_px(info["x"], info["y"])
                            outside, sx_c, sy_c = is_outside_circle(ex, ey)
                            if outside:
                                fading_clamps.append((sx_c, sy_c, QColor(242, 48, 48, alpha)))
                            else:
                                unspotted_q_list.append((ex, ey, alpha))
                continue

            outside, sx_c, sy_c = is_outside_circle(mx, my)
            if outside:
                if is_carrier:
                    c4_style = "carried_t" if is_teammate else "carried_enemy"
                    c4_clamps.append((sx_c, sy_c, c4_style, color if is_teammate else None, 1.0, False))
                else:
                    player_clamps.append((sx_c, sy_c, color))
                continue

            if is_carrier:
                carried_c4_player = (is_teammate, p_id, mx, my, pyaw, pz, color)
            elif is_teammate:
                if p_id == pov_id:
                    pov_draw = (p_id, mx, my, pyaw, pz, color)
                else:
                    teammate_list.append((p_id, mx, my, pyaw, pz, color))
            else:
                enemy_list.append((p_id, mx, my, pyaw, pz, color))

        if self.cfg.get("radar_utility", False):
            cur_tick = int(round(self._exact_tick))
            map_scale = max(0.1, float(self.overview.get("scale", 5.5)))
            for st_f, et_f, fx, fy, fz in self.fires:
                if st_f <= cur_tick <= et_f:
                    rem = et_f - cur_tick
                    a = min(1.0, rem / 50.0) if rem < 50 else 1.0
                    if abs(fz - pov_z) > ELEV_ARROW_THRESHOLD:
                        a *= 0.35
                    ux, uy = self._world_to_map_px(fx, fy)
                    r_u = 135.0 / map_scale
                    painter.setBrush(QColor(232, 118, 46, int(115 * a)))
                    painter.setPen(QPen(QColor(246, 152, 68, int(185 * a)), 1.2 / icon_ref_zoom))
                    painter.drawEllipse(QPointF(ux, uy), r_u, r_u)
                    self._draw_ring_timer(
                        painter, ux, uy, r_u, rem / max(1, et_f - st_f), QColor(255, 196, 120, int(235 * a)), 2.4 / icon_ref_zoom
                    )
            exact = float(self._exact_tick)
            self._draw_detonations(
                painter, self.he_blasts, self._he_blast_ticks, exact, pov_z, map_scale, icon_ref_zoom,
                HE_BLAST_SEC, HE_BLAST_GROW_SEC, HE_BLAST_RADIUS, (222, 52, 48), (255, 92, 80), glow=False,
            )
            self._draw_detonations(
                painter, self.flash_pops, self._flash_pop_ticks, exact, pov_z, map_scale, icon_ref_zoom,
                FLASH_POP_SEC, FLASH_POP_GROW_SEC, FLASH_POP_RADIUS, (255, 242, 180), (255, 252, 228), glow=True,
            )
            for st_s, et_s, sx_w, sy_w, _ in self.smokes:
                if st_s <= cur_tick <= et_s:
                    rem = et_s - cur_tick
                    a = min(1.0, rem / 96.0) if rem < 96 else 1.0
                    ux, uy = self._world_to_map_px(sx_w, sy_w)
                    r_u = 144.0 / map_scale
                    painter.setBrush(QColor(214, 222, 232, int(125 * a)))
                    painter.setPen(QPen(QColor(238, 242, 248, int(185 * a)), 1.2 / icon_ref_zoom))
                    painter.drawEllipse(QPointF(ux, uy), r_u, r_u)
                    self._draw_ring_timer(
                        painter, ux, uy, r_u, rem / max(1, et_s - st_s), QColor(255, 255, 255, int(235 * a)), 2.4 / icon_ref_zoom
                    )
            for st_d, et_d, dx_w, dy_w, _ in self.decoys:
                if st_d <= cur_tick <= et_d:
                    ux, uy = self._world_to_map_px(dx_w, dy_w)
                    self._draw_decoy(painter, ux, uy, dot_r, (et_d - cur_tick) / max(1, et_d - st_d), icon_ref_zoom)
            self._draw_nade_paths(painter, exact, pov_team, icon_ref_zoom, dot_r, rot_deg)
        self._draw_shot_tracers(painter, float(self._exact_tick), p_states, pov_team, icon_ref_zoom)

        hud_col, is_white_hud = self._resolve_hud_color(pov_team, pov_st[7])

        if pov_st[6] == 1 and self._noise_circle is not None:
            world_r, n_alpha = self._noise_circle
            r_map = world_r / max(0.1, float(self.overview.get("scale", 5.5)))
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(hud_col.red(), hud_col.green(), hud_col.blue(), int(105 * n_alpha)), 1.2 / icon_ref_zoom))
            painter.drawEllipse(QPointF(pov_mx, pov_my), r_map, r_map)

        if pov_st[6] == 1 and not is_outside_circle(pov_mx, pov_my)[0]:
            painter.save()
            painter.translate(pov_mx, pov_my)
            painter.rotate(-pov_yaw)
            cone_r = 48.0 / icon_ref_zoom
            grad = QRadialGradient(0, 0, cone_r)
            grad.setColorAt(0.0, QColor(255, 255, 255, 42))
            grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setBrush(grad)
            painter.setPen(Qt.NoPen)
            cone = QPainterPath()
            cone.moveTo(0, 0)
            cone.arcTo(-cone_r, -cone_r, cone_r * 2, cone_r * 2, -POV_CONE_FOV_DEG / 2.0, POV_CONE_FOV_DEG)
            cone.closeSubpath()
            painter.drawPath(cone)
            painter.restore()

        for mx, my, color, x_alpha in dead_list:
            if x_alpha <= 0:
                continue
            x_color = QColor(color.red(), color.green(), color.blue(), x_alpha)
            painter.save()
            painter.translate(mx, my)
            painter.rotate(-rot_deg)
            painter.setPen(QPen(x_color, 2.6 / icon_ref_zoom, Qt.SolidLine, Qt.FlatCap))
            s = dot_r * 0.88
            painter.drawLine(QPointF(-s, -s), QPointF(s, s))
            painter.drawLine(QPointF(s, -s), QPointF(-s, s))
            painter.restore()

        q_scale = (2.22 * RADAR_DOT_R * icon_mul / 24.0) / icon_ref_zoom
        q_path = self._get_glyph_path("?", 24) if unspotted_q_list else None
        for ex, ey, alpha in unspotted_q_list:
            painter.save()
            painter.translate(ex, ey)
            painter.rotate(-rot_deg)
            painter.scale(q_scale, q_scale)
            painter.setPen(Qt.NoPen)
            painter.fillPath(q_path, QColor(255, 70, 70, alpha))
            painter.restore()

        blind_tick = float(self._exact_tick)
        blind_timers: list[tuple[float, float, float, float, float, int]] = []
        blind_edge = QPen(QColor(15, 18, 22, 190), 1.1 / icon_ref_zoom)
        for p_id, mx, my, pyaw, _, color in teammate_list:
            b_level, b_left, b_total = self._blind_state(p_id, blind_tick)
            self._draw_blind_glow(painter, mx, my, dot_r, b_level, b_left, None)
            self._draw_chevron(painter, mx, my, pyaw, dot_r, dot_r, QColor(255, 255, 255, 240), b_left > 0)
            painter.setBrush(self._blind_tint(color, b_left))
            painter.setPen(blind_edge if b_left > 0 else Qt.NoPen)
            painter.drawEllipse(QPointF(mx, my), dot_r, dot_r)
            blind_timers.append((mx, my, dot_r, b_left, b_total, p_id))

        if pov_draw is not None:
            p_id, mx, my, pyaw, _, color = pov_draw
            b_level, b_left, b_total = self._blind_state(p_id, blind_tick)
            self._draw_blind_glow(painter, mx, my, dot_r, b_level, b_left, None)
            self._draw_chevron(painter, mx, my, pyaw, dot_r, dot_r, QColor(255, 255, 255, 255), b_left > 0)
            painter.setBrush(self._blind_tint(color, b_left))
            painter.setPen(blind_edge if b_left > 0 else QPen(QColor(255, 255, 255, 200), 1.1 / icon_ref_zoom))
            painter.drawEllipse(QPointF(mx, my), dot_r, dot_r)
            blind_timers.append((mx, my, dot_r, b_left, b_total, p_id))

        for p_id, mx, my, pyaw, _, color in enemy_list:
            dr = dot_r * 1.18
            b_level, b_left, b_total = self._blind_state(p_id, blind_tick)
            self._draw_blind_glow(painter, mx, my, dr, b_level, b_left, rot_deg)
            chev_dist = self._diamond_chevron_dist(dr, rot_deg - pyaw, dot_r)
            self._draw_chevron(painter, mx, my, pyaw, chev_dist, dot_r, QColor(255, 255, 255, 235), b_left > 0)
            painter.save()
            painter.translate(mx, my)
            painter.rotate(-rot_deg)
            diamond = QPolygonF([QPointF(0, -dr), QPointF(dr, 0), QPointF(0, dr), QPointF(-dr, 0)])
            painter.setBrush(self._blind_tint(color, b_left))
            painter.setPen(QPen(QColor(15, 18, 22, 160), 1.0 / icon_ref_zoom))
            painter.drawPolygon(diamond)
            painter.restore()
            blind_timers.append((mx, my, dr, b_left, b_total, p_id))

        if carried_c4_player is not None:
            is_teammate, p_id, mx, my, pyaw, _, color = carried_c4_player
            b_level, b_left, b_total = self._blind_state(p_id, blind_tick)
            self._draw_blind_glow(painter, mx, my, dot_r * 1.2, b_level, b_left, None)
            blind_timers.append((mx, my, dot_r * 1.45, b_left, b_total, p_id))
            if not is_teammate:
                self._draw_chevron(painter, mx, my, pyaw, dot_r * 1.3, dot_r, QColor(255, 255, 255, 235), b_left > 0)
            if is_teammate:
                self._draw_chevron(
                    painter, mx, my, pyaw, dot_r, dot_r, QColor(255, 255, 255, 255 if p_id == pov_id else 240), b_left > 0
                )
                painter.save()
                painter.translate(mx, my)
                painter.rotate(-rot_deg)
                self._draw_c4_pack(painter, 0.0, 0.0, dot_r * 1.45, "carried_t", tick, carrier_color=color)
                painter.restore()
            else:
                painter.save()
                painter.translate(mx, my)
                painter.rotate(-rot_deg)
                self._draw_c4_pack(painter, 0.0, 0.0, dot_r * 1.45, "carried_enemy", tick)
                painter.restore()

        for mx, my, mark_r, b_left, b_total, _ in blind_timers:
            self._draw_blind_ring(painter, mx, my, mark_r, b_left, b_total, icon_ref_zoom)
        self._draw_bomb_actions(painter, blind_tick, p_states, pov_team, dot_r, rot_deg, icon_ref_zoom)
        if fullmap:
            pst_by_id = {p[0]: p for p in p_states}
            carrier_id = carried_c4_player[1] if carried_c4_player is not None else None
            pack_half_h = dot_r * 1.45 * 0.56
            for mx, my, mark_r, _, _, p_id in blind_timers:
                pst = pst_by_id.get(p_id)
                w_id = int(pst[14]) if pst is not None and len(pst) > 14 else 0
                weapon = self.weapon_names[w_id] if 0 < w_id < len(self.weapon_names) else ""
                hp = int(pst[15]) if pst is not None and len(pst) > 15 else None
                top_r = pack_half_h if p_id == carrier_id else mark_r
                map_labels.append((mx, my, top_r, self._player_names.get(p_id, ""), weapon, hp))

        if c4_info is not None and c4_state in ("dropped", "planted"):
            _, c4_x, c4_y, c4_z, _ = c4_info
            c4_visible = True
            if self.pov_mode and pov_team == 3 and c4_state in ("dropped", "planted"):
                c4_visible = ground_c4_visible_now
            if c4_visible:
                bx, by = self._world_to_map_px(c4_x, c4_y)
                outside, sx_c, sy_c = is_outside_circle(bx, by)
                if outside:
                    c4_style = "planted" if c4_state == "planted" else ("dropped_ct" if pov_team == 3 else "dropped_t")
                    c4_clamps.append((sx_c, sy_c, c4_style, None, 1.0, True))
                else:
                    painter.save()
                    painter.translate(bx, by)
                    painter.rotate(-rot_deg)
                    c4_style = "planted" if c4_state == "planted" else ("dropped_ct" if pov_team == 3 else "dropped_t")
                    self._draw_c4_pack(painter, 0.0, 0.0, dot_r * 1.45, c4_style, fade_tick)
                    painter.restore()
                bomb_left = self._bomb_left(fade_tick) if c4_state == "planted" and not outside else None
                if bomb_left is not None:
                    self._draw_ring_timer(
                        painter, bx, by, dot_r * 1.55, bomb_left / BOMB_TIMER_SEC, QColor(240, 86, 76, 235), 2.0 / icon_ref_zoom
                    )

        if fading_c4 is not None:
            c4_rec, c4_alpha = fading_c4
            bx, by = self._world_to_map_px(c4_rec["x"], c4_rec["y"])
            outside, sx_c, sy_c = is_outside_circle(bx, by)
            if outside:
                c4_clamps.append((sx_c, sy_c, c4_rec["style"], None, c4_alpha, False))
            else:
                painter.save()
                painter.translate(bx, by)
                painter.rotate(-rot_deg)
                self._draw_c4_pack(
                    painter,
                    0.0,
                    0.0,
                    dot_r * 1.45,
                    c4_rec["style"],
                    fade_tick,
                    alpha=c4_alpha,
                    show_pulse=False,
                )
                painter.restore()

        painter.restore()
        painter.setClipping(False)

        border_alpha = 95 if is_white_hud else 185
        painter.setPen(QPen(QColor(hud_col.red(), hud_col.green(), hud_col.blue(), border_alpha), 1.5))
        painter.setBrush(Qt.NoBrush)
        if not square:
            painter.drawEllipse(QPointF(W / 2, H / 2), radius, radius)
        elif not fullmap:
            painter.drawRoundedRect(QRectF(W * 0.06, H * 0.06, W * 0.88, H * 0.88), 8, 8)

        if map_labels:
            self._draw_map_labels(painter, map_labels, W, H, cam_mx, cam_my, zoom, fm_area)

        for site_label, sx_pos, sy_pos in clamped_sites:
            self._draw_site_label(painter, sx_pos, sy_pos, site_label, out_pt, True)

        rim_x_s = max(4.0, dot_r * 0.88 * zoom)
        rim_x_pen = max(2.0, (2.6 / icon_ref_zoom) * zoom)
        for sx_c, sy_c, x_color in dead_clamps:
            ang = math.atan2(sy_c, sx_c)
            ex = W / 2 + math.cos(ang) * (radius * 0.98)
            ey = H / 2 + math.sin(ang) * (radius * 0.98)
            painter.save()
            painter.translate(ex, ey)
            painter.setPen(QPen(x_color, rim_x_pen, Qt.SolidLine, Qt.FlatCap))
            painter.drawLine(QPointF(-rim_x_s, -rim_x_s), QPointF(rim_x_s, rim_x_s))
            painter.drawLine(QPointF(rim_x_s, -rim_x_s), QPointF(-rim_x_s, rim_x_s))
            painter.restore()

        for sx_c, sy_c, c_color in fading_clamps + player_clamps:
            ang = math.atan2(sy_c, sx_c)
            ex = W / 2 + math.cos(ang) * (radius * 0.98)
            ey = H / 2 + math.sin(ang) * (radius * 0.98)
            painter.save()
            painter.translate(ex, ey)
            painter.rotate(math.degrees(ang))
            tri = QPolygonF([QPointF(7.0, 0), QPointF(-5.0, -5.0), QPointF(-5.0, 5.0)])
            painter.setBrush(c_color)
            painter.setPen(QPen(QColor(15, 18, 22, int(220 * c_color.alpha() / 255)), 1.1))
            painter.drawPolygon(tri)
            painter.restore()

        rim_c4_size = max(6.5, dot_r * 1.45 * zoom)
        for sx_c, sy_c, c4_style, c4_col, c4_a, c4_pulse in c4_clamps:
            ang = math.atan2(sy_c, sx_c)
            ex = W / 2 + math.cos(ang) * (radius * 0.96)
            ey = H / 2 + math.sin(ang) * (radius * 0.96)
            self._draw_c4_pack(
                painter,
                ex,
                ey,
                rim_c4_size,
                c4_style,
                fade_tick,
                carrier_color=c4_col,
                alpha=c4_a,
                show_pulse=c4_pulse,
            )

        if not square:
            north_rad = math.radians(rot_deg - 90.0)
            nx = W / 2 + math.cos(north_rad) * (radius + 10.5)
            ny = H / 2 + math.sin(north_rad) * (radius + 10.5)
            painter.save()
            painter.translate(nx, ny)
            painter.rotate(rot_deg - 90.0)
            n_tri = QPolygonF([QPointF(8.0, 0.0), QPointF(-5.5, -5.0), QPointF(-5.5, 5.0)])
            painter.setBrush(QColor(255, 255, 255, 240))
            painter.setPen(QPen(QColor(15, 18, 22, 220), 1.1))
            painter.drawPolygon(n_tri)
            painter.restore()

        painter.restore()

        place_txt = self._get_place_at(pov_id, int(round(tick))) if pov_st[6] == 1 else ""
        if not place_txt and self.calib_mode:
            place_txt = "Middle"
        if fullmap:
            painter.resetTransform()
            self._paint_fullmap_panels(painter, tick, p_states, fm_area)
            exit_rect = self._fullmap_exit_rect(fm_area)
            _draw_hud_button(painter, exit_rect, True, False)
            _draw_map_toggle_arrows(painter, exit_rect.center(), True)
            place_txt = ""
        if place_txt:
            pf = QFont()
            pf.setFamilies(HUD_FONT_FAMILIES)
            pf.setWeight(QFont.Bold)
            pf.setPixelSize(max(10, int(round(H * 0.04))))
            pf.setStyleStrategy(QFont.PreferAntialias)
            fm = QFontMetricsF(pf)
            tw, th = fm.horizontalAdvance(place_txt) + 14.0, fm.height() + 2.0
            lbl_rect = QRectF(H * 0.94 * self._x_stretch() - tw - 6.0, H * 0.94 - th - 6.0, tw, th)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(8, 10, 13, 150))
            painter.drawRoundedRect(lbl_rect, th / 2.0, th / 2.0)
            painter.setFont(pf)
            painter.setPen(QColor(0, 0, 0, 215))
            painter.drawText(lbl_rect.translated(1.0, 1.0), Qt.AlignCenter, place_txt)
            painter.setPen(QColor(hud_col.red(), hud_col.green(), hud_col.blue(), 245))
            painter.drawText(lbl_rect, Qt.AlignCenter, place_txt)

        if self.calib_mode:
            grip = self._grip_rect()
            painter.setBrush(QColor(30, 34, 40, 220))
            painter.setPen(QPen(QColor(220, 226, 234, 210), 1.2))
            painter.drawRoundedRect(grip, 4, 4)
            painter.setFont(QFont("Segoe UI", 10, QFont.Bold))
            painter.drawText(grip, Qt.AlignCenter, "↘")


def load_overlay_assets(source: Path | dict):
    data = source if isinstance(source, dict) else json.loads(source.read_text(encoding="utf-8"))
    ov = data["overview"]
    map_name = ov.get("map_name", "de_cache")

    img_rel = ov.get("image", f"maps/{map_name}_radar.png")
    img_path = BASE_DIR / img_rel
    if not img_path.exists():
        img_path = MAPS_DIR / f"{map_name}_radar.png"
    pixmap = QPixmap(str(img_path))
    if pixmap.isNull():
        raise RuntimeError(f"Failed to load radar image: {img_path}")

    lower_pixmap = None
    lower_rel = ov.get("lower_image") or f"maps/{map_name}_lower_radar.png"
    lower_path = BASE_DIR / lower_rel
    if lower_path.exists():
        lp = QPixmap(str(lower_path))
        if not lp.isNull():
            lower_pixmap = lp
    return data, pixmap, lower_pixmap


def main():
    if len(sys.argv) < 2:
        print("Usage: python truepov_overlay.py <demo.dem|cached.json>")
        sys.exit(1)
    arg = Path(sys.argv[1])
    app = QApplication(sys.argv)
    roots = [BASE_DIR, *((Path(sys._MEIPASS),) if getattr(sys, "_MEIPASS", None) else ())]
    for root in roots:
        found = False
        for name in ("icon.ico", "icon.png"):
            candidate = root / name
            if candidate.exists():
                icon = QIcon(str(candidate))
                if not icon.isNull():
                    app.setWindowIcon(icon)
                    found = True
                    break
        if found:
            break
    if arg.suffix.lower() in (".dem", ".zst", ".zip"):
        from tools.extract_poc_data import parse_demo

        print(f"Parsing demo: {arg} ...")
        source, _ = parse_demo(arg, async_cache=True)
    else:
        source = arg

    data, pixmap, lower_pixmap = load_overlay_assets(source)

    sync_state = SyncState()
    start_gsi_server(sync_state)
    netcon = NetconWorker(sync_state, auto_cvars=True)
    netcon.start()

    overlay = TruePovOverlay(data, pixmap, lower_pixmap, sync_state, netcon)

    def _log_status():
        with sync_state.lock:
            gsi = sync_state.gsi_connected
            nc = sync_state.netcon_connected
            obs = sync_state.observed_steamid
            rd = sync_state.round_num
        f_cur = int(overlay.exact_frame)
        t_cur = overlay.frames[f_cur][0] if overlay.frames else 0
        state_tup = (gsi, nc, obs, rd)
        if getattr(_log_status, "prev", None) != state_tup:
            _log_status.prev = state_tup
            print(f"[Sync] GSI={gsi} | Netcon={nc} | Round={rd} | Tick={t_cur} | POV={obs or '-'}")

    status_timer = QTimer()
    status_timer.timeout.connect(_log_status)
    status_timer.start(500)

    print(
        f"Overlay ready ({data['overview'].get('map_name')}) | "
        f"{overlay.cfg['key_enemies']}: enemies, {overlay.cfg['key_settings']}: settings"
    )
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
