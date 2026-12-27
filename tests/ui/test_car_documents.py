"""Exercise vehicle documents from the car list using an isolated database."""

import os

import pytest
from PySide6.QtGui import QImage, QPainter, QPdfWriter
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox, QPushButton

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


def test_attach_preview_and_save_from_car_list(qtbot, tmp_path, monkeypatch):
    from src.pages.car_documents import CarDocumentsDialog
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
        prompt.setTextValue("Talon față")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(QInputDialog, "exec", enter_name)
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
        button for button in action_cell.findChildren(QPushButton) if button.text() == "Documente"
    )
    documents_button.click()
    (dialog,) = opened
    assert not dialog.open_button.isEnabled()
    attach = next(
        button for button in dialog.findChildren(QPushButton) if button.text() == "Adaugă document"
    )
    attach.click()
    assert dialog.table.item(0, 0).text() == "Talon față"
    source.unlink()

    previews = []
    monkeypatch.setattr(QDialog, "exec", lambda preview: previews.append(preview.windowTitle()))
    dialog.open_button.click()
    assert previews == ["Talon față"]

    dialog.save_button.click()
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
    with pytest.raises(ValueError, match="formatului"):
        add_car_document(car_id, "Talon", source)
    source.write_bytes(b"%PDF-1.7\ncorrupt")
    with pytest.raises(ValueError, match="deteriorat"):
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
    dialog.edit_button.click()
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
    dialog.edit_button.click()
    assert dialog.table.item(0, 1).text() == "talon-nou.png"
    saved = get_car_document(car_id, document_id)
    assert saved["content"] == replacement.read_bytes()

    replacement.write_bytes(b"invalid")
    monkeypatch.setattr("src.pages.car_documents.show_warning", lambda *args: None)
    dialog.edit_button.click()
    assert get_car_document(car_id, document_id) == saved

    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.StandardButton.No)
    dialog.delete_button.click()
    assert get_car_document(car_id, document_id) == saved

    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.StandardButton.Yes)
    dialog.delete_button.click()
    assert dialog.table.rowCount() == 0
    assert not dialog.open_button.isEnabled()
    assert not dialog.delete_button.isEnabled()
    assert get_car_document(car_id, document_id) is None


def test_invalid_attachment_from_dialog_keeps_list_empty(qtbot, tmp_path, monkeypatch):
    from src.pages.car_documents import CarDocumentsDialog

    car_id = add_test_car("B 123 ABC", "UU1ABCDEFGHIJKLMN")
    source = tmp_path / "talon.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\ncorrupt")
    dialog = CarDocumentsDialog({"id": car_id, "plate_number": "B 123 ABC"})
    qtbot.addWidget(dialog)
    warnings = []

    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(source), ""))
    monkeypatch.setattr(QInputDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    monkeypatch.setattr("src.pages.car_documents.show_warning", lambda *a: warnings.append(a[-1]))
    dialog.attach_document()
    assert len(warnings) == 1
    assert dialog.table.rowCount() == 0
    assert not list_car_documents(car_id)
