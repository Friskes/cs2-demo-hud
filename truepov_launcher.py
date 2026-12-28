from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import datetime
import json
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

import segno

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QProxyStyle,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from tools.app_info import APP_NAME, APP_USER_MODEL_ID, LATEST_RELEASE_API, RELEASES_URL, REPO
from tools.demo_library import (
    DemoLibraryCache,
    avatar_path,
    default_demo_dirs,
    fetch_avatar,
    list_demo_files,
    local_steam_ids,
    map_display_name,
    read_match_time,
    summarize_demo,
)
from tools.extract_poc_data import (
    find_cs2_dir,
    find_steam_exe,
    get_app_dir,
    parse_demo,
    resolve_demo_file,
)
from tools.gc_matchlist import main as gc_matchlist_main
from tools.i18n import LANG, LANGUAGES, localize_tree, set_language, tr
from tools.match_downloader import ReplayDownloadJob, ReplayInfo, SteamAuthError, SteamSession, load_remote_replays
from truepov_overlay import (
    GSI_PORT,
    NETCON_HOST,
    NETCON_PORT,
    NetconWorker,
    SyncState,
    TruePovOverlay,
    load_overlay_assets,
    start_gsi_server,
)

APP_DIR = get_app_dir()
MAPS_DIR = APP_DIR / "maps"
LAUNCHER_CFG_PATH = APP_DIR / "launcher_config.json"
MENU_SETTLE_SEC = 1.0
MENU_FIRST_SEC = 6.0
LEAVE_RETRY_SEC = 3.0
LEAVE_LIMIT_SEC = 30.0
GSI_SILENT_SEC = 10.0
_VERSION_RE = re.compile(r"^[vV]?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:[-.](.+))?$")


def get_app_version() -> str | None:
    """Return embedded release tag or git tag when running from source."""
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "version.txt")
    candidates.append(APP_DIR / "_internal" / "version.txt")
    candidates.append(APP_DIR / "version.txt")
    for p in candidates:
        try:
            if p.is_file():
                txt = p.read_text(encoding="utf-8").strip()
                if txt:
                    return txt
        except OSError:
            pass

    if not getattr(sys, "frozen", False):
        try:
            res = subprocess.run(
                ["git", "describe", "--tags", "--abbrev=0"],
                cwd=str(APP_DIR),
                capture_output=True,
                text=True,
                timeout=1.5,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
        except Exception:
            pass
    return None


def _parse_version(ver: str | None) -> tuple[tuple[int, int, int], int, tuple] | None:
    if not ver:
        return None
    m = _VERSION_RE.match(ver.strip())
    if not m:
        return None
    major = int(m.group(1))
    minor = int(m.group(2) or 0)
    patch = int(m.group(3) or 0)
    pre_raw = m.group(4)
    if pre_raw is None:
        is_stable = 1
        pre_key: tuple = ()
    else:
        is_stable = 0
        pre_key = tuple(
            (0, int(part)) if part.isdigit() else (1, part.lower())
            for part in re.split(r"[.-]", pre_raw)
            if part
        )
    return ((major, minor, patch), is_stable, pre_key)


def _is_newer_version(current: str | None, latest: str | None) -> bool:
    parsed_cur = _parse_version(current)
    parsed_lat = _parse_version(latest)
    if parsed_cur is None or parsed_lat is None:
        return False
    return parsed_lat > parsed_cur


def _fetch_latest_release_tag(current_version: str | None, timeout: float = 4.0) -> str | None:
    try:
        req = urllib.request.Request(
            LATEST_RELEASE_API,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": f"{REPO.split('/')[-1]}/{current_version or 'dev'}",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if not isinstance(data, dict):
            return None
        if data.get("draft") or data.get("prerelease"):
            return None
        tag = str(data.get("tag_name") or "").strip()
        return tag or None
    except Exception:
        return None


def _find_icon_path() -> Path | None:
    roots = [APP_DIR]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass))
    for root in roots:
        for name in ("icon.ico", "icon.png"):
            p = root / name
            if p.exists():
                return p
    return None


def _load_app_icon() -> QIcon:
    icon_path = _find_icon_path()
    if icon_path is None:
        return QIcon()
    if icon_path.suffix.lower() == ".ico":
        return QIcon(str(icon_path))
    pm = QPixmap(str(icon_path))
    if pm.isNull():
        return QIcon()
    icon = QIcon()
    for size in (16, 20, 24, 32, 48, 64):
        if pm.width() == size and pm.height() == size:
            icon.addPixmap(pm)
        else:
            icon.addPixmap(pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    return icon


def _set_windows_app_id():
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        except Exception:
            pass

GSI_CFG_CONTENT = """"CS2 TruePOV Radar Integration"
{
    "uri" "http://127.0.0.1:8766"
    "timeout" "5.0"
    "buffer" "0.0"
    "throttle" "0.01"
    "heartbeat" "2.0"
    "data"
    {
        "provider"                  "1"
        "map"                       "1"
        "round"                     "1"
        "player_id"                 "1"
        "player_state"              "1"
        "player_weapons"            "1"
        "allplayers_id"             "1"
        "allplayers_state"          "1"
        "allplayers_position"       "1"
        "allplayers_weapons"        "1"
        "bomb"                      "1"
        "phase_countdowns"          "1"
    }
}
"""

TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_void_p),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


def _is_cs2_running() -> bool:
    kernel32 = ctypes.windll.kernel32
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == INVALID_HANDLE_VALUE:
        return False
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        if not kernel32.Process32FirstW(snap, ctypes.byref(entry)):
            return False
        while True:
            if entry.szExeFile.lower() == "cs2.exe":
                return True
            if not kernel32.Process32NextW(snap, ctypes.byref(entry)):
                break
        return False
    finally:
        kernel32.CloseHandle(snap)


def ensure_gsi_installed(cs2_dir: Path | None = None):
    """Кладёт в CS2 настройку GSI или обновляет прежнюю.

    heartbeat короче 5 секунд, после которых приложение считает игру закрытой: на паузе демки других пакетов нет.
    """
    target_dir = cs2_dir or find_cs2_dir()
    if target_dir is None:
        return
    gsi_path = target_dir / "game" / "csgo" / "cfg" / "gamestate_integration_truepov.cfg"
    if gsi_path.parent.exists():
        txt = gsi_path.read_text(encoding="utf-8", errors="ignore") if gsi_path.exists() else ""
        if (
            '"throttle" "0.01"' not in txt
            or '"heartbeat" "2.0"' not in txt
            or '"bomb"' not in txt
            or '"allplayers_weapons"' not in txt
            or '"player_weapons"' not in txt
            or '"phase_countdowns"' not in txt
        ):
            gsi_path.write_text(GSI_CFG_CONTENT, encoding="utf-8")


def is_netcon_alive() -> bool:
    try:
        with socket.create_connection((NETCON_HOST, NETCON_PORT), timeout=0.4):
            return True
    except OSError:
        return False


def stage_demo_for_cs2(raw_dem: Path, cs2_dir: Path) -> str:
    replays_dir = cs2_dir / "game" / "csgo" / "replays"
    replays_dir.mkdir(parents=True, exist_ok=True)
    dst = replays_dir / "truepov_active.dem"
    if raw_dem.resolve() != dst.resolve():
        shutil.copy2(raw_dem, dst)
    return "replays/truepov_active.dem"


class _FastTooltipStyle(QProxyStyle):
    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint == QStyle.SH_ToolTip_WakeUpDelay:
            return 100
        return super().styleHint(hint, option, widget, returnData)


class DemoDropBanner(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedHeight(96)
        self._title = "Drop .dem file here"
        self._subtitle = ""
        self._match_line = ""
        self._bg_pixmap: QPixmap | None = None
        self._drag_active = False
        self._parsing = False
        self._opens_after = False
        self._progress = 0

    def set_drag_active(self, active: bool):
        if self._drag_active != active:
            self._drag_active = active
            self.update()

    def set_parsing(self, filename: str, pct: int = 0):
        self._title = filename
        self._subtitle = ""
        self._match_line = ""
        self._bg_pixmap = None
        self._parsing = True
        self._progress = max(0, min(100, int(pct)))
        self.update()

    def set_progress(self, pct: int):
        clamped = max(0, min(100, int(pct)))
        if self._parsing and clamped != self._progress:
            self._progress = clamped
            self.update()

    def set_opens_after(self, opens: bool):
        self._opens_after = opens
        self.update()

    def progress_text(self) -> str:
        return f"Parsing... {self._progress}%" + (", then the demo opens by itself" if self._opens_after else "")

    def set_state(self, title: str, subtitle: str = "", bg_path: Path | None = None, match_line: str = ""):
        self._parsing = False
        self._progress = 0
        self._title = title
        self._subtitle = subtitle
        self._match_line = match_line
        if bg_path is not None and bg_path.exists():
            pm = QPixmap(str(bg_path))
            self._bg_pixmap = pm if not pm.isNull() else None
        else:
            self._bg_pixmap = None
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 6.0, 6.0)
        painter.setClipPath(clip)

        if self._bg_pixmap is not None and not self._bg_pixmap.isNull():
            pw, ph = float(self._bg_pixmap.width()), float(self._bg_pixmap.height())
            scale = max(w / max(1.0, pw), h / max(1.0, ph))
            sw, sh = w / scale, h / scale
            sx, sy = (pw - sw) * 0.5, (ph - sh) * 0.5
            painter.drawPixmap(QRectF(0.0, 0.0, w, h), self._bg_pixmap, QRectF(sx, sy, sw, sh))

            grad = QLinearGradient(0.0, 0.0, 0.0, h)
            grad.setColorAt(0.0, QColor(10, 12, 16, 165))
            grad.setColorAt(1.0, QColor(10, 12, 16, 210))
            painter.fillRect(QRectF(0.0, 0.0, w, h), grad)
        else:
            painter.fillRect(QRectF(0.0, 0.0, w, h), QColor("#1a1d22"))
            if self._parsing and self._progress > 0:
                fill_w = w * (self._progress / 100.0)
                painter.fillRect(QRectF(0.0, 0.0, fill_w, h), QColor(51, 93, 138, 65))
                painter.fillRect(QRectF(0.0, h - 2.0, fill_w, 2.0), QColor(72, 123, 176, 210))

        painter.setClipping(False)
        border_col = QColor("#487bb0") if self._drag_active else QColor("#2e333c")
        painter.setPen(QPen(border_col, 1.5 if self._drag_active else 1.0))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(rect, 6.0, 6.0)

        text_w = max(40, int(w - 28))

        if self._parsing:
            title_font = QFont("Segoe UI", 12)
            title_font.setPixelSize(13)
            title_font.setWeight(QFont.DemiBold)
            painter.setFont(title_font)
            elided_title = QFontMetrics(title_font).elidedText(self._title, Qt.ElideMiddle, text_w)
            painter.setPen(QColor("#f0f4f8"))
            painter.drawText(QRectF(14.0, h * 0.5 - 22.0, float(text_w), 22.0), Qt.AlignCenter, elided_title)

            sub_font = QFont("Segoe UI", 11)
            sub_font.setPixelSize(11)
            painter.setFont(sub_font)
            painter.setPen(QColor("#b8c6d8"))
            painter.drawText(QRectF(14.0, h * 0.5 + 2.0, float(text_w), 20.0), Qt.AlignCenter, tr(self.progress_text()))
            return

        if self._match_line:
            f_name = QFont("Segoe UI", 11)
            f_name.setPixelSize(11)
            painter.setFont(f_name)
            painter.setPen(QColor("#9aa4b2"))
            elided_name = QFontMetrics(f_name).elidedText(self._title, Qt.ElideMiddle, text_w)
            painter.drawText(QRectF(14.0, h * 0.5 - 30.0, float(text_w), 18.0), Qt.AlignCenter, elided_name)

            f_match = QFont("Segoe UI", 14)
            f_match.setPixelSize(14)
            f_match.setWeight(QFont.DemiBold)
            painter.setFont(f_match)
            painter.setPen(QColor("#f4f7fb"))
            elided_match = QFontMetrics(f_match).elidedText(self._match_line, Qt.ElideMiddle, text_w)
            painter.drawText(QRectF(14.0, h * 0.5 - 10.0, float(text_w), 22.0), Qt.AlignCenter, elided_match)

            f_map = QFont("Segoe UI", 11)
            f_map.setPixelSize(11)
            painter.setFont(f_map)
            painter.setPen(QColor("#b8c6d8"))
            painter.drawText(QRectF(14.0, h * 0.5 + 14.0, float(text_w), 18.0), Qt.AlignCenter, self._subtitle)
            return

        has_sub = bool(self._subtitle)
        is_idle = self._title == "Drop .dem file here" and not has_sub
        title_font = QFont("Segoe UI", 12)
        title_font.setPixelSize(13 if has_sub else 12)
        title_font.setWeight(QFont.DemiBold if not is_idle else QFont.Normal)
        painter.setFont(title_font)
        elided_title = QFontMetrics(title_font).elidedText(tr(self._title), Qt.ElideMiddle, text_w)
        painter.setPen(QColor("#9aa2ae") if is_idle else QColor("#f0f4f8"))

        if has_sub:
            painter.drawText(QRectF(14.0, h * 0.5 - 22.0, float(text_w), 22.0), Qt.AlignCenter, elided_title)
            sub_font = QFont("Segoe UI", 11)
            sub_font.setPixelSize(11)
            painter.setFont(sub_font)
            painter.setPen(QColor("#b8c2d0"))
            painter.drawText(QRectF(14.0, h * 0.5 + 2.0, float(text_w), 20.0), Qt.AlignCenter, self._subtitle)
        else:
            painter.drawText(QRectF(14.0, 0.0, float(text_w), h), Qt.AlignCenter, elided_title)


