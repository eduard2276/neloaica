"""Settings page layout: scrolling, read-only grey fields, quarter-width fields, language combo."""

from unittest.mock import patch

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox, QScrollArea

from src.i18n import LANGUAGE_EN, set_language, tr

GREY = "#e0e0e0"


@pytest.fixture(autouse=True)
def _english_and_quiet():
    set_language(LANGUAGE_EN)
    with patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Ok):
        yield
    set_language(LANGUAGE_EN)


@pytest.fixture
def page(qtbot):
    with (
        patch("src.pages.settings.get_tva", return_value=21.0),
        patch("src.pages.settings.get_receipt_number", return_value=5),
        patch("src.pages.settings.get_language", return_value="en"),
    ):
        from src.pages.settings import SettingsPage

        widget = SettingsPage()
    qtbot.addWidget(widget)
    return widget


def fields(page):
    return [page.tva_input, page.receipt_number_input, page.language_combo]


class TestReadOnlyAndEditingLook:
    def test_fields_are_grey_while_read_only(self, page):
        for field in fields(page):
            assert GREY in field.styleSheet()

    def test_fields_are_not_grey_while_editing(self, page):
        page.set_editing(True)
        for field in fields(page):
            assert GREY not in field.styleSheet()

    def test_returning_to_read_only_restores_the_grey(self, page):
        page.set_editing(True)
        page.set_editing(False)
        for field in fields(page):
            assert GREY in field.styleSheet()

    def test_cancel_restores_grey_fields(self, page):
        page.start_editing()
        page.cancel_editing()
        for field in fields(page):
            assert GREY in field.styleSheet()

    def test_combo_ignores_the_mouse_and_keyboard_when_read_only(self, page):
        assert page.language_combo.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        assert page.language_combo.focusPolicy() == Qt.FocusPolicy.NoFocus

    def test_combo_reacts_when_editing(self, page):
        page.set_editing(True)
        assert not page.language_combo.testAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents
        )
        assert page.language_combo.focusPolicy() == Qt.FocusPolicy.StrongFocus

    def test_combo_stays_enabled_so_it_does_not_render_disabled_grey(self, page):
        assert page.language_combo.isEnabled()

    def test_line_edits_are_read_only_until_editing(self, page):
        assert page.tva_input.isReadOnly() and page.receipt_number_input.isReadOnly()
        page.set_editing(True)
        assert not page.tva_input.isReadOnly()
        assert not page.receipt_number_input.isReadOnly()


class TestFieldGeometry:
    def test_all_three_fields_share_the_same_minimum_height(self, page):
        heights = {field.minimumHeight() for field in fields(page)}
        assert heights == {40}

    def test_fields_stay_a_quarter_of_the_group(self, page, qtbot):
        page.resize(1200, 700)
        page.show()
        qtbot.waitExposed(page)
        quarter = page._settings_group.width() // 4
        for field in fields(page):
            assert field.maximumWidth() == max(160, quarter)

    def test_fields_never_shrink_their_limit_below_160_px(self, page, qtbot):
        page.resize(300, 500)
        page.show()
        qtbot.waitExposed(page)
        for field in fields(page):
            assert field.maximumWidth() >= 160

    def test_fields_follow_window_resizes(self, page, qtbot):
        page.show()
        qtbot.waitExposed(page)
        page.resize(1600, 700)
        wide = page.tva_input.maximumWidth()
        page.resize(700, 700)
        narrow = page.tva_input.maximumWidth()
        assert wide > narrow

    def test_all_fields_have_equal_width_limits(self, page, qtbot):
        page.resize(1000, 600)
        page.show()
        qtbot.waitExposed(page)
        assert len({field.maximumWidth() for field in fields(page)}) == 1


class TestScrolling:
    def test_content_lives_in_a_scroll_area_like_the_receipt_form(self, page):
        scroll = page.findChild(QScrollArea)
        assert scroll is not None
        assert scroll.widgetResizable()
        assert scroll.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff

    def test_settings_group_is_inside_the_scrolled_content(self, page):
        scroll = page.findChild(QScrollArea)
        assert scroll.widget().isAncestorOf(page._settings_group)

    def test_small_window_does_not_squeeze_the_fields(self, page, qtbot):
        page.resize(500, 250)
        page.show()
        qtbot.waitExposed(page)
        for field in fields(page):
            assert field.height() >= 40


class TestLanguageCombo:
    def test_language_names_are_not_translated(self, page):
        texts = [page.language_combo.itemText(i) for i in range(page.language_combo.count())]
        assert texts == ["English", "Română"]

    def test_combo_data_are_language_codes(self, page):
        assert [page.language_combo.itemData(i) for i in range(2)] == ["en", "ro"]

    def test_labels_are_translated_in_romanian(self, qtbot):
        set_language("ro")
        with (
            patch("src.pages.settings.get_tva", return_value=21.0),
            patch("src.pages.settings.get_receipt_number", return_value=5),
            patch("src.pages.settings.get_language", return_value="ro"),
        ):
            from src.pages.settings import SettingsPage

            widget = SettingsPage()
        qtbot.addWidget(widget)
        assert widget._settings_group.title() == tr("Application Settings")
        assert widget._settings_group.title() != "Application Settings"
        assert widget.language_combo.currentData() == "ro"
