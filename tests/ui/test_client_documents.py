"""Exercise client documents (same behaviour as vehicle documents) on an isolated database."""

import pytest
from PySide6.QtGui import QImage, QPainter, QPdfWriter
from PySide6.QtWidgets import QDialog, QFileDialog, QLabel, QMessageBox, QPushButton

from src.database.connection import DatabaseConnection
from src.database.models import add_client
from src.database.models.car_documents import MAX_DOCUMENT_SIZE
from src.database.models.client_documents import (
    add_client_document,
    get_client_document,
    list_client_documents,
)
from src.pages.entity_documents import AddDocumentDialog, EditDocumentDialog


def write_test_pdf(path):
    writer = QPdfWriter(str(path))
    painter = QPainter(writer)
    painter.drawText(100, 100, "Document de proba")
    painter.end()


def write_test_png(path):
    picture = QImage(40, 30, QImage.Format.Format_RGB32)
    picture.fill(0xFF66A0CF)
    assert picture.save(str(path))


def row_button(dialog, row, tooltip):
    cell = dialog.table.cellWidget(row, 3)
    return next(b for b in cell.findChildren(QPushButton) if b.toolTip() == tooltip)


def make_client(first="Ion", last="Popescu"):
    return add_client(first, last, "Str. Test 1")


def client_dict(client_id, first="Ion", last="Popescu"):
    return {"id": client_id, "first_name": first, "last_name": last}


def test_documents_are_scoped_to_client_and_deleted_with_it(qapp, tmp_path):
    client_id = make_client()
    other_id = make_client("Ana", "Ionescu")
    source = tmp_path / "ci.pdf"
    write_test_pdf(source)
    document_id = add_client_document(client_id, "CI", source)
    assert get_client_document(other_id, document_id) is None
    assert get_client_document(client_id, document_id)["content"] == source.read_bytes()
    assert list_client_documents(other_id) == []

    db = DatabaseConnection()
    with db.connection:
        db.execute("DELETE FROM clients WHERE id = ?", (client_id,))
    assert not list_client_documents(client_id)


def test_rejects_mismatched_corrupt_and_oversized_files(tmp_path):
    client_id = make_client()
    source = tmp_path / "ci.pdf"
    source.write_bytes(b"not a PDF")
    with pytest.raises(ValueError, match="selected format"):
        add_client_document(client_id, "CI", source)
    source.write_bytes(b"%PDF-1.7\ncorrupt")
    with pytest.raises(ValueError, match="damaged"):
        add_client_document(client_id, "CI", source)
    with source.open("wb") as file:
        file.write(b"%PDF-1.7\n")
        file.truncate(MAX_DOCUMENT_SIZE + 1)
    with pytest.raises(ValueError, match="10 MB"):
        add_client_document(client_id, "CI", source)
    assert not list_client_documents(client_id)


def test_documents_button_opens_dialog_from_clients_table(qtbot, tmp_path, monkeypatch):
    from src.pages.client_documents import ClientDocumentsDialog
    from src.pages.clients import ClientsPage

    client_id = make_client()
    source = tmp_path / "ci.pdf"
    write_test_pdf(source)
    add_client_document(client_id, "CI", source)

    opened = []
    monkeypatch.setattr(ClientDocumentsDialog, "exec", lambda self: opened.append(self))
    page = ClientsPage()
    qtbot.addWidget(page)
    cell = page.clients_table.cellWidget(0, 4)
    button = next(b for b in cell.findChildren(QPushButton) if b.toolTip() == "Documents")
    button.click()
    assert len(opened) == 1
    assert opened[0].client_id == client_id
    assert opened[0].table.rowCount() == 1
    assert any("Ion Popescu" in label.text() for label in opened[0].findChildren(QLabel))


def test_dialog_lists_saves_edits_and_deletes(qtbot, tmp_path, monkeypatch):
    from src.pages.client_documents import ClientDocumentsDialog

    client_id = make_client()
    source = tmp_path / "ci.pdf"
    write_test_pdf(source)
    content = source.read_bytes()
    document_id = add_client_document(client_id, "CI", source)

    dialog = ClientDocumentsDialog(client_dict(client_id))
    qtbot.addWidget(dialog)
    assert dialog.table.rowCount() == 1
    assert dialog.table.item(0, 0).text() == "CI"

    # Save a copy
    copy = tmp_path / "copie.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(copy), ""))
    row_button(dialog, 0, "Save a copy").click()
    assert copy.read_bytes() == content

    # Edit (rename)
    def rename(editor):
        editor.name.setText("CI nou")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(EditDocumentDialog, "exec", rename)
    row_button(dialog, 0, "Edit").click()
    assert dialog.table.item(0, 0).text() == "CI nou"

    # Delete: No keeps, Yes removes
    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.StandardButton.No)
    row_button(dialog, 0, "Delete").click()
    assert get_client_document(client_id, document_id) is not None
    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.StandardButton.Yes)
    row_button(dialog, 0, "Delete").click()
    assert dialog.table.rowCount() == 0
    assert get_client_document(client_id, document_id) is None