RESULT_COLORS = {"win": QColor("#5fbf7f"), "loss": QColor("#d86b6b"), "tie": QColor("#c9b458"), "none": QColor("#e8edf3")}
TEAM_COLORS = {3: QColor("#5d79ae"), 2: QColor("#de9b35")}
TEAM_LABELS = {3: "CT", 2: "T"}
SUMMARY_ROLE = Qt.UserRole + 1
REMOTE_PREFIX = "remote:"
_LOCAL_MATCH_RE = re.compile(r"^match730_(\d+)_(\d+)_\d+\.dem$", re.IGNORECASE)


def _map_code(title: str) -> str:
    """Код карты (de_mirage) по её названию из истории матчей Steam ("Mirage", "Dust II"), чтобы найти картинку.

    Запущенный Steam присылает сразу код, он возвращается как есть.
    """
    if title.startswith(("de_", "cs_")):
        return title
    norm = title.lower().replace(" ii", "2").replace(" ", "")
    if not norm:
        return ""
    for p in MAPS_DIR.glob("*_bg.jpg"):
        code = p.name[: -len("_bg.jpg")]
        if map_display_name(code).lower().replace(" ", "") == norm:
            return code
    return ""


def _font(px: int, weight: QFont.Weight = QFont.Normal) -> QFont:
    f = QFont("Segoe UI")
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


def _match_view(summary: dict, my_ids: set[str]) -> tuple[dict | None, int | None, int | None, str]:
    """Мои данные в матче, счёт моей команды и соперника (или больший первым) и исход."""
    me = next((pl for pl in summary.get("players", []) if pl.get("steamid") in my_ids), None)
    scores = {int(k): int(v) for k, v in (summary.get("scores") or {}).items()}
    if not scores:
        return me, None, None, "none"
    if me is not None and me["team"] in scores:
        mine = scores[me["team"]]
        theirs = scores.get(5 - me["team"], 0)
        result = "win" if mine > theirs else ("loss" if mine < theirs else "tie")
        return me, mine, theirs, result
    vals = sorted(scores.values(), reverse=True) + [0]
    return me, vals[0], vals[1], "none"


class _MapThumbs:
    """Картинки карт для превью: фон из maps/<карта>_bg.jpg, один раз на карту."""

    def __init__(self):
        self._cache: dict[str, QPixmap | None] = {}
        self._gray: dict[str, QPixmap | None] = {}

    def get(self, map_name: str) -> QPixmap | None:
        if map_name not in self._cache:
            p = MAPS_DIR / f"{map_name}_bg.jpg"
            pm = QPixmap(str(p)) if p.exists() else QPixmap()
            self._cache[map_name] = None if pm.isNull() else pm
        return self._cache[map_name]

    def get_gray(self, map_name: str) -> QPixmap | None:
        if map_name not in self._gray:
            pm = self.get(map_name)
            self._gray[map_name] = None if pm is None else QPixmap.fromImage(pm.toImage().convertToFormat(QImage.Format_Grayscale8))
        return self._gray[map_name]


def _draw_cover(painter: QPainter, pm: QPixmap, rect: QRectF):
    pw, ph = float(pm.width()), float(pm.height())
    scale = max(rect.width() / max(1.0, pw), rect.height() / max(1.0, ph))
    sw, sh = rect.width() / scale, rect.height() / scale
    painter.drawPixmap(rect, pm, QRectF((pw - sw) * 0.5, (ph - sh) * 0.5, sw, sh))


class DemoCardDelegate(QStyledItemDelegate):
    """Карточка демки в списке: превью карты, дата, длительность, счёт с цветом исхода и мой K/D/A."""

    CARD_H = 64

    def __init__(self, thumbs: _MapThumbs, my_ids: set[str], parent=None):
        super().__init__(parent)
        self.thumbs = thumbs
        self.my_ids = my_ids

    def sizeHint(self, option, index):
        return QSize(10, self.CARD_H + 6)

    @staticmethod
    def download_rect(item_rect: QRect) -> QRectF:
        r = QRectF(item_rect).adjusted(2.0, 3.0, -2.0, -3.0)
        return QRectF(r.right() - 108.0, r.center().y() - 13.0, 98.0, 26.0)

    def _paint_remote(self, painter: QPainter, r: QRectF, s: dict, hovered: bool, button: QRectF):
        """Демка ещё не скачана: серая карточка, единственное действие - кнопка Download, прогресс прямо в строке."""
        painter.setPen(QPen(QColor("#262a31"), 1.0))
        painter.setBrush(QColor("#1c1f24") if hovered else QColor("#17191d"))
        painter.drawRoundedRect(r, 6.0, 6.0)
        thumb = QRectF(r.left() + 6.0, r.top() + 6.0, 92.0, r.height() - 12.0)
        clip = QPainterPath()
        clip.addRoundedRect(thumb, 4.0, 4.0)
        painter.save()
        painter.setClipPath(clip)
        pm = self.thumbs.get_gray(s.get("map", ""))
        if pm is not None:
            painter.setOpacity(0.45)
            _draw_cover(painter, pm, thumb)
            painter.setOpacity(1.0)
        else:
            painter.fillRect(thumb, QColor("#22262c"))
        painter.restore()

        tx = thumb.right() + 12.0
        text_w = max(40.0, button.left() - tx - 86.0)
        title = map_display_name(s["map"]) if s.get("map") else (s.get("map_title") or tr("Match"))
        painter.setFont(_font(14, QFont.DemiBold))
        painter.setPen(QColor("#7f8996"))
        painter.drawText(
            QRectF(tx, r.top() + 9.0, text_w, 20.0), Qt.AlignLeft | Qt.AlignVCenter,
            QFontMetrics(painter.font()).elidedText(title, Qt.ElideRight, int(text_w)),
        )
        dt = datetime.datetime.fromtimestamp(int(s.get("match_time") or 0))
        parts = [dt.strftime("%d.%m.%Y  %H:%M")] + ([tr(s["mode"])] if s.get("mode") else []) + [tr("not downloaded")]
        painter.setFont(_font(11))
        painter.setPen(QColor("#5f6873"))
        painter.drawText(QRectF(tx, r.top() + 31.0, text_w + 80.0, 18.0), Qt.AlignLeft | Qt.AlignVCenter, "  ·  ".join(parts))
        if s.get("score_text"):
            painter.setFont(_font(16, QFont.Bold))
            painter.setPen(QColor("#6b7480"))
            painter.drawText(QRectF(button.left() - 86.0, r.top() + 7.0, 78.0, 24.0), Qt.AlignRight | Qt.AlignVCenter, s["score_text"])

        dl = s.get("dl") or {}
        state = dl.get("state")
        if state in (None, "failed"):
            painter.setPen(QPen(QColor("#487bb0"), 1.0))
            painter.setBrush(QColor("#335d8a"))
            painter.drawRoundedRect(button, 4.0, 4.0)
            painter.setFont(_font(12, QFont.DemiBold))
            painter.setPen(QColor("#f0f4f8"))
            painter.drawText(button, Qt.AlignCenter, tr("Retry") if state == "failed" else tr("Download"))
            if state == "failed":
                painter.setFont(_font(10))
                painter.setPen(QColor("#e06062"))
                painter.drawText(QRectF(button.left(), button.bottom() + 1.0, button.width(), 12.0), Qt.AlignCenter, tr("failed"))
            return
        colors = {"gone": "#e06062", "waiting": "#e5a95c", "queued": "#7c8490"}
        painter.setFont(_font(11, QFont.DemiBold))
        painter.setPen(QColor(colors.get(state, "#c9d0da")))
        label = tr(dl.get("text") or ("queued" if state == "queued" else ""))
        painter.drawText(
            QRectF(button.left() - 40.0, button.top(), button.width() + 40.0, button.height()), Qt.AlignRight | Qt.AlignVCenter,
            QFontMetrics(painter.font()).elidedText(label, Qt.ElideRight, int(button.width() + 40.0)),
        )
        if state in ("downloading", "waiting", "unpacking"):
            bar = QRectF(tx, r.bottom() - 13.0, r.right() - tx - 10.0, 6.0)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#262b33"))
            painter.drawRoundedRect(bar, 3.0, 3.0)
            frac = max(0.0, min(1.0, float(dl.get("pct") or 0.0)))
            if frac > 0.0:
                painter.setBrush(QColor("#e5a95c") if state == "waiting" else (QColor("#66d49e") if state == "unpacking" else QColor("#487bb0")))
                painter.drawRoundedRect(QRectF(bar.left(), bar.top(), max(6.0, bar.width() * frac), bar.height()), 3.0, 3.0)

    def paint(self, painter: QPainter, option, index):
        s: dict = index.data(SUMMARY_ROLE) or {}
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        r = QRectF(option.rect).adjusted(2.0, 3.0, -2.0, -3.0)
        if s.get("remote"):
            self._paint_remote(painter, r, s, bool(option.state & QStyle.State_MouseOver), self.download_rect(option.rect))
            painter.restore()
            return
        selected = bool(option.state & QStyle.State_Selected)
        hovered = bool(option.state & QStyle.State_MouseOver)
        painter.setPen(QPen(QColor("#487bb0") if selected else QColor("#2a2f37"), 1.0))
        painter.setBrush(QColor("#223042") if selected else (QColor("#1f2329") if hovered else QColor("#1a1d22")))
        painter.drawRoundedRect(r, 6.0, 6.0)

        thumb = QRectF(r.left() + 6.0, r.top() + 6.0, 92.0, r.height() - 12.0)
        clip = QPainterPath()
        clip.addRoundedRect(thumb, 4.0, 4.0)
        painter.save()
        painter.setClipPath(clip)
        pm = self.thumbs.get(s.get("map", ""))
        if pm is not None:
            _draw_cover(painter, pm, thumb)
        else:
            painter.fillRect(thumb, QColor("#262b33"))
        painter.restore()

        tx = thumb.right() + 12.0
        right_w = 96.0
        text_w = max(40.0, r.right() - right_w - tx - 8.0)
        indexed = bool(s.get("indexed"))
        title = map_display_name(s["map"]) if s.get("map") else Path(s.get("path", "")).name
        painter.setFont(_font(14, QFont.DemiBold))
        painter.setPen(QColor("#f0f4f8"))
        painter.drawText(
            QRectF(tx, r.top() + 9.0, text_w, 20.0),
            Qt.AlignLeft | Qt.AlignVCenter,
            QFontMetrics(painter.font()).elidedText(title, Qt.ElideRight, int(text_w)),
        )
        dt = datetime.datetime.fromtimestamp(int(s.get("match_time") or s.get("mtime") or 0))
        parts = [dt.strftime("%d.%m.%Y  %H:%M")]
        if s.get("duration_sec"):
            parts.append(tr(f"{int(s['duration_sec']) // 60} min"))
        if s.get("source") and s.get("source") != "Other":
            parts.append(str(s["source"]))
        if not indexed:
            parts.append(tr("indexing...") if Path(s.get("path", "")).name.lower().endswith(".dem") else tr("compressed"))
        painter.setFont(_font(11))
        painter.setPen(QColor("#8e98a6"))
        painter.drawText(QRectF(tx, r.top() + 31.0, text_w, 18.0), Qt.AlignLeft | Qt.AlignVCenter, "  ·  ".join(parts))

        me, mine, theirs, result = _match_view(s, self.my_ids)
        sr = QRectF(r.right() - right_w - 8.0, r.top() + 7.0, right_w, 24.0)
        if mine is not None:
            painter.setFont(_font(18, QFont.Bold))
            painter.setPen(RESULT_COLORS[result])
            painter.drawText(sr, Qt.AlignRight | Qt.AlignVCenter, f"{mine} : {theirs}")
        if me is not None:
            painter.setFont(_font(11))
            painter.setPen(QColor("#aeb7c4"))
            painter.drawText(
                QRectF(sr.left() - 20.0, r.top() + 33.0, right_w + 20.0, 16.0),
                Qt.AlignRight | Qt.AlignVCenter,
                f"{me['k']} / {me['d']} / {me['a']}",
            )
        painter.restore()


