import json

import pytest

from engine.localization.localizer import DEFAULT_LOCALE, Localizer


@pytest.fixture
def locales(tmp_path):
    directory = tmp_path / "locales"
    directory.mkdir()
    (directory / "en-US.json").write_text(
        json.dumps({"menu.file": "File", "greet": "Hello {name}", "only_en": "English"}),
        encoding="utf-8",
    )
    (directory / "ko-KR.json").write_text(
        json.dumps({"menu.file": "파일", "greet": "안녕하세요 {name}"}),
        encoding="utf-8",
    )
    return directory


def test_translates_in_selected_locale(locales) -> None:
    assert Localizer("ko-KR", locales).translate("menu.file") == "파일"
    assert Localizer("en-US", locales).translate("menu.file") == "File"


def test_placeholders_are_substituted(locales) -> None:
    assert Localizer("ko-KR", locales).translate("greet", name="철수") == "안녕하세요 철수"


def test_untranslated_key_falls_back_to_english(locales) -> None:
    """A half-finished translation shows English, not raw keys."""
    assert Localizer("ko-KR", locales).translate("only_en") == "English"


def test_missing_key_returns_the_key(locales) -> None:
    """Never blank: a visible key is diagnosable, an empty label is not."""
    localizer = Localizer("en-US", locales)
    assert localizer.translate("nope.missing") == "nope.missing"
    assert "nope.missing" in localizer.missing_keys


def test_bad_placeholder_does_not_crash(tmp_path) -> None:
    """A translator typo must not take down the UI being drawn."""
    directory = tmp_path / "locales"
    directory.mkdir()
    (directory / "en-US.json").write_text(
        json.dumps({"greet": "Hello {wrong_name}"}), encoding="utf-8"
    )
    result = Localizer("en-US", directory).translate("greet", name="X")
    assert "Hello" in result


def test_unknown_locale_falls_back(locales) -> None:
    localizer = Localizer("fr-FR", locales)
    assert localizer.locale == DEFAULT_LOCALE
    assert localizer.translate("menu.file") == "File"


def test_invalid_json_does_not_crash(tmp_path) -> None:
    directory = tmp_path / "locales"
    directory.mkdir()
    (directory / "en-US.json").write_text("{broken", encoding="utf-8")
    assert Localizer("en-US", directory).translate("anything") == "anything"


def test_available_locales(locales) -> None:
    assert Localizer("en-US", locales).available_locales() == ["en-US", "ko-KR"]


def test_switching_locale_notifies_listeners(locales) -> None:
    """The editor relabels live on this signal instead of requiring a restart."""
    localizer = Localizer("en-US", locales)
    seen = []
    localizer.on_change(seen.append)

    localizer.set_locale("ko-KR")

    assert seen == ["ko-KR"]


def test_callable_shorthand(locales) -> None:
    localizer = Localizer("ko-KR", locales)
    assert localizer("menu.file") == "파일"


def test_shipped_locales_cover_the_same_keys() -> None:
    """Korean and English must not drift apart as the UI grows."""
    from engine.localization.localizer import LOCALES_DIRECTORY

    english = json.loads((LOCALES_DIRECTORY / "en-US.json").read_text(encoding="utf-8"))
    korean = json.loads((LOCALES_DIRECTORY / "ko-KR.json").read_text(encoding="utf-8"))

    missing = set(english) - set(korean)
    assert not missing, f"Korean is missing keys: {sorted(missing)}"

    extra = set(korean) - set(english)
    assert not extra, f"Korean has keys English lacks: {sorted(extra)}"


def test_shipped_locales_have_matching_placeholders() -> None:
    """A translation that drops a {placeholder} breaks the message silently."""
    import re

    from engine.localization.localizer import LOCALES_DIRECTORY

    english = json.loads((LOCALES_DIRECTORY / "en-US.json").read_text(encoding="utf-8"))
    korean = json.loads((LOCALES_DIRECTORY / "ko-KR.json").read_text(encoding="utf-8"))

    pattern = re.compile(r"\{(\w+)\}")
    for key, text in english.items():
        assert pattern.findall(text) == pattern.findall(korean[key]), (
            f"Placeholder mismatch for '{key}'"
        )