def test_each_row_button_acts_on_its_own_row(qtbot, tmp_path, monkeypatch):
    from src.pages.client_documents import ClientDocumentsDialog

    client_id = make_client()
    source = tmp_path / "a.pdf"
    write_test_pdf(source)
    for name in ("Primul", "Al doilea"):
        add_client_document(client_id, name, source)
    dialog = ClientDocumentsDialog(client_dict(client_id))
    qtbot.addWidget(dialog)
    assert dialog.table.rowCount() == 2
    assert len(dialog.table.cellWidget(0, 3).findChildren(QPushButton)) == 4

    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.StandardButton.Yes)
    doomed = dialog.table.item(1, 0).text()
    kept = dialog.table.item(0, 0).text()
    row_button(dialog, 1, "Delete").click()
    assert [d["name"] for d in list_client_documents(client_id)] == [kept]
    assert doomed != kept


def test_empty_state_text(qtbot):
    from src.pages.client_documents import ClientDocumentsDialog

    dialog = ClientDocumentsDialog(client_dict(make_client()))
    qtbot.addWidget(dialog)
    assert dialog.table.rowCount() == 0
    assert "no documents" in dialog.status.text()


def test_invalid_attachment_is_rejected(qtbot, tmp_path, monkeypatch):
    from src.pages.client_documents import ClientDocumentsDialog

    client_id = make_client()
    source = tmp_path / "ci.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\ncorrupt")
    dialog = ClientDocumentsDialog(client_dict(client_id))
    qtbot.addWidget(dialog)
    warnings = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(source), ""))
    monkeypatch.setattr(AddDocumentDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(
        "src.pages.entity_documents.show_warning", lambda *a: warnings.append(a[-1])
    )
    dialog.attach_document()
    assert len(warnings) == 1
    assert not list_client_documents(client_id)


def test_documents_can_be_queued_while_creating_a_client(qtbot, tmp_path, monkeypatch):
    from src.pages.clients import ClientDialog, ClientsPage

    source = tmp_path / "ci.png"
    write_test_png(source)
    dialog = ClientDialog()
    qtbot.addWidget(dialog)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(source), ""))

    def enter_name(prompt):
        prompt.name.setText("CI")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(AddDocumentDialog, "exec", enter_name)
    dialog.add_pending_document()
    dialog.add_pending_document()
    assert len(dialog.document_rows) == 2
    dialog.document_rows[1].findChild(QPushButton).click()
    assert dialog.pending_documents == [("CI", source)]

    client_id = make_client()
    assert ClientsPage._attach_pending_documents(client_id, dialog.pending_documents) == []
    assert [d["name"] for d in list_client_documents(client_id)] == ["CI"]

    broken = tmp_path / "broken.png"
    broken.write_bytes(b"nope")
    assert ClientsPage._attach_pending_documents(client_id, [("Bad", broken)]) == ["Bad"]


def test_add_client_flow_attaches_documents_and_keeps_client_on_failure(
    qtbot, tmp_path, monkeypatch
):
    from src.database.models import get_all_clients
    from src.pages.clients import ClientDialog, ClientsPage

    good = tmp_path / "ci.png"
    write_test_png(good)
    broken = tmp_path / "bad.png"
    broken.write_bytes(b"nope")

    def fake_exec(self):
        self.pending_documents.extend([("CI", good), ("Bad", broken)])
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(ClientDialog, "exec", fake_exec)
    monkeypatch.setattr(
        ClientDialog,
        "get_data",
        lambda self: {"first_name": "Nou", "last_name": "Client", "address": "X"},
    )
    warnings = []
    monkeypatch.setattr("src.pages.clients.show_warning", lambda *a: warnings.append(a[-1]))
    page = ClientsPage()
    qtbot.addWidget(page)
    page.add_client()

    created = next(c for c in get_all_clients() if c["last_name"] == "Client")
    assert [d["name"] for d in list_client_documents(created["id"])] == ["CI"]
    assert len(warnings) == 1 and "Bad" in warnings[0]


def test_cancelled_add_client_creates_nothing(qtbot, monkeypatch):
    from src.database.models import get_all_clients
    from src.pages.clients import ClientDialog, ClientsPage

    monkeypatch.setattr(ClientDialog, "exec", lambda self: QDialog.DialogCode.Rejected)
    page = ClientsPage()
    qtbot.addWidget(page)
    before = len(get_all_clients())
    page.add_client()
    assert len(get_all_clients()) == before


def test_edit_client_dialog_has_no_documents_section():
    from src.pages.clients import ClientDialog

    client = {"id": 1, "first_name": "A", "last_name": "B", "address": ""}
    assert not hasattr(ClientDialog(client=client), "documents_layout")


def test_added_time_is_romania_local_time():
    from src.pages.entity_documents import to_romania_time

    assert to_romania_time("2026-12-28 12:00:00") == "2026-12-28 14:00:00"
    assert to_romania_time("2026-07-01 12:00:00") == "2026-07-01 15:00:00"


def test_romanian_translations_exist():
    from src import i18n

    for text in (
        "Client documents",
        "Documents · {name}",
        "This client has no documents yet.",
    ):
        assert i18n.ROMANIAN[text]