class MatchDetailsView(QWidget):
    """Состав выбранного матча: две команды со счётом, аватарками Steam и K/D/A, моя строка подсвечена."""

    ROW_H = 26

    def __init__(self, thumbs: _MapThumbs, my_ids: set[str], parent=None):
        super().__init__(parent)
        self.thumbs = thumbs
        self.my_ids = my_ids
        self.summary: dict | None = None
        self._avatars: dict[str, QPixmap] = {}
        self.setMinimumHeight(90 + 12 * self.ROW_H)

    def set_summary(self, summary: dict | None):
        self.summary = summary
        self.update()

    def avatar_loaded(self, steamid: str):
        pm = QPixmap(str(avatar_path(steamid)))
        if not pm.isNull():
            self._avatars[steamid] = pm
            if self.summary and any(pl.get("steamid") == steamid for pl in self.summary.get("players", [])):
                self.update()

    def _draw_avatar(self, painter: QPainter, rect: QRectF, pl: dict):
        clip = QPainterPath()
        clip.addRoundedRect(rect, 4.0, 4.0)
        painter.save()
        painter.setClipPath(clip)
        pm = self._avatars.get(pl.get("steamid", ""))
        if pm is None and pl.get("steamid", "").startswith("7656") and avatar_path(pl["steamid"]).exists():
            self.avatar_loaded(pl["steamid"])
            pm = self._avatars.get(pl["steamid"])
        if pm is not None:
            painter.drawPixmap(rect, pm, QRectF(pm.rect()))
        else:
            painter.fillRect(rect, QColor("#2b313a"))
            painter.setFont(_font(11, QFont.DemiBold))
            painter.setPen(QColor("#aeb7c4"))
            painter.drawText(rect, Qt.AlignCenter, (pl.get("name") or "?")[:1].upper())
        painter.restore()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        w = float(self.width())
        box = QRectF(0.5, 0.5, w - 1.0, float(self.height()) - 1.0)
        painter.setPen(QPen(QColor("#2a2f37"), 1.0))
        painter.setBrush(QColor("#181a1e"))
        painter.drawRoundedRect(box, 6.0, 6.0)
        s = self.summary
        if not s:
            painter.setFont(_font(12))
            painter.setPen(QColor("#7c8490"))
            painter.drawText(box, Qt.AlignCenter, tr("Select a demo on the left.\nDouble-click to watch it."))
            return

        head = QRectF(1.0, 1.0, w - 2.0, 64.0)
        clip = QPainterPath()
        clip.addRoundedRect(head, 6.0, 6.0)
        painter.save()
        painter.setClipPath(clip)
        pm = self.thumbs.get(s.get("map", ""))
        if pm is not None:
            _draw_cover(painter, pm, head)
        grad = QLinearGradient(0.0, 0.0, 0.0, head.height())
        grad.setColorAt(0.0, QColor(10, 12, 16, 150))
        grad.setColorAt(1.0, QColor(10, 12, 16, 225))
        painter.fillRect(head, grad)
        painter.restore()

        me, mine, theirs, result = _match_view(s, self.my_ids)
        title = map_display_name(s["map"]) if s.get("map") else Path(s.get("path", "")).name
        painter.setFont(_font(16, QFont.DemiBold))
        painter.setPen(QColor("#f4f7fb"))
        painter.drawText(QRectF(14.0, 8.0, w - 140.0, 26.0), Qt.AlignLeft | Qt.AlignVCenter, title)
        dt = datetime.datetime.fromtimestamp(int(s.get("match_time") or s.get("mtime") or 0))
        sub = dt.strftime("%d.%m.%Y  %H:%M")
        if s.get("rounds"):
            sub += "  ·  " + tr(f"{s['rounds']} rounds")
        painter.setFont(_font(11))
        painter.setPen(QColor("#b8c2d0"))
        painter.drawText(QRectF(14.0, 34.0, w - 140.0, 20.0), Qt.AlignLeft | Qt.AlignVCenter, sub)
        if mine is not None:
            painter.setFont(_font(24, QFont.Bold))
            painter.setPen(RESULT_COLORS[result])
            painter.drawText(QRectF(w - 134.0, 8.0, 120.0, 48.0), Qt.AlignRight | Qt.AlignVCenter, f"{mine} : {theirs}")

        players = s.get("players", [])
        if not players:
            painter.setFont(_font(12))
            painter.setPen(QColor("#7c8490"))
            msg = tr("Indexing...") if not s.get("indexed") else tr("No player data in this demo")
            painter.drawText(QRectF(0.0, 70.0, w, 60.0), Qt.AlignCenter, msg)
            return

        scores = {int(k): int(v) for k, v in (s.get("scores") or {}).items()}
        order = [me["team"], 5 - me["team"]] if me is not None else [3, 2]
        y = 74.0
        for team in order:
            team_players = [pl for pl in players if pl.get("team") == team]
            if not team_players:
                continue
            painter.setPen(Qt.NoPen)
            painter.setBrush(TEAM_COLORS.get(team, QColor("#888")))
            painter.drawRoundedRect(QRectF(12.0, y + 4.0, 4.0, 14.0), 2.0, 2.0)
            painter.setFont(_font(12, QFont.DemiBold))
            painter.setPen(QColor("#dfe5ec"))
            label = f"{TEAM_LABELS.get(team, '?')}  ·  {scores.get(team, '-')}"
            if me is not None and team == me["team"]:
                label += "   " + tr("(your team)")
            painter.drawText(QRectF(22.0, y, w - 120.0, 22.0), Qt.AlignLeft | Qt.AlignVCenter, label)
            painter.setFont(_font(10))
            painter.setPen(QColor("#7c8490"))
            painter.drawText(QRectF(w - 110.0, y, 96.0, 22.0), Qt.AlignRight | Qt.AlignVCenter, "K / D / A")
            y += 24.0
            for pl in team_players:
                row = QRectF(8.0, y, w - 16.0, self.ROW_H - 2.0)
                if me is not None and pl.get("steamid") == me.get("steamid"):
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(QColor(72, 123, 176, 60))
                    painter.drawRoundedRect(row, 4.0, 4.0)
                self._draw_avatar(painter, QRectF(14.0, y + 2.0, 20.0, 20.0), pl)
                painter.setFont(_font(12))
                painter.setPen(QColor("#e8edf3"))
                name_w = w - 170.0
                painter.drawText(
                    QRectF(42.0, y, name_w, self.ROW_H - 2.0),
                    Qt.AlignLeft | Qt.AlignVCenter,
                    QFontMetrics(painter.font()).elidedText(pl.get("name", ""), Qt.ElideRight, int(name_w)),
                )
                painter.setPen(QColor("#c2cad6"))
                painter.drawText(
                    QRectF(w - 110.0, y, 96.0, self.ROW_H - 2.0),
                    Qt.AlignRight | Qt.AlignVCenter,
                    f"{pl.get('k', 0)} / {pl.get('d', 0)} / {pl.get('a', 0)}",
                )
                y += self.ROW_H
            y += 8.0


