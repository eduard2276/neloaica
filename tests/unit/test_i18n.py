"""Lookup behaviour and Romanian catalog completeness."""

import ast
import re
from pathlib import Path

import pytest

from src.i18n import LANGUAGE_EN, ROMANIAN, current_language, set_language, tr

# Shown through tr(variable), so the call site is not a string literal.
DYNAMIC_KEYS = [
    "All",
    "Ongoing",
    "Done",
    "Date: Newest first",
    "Date: Oldest first",
    "Grand Total: High to low",
    "Grand Total: Low to high",
    "Client: A to Z",
    "Client: Z to A",
]


@pytest.fixture(autouse=True)
def _english_language():
    set_language(LANGUAGE_EN)
    yield
    set_language(LANGUAGE_EN)


def test_default_language_is_english():
    assert current_language() == "en"
    assert tr("Add document") == "Add document"


def test_romanian_returns_the_catalog_text():
    set_language("ro")
    assert tr("Add document") == "Adaugă document"
    assert tr("Clients") == "Clienți"


def test_unknown_key_stays_english():
    set_language("ro")
    assert tr("This string is not in the catalog") == "This string is not in the catalog"


def test_unknown_language_code_stays_english():
    set_language("fr")
    assert current_language() == "en"
    assert tr("Add document") == "Add document"


def _string_literal(node):
    """Return a constant string, including implicitly joined literals."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def test_every_tr_call_has_romanian_text():
    root = Path(__file__).resolve().parents[2] / "src"
    missing = []
    for path in root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if not isinstance(func, ast.Name) or func.id != "tr":
                continue
            if not node.args:
                continue
            key = _string_literal(node.args[0])
            if key is None:
                continue
            if key not in ROMANIAN:
                missing.append(f"{path.name}: {key}")
    assert missing == []


def test_dynamic_keys_have_romanian_text():
    missing = [key for key in DYNAMIC_KEYS if key not in ROMANIAN]
    assert missing == []
    set_language("ro")
    assert tr("All") == "Toate"
    assert tr("Date: Newest first") == "Dată: cele mai noi"


def _used_keys():
    """Every literal passed to tr() anywhere in src, plus the dynamic keys."""
    root = Path(__file__).resolve().parents[2] / "src"
    used = set(DYNAMIC_KEYS)
    for path in root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "tr"
                and node.args
            ):
                key = _string_literal(node.args[0])
                if key is not None:
                    used.add(key)
    return used


def _placeholders(text):
    return sorted(re.findall(r"\{[^{}]*\}", text))


def test_romanian_text_keeps_the_same_placeholders_as_english():
    broken = [key for key, value in ROMANIAN.items() if _placeholders(key) != _placeholders(value)]
    assert broken == []


def test_every_placeholder_text_formats_in_both_languages():
    for key, value in ROMANIAN.items():
        names = {p.strip("{}") for p in _placeholders(key)}
        if not names:
            continue
        values = {name: "X" for name in names}
        assert "X" in key.format(**values)
        assert "X" in value.format(**values)


def test_no_romanian_translation_is_blank():
    assert [key for key, value in ROMANIAN.items() if not value.strip()] == []


def test_no_catalog_entry_is_dead():
    assert sorted(set(ROMANIAN) - _used_keys()) == []


def test_translated_message_with_placeholder_is_filled_in():
    set_language("ro")
    text = tr("These documents could not be attached: {names}").format(names="Talon, CIV")
    assert "Talon, CIV" in text
    assert "{names}" not in text


def test_switching_back_to_english_restores_english_text():
    set_language("ro")
    assert tr("Add document") == "Adaugă document"
    set_language("en")
    assert tr("Add document") == "Add document"
