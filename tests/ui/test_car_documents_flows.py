"""Extra coverage for vehicle documents: Add Car flow, actions column, local time, labels.

Uses the isolated in-memory database from ``tests/conftest.py``.
"""

from pathlib import Path

import pytest
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QDialog, QFileDialog, QPushButton, QSizePolicy

from src.database.connection import DatabaseConnection
from src.database.models.car_documents import (
    add_car_document,
    list_car_documents,
    validate_car_document,
)
from src.database.models.cars import get_all_cars
from src.i18n import LANGUAGE_EN, set_language, tr
from tests.ui.test_car_documents import add_test_car, row_button


@pytest.fixture(autouse=True)
def _english():
    set_language(LANGUAGE_EN)
    yield
    set_language(LANGUAGE_EN)


def make_png(path: Path, width=40, height=30) -> Path:
    picture = QImage(width, height, QImage.Format.Format_RGB32)
    picture.fill(0xFF66A0CF)
    assert picture.save(str(path))
    return path


def add_client() -> int:
    db = DatabaseConnection()
    with db.connection:
        return db.execute(
            "INSERT INTO clients (first_name, last_name) VALUES (?, ?)", ("Ana", "Pop")
        ).lastrowid


@pytest.fixture
def warnings(monkeypatch):
    """Capture show_warning calls made from the cars page and its documents section."""
    captured = []
    monkeypatch.setattr("src.pages.cars.show_warning", lambda *args: captured.append(args))
    monkeypatch.setattr(
        "src.pages.entity_documents.show_warning", lambda *args: captured.append(args)
    )
    return captured


@pytest.fixture
def name_prompt(monkeypatch):
    """Make the 'name this document' dialog answer from a queue of names."""
    from src.pages.car_documents import AddCarDocumentDialog

    names = []

    def answer(prompt):
        prompt.name.setText(names.pop(0) if names else "Document")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(AddCarDocumentDialog, "exec", answer)
    return names


def choose_file(monkeypatch, path):
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(path), ""))


# ---------------------------------------------------------------------------
# validate_car_document
# ---------------------------------------------------------------------------


class TestValidateCarDocument:
    def test_valid_image_passes(self, qapp, tmp_path):
        validate_car_document(make_png(tmp_path / "ok.png"))

    def test_unsupported_extension_is_rejected(self, qapp, tmp_path):
        text = tmp_path / "notes.txt"
        text.write_text("hello")
        with pytest.raises(ValueError):
            validate_car_document(text)

    def test_corrupt_image_is_rejected(self, qapp, tmp_path):
        broken = tmp_path / "broken.png"
        broken.write_bytes(b"\x89PNG\r\n\x1a\ncorrupt")
        with pytest.raises(ValueError):
            validate_car_document(broken)

    def test_oversized_file_is_rejected(self, qapp, tmp_path, monkeypatch):
        monkeypatch.setattr("src.database.models.car_documents.MAX_DOCUMENT_SIZE", 10)
        with pytest.raises(ValueError):
            validate_car_document(make_png(tmp_path / "big.png"))

    def test_missing_file_raises_oserror(self, qapp, tmp_path):
        with pytest.raises(OSError):
            validate_car_document(tmp_path / "missing.png")

    def test_validation_does_not_write_to_the_database(self, qapp, tmp_path):
        validate_car_document(make_png(tmp_path / "ok.png"))
        assert DatabaseConnection().fetchall("SELECT id FROM car_documents") == []


# ---------------------------------------------------------------------------
# Add Car dialog — queued documents
# ---------------------------------------------------------------------------


