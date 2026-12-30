"""Exercise vehicle documents from the car list using an isolated database."""

import os

import pytest
from PySide6.QtGui import QImage, QPainter, QPdfWriter
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox, QPushButton

from src.database.connection import DatabaseConnection
from src.database.models.car_documents import (
    MAX_DOCUMENT_SIZE,
    add_car_document,
    get_car_document,
    list_car_documents,
)


def add_test_car(plate, vin):
    db = DatabaseConnection()
    with db.connection:
        client = db.execute(
            "INSERT INTO clients (first_name, last_name) VALUES (?, ?)", ("Client", "Test")
        ).lastrowid
        return db.execute(
            "INSERT INTO cars (client_id, plate_number, vin, model) VALUES (?, ?, ?, ?)",
            (client, plate, vin, "Dacia Logan"),
        ).lastrowid


def write_test_pdf(path):
    writer = QPdfWriter(str(path))
    painter = QPainter(writer)
    painter.drawText(100, 100, "Document de proba")
    painter.end()


def row_button(dialog, row, tooltip):
    """Return the action button with the given tooltip from a row's actions cell."""
    cell = dialog.table.cellWidget(row, 3)
    return next(button for button in cell.findChildren(QPushButton) if button.toolTip() == tooltip)


def test_attach_preview_and_save_from_car_list(qtbot, tmp_path, monkeypatch):
    from src.pages.car_documents import AddCarDocumentDialog, CarDocumentsDialog
    from src.pages.cars import CarsPage

    car_id = add_test_car("B 123 ABC", "UU1ABCDEFGHIJKLMN")
    source = tmp_path / "talon-fata.png"
    copy = tmp_path / "talon-copie.png"
    picture = QImage(160, 100, QImage.Format.Format_RGB32)
    picture.fill(0xFF66A0CF)
    assert picture.save(str(source))
    original = source.read_bytes()

    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(source), ""))

    def enter_name(prompt):
        prompt.name.setText("Talon față")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(AddCarDocumentDialog, "exec", enter_name)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(copy), ""))
    opened = []

    def show_documents(dialog):
        opened.append(dialog)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(CarDocumentsDialog, "exec", show_documents)
    page = CarsPage()
    qtbot.addWidget(page)
    action_cell = page.cars_table.cellWidget(0, 6)
    documents_button = next(
        button
        for button in action_cell.findChildren(QPushButton)
        if button.toolTip() == "Documents"
    )
    documents_button.click()
    (dialog,) = opened
    assert dialog.table.rowCount() == 0
    attach = next(
        button for button in dialog.findChildren(QPushButton) if button.text() == "Add document"
    )
    attach.click()
    assert dialog.table.item(0, 0).text() == "Talon față"
    source.unlink()

    previews = []
    monkeypatch.setattr(QDialog, "exec", lambda preview: previews.append(preview.windowTitle()))
    row_button(dialog, 0, "Open").click()
    assert previews == ["Talon față"]

    row_button(dialog, 0, "Save a copy").click()
    assert copy.read_bytes() == original
    assert len(list_car_documents(car_id)) == 1

    screenshot = os.environ.get("NELOAICA_DOCUMENTS_SCREENSHOT")
    if screenshot:
        back = tmp_path / "talon-verso.png"
        back.write_bytes(original)
        add_car_document(car_id, "Talon verso", back)
        dialog.reload_documents()
        dialog.show()
        qtbot.wait(100)
        assert dialog.grab().save(screenshot)


def test_documents_are_scoped_to_car_and_deleted_with_it(qapp, tmp_path):
    car_id = add_test_car("B 123 ABC", "UU1ABCDEFGHIJKLMN")
    other_id = add_test_car("B 456 ABC", "UU2ABCDEFGHIJKLMN")
    source = tmp_path / "talon.pdf"
    write_test_pdf(source)
    content = source.read_bytes()
    document_id = add_car_document(car_id, "Talon", source)
    assert get_car_document(other_id, document_id) is None
    assert get_car_document(car_id, document_id)["content"] == content

    db = DatabaseConnection()
    with db.connection:
        db.execute("DELETE FROM cars WHERE id = ?", (car_id,))
    assert not list_car_documents(car_id)


def test_rejects_mismatched_and_oversized_files(tmp_path):
    car_id = add_test_car("B 123 ABC", "UU1ABCDEFGHIJKLMN")
    source = tmp_path / "talon.pdf"
    source.write_bytes(b"not a PDF")
    with pytest.raises(ValueError, match="selected format"):
        add_car_document(car_id, "Talon", source)
    source.write_bytes(b"%PDF-1.7\ncorrupt")
    with pytest.raises(ValueError, match="damaged"):
        add_car_document(car_id, "Talon", source)
    with source.open("wb") as file:
        file.write(b"%PDF-1.7\n")
        file.truncate(MAX_DOCUMENT_SIZE + 1)
    with pytest.raises(ValueError, match="10 MB"):
        add_car_document(car_id, "Talon", source)
    assert not list_car_documents(car_id)


