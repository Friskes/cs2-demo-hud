"""Прицел на 100% только на время просмотра демок через приложение.

CS2 сохраняет настройки прицела в свой конфиг и в облако Steam, поэтому временные значения держатся только пока
идёт демка: при выходе в меню и при закрытии приложения исходные возвращаются через консоль, и игра сохраняет уже их.
Если CS2 закрыли прямо из демки, исходные вписываются в её конфиги после выхода; облако может вернуть временные
значения игрока, поэтому настройки, которые важно держать, лучше продублировать в autoexec.cfg.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

from tools.extract_poc_data import CACHE_DIR, find_steam_dir

STATE_PATH = CACHE_DIR / "crosshair_session.json"
CONVAR_FILES = ("cs2_user_convars_0_slot0.vcfg", "cs2_machine_convars.vcfg")
SOLID_CVARS = {"cl_show_observer_crosshair": "0", "cl_crosshaircolor_a": "255"}
OUTLINE_SWITCH = "cl_crosshair_drawoutline"
OUTLINE_ALPHA = "cl_crosshairoutline_a"
QUERY_CVARS = (*SOLID_CVARS, OUTLINE_ALPHA, OUTLINE_SWITCH)
CS2_EXIT_WAIT_SEC = 120.0
_CONVAR_RE = re.compile(r'^\s*"([^"]+)"\s+"([^"]*)"', re.M)


def parse_console_values(text: str, names) -> dict[str, str]:
    """Значения переменных из ответа консоли CS2 на их имена ("name = value", бывает и с кавычками или двоеточием)."""
    found = {}
    for name in names:
        m = re.search(rf'(?:^|[\s"]){re.escape(name)}"?\s*[=:]\s*"?([^\s",]+)', text, re.M)
        if m:
            found[name] = m.group(1)
    return found


def find_convar_files() -> list[Path]:
    """Конфиги CS2 (настройки игрока и машины) из папки с самым свежим изменением: аккаунтов Steam бывает несколько."""
    steam = find_steam_dir()
    if steam is None:
        return []
    found = list((steam / "userdata").glob(f"*/730/local/cfg/{CONVAR_FILES[0]}"))
    if not found:
        return []
    cfg_dir = max(found, key=lambda p: p.stat().st_mtime).parent
    return [cfg_dir / name for name in CONVAR_FILES if (cfg_dir / name).exists()]


def read_convars(path: Path) -> dict[str, str]:
    try:
        return dict(_CONVAR_RE.findall(path.read_text(encoding="utf-8", errors="replace")))
    except OSError:
        return {}


def is_cs2_running() -> bool:
    """Вывод tasklist сверяется байтами: в его кодировке бывают символы, которых нет в кодировке Python по умолчанию."""
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq cs2.exe", "/NH"],
            capture_output=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return True
    return b"cs2.exe" in out.lower()


class CrosshairSession:
    """Временные значения прицела на сеанс CS2 и возврат исходных; запись о них переживает падение приложения.

    Меняются только те значения, что отличаются от нужных: свой прицел вместо прицела наблюдаемого игрока
    (иначе в своих демках виден код прицела с нулевой прозрачностью), непрозрачность 255 и у обводки, если она включена.
    """

    def __init__(self, state_path: Path = STATE_PATH):
        self.state_path = state_path
        self._lock = threading.Lock()
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
            self._files: dict[str, str] = dict(state["files"])
            self._original: dict[str, str] = dict(state["original"])
            self._solid: dict[str, str] = dict(state["solid"])
        except (OSError, ValueError, KeyError, TypeError):
            self._files, self._original, self._solid = {}, {}, {}

    @property
    def active(self) -> bool:
        return bool(self._original)

    def apply_command(self, live: dict[str, str] | None = None) -> str:
        """Команда консоли для временных значений; исходные берутся один раз и хранятся до возврата.

        live - значения, прочитанные из запущенной игры (в них уже учтён autoexec); чего там нет, берётся из конфигов.
        """
        with self._lock:
            if not self._original:
                current: dict[str, tuple[str, Path]] = {}
                for path in reversed(find_convar_files()):
                    current.update({k: (v, path) for k, v in read_convars(path).items()})
                for name, value in (live or {}).items():
                    current[name] = (value, current[name][1] if name in current else Path())
                solid = dict(SOLID_CVARS)
                if current.get(OUTLINE_SWITCH, ("0", None))[0] not in ("0", "false"):
                    solid[OUTLINE_ALPHA] = "255"
                changed = [k for k in solid if k in current and current[k][0] != solid[k]]
                if not changed:
                    return ""
                self._original = {k: current[k][0] for k in changed}
                self._files = {k: str(current[k][1]) for k in changed}
                self._solid = {k: solid[k] for k in changed}
                self._save()
            return "; ".join(f"{k} {v}" for k, v in self._solid.items())

    def restore_command(self) -> str:
        with self._lock:
            return "; ".join(f"{k} {v}" for k, v in self._original.items())

    def mark_restored(self):
        with self._lock:
            self._files, self._original, self._solid = {}, {}, {}
            try:
                self.state_path.unlink()
            except OSError:
                pass

    def restore_config_file(self) -> bool:
        """Вписывает исходные значения прямо в конфиги закрытой CS2; True, если возвращать больше нечего."""
        with self._lock:
            if not self._original:
                return True
            by_file: dict[str, dict[str, str]] = {}
            for name, value in self._original.items():
                by_file.setdefault(self._files.get(name, ""), {})[name] = value
        for file_name, values in by_file.items():
            if file_name in ("", "."):
                continue
            cfg = Path(file_name)
            try:
                text = cfg.read_text(encoding="utf-8")
            except OSError:
                return False
            for name, value in values.items():
                text = re.sub(rf'("{re.escape(name)}"\s+")([^"]*)(")', lambda m, v=value: m.group(1) + v + m.group(3), text)
            tmp = cfg.with_name(cfg.name + ".truepov.tmp")
            try:
                tmp.write_text(text, encoding="utf-8")
                os.replace(tmp, cfg)
            except OSError:
                return False
        self.mark_restored()
        return True

    def restore_after_exit(self):
        """В фоне ждёт, пока CS2 закроется и допишет свой конфиг, и возвращает в нём исходные значения."""

        def worker():
            deadline = time.monotonic() + CS2_EXIT_WAIT_SEC
            while time.monotonic() < deadline and self.active:
                if not is_cs2_running():
                    time.sleep(1.0)
                    self.restore_config_file()
                    return
                time.sleep(1.0)

        threading.Thread(target=worker, daemon=True).start()

    def _save(self):
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"files": self._files, "original": self._original, "solid": self._solid}), encoding="utf-8"
        )
        os.replace(tmp, self.state_path)