class TestAddCarDialogDocuments:
    def test_dialog_starts_without_documents(self, qtbot):
        from src.pages.cars import CarDialog

        dialog = CarDialog()
        qtbot.addWidget(dialog)
        assert dialog.pending_documents == []
        assert dialog.document_rows == []

    @pytest.mark.parametrize("bad_name", ["", "   "])
    def test_blank_document_name_is_rejected(
        self, qtbot, tmp_path, monkeypatch, name_prompt, warnings, bad_name
    ):
        from src.pages.cars import CarDialog

        dialog = CarDialog()
        qtbot.addWidget(dialog)
        choose_file(monkeypatch, make_png(tmp_path / "a.png"))
        name_prompt.append(bad_name)
        dialog.add_pending_document()
        assert dialog.pending_documents == []
        assert len(warnings) == 1

    def test_cancelling_the_name_prompt_adds_nothing(self, qtbot, tmp_path, monkeypatch):
        from src.pages.car_documents import AddCarDocumentDialog
        from src.pages.cars import CarDialog

        dialog = CarDialog()
        qtbot.addWidget(dialog)
        choose_file(monkeypatch, make_png(tmp_path / "a.png"))
        monkeypatch.setattr(
            AddCarDocumentDialog, "exec", lambda prompt: QDialog.DialogCode.Rejected
        )
        dialog.add_pending_document()
        assert dialog.pending_documents == []

    def test_cancelling_the_file_chooser_adds_nothing(self, qtbot, monkeypatch):
        from src.pages.cars import CarDialog

        dialog = CarDialog()
        qtbot.addWidget(dialog)
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: ("", ""))
        dialog.add_pending_document()
        assert dialog.pending_documents == []

    def test_invalid_file_is_refused_with_a_warning(self, qtbot, tmp_path, monkeypatch, warnings):
        from src.pages.cars import CarDialog

        dialog = CarDialog()
        qtbot.addWidget(dialog)
        text = tmp_path / "notes.txt"
        text.write_text("hello")
        choose_file(monkeypatch, text)
        dialog.add_pending_document()
        assert dialog.pending_documents == []
        assert dialog.document_rows == []
        assert len(warnings) == 1

    def test_unreadable_file_shows_a_critical_error(self, qtbot, tmp_path, monkeypatch):
        from src.pages.cars import CarDialog

        dialog = CarDialog()
        qtbot.addWidget(dialog)
        critical = []
        monkeypatch.setattr(
            "src.pages.entity_documents.show_critical", lambda *args: critical.append(args)
        )
        choose_file(monkeypatch, tmp_path / "missing.png")
        dialog.add_pending_document()
        assert dialog.pending_documents == []
        assert len(critical) == 1

    def test_removing_a_middle_row_keeps_rows_and_documents_aligned(
        self, qtbot, tmp_path, monkeypatch, name_prompt
    ):
        from src.pages.cars import CarDialog, ElidedLabel

        dialog = CarDialog()
        qtbot.addWidget(dialog)
        for label in ("first", "second", "third"):
            path = make_png(tmp_path / f"{label}.png")
            choose_file(monkeypatch, path)
            name_prompt.append(label)
            dialog.add_pending_document()
        assert [name for name, _ in dialog.pending_documents] == ["first", "second", "third"]

        dialog.document_rows[1].findChild(QPushButton).click()

        assert [name for name, _ in dialog.pending_documents] == ["first", "third"]
        shown = [row.findChild(ElidedLabel).toolTip() for row in dialog.document_rows]
        assert shown == ["first — first.png", "third — third.png"]
        assert len(dialog.document_rows) == 2

    def test_same_file_can_be_queued_twice_and_removed_independently(
        self, qtbot, tmp_path, monkeypatch, name_prompt
    ):
        from src.pages.cars import CarDialog

        dialog = CarDialog()
        qtbot.addWidget(dialog)
        choose_file(monkeypatch, make_png(tmp_path / "same.png"))
        name_prompt.extend(["one", "two"])
        dialog.add_pending_document()
        dialog.add_pending_document()
        dialog.document_rows[0].findChild(QPushButton).click()
        assert [name for name, _ in dialog.pending_documents] == ["two"]

    def test_each_row_has_its_own_delete_button_with_tooltip(
        self, qtbot, tmp_path, monkeypatch, name_prompt
    ):
        from src.pages.cars import CarDialog

        dialog = CarDialog()
        qtbot.addWidget(dialog)
        choose_file(monkeypatch, make_png(tmp_path / "a.png"))
        dialog.add_pending_document()
        (row,) = dialog.document_rows
        (button,) = row.findChildren(QPushButton)
        assert button.toolTip() == "Delete"


# ---------------------------------------------------------------------------
# CarsPage.add_car — end to end
# ---------------------------------------------------------------------------


def fill_car_dialog(dialog, client_id, plate="B-123-ABC", vin="UU1ABCDEFGHIJKLMN"):
    dialog.client_combo.setCurrentIndex(dialog.client_combo.findData(client_id))
    dialog.plate_input.setText(plate)
    dialog.vin_input.setText(vin)
    dialog.model_input.setText("Dacia Logan")
    dialog.kilometers_input.setText("120000")


