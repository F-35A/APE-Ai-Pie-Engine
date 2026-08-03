"""Localization: translated strings for the editor and engine messages.

Design
------
Strings are looked up by **key**, not by English source text
(`"menu.file"`, not `"File"`). Source-text keys look convenient but break
the moment English wording is tweaked, silently orphaning every
translation. Keys also make it obvious in code where a string is a UI
label versus incidental text.

A missing key returns the key itself rather than an empty string. A UI
showing `menu.file` is ugly but usable and instantly diagnosable; a UI
showing blank buttons is neither. Missing keys are logged once each, so a
translator gets a list of what still needs doing without the console being
flooded every frame.

Locales live in `locales/*.json` -- plain JSON, editable by a translator
with no Python knowledge, and matching the format choice made everywhere
else in the engine.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Callable, Optional

logger = logging.getLogger("ape.localization")

LOCALES_DIRECTORY = Path(__file__).parent / "locales"

#: Used when a requested locale has no file, and as the source of fallback
#: strings for keys a translation has not covered yet.
DEFAULT_LOCALE = "en-US"


class Localizer:
    """Loads locale files and translates keys.

    Args:
        locale: Locale code such as "en-US" or "ko-KR".
        locales_directory: Where to look for `<locale>.json`.
    """

    def __init__(
        self,
        locale: str = DEFAULT_LOCALE,
        locales_directory: Path | str | None = None,
    ) -> None:
        self.locales_directory = Path(locales_directory or LOCALES_DIRECTORY)
        self._strings: dict[str, str] = {}
        self._fallback: dict[str, str] = {}
        self._missing_keys: set[str] = set()
        self._listeners: list[Callable[[str], None]] = []
        self.locale = DEFAULT_LOCALE

        self._fallback = self._load_file(DEFAULT_LOCALE)
        self.set_locale(locale)

    # --- Loading -------------------------------------------------------------

    def _load_file(self, locale: str) -> dict[str, str]:
        path = self.locales_directory / f"{locale}.json"
        if not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            logger.warning("Invalid locale file %s: %s", path.name, exc)
            return {}
        return {str(key): str(value) for key, value in data.items()}

    def available_locales(self) -> list[str]:
        """Every locale with a file present, sorted."""
        if not self.locales_directory.is_dir():
            return [DEFAULT_LOCALE]
        found = sorted(path.stem for path in self.locales_directory.glob("*.json"))
        return found or [DEFAULT_LOCALE]

    def set_locale(self, locale: str) -> bool:
        """Switch language. Returns False if the locale has no file.

        Falling back rather than raising means a `project.ape` naming a
        locale this build does not ship still opens, in English.
        """
        strings = self._load_file(locale)
        if not strings and locale != DEFAULT_LOCALE:
            logger.warning("No locale file for '%s', using %s", locale, DEFAULT_LOCALE)
            self.locale = DEFAULT_LOCALE
            self._strings = dict(self._fallback)
            self._notify()
            return False

        self.locale = locale
        self._strings = strings
        self._missing_keys.clear()
        self._notify()
        return True

    # --- Translation ---------------------------------------------------------

    def translate(self, key: str, **params: Any) -> str:
        """Translate a key, substituting any `{named}` placeholders.

        Lookup order is current locale, then English, then the key itself.
        The English step matters during translation work: a half-finished
        Korean file shows Korean where it exists and English elsewhere,
        instead of a mix of Korean and raw keys.
        """
        text = self._strings.get(key)
        if text is None:
            text = self._fallback.get(key)
        if text is None:
            if key not in self._missing_keys:
                self._missing_keys.add(key)
                logger.debug("Missing translation for '%s' (%s)", key, self.locale)
            text = key

        if not params:
            return text
        try:
            return text.format(**params)
        except (KeyError, IndexError):
            # A translator typo'd a placeholder; showing the unformatted
            # string beats crashing the UI that was about to display it.
            logger.warning("Bad placeholder in '%s' for locale %s", key, self.locale)
            return text

    #: Short alias, since this is called constantly in UI code.
    def __call__(self, key: str, **params: Any) -> str:
        return self.translate(key, **params)

    @property
    def missing_keys(self) -> list[str]:
        """Keys requested but not found, for translators to fill in."""
        return sorted(self._missing_keys)

    # --- Change notification -------------------------------------------------

    def on_change(self, callback: Callable[[str], None]) -> None:
        """Register a callback fired whenever the locale changes.

        The editor uses this to relabel its menus and panels live, so
        switching language does not require a restart.
        """
        self._listeners.append(callback)

    def _notify(self) -> None:
        for callback in list(self._listeners):
            callback(self.locale)

    def __repr__(self) -> str:
        return f"<Localizer '{self.locale}' ({len(self._strings)} strings)>"


#: The shared instance the editor and engine use. Rebound by Application
#: from `project.ape`'s `language` setting.
_current = Localizer()


def current() -> Localizer:
    """The active Localizer."""
    return _current


def set_locale(locale: str) -> bool:
    """Switch the active locale."""
    return _current.set_locale(locale)


def tr(key: str, **params: Any) -> str:
    """Translate a key using the active Localizer.

    The short name is deliberate: this appears in nearly every UI line, and
    a long name would make layout code harder to read than the strings it
    is wrapping.
    """
    return _current.translate(key, **params)