def _qr_pixmap(text: str, module_px: int = 6) -> QPixmap:
    matrix = segno.make(text, error="m").matrix
    quiet = 4
    side = (len(matrix) + quiet * 2) * module_px
    pm = QPixmap(side, side)
    pm.fill(QColor("#ffffff"))
    painter = QPainter(pm)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#000000"))
    for y, row in enumerate(matrix):
        for x, cell in enumerate(row):
            if cell:
                painter.drawRect((x + quiet) * module_px, (y + quiet) * module_px, module_px, module_px)
    painter.end()
    return pm


class SteamQrLoginDialog(QDialog):
    """Вход в Steam по QR-коду из мобильного приложения: пароль в программу не вводится.

    QR-код живёт несколько минут; истёкший или сброшенный Steam'ом код заменяется новым сам.
    """

    challenge = Signal(str)
    status = Signal(str)
    finished_ok = Signal()

    def __init__(self, session: SteamSession, parent: QWidget | None = None):
        super().__init__(parent)
        self.session = session
        self._stop = threading.Event()
        self.setWindowTitle("Sign in to Steam")
        self.setModal(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(10)
        info = QLabel(
            "Open the Steam app on your phone, tap the Steam Guard shield, then Scan a QR code, and confirm the sign-in.\n"
            "Needed once: the app reads your CS2 match history to find demo links. Your password is never entered here."
        )
        info.setWordWrap(True)
        lay.addWidget(info)
        self.qr_lbl = QLabel("Requesting a QR code from Steam...")
        self.qr_lbl.setAlignment(Qt.AlignCenter)
        self.qr_lbl.setMinimumSize(260, 260)
        lay.addWidget(self.qr_lbl, 1)
        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet("color: #7c8490; font-size: 11px;")
        lay.addWidget(self.status_lbl)
        self.use_running_steam = False
        btn_row = QHBoxLayout()
        fallback = QPushButton("Use running Steam instead (last 8 matches)")
        fallback.setProperty("class", "sec")
        fallback.setToolTip(
            "No sign-in: asks the Steam client that is already running.\n"
            "Valve gives only the last 8 matches this way, and CS2 must be closed while the list is fetched."
        )
        fallback.clicked.connect(self._choose_running_steam)
        btn_row.addWidget(fallback)
        btn_row.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setProperty("class", "sec")
        cancel.clicked.connect(self.reject)
        btn_row.addWidget(cancel)
        lay.addLayout(btn_row)
        self.challenge.connect(lambda url: self.qr_lbl.setPixmap(_qr_pixmap(url)))
        self.status.connect(lambda text: self.status_lbl.setText(tr(text)))
        self.finished_ok.connect(self.accept)
        localize_tree(self)
        threading.Thread(target=self._login_loop, daemon=True).start()

    def _login_loop(self):
        while not self._stop.is_set():
            try:
                start = self.session.begin_qr()
            except (OSError, ValueError, SteamAuthError) as exc:
                self.status.emit(f"Steam is not reachable, retrying... ({exc})")
                self._stop.wait(5.0)
                continue
            client_id, request_id = str(start["client_id"]), str(start["request_id"])
            interval = max(1.0, float(start.get("interval") or 5))
            self.challenge.emit(str(start["challenge_url"]))
            self.status.emit("Waiting for confirmation in the Steam app...")
            deadline = time.monotonic() + 170.0
            while not self._stop.wait(interval):
                if time.monotonic() > deadline:
                    break
                try:
                    got = self.session.poll_qr(client_id, request_id)
                except urllib.error.HTTPError:
                    break
                except (OSError, ValueError) as exc:
                    self.status.emit(f"Connection problem, still waiting... ({exc})")
                    continue
                if got.get("done"):
                    self.finished_ok.emit()
                    return
                if got.get("challenge_url"):
                    if got.get("client_id"):
                        client_id = str(got["client_id"])
                    self.challenge.emit(str(got["challenge_url"]))
            if not self._stop.is_set():
                self.status.emit("QR code expired, showing a new one...")

    def _choose_running_steam(self):
        self.use_running_steam = True
        self.reject()

    def done(self, result: int):
        self._stop.set()
        super().done(result)


class _Opening:
    """Демка, которую CS2 открывает прямо сейчас: от команды игре до первых кадров на экране.

    Шаги: steam - игры ещё нет, start - запущена, но молчит, menu - дошла до меню, map - грузит карту.
    """

    LIMIT_SEC = {"steam": 60.0, "start": 90.0, "menu": 20.0, "map": 30.0}
    MOVES = 3

    def __init__(self, demo: Path, now: float, step: str, moves: int):
        self.demo, self.since = demo, now
        self.step, self.step_since = step, now
        self.moves = moves
        self.stalled = False

    def follow(self, now: float, running: bool, activity: str, moves: int) -> str:
        """Чем кончилось: shown, closed или failed; пусто - ещё открывается.

        moves - сколько раз сменились места игроков и таймер раунда. На заставке карты CS2 присылает места один раз, поэтому на экране
        демка с третьей смены. Steam может запускать игру и дольше отведённого (обновление), поэтому такой запуск не отменяется, а
        только разрешает нажать ещё раз (stalled).
        """
        before, self.step = self.step, "steam" if not running else "start" if not activity else "menu" if activity == "menu" else "map"
        if self.step != before:
            self.step_since = now
            if self.step == "steam":
                return "closed"
        late = now - self.step_since > self.LIMIT_SEC[self.step]
        self.stalled = late and self.step == "steam"
        if self.step == "map" and (late or moves - self.moves >= self.MOVES):
            return "shown"
        return "failed" if late and not self.stalled else ""


class LauncherWindow(QWidget):
    demo_parsed = Signal(int, object, str)
    parse_progress = Signal(int, int)
    parse_error = Signal(int, str)
    remote_control = Signal(dict)
    update_available = Signal(str)
    library_listed = Signal(int, object)
    library_item_ready = Signal(int, object, int, int)
    avatar_ready = Signal(str)
    download_event = Signal(dict)
    remote_event = Signal(dict)

    def __init__(self, initial_demo: Path | None = None):
        super().__init__()
        self._closing = False
        self._app_version = get_app_version()
        app = QApplication.instance()
        if app is not None and not isinstance(app.style(), _FastTooltipStyle):
            app.setStyle(_FastTooltipStyle(app.style()))

        self.setAcceptDrops(True)
        self.setWindowTitle(APP_NAME)
        icon = app.windowIcon() if app is not None and not app.windowIcon().isNull() else _load_app_icon()
        if not icon.isNull():
            self.setWindowIcon(icon)
        self.setMinimumSize(900, 560)
        self.resize(1120, 720)
        self.setStyleSheet(
            """
            QWidget { background: #15171a; color: #dcdfe4; font-family: "Segoe UI", sans-serif; font-size: 12px; }
            QListWidget { background: transparent; border: none; outline: 0; }
            QScrollBar:vertical { background: #15171a; width: 10px; margin: 0; }
            QScrollBar::handle:vertical { background: #2e343d; border-radius: 4px; min-height: 30px; }
            QScrollBar::handle:vertical:hover { background: #3b4350; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
            QMenu { background: #1f2329; border: 1px solid #303640; }
            QMenu::item:selected { background: #335d8a; }
            QPushButton {
                background: #335d8a; border: 1px solid #487bb0; border-radius: 4px;
                padding: 6px 12px; font-weight: 600; color: #f0f4f8;
            }
            QPushButton:hover { background: #3d6da1; }
            QPushButton:disabled { background: #1f2a36; border-color: #293644; color: #5f6c7a; }
            QPushButton.sec { background: #1f2329; border: 1px solid #303640; color: #dcdfe4; font-weight: normal; }
            QPushButton.sec:hover { background: #282d35; }
            QPushButton.sec:disabled { background: #1a1d22; color: #5b626e; border-color: #262a31; }
            QLineEdit { background: #1a1d22; border: 1px solid #2e333c; border-radius: 4px; padding: 4px 8px; }
            QComboBox { background: #1a1d22; border: 1px solid #2e333c; border-radius: 4px; padding: 3px 8px; color: #dcdfe4; }
            QComboBox:hover { border-color: #487bb0; }
            QComboBox::drop-down { border: none; width: 18px; }
            QComboBox QAbstractItemView {
                background: #1a1d22; border: 1px solid #303640; color: #dcdfe4;
                selection-background-color: #335d8a; selection-color: #f0f4f8; outline: 0;
            }
            QFrame#updateBanner { background: #1b2a3a; border: 1px solid #35587c; border-radius: 5px; }
            QFrame#updateBanner QLabel { background: transparent; border: none; color: #dbe8f5; font-size: 11px; font-weight: 600; }
            QPushButton#updateDownloadBtn {
                background: #335d8a; border: 1px solid #487bb0; border-radius: 4px;
                padding: 3px 10px; font-size: 11px; font-weight: 600; color: #f0f4f8;
            }
            QPushButton#updateDownloadBtn:hover { background: #3d6da1; }
            QPushButton#updateDismissBtn {
                background: transparent; border: none; color: #8fa6bf;
                padding: 0px 4px; font-size: 13px; font-weight: 600;
            }
            QPushButton#updateDismissBtn:hover { color: #e2ecf6; }
            """
        )

        self.cfg = {"insecure": True, "extra_args": "", "demo_dirs": [str(d) for d in default_demo_dirs()], "language": ""}
        if LAUNCHER_CFG_PATH.exists():
            try:
                loaded = json.loads(LAUNCHER_CFG_PATH.read_text(encoding="utf-8"))
                self.cfg["insecure"] = bool(loaded.get("insecure", True))
                self.cfg["extra_args"] = str(loaded.get("extra_args", ""))
                self.cfg["language"] = str(loaded.get("language", ""))
                if isinstance(loaded.get("demo_dirs"), list):
                    self.cfg["demo_dirs"] = [str(d) for d in loaded["demo_dirs"]]
            except Exception:
                pass

        self.sync_state = SyncState()
        self.remote_control.connect(self._on_remote_control)
        self.gsi_server = start_gsi_server(self.sync_state, control_callback=lambda p: self.remote_control.emit(p))
        self.netcon = NetconWorker(self.sync_state, auto_cvars=True)
        self.netcon.start()
        self.overlay: TruePovOverlay | None = None
        self._load_gen = 0
        self._auto_watch_gen: int | None = None
        self._ready_assets: tuple[dict, QPixmap, QPixmap | None] | None = None
        self._ready_raw_dem: Path | None = None
        self._loaded_src: Path | None = None
        self._watch_state = "idle"
        self._opening: _Opening | None = None
        self._open_next = False
        self._leave_since: float | None = None
        self._leave_ts = 0.0
        self._menu_since: float | None = None
        self._cs2_played = False
        self._last_status_pair: tuple[str, str] | None = None
        self._my_ids = local_steam_ids()
        self._thumbs = _MapThumbs()
        self._lib_cache = DemoLibraryCache()
        self._lib_gen = 0
        self._lib_indexing = False
        self._lib_items: dict[str, QListWidgetItem] = {}
        self._selected_demo: Path | None = None
        self._avatar_q: queue.Queue[str | None] = queue.Queue()
        self._avatar_requested: set[str] = set()

        outer = QHBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 14)
        outer.setSpacing(12)

        lib_col = QVBoxLayout()
        lib_col.setSpacing(8)
        lib_head = QHBoxLayout()
        self.lib_search = QLineEdit()
        self.lib_search.setPlaceholderText("Search map or player")
        self.lib_search.setClearButtonEnabled(True)
        self.lib_search.textChanged.connect(self._apply_library_filter)
        lib_head.addWidget(self.lib_search, 1)
        self.lib_refresh_btn = QPushButton("Refresh")
        self.lib_refresh_btn.setProperty("class", "sec")
        self.lib_refresh_btn.setToolTip("Rescan demo folders and ask Steam for matches not on this PC")
        self.lib_refresh_btn.clicked.connect(self._start_library_scan)
        self.lib_refresh_btn.clicked.connect(lambda: self._refresh_remote_list(manual=True))
        lib_head.addWidget(self.lib_refresh_btn)
        self.lib_folders_btn = QPushButton("Folders")
        self.lib_folders_btn.setProperty("class", "sec")
        self.lib_folders_btn.setToolTip("Choose which folders are scanned for demos")
        self.lib_folders_btn.clicked.connect(self._show_folders_menu)
        lib_head.addWidget(self.lib_folders_btn)
        self.lib_dl_btn = QPushButton("Download all")
        self.lib_dl_btn.setProperty("class", "sec")
        self.lib_dl_btn.setToolTip(
            "Download every match demo from your Steam account that is not on this PC yet.\n"
            "Goes straight to Valve's servers, so CS2 updates or a stuck in-game download do not matter.\n"
            "Retries on network errors and resumes broken files. Needs a one-time Steam sign-in by QR code."
        )
        self.lib_dl_btn.clicked.connect(self._on_download_all)
        lib_head.addWidget(self.lib_dl_btn)
        lib_col.addLayout(lib_head)

        self.lib_list = QListWidget()
        self.lib_list.setItemDelegate(DemoCardDelegate(self._thumbs, self._my_ids, self.lib_list))
        self.lib_list.setMouseTracking(True)
        self.lib_list.setUniformItemSizes(True)
        self.lib_list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.lib_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lib_list.setResizeMode(QListWidget.Adjust)
        self.lib_list.itemSelectionChanged.connect(self._on_library_selection)
        self.lib_list.itemDoubleClicked.connect(self._on_library_double_click)
        self.lib_list.viewport().installEventFilter(self)
        lib_col.addWidget(self.lib_list, 1)
        self.lib_status = QLabel("")
        self.lib_status.setStyleSheet("color: #7c8490; font-size: 11px;")
        lib_col.addWidget(self.lib_status)
        self.dl_status = QLabel("")
        self.dl_status.setWordWrap(True)
        self.dl_status.setStyleSheet("color: #7c8490; font-size: 11px;")
        self.dl_status.setVisible(False)
        lib_col.addWidget(self.dl_status)
        self._dl_rows: dict[str, dict] = {}
        self._remote: dict[str, ReplayInfo] = {r.file_name: r for r in load_remote_replays()}
        self._dl_job: ReplayDownloadJob | None = None
        self._dl_state: dict = {}
        self._remote_lister: ReplayDownloadJob | None = None
        self._remote_manual = False
        self._download_after_list = False
        self._watch_after_list = False
        outer.addLayout(lib_col, 3)

        root = QVBoxLayout()
        root.setSpacing(8)
        outer.addLayout(root, 2)

        self.update_banner = QFrame(self)
        self.update_banner.setObjectName("updateBanner")
        banner_row = QHBoxLayout(self.update_banner)
        banner_row.setContentsMargins(10, 5, 6, 5)
        banner_row.setSpacing(8)
        self.update_lbl = QLabel("")
        banner_row.addWidget(self.update_lbl)
        banner_row.addStretch(1)
        dl_btn = QPushButton("Download")
        dl_btn.setObjectName("updateDownloadBtn")
        dl_btn.setCursor(Qt.PointingHandCursor)
        dl_btn.setToolTip("Open the releases page")
        dl_btn.clicked.connect(lambda: webbrowser.open(RELEASES_URL))
        banner_row.addWidget(dl_btn)
        dismiss_btn = QPushButton("×")
        dismiss_btn.setObjectName("updateDismissBtn")
        dismiss_btn.setFixedSize(20, 20)
        dismiss_btn.setCursor(Qt.PointingHandCursor)
        dismiss_btn.setToolTip("Dismiss")
        dismiss_btn.clicked.connect(self._dismiss_update_banner)
        banner_row.addWidget(dismiss_btn)
        self.update_banner.setVisible(False)
        root.addWidget(self.update_banner)

        self.details_view = MatchDetailsView(self._thumbs, self._my_ids, self)
        root.addWidget(self.details_view, 1)

        self.drop_banner = DemoDropBanner(self)
        root.addWidget(self.drop_banner)

        btn_row = QHBoxLayout()
        pick_btn = QPushButton("Open...")
        pick_btn.setProperty("class", "sec")
        pick_btn.clicked.connect(self._pick_file)
        btn_row.addWidget(pick_btn)

        self.watch_btn = QPushButton("Watch")
        self.watch_btn.setEnabled(False)
        self.watch_btn.clicked.connect(self._on_watch_button)
        btn_row.addWidget(self.watch_btn)

        self.calib_btn = QPushButton("Settings")
        self.calib_btn.setProperty("class", "sec")
        self.calib_btn.setEnabled(False)
        self.calib_btn.clicked.connect(self._toggle_overlay_calib)
        btn_row.addWidget(self.calib_btn)
        root.addLayout(btn_row)

        opt_row = QHBoxLayout()
        self.chk_insecure = QCheckBox("-insecure")
        self.chk_insecure.setChecked(bool(self.cfg["insecure"]))
        self.chk_insecure.setToolTip(
            "Keep enabled for safety. Close any anti-cheat before watching demos. Uncheck at your own risk."
        )
        self.chk_insecure.toggled.connect(lambda v: self._save_launcher_cfg("insecure", bool(v)))
        opt_row.addWidget(self.chk_insecure)

        opt_row.addWidget(QLabel("Args:"))
        self.args_edit = QLineEdit(self.cfg["extra_args"])
        self.args_edit.setPlaceholderText("e.g. -novid +exec autoexec")
        self.args_edit.editingFinished.connect(
            lambda: self._save_launcher_cfg("extra_args", self.args_edit.text().strip())
        )
        opt_row.addWidget(self.args_edit, 1)
        self.lang_combo = QComboBox()
        for code, label in LANGUAGES.items():
            self.lang_combo.addItem(label, code)
        self.lang_combo.setCurrentIndex(max(0, self.lang_combo.findData(LANG.code)))
        self.lang_combo.setToolTip("Interface language")
        self.lang_combo.currentIndexChanged.connect(self._on_language_changed)
        opt_row.addWidget(self.lang_combo)
        root.addLayout(opt_row)

        footer_row = QHBoxLayout()
        footer_row.setContentsMargins(0, 0, 0, 0)
        footer_row.setSpacing(8)
        self.version_lbl = QLabel(self._app_version or "dev")
        self.version_lbl.setStyleSheet("color: #5f6773; font-size: 11px;")
        footer_row.addWidget(self.version_lbl)
        self.status_lbl = QLabel("Ready")
        self.status_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.status_lbl.setStyleSheet("color: #7c8490; font-size: 11px;")
        footer_row.addWidget(self.status_lbl, 1)
        root.addLayout(footer_row)

        self.demo_parsed.connect(self._on_demo_ready)
        self.parse_progress.connect(self._on_parse_progress)
        self.parse_error.connect(self._on_parse_error)
        self.update_available.connect(self._on_update_available)
        self.library_listed.connect(self._on_library_listed)
        self.library_item_ready.connect(self._on_library_item)
        self.avatar_ready.connect(self.details_view.avatar_loaded)
        self.download_event.connect(self._on_download_event)
        self.remote_event.connect(self._on_remote_event)
        localize_tree(self)
        threading.Thread(target=self._avatar_worker, daemon=True).start()
        self._start_library_scan()
        self._refresh_remote_list()

        self._status_timer = QTimer(self)
        self._status_timer.timeout.connect(self._poll_cs2_status)
        self._status_timer.start(250)

        ensure_gsi_installed()
        if _parse_version(self._app_version) is not None:
            self._start_update_check()
        if initial_demo is not None:
            self.load_demo(initial_demo, auto_watch=True)

    def _save_launcher_cfg(self, key: str, val):
        self.cfg[key] = val
        LAUNCHER_CFG_PATH.write_text(json.dumps(self.cfg, indent=2), encoding="utf-8")

    def _on_language_changed(self, _index: int):
        """Язык сохраняется сразу, а окна перестраиваются при следующем запуске: подписи создаются один раз."""
        code = str(self.lang_combo.currentData())
        self._save_launcher_cfg("language", code)
        restart_note = {"en": "The language will change after you restart the app.", "ru": "Язык сменится после перезапуска программы."}
        QMessageBox.information(self, APP_NAME, restart_note.get(code, restart_note["en"]))

    def _start_library_scan(self):
        """Список демок из папок: сначала мгновенно из кэша, потом в фоне дочитываются новые файлы."""
        self._lib_gen += 1
        gen = self._lib_gen
        dirs = [Path(d) for d in self.cfg.get("demo_dirs", [])]
        self.lib_status.setText(tr("Scanning folders..."))

        def worker():
            entries = []
            for p in list_demo_files(dirs):
                cached = self._lib_cache.get(p)
                if cached is None:
                    try:
                        mtime = int(p.stat().st_mtime)
                    except OSError:
                        continue
                    cached = {"path": str(p), "mtime": mtime, "match_time": read_match_time(p) or mtime, "indexed": False}
                entries.append(cached)
            entries.sort(key=lambda s: int(s.get("match_time") or 0), reverse=True)
            self.library_listed.emit(gen, entries)
            todo = [s for s in entries if not s.get("indexed") and s["path"].lower().endswith(".dem")]
            for i, s in enumerate(todo, start=1):
                if gen != self._lib_gen or self._closing:
                    break
                p = Path(s["path"])
                try:
                    summary = summarize_demo(p)
                except Exception:
                    summary = dict(s, indexed=True)
                self._lib_cache.put(p, summary)
                self.library_item_ready.emit(gen, summary, i, len(todo))
                if i % 10 == 0:
                    self._lib_cache.save()
            if todo:
                self._lib_cache.save()

        threading.Thread(target=worker, daemon=True).start()

    def _on_library_listed(self, gen: int, entries: list):
        if gen != self._lib_gen:
            return
        prev = os.path.normcase(str(self._selected_demo)) if self._selected_demo else None
        self.lib_list.clear()
        self._lib_items.clear()
        local_keys = {m.groups() for s in entries if (m := _LOCAL_MATCH_RE.match(Path(s["path"]).name))}
        remote = [
            self._remote_summary(r) for r in self._remote.values() if (r.match_id, r.token) not in local_keys
        ]
        for s in sorted(entries + remote, key=lambda e: int(e.get("match_time") or 0), reverse=True):
            item = QListWidgetItem()
            item.setData(SUMMARY_ROLE, s)
            if s.get("remote"):
                item.setFlags(Qt.ItemIsEnabled)
            self.lib_list.addItem(item)
            self._lib_items[os.path.normcase(s["path"])] = item
        if prev and prev in self._lib_items:
            self.lib_list.setCurrentItem(self._lib_items[prev])
        self._apply_library_filter()
        pending = sum(1 for s in entries if not s.get("indexed") and s["path"].lower().endswith(".dem"))
        self._lib_indexing = pending > 0
        self.lib_status.setText(
            tr(f"{len(entries)} demos")
            + (tr(f", {len(remote)} not downloaded") if remote else "")
            + ("  ·  " + tr(f"indexing {pending} new...") if pending else "")
        )

    def _remote_summary(self, r: ReplayInfo) -> dict:
        """Серая строка демки, которой ещё нет на ПК: карта (если известна), режим, дата, счёт и состояние скачивания."""
        return {
            "remote": True,
            "path": REMOTE_PREFIX + r.file_name,
            "file_name": r.file_name,
            "match_time": r.played_at,
            "map": _map_code(r.map_name),
            "map_title": r.map_name,
            "mode": "" if r.mode == "Recent" else r.mode,
            "score_text": r.score,
            "indexed": True,
            "dl": self._dl_rows.get(r.file_name),
        }

    def _on_library_item(self, gen: int, summary: dict, done: int, total: int):
        if gen != self._lib_gen:
            return
        item = self._lib_items.get(os.path.normcase(summary["path"]))
        if item is not None:
            item.setData(SUMMARY_ROLE, summary)
            if item.isSelected():
                self._show_details(summary)
        self._apply_library_filter()
        n = len(self._lib_items)
        self._lib_indexing = done < total
        self.lib_status.setText(tr(f"{n} demos") + ("  ·  " + tr(f"indexing {done}/{total}") if done < total else ""))

    def _apply_library_filter(self, *_):
        q = self.lib_search.text().strip().lower()
        shown = 0
        for i in range(self.lib_list.count()):
            item = self.lib_list.item(i)
            if not q:
                item.setHidden(False)
                shown += 1
                continue
            s = item.data(SUMMARY_ROLE) or {}
            hay = " ".join(
                [map_display_name(s.get("map", "")), s.get("map", ""), s.get("map_title", ""), s.get("mode", ""), Path(s.get("path", "")).name]
                + [pl.get("name", "") for pl in s.get("players", [])]
            ).lower()
            item.setHidden(q not in hay)
            shown += 0 if item.isHidden() else 1
        if q:
            self.lib_status.setText(tr(f"{shown} of {self.lib_list.count()} demos"))
        elif not self._lib_indexing:
            self.lib_status.setText(tr(f"{self.lib_list.count()} demos"))

    def _show_details(self, summary: dict):
        self.details_view.set_summary(summary)
        for pl in summary.get("players", []):
            sid = str(pl.get("steamid", ""))
            if sid.startswith("7656") and sid not in self._avatar_requested and not avatar_path(sid).exists():
                self._avatar_requested.add(sid)
                self._avatar_q.put(sid)

    def _on_library_selection(self):
        items = self.lib_list.selectedItems()
        if not items:
            return
        s = items[0].data(SUMMARY_ROLE) or {}
        self._selected_demo = Path(s["path"])
        self._show_details(s)
        self._sync_watch_button()

    def _remote_button_at(self, pos) -> dict | None:
        """Серая строка, если pos на её кнопке Download (кнопка есть, пока демка не качается)."""
        item = self.lib_list.itemAt(pos)
        if item is None:
            return None
        s = item.data(SUMMARY_ROLE) or {}
        if not s.get("remote") or (s.get("dl") or {}).get("state") not in (None, "failed"):
            return None
        return s if DemoCardDelegate.download_rect(self.lib_list.visualItemRect(item)).contains(QPointF(pos)) else None

    def eventFilter(self, obj, event):
        if obj is self.lib_list.viewport():
            if event.type() == QEvent.MouseMove:
                obj.setCursor(Qt.PointingHandCursor if self._remote_button_at(event.position().toPoint()) else Qt.ArrowCursor)
            elif event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
                s = self._remote_button_at(event.position().toPoint())
                if s is not None:
                    self._download_one(s)
                    return True
        return super().eventFilter(obj, event)

    def _on_library_double_click(self, item: QListWidgetItem):
        s = item.data(SUMMARY_ROLE) or {}
        if s.get("path") and not s.get("remote"):
            self._selected_demo = Path(s["path"])
            self._open_demo(self._selected_demo)

    def _is_loaded(self, demo: Path) -> bool:
        return self._loaded_src is not None and os.path.normcase(str(demo)) == os.path.normcase(str(self._loaded_src))

    def _open_demo(self, demo: Path):
        """Разбирает и сразу открывает. Если эта демка уже разбирается или открывается, второй раз не начинает."""
        if not (self._busy_text() and self._is_loaded(demo)):
            self.load_demo(demo, auto_watch=True)
        elif self.drop_banner._parsing:
            self._auto_watch_gen = self._load_gen
            self.drop_banner.set_opens_after(True)
        else:
            self._on_watch_clicked()

    def _on_watch_button(self):
        sel = self._selected_demo
        if sel is not None and not self._is_loaded(sel):
            self._open_demo(sel)
            return
        self._on_watch_clicked()

    def _busy_text(self) -> str:
        """Чем занята программа, пока демка разбирается или открывается; пусто - можно открывать."""
        if self.drop_banner._parsing:
            return "Parsing..."
        if self._watch_after_list:
            return "Waiting for Steam..."
        if self._leave_since is not None:
            return "Opening..."
        if self._opening is not None and not self._opening.stalled:
            return {"steam": "Waiting for Steam...", "start": "CS2 is starting..."}.get(self._opening.step, "Opening...")
        return ""

    def _sync_watch_button(self):
        busy = self._busy_text()
        self.watch_btn.setText(tr(busy or "Watch"))
        self.watch_btn.setEnabled(not busy and (self._selected_demo is not None or self._ready_assets is not None))

    def _avatar_worker(self):
        """Качает аватарки по одной с паузой: на частые запросы Steam отвечает 429, тогда ждём и пробуем снова."""
        attempts: dict[str, int] = {}
        while True:
            sid = self._avatar_q.get()
            if sid is None or self._closing:
                return
            try:
                if fetch_avatar(sid):
                    self.avatar_ready.emit(sid)
                time.sleep(0.7)
            except urllib.error.HTTPError as e:
                attempts[sid] = attempts.get(sid, 0) + 1
                if e.code == 429 and attempts[sid] < 4:
                    time.sleep(15.0)
                    self._avatar_q.put(sid)
            except Exception:
                time.sleep(0.7)

    def _show_folders_menu(self):
        menu = QMenu(self)
        for d in self.cfg.get("demo_dirs", []):
            sub = menu.addMenu(d)
            sub.addAction(tr("Open in Explorer"), lambda d=d: os.startfile(d) if Path(d).is_dir() else None)
            sub.addAction(tr("Remove from list"), lambda d=d: self._set_demo_dirs([x for x in self.cfg["demo_dirs"] if x != d]))
        menu.addSeparator()
        menu.addAction(tr("Add folder..."), self._add_demo_dir)
        menu.exec(self.lib_folders_btn.mapToGlobal(self.lib_folders_btn.rect().bottomLeft()))

    def _add_demo_dir(self):
        path = QFileDialog.getExistingDirectory(self, tr("Folder with demos"), str(Path.home()))
        if path and path not in self.cfg["demo_dirs"]:
            self._set_demo_dirs(self.cfg["demo_dirs"] + [path])

    def _set_demo_dirs(self, dirs: list[str]):
        self._save_launcher_cfg("demo_dirs", dirs)
        self._start_library_scan()

    def _set_download_status(self, text: str, color: str = "#7c8490"):
        self.dl_status.setStyleSheet(f"color: {color}; font-size: 11px;")
        self.dl_status.setText(tr(text))
        self.dl_status.setVisible(bool(text))

    def _on_download_all(self):
        if self._dl_job is not None:
            self._dl_job.stop()
            self.lib_dl_btn.setEnabled(False)
            self.lib_dl_btn.setText(tr("Stopping..."))
            return
        if self._remote_lister is not None:
            self._download_after_list = True
            self._set_download_status("Reading the match list, the download starts right after...")
            return
        session = SteamSession()
        if session.has_login:
            self._start_download_job(session)
        else:
            self._sign_in_and_download(session)

    def _sign_in_and_download(self, session: SteamSession):
        dlg = SteamQrLoginDialog(session, self)
        accepted = dlg.exec() == QDialog.Accepted
        if dlg.use_running_steam:
            self._start_download_job(None)
        elif accepted:
            self._start_download_job(session)

    def _start_download_job(self, session: SteamSession | None, only: list[ReplayInfo] | None = None):
        """Демки качаются в папку replays CS2 под теми же именами, что даёт сама игра, и сразу видны в списке.

        session=None без only: список последних матчей у запущенного Steam, CS2 в это время должна быть закрыта.
        only: скачать эти демки по уже известным ссылкам, без входа и списка (кнопка в серой строке).
        """
        cs2 = find_cs2_dir()
        if session is None and only is None and (cs2 is None or _is_cs2_running()):
            self._set_download_status(
                "CS2 not found." if cs2 is None else "Close CS2 first: Valve gives the match list to one CS2 client at a time.",
                "#e5a95c",
            )
            return
        dirs = [Path(d) for d in self.cfg.get("demo_dirs", [])]
        dest = cs2 / "game" / "csgo" / "replays" if cs2 is not None else (dirs[0] if dirs else APP_DIR / "demos")
        self._dl_state = {"total": 0, "done": 0, "files": []}
        self._dl_job = ReplayDownloadJob(session, dest, [dest, *dirs], self.download_event.emit, cs2_dir=cs2, only=only)
        self.lib_dl_btn.setText(tr("Stop download"))
        if only is None:
            self._set_download_status("Signing in to Steam..." if session is not None else "Asking the running Steam...")
        threading.Thread(target=self._dl_job.run, daemon=True).start()

    def _finish_download_job(self):
        self._dl_job = None
        self.lib_dl_btn.setEnabled(True)
        self.lib_dl_btn.setText(tr("Download all"))
        for name in list(self._dl_rows):
            if self._dl_rows[name].get("state") != "gone":
                self._set_row_download(name, None)

    def _set_row_download(self, name: str, state: dict | None):
        """Состояние скачивания в серой строке демки: очередь, проценты, распаковка, ошибка; None - снова кнопка."""
        if state is None:
            self._dl_rows.pop(name, None)
        else:
            self._dl_rows[name] = state
        item = self._lib_items.get(os.path.normcase(REMOTE_PREFIX + name))
        if item is not None:
            s = dict(item.data(SUMMARY_ROLE) or {})
            s["dl"] = state
            item.setData(SUMMARY_ROLE, s)

    def _download_one(self, s: dict):
        info = self._remote.get(str(s.get("file_name", "")))
        if info is None:
            return
        if self._dl_job is not None:
            if not self._dl_job.enqueue(info):
                self._set_download_status("Finishing the current download, click again in a moment.", "#e5a95c")
            return
        self._start_download_job(None, only=[info])

    def _on_remote_listed(self, replays: list):
        """Новый список дописывается к сохранённому: запущенный Steam знает только 8 последних матчей."""
        self._remote = {r.file_name: r for r in load_remote_replays()}
        for d in replays:
            try:
                r = ReplayInfo.from_dict(d)
            except (KeyError, ValueError, TypeError):
                continue
            self._remote[r.file_name] = r
        self._start_library_scan()

    def _refresh_remote_list(self, manual: bool = False):
        """Список матчей аккаунта для серых строк нескачанных демок: со входом по QR вся история с сайта Steam.

        Без входа - 8 последних матчей у запущенного Steam, и только при закрытой CS2: Valve отдаёт список
        одному клиенту CS2 за раз. manual: кнопка Refresh, тогда причина отказа и ход чтения видны в статусе.
        """
        if self._dl_job is not None or self._remote_lister is not None:
            return
        session: SteamSession | None = SteamSession()
        cs2 = find_cs2_dir()
        if not session.has_login:
            if cs2 is None or _is_cs2_running():
                if manual:
                    self._set_download_status(
                        "CS2 not found." if cs2 is None
                        else "Close CS2 and press Refresh: Valve gives the match list to one CS2 client at a time. "
                        "Sign in with Download all to see new matches while CS2 is open.",
                        "#e5a95c",
                    )
                return
            session = None
        dirs = [Path(d) for d in self.cfg.get("demo_dirs", [])]
        self._remote_manual = manual
        self._remote_lister = ReplayDownloadJob(session, APP_DIR, dirs, self.remote_event.emit, cs2_dir=cs2, list_only=True)
        threading.Thread(target=self._remote_lister.run, daemon=True).start()

    def _on_remote_event(self, ev: dict):
        phase = ev.get("phase")
        quiet = self._dl_job is not None
        if phase == "listing" and self._remote_manual and not quiet:
            self._set_download_status(str(ev.get("message", "")))
        elif phase == "listed":
            self._on_remote_listed(ev.get("replays") or [])
        if phase not in ("finished", "error", "auth", "stopped"):
            return
        self._remote_lister = None
        if not quiet:
            if phase == "error":
                self._set_download_status(f"Could not read the match list: {ev.get('message', '')}", "#e5a95c")
            elif phase == "auth":
                self._set_download_status("Steam sign-in expired: press Download all to sign in again.", "#e5a95c")
            elif self._remote_manual:
                self._set_download_status("")
        if self._watch_after_list:
            self._watch_after_list = False
            self._on_watch_clicked()
        if self._download_after_list:
            self._download_after_list = False
            self._on_download_all()

    def _on_download_event(self, ev: dict):
        if self._dl_job is None:
            return
        phase = ev.get("phase")
        st = self._dl_state
        name = str(ev.get("name", ""))
        if phase in ("listing", "retry"):
            self._set_download_status(str(ev.get("message", "")), "#e5a95c" if phase == "retry" else "#7c8490")
        elif phase == "listed":
            self._on_remote_listed(ev.get("replays") or [])
        elif phase == "queued":
            st["total"] = int(ev.get("total", 0))
            for queued in ev.get("names") or []:
                self._set_row_download(str(queued), {"state": "queued"})
            if ev.get("already"):
                self._set_download_status(f"New demos: {st['total']}, already on this PC: {ev['already']}")
        elif phase == "file":
            self._set_row_download(name, {"state": "downloading", "pct": 0.0, "text": "starting..."})
        elif phase == "bytes":
            self._set_download_status(f"Done {st['done']} of {st['total']}, {float(ev.get('speed', 0)) / 1e6:.1f} MB/s")
            have, size = int(ev.get("file_done", 0)), int(ev.get("file_total", 0))
            self._set_row_download(name, {
                "state": "downloading",
                "pct": have / size if size else 0.0,
                "text": f"{100 * have / size:.0f}%  {have / 1e6:.0f} / {size / 1e6:.0f} MB" if size else f"{have / 1e6:.0f} MB",
            })
        elif phase == "file_wait":
            prev = self._dl_rows.get(name) or {}
            self._set_row_download(name, {"state": "waiting", "pct": prev.get("pct", 0.0), "text": str(ev.get("message", ""))})
        elif phase == "unpack":
            self._set_row_download(name, {"state": "unpacking", "pct": 1.0, "text": "unpacking..."})
        elif phase == "file_end":
            gone = ev.get("outcome") == "gone"
            self._set_row_download(name, {"state": "gone" if gone else "failed", "text": "deleted by Valve" if gone else "failed"})
        elif phase == "file_done":
            self._set_row_download(name, None)
            st["done"] = int(ev.get("done", st["done"] + 1))
            self._start_library_scan()
        elif phase == "finished":
            parts = [tr(f"Downloaded {ev.get('downloaded', 0)}"), tr(f"already on this PC {ev.get('already', 0)}")]
            if ev.get("gone"):
                parts.append(tr(f"deleted by Valve {ev['gone']}"))
            if ev.get("failed"):
                parts.append(tr(f"failed {ev['failed']}"))
            failures = ev.get("failures") or []
            self._set_download_status(
                ", ".join(parts) + ("\n" + "\n".join(failures) if failures else ""),
                "#e06062" if failures else "#66d49e",
            )
            self._finish_download_job()
        elif phase == "stopped":
            self._set_download_status(f"Stopped. Downloaded {ev.get('downloaded', 0)}; unfinished files resume next time.")
            self._finish_download_job()
        elif phase == "auth":
            job = self._dl_job
            self._finish_download_job()
            if job is None:
                return
            job.session.forget()
            self._set_download_status("Steam sign-in expired, please sign in again.", "#e5a95c")
            self._sign_in_and_download(job.session)
        elif phase == "error":
            self._set_download_status(f"Download stopped: {ev.get('message', '')}", "#e06062")
            if self._dl_job is not None:
                self._dl_job.stop()
            self._finish_download_job()

    def _set_status(self, text: str, color: str = "#7c8490"):
        pair = (text, color)
        if self._last_status_pair == pair:
            return
        self._last_status_pair = pair
        self.status_lbl.setStyleSheet(f"color: {color}; font-size: 11px;")
        self.status_lbl.setText(tr(text))

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for u in event.mimeData().urls():
                if u.toLocalFile().lower().endswith((".dem", ".zst", ".zip")):
                    self.drop_banner.set_drag_active(True)
                    event.acceptProposedAction()
                    return

    def dragLeaveEvent(self, event):
        self.drop_banner.set_drag_active(False)

    def dropEvent(self, event):
        self.drop_banner.set_drag_active(False)
        for u in event.mimeData().urls():
            p = Path(u.toLocalFile())
            if p.exists() and p.name.lower().endswith((".dem", ".zst", ".zip")):
                self.load_demo(p)
                break

    def _pick_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, tr("Open Demo"), str(APP_DIR), tr("CS2 Demo (*.dem *.dem.zst *.zip)")
        )
        if path:
            self.load_demo(Path(path))

    def load_demo(self, dem_input: Path, auto_watch: bool = False):
        """Разбирает демку в фоне; с auto_watch сразу запускает просмотр (демка открыта из проводника)."""
        self._load_gen += 1
        gen = self._load_gen
        self._auto_watch_gen = gen if auto_watch else None
        self._open_next = False
        self._selected_demo = self._loaded_src = dem_input
        self._ready_assets = None
        self._ready_raw_dem = None
        self.drop_banner.set_parsing(dem_input.name, 0)
        self.drop_banner.set_opens_after(auto_watch)
        self._sync_watch_button()
        self._set_status(self.drop_banner.progress_text())

        max_pct = [0]

        def on_prog(pct: int):
            if pct > max_pct[0]:
                max_pct[0] = pct
                self.parse_progress.emit(gen, pct)

        def worker():
            try:
                raw_dem = resolve_demo_file(dem_input, progress_cb=on_prog)
                data, _ = parse_demo(raw_dem, progress_cb=on_prog, async_cache=True)
                self.demo_parsed.emit(gen, data, str(raw_dem))
            except Exception as e:
                self.parse_error.emit(gen, str(e))

        threading.Thread(target=worker, daemon=True).start()

    def _on_parse_progress(self, gen: int, pct: int):
        if gen != self._load_gen:
            return
        self.drop_banner.set_progress(pct)
        self._set_status(self.drop_banner.progress_text())

    def _on_parse_error(self, gen: int, err: str):
        if gen != self._load_gen:
            return
        self._ready_assets = None
        self._ready_raw_dem = self._loaded_src = None
        self.drop_banner.set_state(f"Error: {err}", "", None)
        self._set_status("Parse failed", "#d87070")
        self._sync_watch_button()

    def _on_demo_ready(self, gen: int, parsed_data: object, raw_dem_str: str):
        if gen != self._load_gen:
            return
        try:
            data, pixmap, lower_pixmap = load_overlay_assets(parsed_data)
        except Exception as e:
            self._on_parse_error(gen, str(e))
            return

        self._ready_assets = (data, pixmap, lower_pixmap)
        self._ready_raw_dem = Path(raw_dem_str)

        map_name = data["overview"].get("map_name", "?")
        bg_path = MAPS_DIR / f"{map_name}_bg.jpg"
        mi = data.get("match_info")
        match_line = ""
        if isinstance(mi, dict) and "team1" in mi and "team2" in mi:
            match_line = f"{mi['team1']}  {mi['score1']} : {mi['score2']}  {mi['team2']}"

        self.drop_banner.set_state(
            data["demo"],
            map_name,
            bg_path if bg_path.exists() else None,
            match_line=match_line,
        )
        if gen == self._auto_watch_gen:
            self._auto_watch_gen = None
            self._on_watch_clicked()
        elif not self._busy_text():
            self._set_status("Ready: click Watch to launch CS2")
        self._sync_watch_button()

    def _on_watch_clicked(self):
        """Открывает разобранную демку. Пока открывается другая, эта ждёт: команда игре посреди загрузки испортила бы обе."""
        if self._ready_assets is None or self._ready_raw_dem is None:
            return
        if self._remote_lister is not None and self._remote_lister.session is None:
            self._watch_after_list = True
            self._set_status("Steam is sending the match list, CS2 starts right after...")
        elif self._opening is not None and not self._opening.stalled:
            self._open_next = self._ready_raw_dem != self._opening.demo
        elif self._leave_since is None or not _is_cs2_running():
            self._start_opening()
        self._sync_watch_button()

    def _start_opening(self):
        cs2_dir = find_cs2_dir()
        if cs2_dir is None:
            self._set_status("CS2 installation not found", "#e5a95c")
            return

        ensure_gsi_installed(cs2_dir)

        if is_netcon_alive():
            if self._menu_since is None:
                self.netcon.send_cmd("disconnect")
            self._opening = None
            self._leave_since = self._leave_ts = time.perf_counter()
            self._watch_state = "launching"
            self._set_status("Switching demo...")
        elif _is_cs2_running():
            self._set_status(
                f"CS2 is already running without {APP_NAME}. Close CS2 first, then click Watch.",
                "#e5a95c",
            )
        else:
            rel_demo = self._stage_ready_demo(cs2_dir)
            args = ["-applaunch", "730", "-netconport", str(NETCON_PORT)]
            if self.chk_insecure.isChecked():
                args.append("-insecure")
            extra = self.args_edit.text().strip()
            if extra:
                args.extend(extra.split())
            args.extend(["+cl_demo_predict", "1", "+playdemo", rel_demo])

            steam_exe = find_steam_exe()
            if steam_exe is not None:
                subprocess.Popen([str(steam_exe), *args])
            else:
                cs2_exe = cs2_dir / "game" / "bin" / "win64" / "cs2.exe"
                subprocess.Popen([str(cs2_exe), "-steam", *args[2:]])
            with self.sync_state.lock:
                self.sync_state.gsi_connected = False
            self._leave_since = None
            self._opening = _Opening(self._ready_raw_dem, time.perf_counter(), "steam", self._demo_moves())
            self._cs2_played = False
            self._watch_state = "launching"
            self._set_status("Launching CS2...")

    def _stage_ready_demo(self, cs2_dir: Path) -> str:
        """Кладёт выбранную демку в папку CS2 и отдаёт её разбор HUD."""
        data, pixmap, lower_pixmap = self._ready_assets
        if self.overlay is None:
            self.overlay = TruePovOverlay(data, pixmap, lower_pixmap, self.sync_state, self.netcon)
        else:
            self.overlay.reload_demo(data, pixmap, lower_pixmap)
        self.calib_btn.setEnabled(True)
        return stage_demo_for_cs2(self._ready_raw_dem, cs2_dir)

    def _play_from_menu(self):
        cs2_dir = find_cs2_dir()
        if cs2_dir is None:
            self._stop_opening("connected", "CS2 installation not found", "#e5a95c")
            return
        rel_demo = self._stage_ready_demo(cs2_dir)
        radar_on = bool(self.overlay.cfg.get("radar_enabled", True))
        radar_cvar = "cl_drawhud_force_radar -1" if radar_on else "cl_drawhud_force_radar 0"
        xray = 1 if self.overlay.cfg.get("xray", False) else 0
        if not self.netcon.send_cmd(
            f"cl_demo_predict 1; playdemo {rel_demo}; {radar_cvar}; spec_show_xray {xray}; cl_spec_show_bindings 0"
        ):
            self._stop_opening("idle", "CS2 Closed")
            return
        if radar_on:
            self.netcon.mark_radar_hidden()
        self._leave_since = None
        self._opening = _Opening(self._ready_raw_dem, time.perf_counter(), "menu", self._demo_moves())

    def _stop_opening(self, watch_state: str, status: str = "", color: str = "#7c8490"):
        self._opening = self._leave_since = None
        self._watch_state = watch_state
        if status and not self.drop_banner._parsing:
            self._set_status(status, color)

    def _open_from_menu(self, now: float, gsi_ok: bool, netcon_ok: bool):
        """Открывает демку в запущенной CS2, и только из меню: загруженная поверх другой, она остаётся без раундов и убийств на таймлайне.

        Меню должно продержаться: только что запущенная CS2 сама открывает демку из команды запуска через пару секунд после него.
        """
        settle = MENU_SETTLE_SEC if self._cs2_played else MENU_FIRST_SEC
        settled = self._menu_since is not None and now - self._menu_since >= settle
        waited = now - self._leave_since
        if not _is_cs2_running():
            self._stop_opening("idle", "CS2 Closed")
        elif self._ready_assets is None:
            self._stop_opening("connected")
        elif waited > LEAVE_LIMIT_SEC:
            self._stop_opening("connected", "The demo did not open in CS2. Click Watch to try again.", "#e5a95c")
        elif netcon_ok and (settled or not gsi_ok and waited > GSI_SILENT_SEC):
            self._play_from_menu()
        elif self._menu_since is None and now - self._leave_ts > LEAVE_RETRY_SEC:
            self.netcon.send_cmd("disconnect")
            self._leave_ts = now

    def _demo_moves(self) -> int:
        return self.sync_state.gsi_pos_seq + self.sync_state.gsi_timer_seq

    def _follow_opening(self, now: float, activity: str):
        """Ведёт демку до первых кадров: пока она открывается, в строке состояния видно, что происходит и что нажимать ничего не нужно."""
        opening, step_was = self._opening, self._opening.step
        end = opening.follow(now, _is_cs2_running(), activity, self._demo_moves())
        if opening.step == "map" != step_was:
            self._sync_radar()
        if end == "closed":
            self._stop_opening("idle", "CS2 Closed")
        elif end == "failed":
            self._stop_opening("connected", "The demo did not open in CS2. Click Watch to try again.", "#e5a95c")
        elif end == "shown":
            self._opening = None
        elif self.drop_banner._parsing:
            return
        elif opening.stalled:
            self._set_status("CS2 has not started yet. Check Steam, then click Watch again.", "#e5a95c")
        elif opening.step == "steam":
            self._set_status(f"Steam is preparing CS2, {int(now - opening.since)} s. The demo will open by itself")
        elif opening.step == "start":
            self._set_status(f"CS2 is starting, {int(now - opening.since)} s. The demo will open by itself")
        else:
            self._set_status("CS2 is loading the demo...")
        if end or opening.stalled:
            queued, self._open_next = self._open_next and end != "closed", False
            if queued:
                self._on_watch_clicked()

    def _sync_radar(self):
        radar_on = True if self.overlay is None else bool(self.overlay.cfg.get("radar_enabled", True))
        self.netcon.sync_radar_cvar(radar_on, in_menu=False)

    def _poll_cs2_status(self):
        now = time.perf_counter()
        with self.sync_state.lock:
            gsi_ok = self.sync_state.gsi_connected and (now - self.sync_state.gsi_last_ts < 5.0)
            netcon_ok = self.sync_state.netcon_connected
            activity = self.sync_state.activity if gsi_ok else ""
        if activity != "menu":
            self._menu_since = None
        elif self._menu_since is None:
            self._menu_since = now
        self._cs2_played = self._cs2_played or activity not in ("", "menu")
        if self._opening is not None:
            self._follow_opening(now, activity)
        if self._leave_since is not None:
            if self.drop_banner._parsing:
                self._leave_since = now
            else:
                self._open_from_menu(now, gsi_ok, netcon_ok)
        elif self._opening is None and self._watch_state != "idle" and not self.drop_banner._parsing:
            self._follow_cs2(gsi_ok, netcon_ok, activity)
        if self.overlay is not None:
            self.overlay.demo_loading = self._opening is not None
        self._sync_watch_button()

    def _follow_cs2(self, gsi_ok: bool, netcon_ok: bool, activity: str):
        if gsi_ok and activity != "menu":
            if self._watch_state != "watching":
                self._sync_radar()
            self._watch_state = "watching"
            self._set_status("Watching demo...")
        elif netcon_ok or gsi_ok:
            if self._watch_state == "watching" and activity == "menu":
                self.netcon.restore_radar()
                self.netcon.restore_voice()
            if self._watch_state == "launching" or (self._watch_state == "watching" and activity == "menu"):
                self._watch_state = "connected"
                self._set_status("CS2 Connected")
        elif self._watch_state in ("connected", "watching") and not _is_cs2_running():
            self._watch_state = "idle"
            self._set_status("CS2 Closed")

    def _toggle_overlay_calib(self):
        if self.overlay:
            self.overlay._toggle_calib_mode()

    def _on_remote_control(self, payload: dict):
        action = payload.get("action")
        if action == "load" and payload.get("demo"):
            p = Path(payload["demo"])
            if p.exists():
                self._open_demo(p)
                self.showNormal()
                self.raise_()
                self.activateWindow()
        elif action == "focus":
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def _start_update_check(self):
        current = self._app_version

        def worker():
            latest = _fetch_latest_release_tag(current)
            if latest and not self._closing and _is_newer_version(current, latest):
                self.update_available.emit(latest)

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_available(self, latest_tag: str):
        if self._closing:
            return
        self.update_lbl.setText(tr(f"Update available: {latest_tag}"))
        self.update_banner.setVisible(True)
        self.resize(self.width(), max(self.height(), self.sizeHint().height()))

    def _dismiss_update_banner(self):
        self.update_banner.setVisible(False)
        QTimer.singleShot(0, lambda: self.resize(self.width(), self.sizeHint().height()))

    def closeEvent(self, event):
        self._closing = True
        if self._dl_job is not None:
            self._dl_job.stop()
        self._avatar_q.put(None)
        self._status_timer.stop()
        if self.overlay is not None and self.overlay.showimpacts_on:
            self.netcon.send_cmd("sv_showimpacts 0")
        self.netcon.stop_and_restore()
        if self.gsi_server is not None:
            threading.Thread(target=self.gsi_server.shutdown, daemon=True).start()
        if self.overlay is not None:
            self.overlay.quit_overlay()
        QApplication.quit()
        super().closeEvent(event)


def _forward_to_running_instance(init_demo: Path | None) -> bool:
    payload = {"action": "load", "demo": str(init_demo.resolve())} if init_demo else {"action": "focus"}
    req = urllib.request.Request(
        f"http://127.0.0.1:{GSI_PORT}/control",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=0.6) as resp:
            return resp.status == 200
    except Exception:
        return False


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--gc-matchlist":
        sys.exit(gc_matchlist_main(sys.argv[2:]))
    init_demo = Path(sys.argv[1]) if len(sys.argv) > 1 and Path(sys.argv[1]).exists() else None
    if _forward_to_running_instance(init_demo):
        return
    _set_windows_app_id()
    app = QApplication(sys.argv)
    app_icon = _load_app_icon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)
    app.setStyle(_FastTooltipStyle(app.style()))
    set_language(_saved_language())
    win = LauncherWindow(init_demo)
    win.show()
    sys.exit(app.exec())


def _saved_language() -> str:
    try:
        return str(json.loads(LAUNCHER_CFG_PATH.read_text(encoding="utf-8")).get("language", ""))
    except (OSError, ValueError, AttributeError):
        return ""


if __name__ == "__main__":
    main()