class TestAddCarEndToEnd:
    def test_saving_attaches_every_queued_document_to_the_new_car(
        self, qtbot, tmp_path, monkeypatch, name_prompt
    ):
        from src.pages.cars import CarDialog, CarsPage

        client_id = add_client()
        files = [make_png(tmp_path / "front.png"), make_png(tmp_path / "back.png")]

        def run(dialog):
            fill_car_dialog(dialog, client_id)
            for name, path in zip(("Front", "Back"), files):
                choose_file(monkeypatch, path)
                name_prompt.append(name)
                dialog.add_pending_document()
            dialog.validate_and_accept()
            return dialog.result()

        monkeypatch.setattr(CarDialog, "exec", run)
        page = CarsPage()
        qtbot.addWidget(page)
        page.add_car()

        (car,) = get_all_cars()
        documents = list_car_documents(car["id"])
        assert sorted(d["name"] for d in documents) == ["Back", "Front"]
        assert sorted(d["original_filename"] for d in documents) == ["back.png", "front.png"]

    def test_cancelling_creates_neither_car_nor_documents(
        self, qtbot, tmp_path, monkeypatch, name_prompt
    ):
        from src.pages.cars import CarDialog, CarsPage

        client_id = add_client()

        def run(dialog):
            fill_car_dialog(dialog, client_id)
            choose_file(monkeypatch, make_png(tmp_path / "a.png"))
            dialog.add_pending_document()
            dialog.reject()
            return dialog.result()

        monkeypatch.setattr(CarDialog, "exec", run)
        page = CarsPage()
        qtbot.addWidget(page)
        page.add_car()

        assert get_all_cars() == []
        assert DatabaseConnection().fetchall("SELECT id FROM car_documents") == []

    def test_a_car_without_documents_is_still_saved(self, qtbot, monkeypatch):
        from src.pages.cars import CarDialog, CarsPage

        client_id = add_client()

        def run(dialog):
            fill_car_dialog(dialog, client_id)
            dialog.validate_and_accept()
            return dialog.result()

        monkeypatch.setattr(CarDialog, "exec", run)
        page = CarsPage()
        qtbot.addWidget(page)
        page.add_car()
        (car,) = get_all_cars()
        assert list_car_documents(car["id"]) == []

    def test_documents_that_fail_are_reported_but_the_car_is_kept(
        self, qtbot, tmp_path, monkeypatch, name_prompt, warnings
    ):
        from src.pages.cars import CarDialog, CarsPage

        client_id = add_client()
        good = make_png(tmp_path / "good.png")
        bad = make_png(tmp_path / "bad.png")

        def run(dialog):
            fill_car_dialog(dialog, client_id)
            for name, path in (("Good", good), ("Bad", bad)):
                choose_file(monkeypatch, path)
                name_prompt.append(name)
                dialog.add_pending_document()
            bad.unlink()  # disappears between choosing and saving
            dialog.validate_and_accept()
            return dialog.result()

        monkeypatch.setattr(CarDialog, "exec", run)
        page = CarsPage()
        qtbot.addWidget(page)
        page.add_car()

        (car,) = get_all_cars()
        assert [d["name"] for d in list_car_documents(car["id"])] == ["Good"]
        assert len(warnings) == 1
        assert "Bad" in warnings[0][2]

    def test_duplicate_vin_creates_no_documents(
        self, qtbot, tmp_path, monkeypatch, name_prompt, warnings
    ):
        from src.pages.cars import CarDialog, CarsPage

        client_id = add_client()
        existing = add_test_car("B-111-AAA", "UU1ABCDEFGHIJKLMN")

        def run(dialog):
            fill_car_dialog(dialog, client_id, plate="B-222-BBB", vin="UU1ABCDEFGHIJKLMN")
            choose_file(monkeypatch, make_png(tmp_path / "a.png"))
            dialog.add_pending_document()
            dialog.validate_and_accept()
            return dialog.result()

        monkeypatch.setattr(CarDialog, "exec", run)
        page = CarsPage()
        qtbot.addWidget(page)
        page.add_car()

        assert len(get_all_cars()) == 1
        assert list_car_documents(existing) == []
        assert DatabaseConnection().fetchall("SELECT id FROM car_documents") == []


# ---------------------------------------------------------------------------
# ElidedLabel
# ---------------------------------------------------------------------------


