"""Tests for `LaborSectionWidget`.

Covers:
  * Initial state empty
  * Adding labor from the combo
  * Removing labor returns it to the combo
  * Cost text formatting (thousand separators, max 2 decimals)
  * get_total_labor_cost parses formatted text
  * labor_changed signal carries (ids, total)
  * set_data round-trip
"""

from unittest.mock import patch

import pytest

_LABOR = [
    {"id": 1, "service_name": "Oil change"},
    {"id": 2, "service_name": "Brake replacement"},
    {"id": 3, "service_name": "Wheel alignment"},
]


@pytest.fixture
def widget(qapp):
    with patch("src.pages.receipts.labor_section.get_all_labor", return_value=list(_LABOR)):
        from src.pages.receipts.labor_section import LaborSectionWidget

        return LaborSectionWidget()


# ===========================================================================
# TestInitialState
# ===========================================================================


class TestInitialState:
    def test_empty(self, widget):
        assert widget.get_selected_labor() == []
        assert widget.get_total_labor_cost() == 0.0

    def test_combo_populated(self, widget):
        assert widget.labor_combo.count() == 4  # sentinel + 3


# ===========================================================================
# TestAddRemove
# ===========================================================================


class TestAddRemove:
    def test_select_combo_adds(self, widget):
        widget.labor_combo.setCurrentIndex(1)
        assert 1 in widget.get_selected_labor()

    def test_remove(self, widget):
        widget.labor_combo.setCurrentIndex(1)
        widget.remove_labor(1)
        assert 1 not in widget.get_selected_labor()

    def test_remove_unknown_is_silent(self, widget):
        widget.remove_labor(9999)
        assert widget.get_selected_labor() == []


class TestRemoveTheRightRow:
    """Removing one of several labors must delete that row, not the first one."""

    @staticmethod
    def _add_all(widget):
        for labor_id in (1, 2, 3):
            index = widget.labor_combo.findData(labor_id)
            widget.labor_combo.setCurrentIndex(index)

    @staticmethod
    def _row_texts(widget):
        from PySide6.QtWidgets import QLabel

        texts = []
        for i in range(widget.labor_list.count()):
            row = widget.labor_list.itemWidget(widget.labor_list.item(i))
            texts.append(row.findChild(QLabel).text())
        return texts

    @staticmethod
    def _delete_button(widget, row):
        from PySide6.QtWidgets import QPushButton

        return widget.labor_list.itemWidget(widget.labor_list.item(row)).findChild(QPushButton)

    def test_rows_appear_in_the_order_they_were_added(self, widget):
        self._add_all(widget)
        assert self._row_texts(widget) == ["Oil change", "Brake replacement", "Wheel alignment"]

    @pytest.mark.parametrize(
        "row, expected_texts, expected_ids",
        [
            (0, ["Brake replacement", "Wheel alignment"], [2, 3]),
            (1, ["Oil change", "Wheel alignment"], [1, 3]),
            (2, ["Oil change", "Brake replacement"], [1, 2]),
        ],
    )
    def test_clicking_a_rows_own_button_removes_that_row(
        self, widget, row, expected_texts, expected_ids
    ):
        self._add_all(widget)
        self._delete_button(widget, row).click()
        assert self._row_texts(widget) == expected_texts
        assert widget.get_selected_labor() == expected_ids

    def test_removing_the_last_row_keeps_the_others(self, widget):
        self._add_all(widget)
        widget.remove_labor(3)
        assert self._row_texts(widget) == ["Oil change", "Brake replacement"]

    def test_removing_all_rows_one_by_one_from_the_middle_out(self, widget):
        self._add_all(widget)
        for labor_id, remaining in (
            (2, ["Oil change", "Wheel alignment"]),
            (3, ["Oil change"]),
            (1, []),
        ):
            widget.remove_labor(labor_id)
            assert self._row_texts(widget) == remaining
        assert widget.get_selected_labor() == []
        assert widget.labor_list.count() == 0

    def test_removed_labor_returns_to_the_combo_and_can_be_added_again(self, widget):
        self._add_all(widget)
        widget.remove_labor(2)
        assert widget.labor_combo.findData(2) != -1
        widget.labor_combo.setCurrentIndex(widget.labor_combo.findData(2))
        assert self._row_texts(widget) == ["Oil change", "Wheel alignment", "Brake replacement"]
        # The re-added row is bound to its own id too.
        self._delete_button(widget, 2).click()
        assert self._row_texts(widget) == ["Oil change", "Wheel alignment"]

    def test_signal_reports_the_remaining_ids(self, widget):
        self._add_all(widget)
        captured = []
        widget.labor_changed.connect(lambda ids, total: captured.append(list(ids)))
        self._delete_button(widget, 1).click()
        assert captured[-1] == [1, 3]

    def test_rows_stay_bound_after_the_catalog_is_reloaded(self, widget):
        self._add_all(widget)
        with patch("src.pages.receipts.labor_section.get_all_labor", return_value=list(_LABOR)):
            widget.load_data(restore_state=True)
        self._delete_button(widget, 1).click()
        assert self._row_texts(widget) == ["Oil change", "Wheel alignment"]

    def test_rows_loaded_with_set_data_remove_correctly(self, widget):
        with patch("src.pages.receipts.labor_section.get_all_labor", return_value=list(_LABOR)):
            widget.set_data([1, 2, 3], 100.0)
        self._delete_button(widget, 0).click()
        assert self._row_texts(widget) == ["Brake replacement", "Wheel alignment"]
        assert widget.get_total_labor_cost() == pytest.approx(100.0)


