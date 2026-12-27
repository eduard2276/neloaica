"""Document list and preview for a single car."""

import sqlite3
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSaveFile, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from src.database.models.car_documents import (
    add_car_document,
    delete_car_document,
    get_car_document,
    list_car_documents,
    update_car_document,
)
from src.styles import theme
from src.utils import show_critical, show_warning

DOCUMENT_FILTER = "Documente (*.pdf *.jpg *.jpeg *.png)"


class EditCarDocumentDialog(QDialog):
    def __init__(self, document, parent=None):
        super().__init__(parent)
        self.replacement = None
        self.setWindowTitle("Editează documentul")
        self.setStyleSheet(theme.dialog() + theme.line_edit_dialog())
        self.resize(540, 180)

        form = QFormLayout(self)
        self.name = QLineEdit(document["name"])
        form.addRow("Nume", self.name)
        self.filename = QLabel(document["original_filename"])
        self.filename.setTextFormat(Qt.TextFormat.PlainText)
        self.filename.setWordWrap(True)
        form.addRow("Fișier", self.filename)

        replace = QPushButton("Alege alt fișier")
        replace.setStyleSheet(theme.button("gray"))
        replace.clicked.connect(self.choose_replacement)
        form.addRow(replace)

        actions = QHBoxLayout()
        cancel = QPushButton("Anulează")
        cancel.setStyleSheet(theme.button("cancel"))
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        save = QPushButton("Salvează")
        save.setStyleSheet(theme.button("primary"))
        save.clicked.connect(self.accept)
        actions.addWidget(save)
        form.addRow(actions)

    def choose_replacement(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Alege documentul", "", DOCUMENT_FILTER)
        if filename:
            self.replacement = Path(filename)
            self.filename.setText(self.replacement.name)


class CarDocumentsDialog(QDialog):
    def __init__(self, car: dict, parent=None):
        super().__init__(parent)
        self.car_id = car["id"]
        self.setWindowTitle("Documente mașină")
        self.setStyleSheet(theme.dialog())
        self.resize(900, 420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        heading = QLabel(f"Documente · {car['plate_number']}")
        heading.setTextFormat(Qt.TextFormat.PlainText)
        heading.setStyleSheet(theme.page_title())
        layout.addWidget(heading)

        self.status = QLabel()
        layout.addWidget(self.status)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Nume", "Fișier", "Data adăugării (UTC)"])
        self.table.setStyleSheet(theme.table())
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self.update_actions)
        self.table.doubleClicked.connect(self.open_document)
        layout.addWidget(self.table)

        actions = QHBoxLayout()
        add = QPushButton("Adaugă document")
        add.setStyleSheet(theme.button("success"))
        add.clicked.connect(self.attach_document)
        actions.addWidget(add)
        actions.addStretch()

        self.open_button = QPushButton("Deschide")
        self.open_button.setStyleSheet(theme.button("primary"))
        self.open_button.clicked.connect(self.open_document)
        actions.addWidget(self.open_button)

        self.save_button = QPushButton("Salvează o copie")
        self.save_button.setStyleSheet(theme.button("gray"))
        self.save_button.clicked.connect(self.save_document)
        actions.addWidget(self.save_button)
        self.edit_button = QPushButton("Editează")
        self.edit_button.setStyleSheet(theme.button("primary"))
        self.edit_button.clicked.connect(self.edit_document)
        actions.addWidget(self.edit_button)

        self.delete_button = QPushButton("Șterge")
        self.delete_button.setStyleSheet(theme.button("danger"))
        self.delete_button.clicked.connect(self.delete_document)
        actions.addWidget(self.delete_button)
        layout.addLayout(actions)

        self.reload_documents()

    def reload_documents(self):
        documents = list_car_documents(self.car_id)
        self.table.clearContents()
        self.table.setRowCount(len(documents))
        for row, document in enumerate(documents):
            name = QTableWidgetItem(document["name"])
            name.setData(Qt.ItemDataRole.UserRole, document["id"])
            self.table.setItem(row, 0, name)
            self.table.setItem(row, 1, QTableWidgetItem(document["original_filename"]))
            self.table.setItem(row, 2, QTableWidgetItem(document["added_at"]))

        if documents:
            self.status.setText("Selectează un document ca să-l deschizi sau să salvezi o copie.")
            self.table.selectRow(0)
        else:
            self.status.setText("Mașina nu are încă documente atașate.")
        self.update_actions()

    def update_actions(self):
        selected = bool(self.table.selectionModel().selectedRows())
        self.open_button.setEnabled(selected)
        self.save_button.setEnabled(selected)
        self.edit_button.setEnabled(selected)
        self.delete_button.setEnabled(selected)

    def attach_document(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Alege documentul", "", DOCUMENT_FILTER)
        if not filename:
            return

        path = Path(filename)
        prompt = QInputDialog(self)
        prompt.setWindowTitle("Adaugă document")
        prompt.setLabelText("Nume")
        prompt.setTextValue(path.stem)
        prompt.setOkButtonText("Adaugă")
        prompt.setCancelButtonText("Anulează")
        prompt.setStyleSheet(theme.dialog() + theme.line_edit_dialog())
        if prompt.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            add_car_document(self.car_id, prompt.textValue(), path)
        except ValueError as exc:
            show_warning(self, "Document invalid", str(exc))
            return
        except (OSError, sqlite3.Error):
            show_critical(self, "Eroare", "Documentul nu a putut fi atașat.")
            return
        self.reload_documents()

    def selected_document(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        item = self.table.item(rows[0].row(), 0)
        if item is None:
            return None
        document = get_car_document(self.car_id, item.data(Qt.ItemDataRole.UserRole))
        if document is None:
            self.reload_documents()
            show_warning(self, "Document indisponibil", "Documentul nu mai este disponibil.")
        return document

    def edit_document(self):
        document = self.selected_document()
        if document is None:
            return
        editor = EditCarDocumentDialog(document, self)
        if editor.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            changed = update_car_document(
                self.car_id, document["id"], editor.name.text(), editor.replacement
            )
        except ValueError as exc:
            show_warning(self, "Document invalid", str(exc))
            return
        except (OSError, sqlite3.Error):
            show_critical(self, "Eroare", "Modificările nu au putut fi salvate.")
            return
        self.reload_documents()
        if not changed:
            show_warning(self, "Document indisponibil", "Documentul nu mai este disponibil.")

    def delete_document(self):
        document = self.selected_document()
        if document is None:
            return
        prompt = QMessageBox(self)
        prompt.setWindowTitle("Confirmă ștergerea")
        prompt.setTextFormat(Qt.TextFormat.PlainText)
        prompt.setText(f"Ștergi documentul «{document['name']}»?")
        prompt.setIcon(QMessageBox.Icon.Question)
        prompt.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        prompt.setDefaultButton(QMessageBox.StandardButton.No)
        prompt.button(QMessageBox.StandardButton.Yes).setText("Șterge")
        prompt.button(QMessageBox.StandardButton.No).setText("Anulează")
        prompt.setStyleSheet(theme.message_box_confirm())
        if prompt.exec() != QMessageBox.StandardButton.Yes:
            return
        try:
            delete_car_document(self.car_id, document["id"])
        except sqlite3.Error:
            show_critical(self, "Eroare", "Documentul nu a putut fi șters.")
            return
        self.reload_documents()

    def open_document(self):
        document = self.selected_document()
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
                show_warning(self, "Previzualizare indisponibilă", "PDF-ul nu poate fi deschis.")
                return
            view = QPdfView(preview)
            view.setDocument(pdf)
            view.setPageMode(QPdfView.PageMode.MultiPage)
            view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
            layout.addWidget(view)
        else:
            pixmap = QPixmap()
            if not pixmap.loadFromData(document["content"]):
                show_warning(self, "Previzualizare indisponibilă", "Imaginea nu se poate deschide.")
                return
            image = QLabel()
            image.setAlignment(Qt.AlignmentFlag.AlignCenter)
            image.setPixmap(pixmap)
            scroll = QScrollArea()
            scroll.setWidget(image)
            scroll.setWidgetResizable(True)
            layout.addWidget(scroll)

        preview.exec()

    def save_document(self):
        document = self.selected_document()
        if document is None:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self, "Salvează o copie", document["original_filename"]
        )
        if not filename:
            return

        output = QSaveFile(filename)
        content = document["content"]
        if not output.open(QIODevice.OpenModeFlag.WriteOnly):
            show_critical(self, "Eroare", "Fișierul nu a putut fi salvat.")
        elif output.write(content) != len(content):
            output.cancelWriting()
            show_critical(self, "Eroare", "Fișierul nu a putut fi salvat.")
        elif not output.commit():
            show_critical(self, "Eroare", "Fișierul nu a putut fi salvat.")