def test_edit_replace_and_confirm_delete(qtbot, tmp_path, monkeypatch):
    from src.pages.car_documents import CarDocumentsDialog, EditCarDocumentDialog

    car_id = add_test_car("B 123 ABC", "UU1ABCDEFGHIJKLMN")
    source = tmp_path / "talon.pdf"
    write_test_pdf(source)
    content = source.read_bytes()
    document_id = add_car_document(car_id, "Talon", source)
    dialog = CarDocumentsDialog({"id": car_id, "plate_number": "B 123 ABC"})
    qtbot.addWidget(dialog)

    def verify_pdf(preview):
        view = preview.findChild(QPdfView)
        assert view.document().pageCount() == 1

    monkeypatch.setattr(QDialog, "exec", verify_pdf)
    dialog.open_document()

    def rename(editor):
        editor.name.setText("Talon actualizat")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(EditCarDocumentDialog, "exec", rename)
    row_button(dialog, 0, "Edit").click()
    assert dialog.table.item(0, 0).text() == "Talon actualizat"
    assert get_car_document(car_id, document_id)["content"] == content

    replacement = tmp_path / "talon-nou.png"
    picture = QImage(40, 30, QImage.Format.Format_RGB32)
    picture.fill(0xFF66A0CF)
    assert picture.save(str(replacement))

    def replace(editor):
        editor.choose_replacement()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(EditCarDocumentDialog, "exec", replace)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(replacement), ""))
    row_button(dialog, 0, "Edit").click()
    assert dialog.table.item(0, 1).text() == "talon-nou.png"
    saved = get_car_document(car_id, document_id)
    assert saved["content"] == replacement.read_bytes()

    replacement.write_bytes(b"invalid")
    monkeypatch.setattr("src.pages.entity_documents.show_warning", lambda *args: None)
    row_button(dialog, 0, "Edit").click()
    assert get_car_document(car_id, document_id) == saved

    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.StandardButton.No)
    row_button(dialog, 0, "Delete").click()
    assert get_car_document(car_id, document_id) == saved

    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.StandardButton.Yes)
    row_button(dialog, 0, "Delete").click()
    assert dialog.table.rowCount() == 0
    assert get_car_document(car_id, document_id) is None


def test_invalid_attachment_from_dialog_keeps_list_empty(qtbot, tmp_path, monkeypatch):
    from src.pages.car_documents import AddCarDocumentDialog, CarDocumentsDialog

    car_id = add_test_car("B 123 ABC", "UU1ABCDEFGHIJKLMN")
    source = tmp_path / "talon.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\ncorrupt")
    dialog = CarDocumentsDialog({"id": car_id, "plate_number": "B 123 ABC"})
    qtbot.addWidget(dialog)
    warnings = []

    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(source), ""))
    monkeypatch.setattr(AddCarDocumentDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(
        "src.pages.entity_documents.show_warning", lambda *a: warnings.append(a[-1])
    )
    dialog.attach_document()
    assert len(warnings) == 1
    assert dialog.table.rowCount() == 0
    assert not list_car_documents(car_id)


def test_added_time_is_shown_in_romania_local_time():
    from src.pages.car_documents import _to_romania_time

    assert _to_romania_time("2026-12-28 12:00:00") == "2026-12-28 14:00:00"  # winter: UTC+2
    assert _to_romania_time("2026-07-01 12:00:00") == "2026-07-01 15:00:00"  # summer: UTC+3
    assert _to_romania_time("not a date") == "not a date"


def test_documents_can_be_added_while_creating_a_car(qtbot, tmp_path, monkeypatch):
    from src.pages.car_documents import AddCarDocumentDialog
    from src.pages.cars import CarDialog, CarsPage

    source = tmp_path / "talon.png"
    picture = QImage(40, 30, QImage.Format.Format_RGB32)
    picture.fill(0xFF66A0CF)
    assert picture.save(str(source))

    dialog = CarDialog()
    qtbot.addWidget(dialog)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(source), ""))

    def enter_name(prompt):
        prompt.name.setText("Talon")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(AddCarDocumentDialog, "exec", enter_name)
    dialog.add_pending_document()
    dialog.add_pending_document()
    assert len(dialog.document_rows) == 2
    # Each queued document has its own delete button.
    dialog.document_rows[1].findChild(QPushButton).click()
    assert len(dialog.document_rows) == 1
    assert dialog.pending_documents == [("Talon", source)]

    car_id = add_test_car("B 321 ABC", "UU9ABCDEFGHIJKLMN")
    failed = CarsPage._attach_pending_documents(car_id, dialog.pending_documents)
    assert failed == []
    assert [d["name"] for d in list_car_documents(car_id)] == ["Talon"]

    broken = tmp_path / "broken.png"
    broken.write_bytes(b"nope")
    assert CarsPage._attach_pending_documents(car_id, [("Bad", broken)]) == ["Bad"]


def test_edit_car_dialog_has_no_documents_section():
    from src.pages.cars import CarDialog

    car = {"client_id": None, "plate_number": "B 1", "vin": "V", "model": "M", "kilometers": 0}
    assert not hasattr(CarDialog(car=car), "documents_layout")