# ===========================================================================
# TestCostFormatting
# ===========================================================================


class TestCostFormatting:
    def test_thousand_separator(self, widget):
        widget.total_cost_input.setText("12345")
        assert widget.total_cost_input.text() == "12 345"

    def test_decimal_kept(self, widget):
        widget.total_cost_input.setText("12.34")
        assert widget.total_cost_input.text() == "12.34"

    def test_decimal_capped(self, widget):
        widget.total_cost_input.setText("12.3456")
        assert widget.total_cost_input.text() == "12.34"

    def test_total_cost_parsing(self, widget):
        widget.total_cost_input.setText("1 234.50")
        assert widget.get_total_labor_cost() == pytest.approx(1234.5)

    def test_blank_total_is_zero(self, widget):
        widget.total_cost_input.setText("")
        assert widget.get_total_labor_cost() == 0.0


# ===========================================================================
# TestSignal
# ===========================================================================


class TestSignal:
    def test_signal_payload(self, widget):
        captured = []
        widget.labor_changed.connect(lambda ids, total: captured.append((list(ids), total)))
        widget.labor_combo.setCurrentIndex(1)
        widget.total_cost_input.setText("500.00")
        ids, total = captured[-1]
        assert ids == [1]
        assert total == pytest.approx(500.0)


# ===========================================================================
# TestSetData
# ===========================================================================


class TestSetData:
    def test_round_trip(self, widget):
        with patch("src.pages.receipts.labor_section.get_all_labor", return_value=list(_LABOR)):
            widget.set_data([1, 3], total_cost=2500.0)
        assert sorted(widget.get_selected_labor()) == [1, 3]
        assert widget.get_total_labor_cost() == pytest.approx(2500.0)

    def test_set_data_zero_cost_leaves_input_blank(self, widget):
        widget.total_cost_input.setText("")
        with patch("src.pages.receipts.labor_section.get_all_labor", return_value=list(_LABOR)):
            widget.set_data([1], total_cost=0.0)
        assert widget.total_cost_input.text() == ""

    def test_format_cost_helper(self, widget):
        assert widget._format_cost(1500.0) == "1 500.00"
        assert widget._format_cost(0.5) == "0.50"
        assert widget._format_cost(1234567.89) == "1 234 567.89"
