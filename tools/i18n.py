"""Перевод интерфейса: строки в коде на английском, русский текст берётся из словаря tools/i18n_ru.py.

Строки с числами и именами переводятся по шаблонам с {}: ключ "Done {} of {}" подходит к "Done 3 of 7",
а подставленные куски переводятся тем же словарём. Язык выбирается при запуске, смена требует перезапуска.
"""

from __future__ import annotations

import re
from functools import lru_cache

from PySide6.QtCore import QLocale, Qt
from PySide6.QtWidgets import QAbstractButton, QComboBox, QGroupBox, QLabel, QLineEdit, QWidget

from tools.i18n_ru import RU

LANGUAGES = {"en": "English", "ru": "Русский"}


class _Language:
    code = "en"


LANG = _Language()
_TEMPLATES = sorted(
    (
        (re.compile("".join("(.+?)" if part == "{}" else re.escape(part) for part in re.split(r"(\{\})", key)), re.S), value)
        for key, value in RU.items()
        if "{}" in key
    ),
    key=lambda item: -len(item[0].pattern),
)


def system_language() -> str:
    lang = QLocale.system().language()
    return "ru" if lang in (QLocale.Language.Russian, QLocale.Language.Ukrainian, QLocale.Language.Belarusian) else "en"


def set_language(code: str | None):
    """code из настроек лаунчера; пусто или неизвестно - язык системы."""
    LANG.code = code if code in LANGUAGES else system_language()
    _translate.cache_clear()


def tr(text: str) -> str:
    if LANG.code == "en" or not text:
        return text
    return _translate(text)


@lru_cache(maxsize=4096)
def _translate(text: str) -> str:
    exact = RU.get(text)
    if exact is not None:
        return exact
    for pattern, target in _TEMPLATES:
        m = pattern.fullmatch(text)
        if m:
            return target.format(*(_translate(g) for g in m.groups()))
    return text


def localize_tree(root: QWidget):
    """Переводит надписи готового окна: тексты, подсказки, заголовки и пункты списков.

    Ники, пути и прочие данные не меняются: переводятся только строки, которые есть в словаре.
    """
    if LANG.code == "en":
        return
    for w in (root, *root.findChildren(QWidget)):
        if w.toolTip():
            w.setToolTip(tr(w.toolTip()))
        if w.isWindow() and w.windowTitle():
            w.setWindowTitle(tr(w.windowTitle()))
        if isinstance(w, (QAbstractButton, QLabel)) and w.text():
            w.setText(tr(w.text()))
        elif isinstance(w, QLineEdit) and w.placeholderText():
            w.setPlaceholderText(tr(w.placeholderText()))
        elif isinstance(w, QComboBox):
            for i in range(w.count()):
                w.setItemText(i, tr(w.itemText(i)))
                tip = w.itemData(i, Qt.ToolTipRole)
                if isinstance(tip, str) and tip:
                    w.setItemData(i, tr(tip), Qt.ToolTipRole)
        elif isinstance(w, QGroupBox) and w.title():
            w.setTitle(tr(w.title()))
