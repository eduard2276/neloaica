"""Document list, preview and "add documents" section shared by cars and clients.

Cars and clients have exactly the same document feature, so the UI lives here once:

* :class:`DocumentsDialog`: table with Open / Save a copy / Edit / Delete per row.
* :class:`AddDocumentDialog` / :class:`EditDocumentDialog`: name prompts.
* :class:`PendingDocumentsMixin`: the "Documents" section of the *Add* dialogs, where files are
  queued and attached once the new record is saved.
* :class:`ElidedLabel`: single-line label that shows "..." instead of growing.

Each entity only supplies a :class:`DocumentStore` (its database functions) and its own texts.
"""

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QBuffer, QByteArray, QDateTime, QIODevice, QSaveFile, Qt, QTimeZone
from PySide6.QtGui import QPixmap
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.i18n import tr
from src.styles import theme
from src.utils import localize_message_box, show_critical, show_warning

_ROMANIA_TZ = QTimeZone(b"Europe/Bucharest")


def to_romania_time(utc_text: str) -> str:
    """Convert a stored UTC timestamp (SQLite CURRENT_TIMESTAMP) to Romania local time."""
    try:
        moment = datetime.strptime(utc_text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return utc_text or ""
    local = QDateTime.fromSecsSinceEpoch(int(moment.timestamp()), _ROMANIA_TZ)
    return local.toString("yyyy-MM-dd HH:mm:ss")


@dataclass(frozen=True)
class DocumentStore:
    """The database functions of one kind of document (cars, clients, ...)."""

    list_documents: Callable
    get_document: Callable
    add_document: Callable
    update_document: Callable
    delete_document: Callable


class ElidedLabel(QLabel):
    """Single-line label that shows "..." instead of growing when the text is too long."""

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self._full_text = text
        self.setToolTip(text)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self._elide()

    def _elide(self):
        metrics = self.fontMetrics()
        self.setText(metrics.elidedText(self._full_text, Qt.TextElideMode.ElideRight, self.width()))

    def resizeEvent(self, event):  # noqa: N802 (Qt naming)
        super().resizeEvent(event)
        self._elide()


class AddDocumentDialog(QDialog):
    """Name prompt shown after a file is chosen, styled like the other forms."""

    def __init__(self, suggested_name: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Add document"))
        self.setMinimumWidth(400)
        self.setStyleSheet(theme.dialog() + theme.line_edit_dialog())

        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        form = QFormLayout()
        form.setSpacing(10)
        self.name = QLineEdit(suggested_name)
        self.name.setPlaceholderText(tr("Document name"))
        form.addRow(tr("Name:"), self.name)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton(tr("Cancel"))
        cancel.setStyleSheet(theme.button("cancel"))
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        add = QPushButton(tr("Add"))
        add.setStyleSheet(theme.button("success"))
        add.clicked.connect(self.accept)
        buttons.addWidget(add)
        layout.addLayout(buttons)

    def keyPressEvent(self, event):  # noqa: N802 (Qt naming)
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.accept()
        else:
            super().keyPressEvent(event)


class EditDocumentDialog(QDialog):
    def __init__(self, document, parent=None):
        super().__init__(parent)
        self.replacement = None
        self.setWindowTitle(tr("Edit document"))
        self.setStyleSheet(theme.dialog() + theme.line_edit_dialog())
        self.resize(540, 180)

        form = QFormLayout(self)
        self.name = QLineEdit(document["name"])
        form.addRow(tr("Name"), self.name)
        self.filename = QLabel(document["original_filename"])
        self.filename.setTextFormat(Qt.TextFormat.PlainText)
        self.filename.setWordWrap(True)
        form.addRow(tr("File"), self.filename)

        replace = QPushButton(tr("Choose another file"))
        replace.setStyleSheet(theme.button("gray"))
        replace.clicked.connect(self.choose_replacement)
        form.addRow(replace)

        actions = QHBoxLayout()
        cancel = QPushButton(tr("Cancel"))
        cancel.setStyleSheet(theme.button("cancel"))
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        save = QPushButton(tr("Save"))
        save.setStyleSheet(theme.button("primary"))
        save.clicked.connect(self.accept)
        actions.addWidget(save)
        form.addRow(actions)

    def choose_replacement(self):
        filename, _ = QFileDialog.getOpenFileName(
            self,
            tr("Choose a document"),
            "",
            tr("Documents (*.pdf *.jpg *.jpeg *.png)"),
        )
        if filename:
            self.replacement = Path(filename)
            self.filename.setText(self.replacement.name)


class DocumentsDialog(QDialog):
    """Documents of one record (a car, a client...): list, preview, edit, save a copy, delete."""

    def __init__(
        self,
        owner_id: int,
        store: DocumentStore,
        *,
        window_title: str,
        heading: str,
        empty_text: str,
        parent=None,
    ):
        super().__init__(parent)
        self.owner_id = owner_id
        self._store = store
        self._empty_text = empty_text
        self.setWindowTitle(window_title)
        self.setStyleSheet(theme.dialog())
        self.resize(900, 420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title = QLabel(heading)
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setStyleSheet(theme.page_title())
        layout.addWidget(title)

        self.status = QLabel()
        layout.addWidget(self.status)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([tr("Name"), tr("File"), tr("Added"), tr("Actions")])
        self.table.setStyleSheet(theme.table())
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(3, 190)
        self.table.doubleClicked.connect(
            lambda index: self.open_document(self._row_id(index.row()))
        )
        layout.addWidget(self.table)

        actions = QHBoxLayout()
        add = QPushButton(tr("Add document"))
        add.setStyleSheet(theme.button("success"))
        add.clicked.connect(self.attach_document)
        actions.addWidget(add)
        actions.addStretch()

        layout.addLayout(actions)

        self.reload_documents()

    def reload_documents(self):
        documents = self._store.list_documents(self.owner_id)
        self.table.clearContents()
        self.table.setRowCount(len(documents))
        for row, document in enumerate(documents):
            name = QTableWidgetItem(document["name"])
            name.setData(Qt.ItemDataRole.UserRole, document["id"])
            self.table.setItem(row, 0, name)
            self.table.setItem(row, 1, QTableWidgetItem(document["original_filename"]))
            self.table.setItem(row, 2, QTableWidgetItem(to_romania_time(document["added_at"])))
            self.table.setCellWidget(row, 3, self._actions_cell(document["id"]))

        if documents:
            self.status.setText(tr("Use the actions column to open, edit, save a copy or delete."))
            self.table.selectRow(0)
        else:
            self.status.setText(self._empty_text)

    def _actions_cell(self, document_id: int) -> QWidget:
        """Open / save a copy / edit / delete buttons for one table row."""
        cell = QWidget()
        cell.setStyleSheet("background-color: transparent;")
        layout = QHBoxLayout(cell)
        layout.setContentsMargins(5, 0, 2, 0)
        layout.setSpacing(5)
        for icon, tooltip, variant, handler in (
            ("📂", tr("Open"), "edit", self.open_document),
            ("💾", tr("Save a copy"), "edit", self.save_document),
            ("✏️", tr("Edit"), "edit", self.edit_document),
            ("🗑️", tr("Delete"), "delete", self.delete_document),
        ):
            button = QPushButton(icon)
            button.setStyleSheet(theme.button_icon(variant))
            button.setToolTip(tooltip)
            button.clicked.connect(lambda checked=False, h=handler, i=document_id: h(i))
            layout.addWidget(button)
        return cell

    def _row_id(self, row: int):
        item = self.table.item(row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def attach_document(self):
        filename, _ = QFileDialog.getOpenFileName(
            self,
            tr("Choose a document"),
            "",
            tr("Documents (*.pdf *.jpg *.jpeg *.png)"),
        )
        if not filename:
            return

        path = Path(filename)
        prompt = AddDocumentDialog(path.stem, self)
        if prompt.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._store.add_document(self.owner_id, prompt.name.text(), path)
        except ValueError as exc:
            show_warning(self, tr("Invalid document"), str(exc))
            return
        except (OSError, sqlite3.Error):
            show_critical(self, tr("Error"), tr("The document could not be attached."))
            return
        self.reload_documents()

    def selected_document(self, document_id=None):
        """Load a document by id, or the selected row's document when no id is given."""
        if document_id is None:
            rows = self.table.selectionModel().selectedRows()
            if not rows:
                return None
            document_id = self._row_id(rows[0].row())
            if document_id is None:
                return None
        document = self._store.get_document(self.owner_id, document_id)
        if document is None:
            self.reload_documents()
            show_warning(
                self, tr("Document unavailable"), tr("The document is no longer available.")
            )
        return document

    def edit_document(self, document_id=None):
        document = self.selected_document(document_id)
        if document is None:
            return
        editor = EditDocumentDialog(document, self)
        if editor.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            changed = self._store.update_document(
                self.owner_id, document["id"], editor.name.text(), editor.replacement
            )
        except ValueError as exc:
            show_warning(self, tr("Invalid document"), str(exc))
            return
        except (OSError, sqlite3.Error):
            show_critical(self, tr("Error"), tr("The changes could not be saved."))
            return
        self.reload_documents()
        if not changed:
            show_warning(
                self, tr("Document unavailable"), tr("The document is no longer available.")
            )

    def delete_document(self, document_id=None):
        document = self.selected_document(document_id)
        if document is None:
            return
        prompt = QMessageBox(self)
        prompt.setWindowTitle(tr("Confirm deletion"))
        prompt.setTextFormat(Qt.TextFormat.PlainText)
        prompt.setText(tr('Delete the document "{name}"?').format(name=document["name"]))
        prompt.setIcon(QMessageBox.Icon.Question)
        prompt.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        localize_message_box(prompt)
        prompt.setDefaultButton(QMessageBox.StandardButton.No)
        prompt.button(QMessageBox.StandardButton.Yes).setText(tr("Delete"))
        prompt.button(QMessageBox.StandardButton.No).setText(tr("Cancel"))
        prompt.setStyleSheet(theme.message_box_confirm())
        if prompt.exec() != QMessageBox.StandardButton.Yes:
            return
        try:
            self._store.delete_document(self.owner_id, document["id"])
        except sqlite3.Error:
            show_critical(self, tr("Error"), tr("The document could not be deleted."))
            return
        self.reload_documents()

    def open_document(self, document_id=None):
        document = self.selected_document(document_id)
        if document is None:
            return
        preview = QDialog(self)
        preview.setWindowTitle(document["name"])
        preview.setStyleSheet(theme.dialog())
        preview.resize(780, 600)
        layout = QVBoxLayout(preview)

        if document["media_type"] == "application/pdf":
            buffer = QBuffer(preview)
            buffer.setData(QByteArray(document["content"]))
            buffer.open(QIODevice.OpenModeFlag.ReadOnly)
            pdf = QPdfDocument(preview)
            pdf.load(buffer)
            if pdf.status() == QPdfDocument.Status.Error:
                show_warning(self, tr("Preview unavailable"), tr("The PDF cannot be opened."))
                return
            view = QPdfView(preview)
            view.setDocument(pdf)
            view.setPageMode(QPdfView.PageMode.MultiPage)
            view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
            layout.addWidget(view)
        else:
            pixmap = QPixmap()
            if not pixmap.loadFromData(document["content"]):
                show_warning(self, tr("Preview unavailable"), tr("The image cannot be opened."))
                return
            image = QLabel()
            image.setAlignment(Qt.AlignmentFlag.AlignCenter)
            image.setPixmap(pixmap)
            scroll = QScrollArea()
            scroll.setWidget(image)
            scroll.setWidgetResizable(True)
            layout.addWidget(scroll)

        preview.exec()

    def save_document(self, document_id=None):
        document = self.selected_document(document_id)
        if document is None:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self, tr("Save a copy"), document["original_filename"]
        )
        if not filename:
            return

        output = QSaveFile(filename)
        content = document["content"]
        if not output.open(QIODevice.OpenModeFlag.WriteOnly):
            show_critical(self, tr("Error"), tr("The file could not be saved."))
        elif output.write(content) != len(content):
            output.cancelWriting()
            show_critical(self, tr("Error"), tr("The file could not be saved."))
        elif not output.commit():
            show_critical(self, tr("Error"), tr("The file could not be saved."))


class PendingDocumentsMixin:
    """The "Documents" section of an *Add* dialog.

    Files are validated and queued (name + path) while the record does not exist yet; the page
    attaches them after the record is saved. A subclass sets ``validate_document``.
    Call :meth:`_init_pending_documents` before building the UI.
    """

    #: Raises ValueError (bad file) or OSError (unreadable) for a file that cannot be attached.
    validate_document = staticmethod(lambda path: None)

    def _init_pending_documents(self):
        self.pending_documents: list[tuple[str, Path]] = []
        self.document_rows: list[QWidget] = []

    def _build_documents_section(self) -> QVBoxLayout:
        section = QVBoxLayout()
        section.setSpacing(8)
        section.addWidget(QLabel(tr("Documents:")))

        # One row per queued document: its name and its own delete button.
        self.documents_layout = QVBoxLayout()
        self.documents_layout.setSpacing(4)
        section.addLayout(self.documents_layout)

        row = QHBoxLayout()
        add_btn = QPushButton(tr("Add document"))
        add_btn.setStyleSheet(theme.button("success"))
        add_btn.clicked.connect(self.add_pending_document)
        row.addWidget(add_btn)
        row.addStretch()
        section.addLayout(row)
        return section

    def add_pending_document(self):
        """Pick a file and queue it to be attached once the record is saved."""
        filename, _ = QFileDialog.getOpenFileName(
            self, tr("Choose a document"), "", tr("Documents (*.pdf *.jpg *.jpeg *.png)")
        )
        if not filename:
            return
        path = Path(filename)
        try:
            self.validate_document(path)
        except ValueError as exc:
            show_warning(self, tr("Invalid document"), str(exc))
            return
        except OSError:
            show_critical(self, tr("Error"), tr("The document could not be attached."))
            return

        prompt = AddDocumentDialog(path.stem, self)
        if prompt.exec() != QDialog.DialogCode.Accepted:
            return
        name = prompt.name.text().strip()
        if not name:
            show_warning(self, tr("Invalid document"), tr("Enter a name for the document."))
            return
        self.pending_documents.append((name, path))
        self._add_document_row(f"{name} — {path.name}")

    def _add_document_row(self, text: str):
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(8)

        label = ElidedLabel(text)
        label.setStyleSheet("color: #2c3e50; font-size: 14px;")
        row_layout.addWidget(label, 1)

        delete_btn = QPushButton("🗑️")
        delete_btn.setStyleSheet(theme.button_icon("delete"))
        delete_btn.setToolTip(tr("Delete"))
        delete_btn.clicked.connect(lambda checked=False, r=row: self.remove_pending_document(r))
        row_layout.addWidget(delete_btn)

        self.document_rows.append(row)
        self.documents_layout.addWidget(row)

    def remove_pending_document(self, row: QWidget):
        index = self.document_rows.index(row)
        del self.document_rows[index]
        del self.pending_documents[index]
        self.documents_layout.removeWidget(row)
        row.deleteLater()


def attach_pending_documents(add_document: Callable, owner_id: int, documents) -> list[str]:
    """Attach queued ``(name, path)`` documents to a new record; return the names that failed."""
    failed = []
    for name, path in documents:
        try:
            add_document(owner_id, name, path)
        except (ValueError, OSError, sqlite3.Error):
            failed.append(name)
    return failed