class TestElidedLabel:
    def test_short_text_is_kept(self, qtbot):
        from src.pages.cars import ElidedLabel

        label = ElidedLabel("short")
        qtbot.addWidget(label)
        label.show()
        label.resize(400, 30)
        assert label.text() == "short"

    def test_long_text_is_cut_with_an_ellipsis_and_full_text_is_in_the_tooltip(self, qtbot):
        from src.pages.cars import ElidedLabel

        long_text = "Document with a very long name — " + "x" * 200 + ".pdf"
        label = ElidedLabel(long_text)
        qtbot.addWidget(label)
        label.show()
        label.resize(120, 30)
        assert label.text().endswith("…")
        assert len(label.text()) < len(long_text)
        assert label.toolTip() == long_text

    def test_text_expands_again_when_the_label_grows(self, qtbot):
        from src.pages.cars import ElidedLabel

        text = "A moderately long document name.pdf"
        label = ElidedLabel(text)
        qtbot.addWidget(label)
        label.show()
        label.resize(60, 30)
        assert label.text().endswith("…")
        label.resize(600, 30)
        assert label.text() == text

    def test_label_never_forces_a_horizontal_scroll(self, qtbot):
        from src.pages.cars import ElidedLabel

        label = ElidedLabel("x" * 500)
        qtbot.addWidget(label)
        label.show()
        assert label.minimumWidth() == 0
        assert label.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Ignored


# ---------------------------------------------------------------------------
# Documents dialog — actions column and local time
# ---------------------------------------------------------------------------


@pytest.fixture
def two_documents(qtbot, tmp_path):
    from src.pages.car_documents import CarDocumentsDialog

    car_id = add_test_car("B-123-ABC", "UU1ABCDEFGHIJKLMN")
    first = add_car_document(car_id, "Alpha", make_png(tmp_path / "alpha.png"))
    second = add_car_document(car_id, "Beta", make_png(tmp_path / "beta.png"))
    dialog = CarDocumentsDialog({"id": car_id, "plate_number": "B-123-ABC"})
    qtbot.addWidget(dialog)
    return dialog, car_id, first, second


def names(dialog):
    return [dialog.table.item(row, 0).text() for row in range(dialog.table.rowCount())]


class TestActionsColumn:
    def test_headers_include_added_and_actions(self, two_documents):
        dialog, *_ = two_documents
        headers = [
            dialog.table.horizontalHeaderItem(i).text() for i in range(dialog.table.columnCount())
        ]
        assert headers == ["Name", "File", "Added", "Actions"]

    def test_every_row_has_four_action_buttons(self, two_documents):
        dialog, *_ = two_documents
        for row in range(dialog.table.rowCount()):
            tooltips = [
                b.toolTip() for b in dialog.table.cellWidget(row, 3).findChildren(QPushButton)
            ]
            assert tooltips == ["Open", "Save a copy", "Edit", "Delete"]

    def test_delete_button_removes_only_its_own_row_even_if_another_is_selected(
        self, two_documents, monkeypatch
    ):
        from PySide6.QtWidgets import QMessageBox

        dialog, car_id, *_ = two_documents
        # Newest first: row 0 is Beta, row 1 is Alpha. Select row 0, delete row 1.
        assert names(dialog) == ["Beta", "Alpha"]
        dialog.table.selectRow(0)
        monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.StandardButton.Yes)
        row_button(dialog, 1, "Delete").click()
        assert names(dialog) == ["Beta"]
        assert [d["name"] for d in list_car_documents(car_id)] == ["Beta"]

    def test_open_button_previews_its_own_row(self, two_documents, monkeypatch):
        dialog, *_ = two_documents
        titles = []
        monkeypatch.setattr(QDialog, "exec", lambda preview: titles.append(preview.windowTitle()))
        dialog.table.selectRow(0)
        row_button(dialog, 1, "Open").click()
        assert titles == ["Alpha"]

    def test_double_click_opens_the_clicked_row_not_the_selected_one(
        self, two_documents, monkeypatch
    ):
        dialog, *_ = two_documents
        titles = []
        monkeypatch.setattr(QDialog, "exec", lambda preview: titles.append(preview.windowTitle()))
        dialog.table.selectRow(0)
        dialog.table.doubleClicked.emit(dialog.table.model().index(1, 0))
        assert titles == ["Alpha"]

    def test_save_a_copy_button_writes_its_own_row(self, two_documents, tmp_path, monkeypatch):
        dialog, car_id, first, _ = two_documents
        target = tmp_path / "copy.png"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(target), ""))
        dialog.table.selectRow(0)
        row_button(dialog, 1, "Save a copy").click()
        assert target.read_bytes() == (tmp_path / "alpha.png").read_bytes()

    def test_actions_on_a_removed_document_warn_instead_of_crashing(
        self, two_documents, monkeypatch
    ):
        dialog, car_id, first, second = two_documents
        warned = []
        monkeypatch.setattr(
            "src.pages.entity_documents.show_warning", lambda *args: warned.append(args)
        )
        DatabaseConnection().execute("DELETE FROM car_documents WHERE id = ?", (first,))
        DatabaseConnection().commit()
        row_button(dialog, 1, "Open").click()  # Alpha was deleted behind the dialog's back
        assert len(warned) == 1
        assert names(dialog) == ["Beta"]

    def test_no_bottom_action_buttons_are_left(self, two_documents):
        dialog, *_ = two_documents
        for attribute in ("open_button", "save_button", "edit_button", "delete_button"):
            assert not hasattr(dialog, attribute)

    def test_empty_list_shows_the_empty_message(self, qtbot):
        from src.pages.car_documents import CarDocumentsDialog

        car_id = add_test_car("B-999-ZZZ", "UU9ABCDEFGHIJKLMN")
        dialog = CarDocumentsDialog({"id": car_id, "plate_number": "B-999-ZZZ"})
        qtbot.addWidget(dialog)
        assert dialog.table.rowCount() == 0
        assert dialog.status.text() == "This vehicle has no documents yet."


