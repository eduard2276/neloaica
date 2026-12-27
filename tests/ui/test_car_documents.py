"""Exercise vehicle documents from the car list using an isolated database."""

import os

import pytest
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QPushButton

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
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("Talon față", True))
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


def test_documents_are_scoped_to_car_and_deleted_with_it(tmp_path):
    car_id = add_test_car("B 123 ABC", "UU1ABCDEFGHIJKLMN")
    other_id = add_test_car("B 456 ABC", "UU2ABCDEFGHIJKLMN")
    source = tmp_path / "talon.pdf"
    content = b"%PDF-1.7\n"
    source.write_bytes(content)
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
    with source.open("wb") as file:
        file.write(b"%PDF-1.7\n")
        file.truncate(MAX_DOCUMENT_SIZE + 1)
    with pytest.raises(ValueError, match="10 MB"):
        add_car_document(car_id, "Talon", source)
    assert not list_car_documents(car_id)
