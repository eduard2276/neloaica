"""Receipts list keeps working (sort / status filter) when the UI language is Romanian.

Sort and status options are shown translated but stored as English item data, so
the logic must never depend on the translated text.
"""

from unittest.mock import patch

import pytest

from src.i18n import LANGUAGE_EN, set_language, tr


@pytest.fixture(autouse=True)
def _reset_language():
    set_language(LANGUAGE_EN)
    yield
    set_language(LANGUAGE_EN)


def _receipt(rid, date, grand_total=0.0, client_name=""):
    return {
        "id": rid,
        "client_id": None,
        "car_id": None,
        "client_name": client_name or f"Client {rid}",
        "car_model": "Model",
        "plate_number": "XX00TST",
        "vin": "",
        "kilometers": "0",
        "executant_name": "",
        "date": date,
        "estimate_cost": 0.0,
        "estimated_final_date": "",
        "defects": [],
        "discovered_defects": [],
        "parts": [],
        "labor": [],
        "total_labor_cost": 0.0,
        "billable_parts": [],
        "total_parts_cost": 0.0,
        "grand_total": grand_total,
        "status": "Ongoing",
        "created_at": "2026-01-01 00:00:00",
        "updated_at": "2026-01-01 00:00:00",
    }


def _page(qapp, receipts):
    from src.pages.receipts.receipts import ReceiptsPage

    with patch("src.pages.receipts.receipts.get_all_receipts", return_value=receipts):
        return ReceiptsPage()


def _column(page, column):
    table = page.receipts_table
    return [table.item(row, column).text() for row in range(table.rowCount())]


RECEIPTS = [
    _receipt(1, "01.03.2026", 100.0, "Bob"),
    _receipt(2, "15.03.2026", 300.0, "Alice"),
    _receipt(3, "10.03.2026", 200.0, "Carol"),
]


def _choose_sort(page, option):
    page.sort_combo.setCurrentIndex(page.sort_combo.findData(option))


def test_sort_options_are_translated_but_keep_english_data(qapp):
    set_language("ro")
    page = _page(qapp, RECEIPTS)
    texts = [page.sort_combo.itemText(i) for i in range(page.sort_combo.count())]
    data = [page.sort_combo.itemData(i) for i in range(page.sort_combo.count())]
    assert texts == [tr(option) for option in data]
    assert "Date: Newest first" in data
    assert texts != data  # really translated


@pytest.mark.parametrize(
    "option, expected_dates",
    [
        ("Date: Newest first", ["15.03.2026", "10.03.2026", "01.03.2026"]),
        ("Date: Oldest first", ["01.03.2026", "10.03.2026", "15.03.2026"]),
    ],
)
def test_date_sort_works_in_romanian(qapp, option, expected_dates):
    set_language("ro")
    page = _page(qapp, RECEIPTS)
    _choose_sort(page, option)
    assert _column(page, 3) == expected_dates


@pytest.mark.parametrize(
    "option, expected_clients",
    [
        ("Client: A to Z", ["Alice", "Bob", "Carol"]),
        ("Client: Z to A", ["Carol", "Bob", "Alice"]),
    ],
)
def test_client_sort_works_in_romanian(qapp, option, expected_clients):
    set_language("ro")
    page = _page(qapp, RECEIPTS)
    _choose_sort(page, option)
    assert _column(page, 1) == expected_clients


def test_status_filter_dialog_returns_english_value_in_romanian(qapp):
    from src.pages.receipts.receipts import FilterDialog

    set_language("ro")
    dialog = FilterDialog(current_status="Done")
    assert dialog.get_selected_status() == "Done"
    assert dialog.status_combo.currentText() == tr("Done")
    assert dialog.status_combo.currentText() != "Done"