class TestAddedColumnShowsRomaniaTime:
    @pytest.mark.parametrize(
        "stored_utc, shown",
        [
            ("2026-01-15 10:30:00", "2026-01-15 12:30:00"),  # winter, UTC+2
            ("2026-07-15 10:30:00", "2026-07-15 13:30:00"),  # summer, UTC+3
            ("2026-03-29 00:59:59", "2026-03-29 02:59:59"),  # last second before DST starts
            ("2026-03-29 01:00:00", "2026-03-29 04:00:00"),  # DST starts (03:00 -> 04:00)
            ("2026-10-25 00:59:59", "2026-10-25 03:59:59"),  # last second of summer time
            ("2026-10-25 01:00:00", "2026-10-25 03:00:00"),  # DST ends (04:00 -> 03:00)
            ("2026-12-31 22:30:00", "2027-01-01 00:30:00"),  # crosses midnight and the year
        ],
    )
    def test_conversion(self, qapp, stored_utc, shown):
        from src.pages.car_documents import _to_romania_time

        assert _to_romania_time(stored_utc) == shown

    @pytest.mark.parametrize("value", [None, "", "yesterday", "2026-13-45 99:99:99"])
    def test_unparseable_values_do_not_crash(self, qapp, value):
        from src.pages.car_documents import _to_romania_time

        assert _to_romania_time(value) == (value or "")

    def test_table_cell_is_converted_but_database_stays_utc(self, two_documents):
        dialog, car_id, first, _ = two_documents
        db = DatabaseConnection()
        db.execute(
            "UPDATE car_documents SET added_at = ? WHERE id = ?", ("2026-07-01 12:00:00", first)
        )
        db.commit()
        dialog.reload_documents()
        row = names(dialog).index("Alpha")
        assert dialog.table.item(row, 2).text() == "2026-07-01 15:00:00"
        stored = db.fetchone("SELECT added_at FROM car_documents WHERE id = ?", (first,))
        assert stored["added_at"] == "2026-07-01 12:00:00"


class TestDocumentsInRomanian:
    def test_headers_and_actions_are_translated(self, qtbot, two_documents):
        from src.pages.car_documents import CarDocumentsDialog

        _, car_id, *_ = two_documents
        set_language("ro")
        dialog = CarDocumentsDialog({"id": car_id, "plate_number": "B-123-ABC"})
        qtbot.addWidget(dialog)
        headers = [
            dialog.table.horizontalHeaderItem(i).text() for i in range(dialog.table.columnCount())
        ]
        assert headers == [tr("Name"), tr("File"), tr("Added"), tr("Actions")]
        assert headers[2] == "Adăugat"
        tooltips = [b.toolTip() for b in dialog.table.cellWidget(0, 3).findChildren(QPushButton)]
        assert tooltips == [tr("Open"), tr("Save a copy"), tr("Edit"), tr("Delete")]
        assert "Open" not in tooltips

    def test_add_car_dialog_documents_section_is_translated(self, qtbot):
        from PySide6.QtWidgets import QLabel

        from src.pages.cars import CarDialog

        set_language("ro")
        dialog = CarDialog()
        qtbot.addWidget(dialog)
        label_texts = [label.text() for label in dialog.findChildren(QLabel)]
        assert "Documente:" in label_texts
        button_texts = [button.text() for button in dialog.findChildren(QPushButton)]
        assert tr("Add document") in button_texts
