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
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from src.database.models.car_documents import add_car_document, get_car_document, list_car_documents
from src.styles import theme
from src.utils import show_critical, show_warning


class CarDocumentsDialog(QDialog):
    def __init__(self, car: dict, parent=None):
        super().__init__(parent)
        self.car_id = car["id"]
        self.setWindowTitle("Documente mașină")
        self.resize(820, 420)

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
        self.open_button.clicked.connect(self.open_document)
        actions.addWidget(self.open_button)

        self.save_button = QPushButton("Salvează o copie")
        self.save_button.clicked.connect(self.save_document)
        actions.addWidget(self.save_button)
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

    def attach_document(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, "Alege documentul", "", "Documente (*.pdf *.jpg *.jpeg *.png)"
        )
        if not filename:
            return

        path = Path(filename)
        name, accepted = QInputDialog.getText(self, "Adaugă document", "Nume", text=path.stem)
        if not accepted:
            return
        try:
            add_car_document(self.car_id, name, path)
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

    def open_document(self):
        document = self.selected_document()
        if document is None:
            return
        preview = QDialog(self)
        preview.setWindowTitle(document["name"])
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
