"""Cars page."""

import sqlite3
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.database.models import (
    add_car,
    delete_car,
    get_all_cars,
    get_clients_for_dropdown,
    update_car,
)
from src.database.models.car_documents import add_car_document, validate_car_document
from src.i18n import tr
from src.pages.car_documents import AddCarDocumentDialog, CarDocumentsDialog
from src.styles import theme
from src.utils import localize_message_box, show_critical, show_warning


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


class CarDialog(QDialog):
    """Dialog for adding or editing a car."""

    def __init__(self, parent=None, car=None):
        super().__init__(parent)
        self.car = car
        self.clients = get_clients_for_dropdown()
        # Sort clients alphabetically by name
        self.clients.sort(key=lambda c: c["name"].lower())
        self._km_updating = False
        self.pending_documents: list[tuple[str, Path]] = []
        self.document_rows: list[QWidget] = []
        self.setup_ui()

        if car:
            self.setWindowTitle(tr("Edit Car"))
            # Set client dropdown
            for i in range(self.client_combo.count()):
                if self.client_combo.itemData(i) == car["client_id"]:
                    self.client_combo.setCurrentIndex(i)
                    break
            self.plate_input.setText(car["plate_number"])
            self.vin_input.setText(car["vin"])
            self.model_input.setText(car["model"])
            km_value = car.get("kilometers", 0)
            if km_value > 0:
                self.kilometers_input.setText(self.format_kilometers(km_value))
        else:
            self.setWindowTitle(tr("Add Car"))

    def setup_ui(self):
        """Setup the dialog UI."""
        self.setMinimumWidth(400)
        self.setStyleSheet(theme.dialog() + theme.line_edit_dialog() + theme.combobox())

        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        # Form
        form_layout = QFormLayout()
        form_layout.setSpacing(10)

        # Client dropdown
        self.client_combo = QComboBox()
        self.client_combo.addItem(tr("-- Select Client --"), None)
        for client in self.clients:
            self.client_combo.addItem(client["name"], client["id"])
        form_layout.addRow(tr("Client:"), self.client_combo)

        self.plate_input = QLineEdit()
        self.plate_input.setPlaceholderText(tr("Enter plate number (e.g., ABC-1234)"))
        form_layout.addRow(tr("Plate Number:"), self.plate_input)

        self.vin_input = QLineEdit()
        self.vin_input.setPlaceholderText(tr("Enter VIN (17 characters)"))
        self.vin_input.setMaxLength(17)
        form_layout.addRow(tr("VIN:"), self.vin_input)

        self.model_input = QLineEdit()
        self.model_input.setPlaceholderText(tr("Enter model (e.g., Audi A4)"))
        form_layout.addRow(tr("Model:"), self.model_input)

        self.kilometers_input = QLineEdit()
        self.kilometers_input.setPlaceholderText(tr("e.g. 120 000"))
        self.kilometers_input.textChanged.connect(self.on_km_text_changed)
        form_layout.addRow(tr("Kilometers:"), self.kilometers_input)

        layout.addLayout(form_layout)

        # Documents are attached when the car is created; existing cars use the
        # Documents button in the cars table.
        if self.car is None:
            layout.addLayout(self._build_documents_section())

        # Buttons
        button_layout = QHBoxLayout()
        button_layout.addStretch()

        cancel_btn = QPushButton(tr("Cancel"))
        cancel_btn.setStyleSheet(theme.button("cancel"))
        cancel_btn.clicked.connect(self.reject)
        button_layout.addWidget(cancel_btn)

        save_btn = QPushButton(tr("Save"))
        save_btn.setStyleSheet(theme.button("primary"))
        save_btn.clicked.connect(self.validate_and_accept)
        button_layout.addWidget(save_btn)

        layout.addLayout(button_layout)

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
        """Pick a file and queue it to be attached once the car is saved."""
        filename, _ = QFileDialog.getOpenFileName(
            self, tr("Choose a document"), "", tr("Documents (*.pdf *.jpg *.jpeg *.png)")
        )
        if not filename:
            return
        path = Path(filename)
        try:
            validate_car_document(path)
        except ValueError as exc:
            show_warning(self, tr("Invalid document"), str(exc))
            return
        except OSError:
            show_critical(self, tr("Error"), tr("The document could not be attached."))
            return

        prompt = AddCarDocumentDialog(path.stem, self)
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

    def on_km_text_changed(self, text):
        """Handle kilometers input change with formatting."""
        if self._km_updating:
            return

        self._km_updating = True

        # Get cursor position before formatting
        cursor_pos = self.kilometers_input.cursorPosition()
        old_text = text

        # Remove all non-digit characters
        digits_only = "".join(c for c in text if c.isdigit())

        # Format with thousand separators
        if digits_only:
            formatted = self.format_kilometers(int(digits_only))
        else:
            formatted = ""

        # Calculate new cursor position
        # Count how many digits were before the cursor in old text
        digits_before_cursor = sum(1 for c in old_text[:cursor_pos] if c.isdigit())

        # Find where to place cursor in new formatted text
        new_cursor_pos = 0
        digit_count = 0
        for i, c in enumerate(formatted):
            if digit_count >= digits_before_cursor:
                break
            if c.isdigit():
                digit_count += 1
            new_cursor_pos = i + 1

        # Update the text
        self.kilometers_input.setText(formatted)
        self.kilometers_input.setCursorPosition(new_cursor_pos)

        self._km_updating = False

    def format_kilometers(self, value) -> str:
        """Format a number with thousand separators (spaces)."""
        try:
            num = int(value)
            # Format with spaces as thousand separators
            formatted = f"{num:,}".replace(",", " ")
            return formatted
        except (ValueError, TypeError):
            return str(value) if value else ""

    def parse_kilometers(self, text: str) -> int:
        """Parse formatted kilometers text to raw number."""
        # Remove all spaces and non-digit characters
        digits = "".join(c for c in text if c.isdigit())
        try:
            return int(digits) if digits else 0
        except ValueError:
            return 0

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.validate_and_accept()
        else:
            super().keyPressEvent(event)

    def validate_and_accept(self):
        """Validate input and accept dialog."""
        client_id = self.client_combo.currentData()
        plate_number = self.plate_input.text().strip()
        vin = self.vin_input.text().strip()
        model = self.model_input.text().strip()
        kilometers_text = self.kilometers_input.text().strip()

        # Validate client selection
        if not client_id:
            show_warning(self, tr("Validation Error"), tr("Please select a client."))
            self.client_combo.setFocus()
            return

        # Validate plate number
        if not plate_number:
            show_warning(self, tr("Validation Error"), tr("Plate number is required."))
            self.plate_input.setFocus()
            return

        # Plate number must contain at least one dash
        if "-" not in plate_number:
            show_warning(
                self,
                tr("Validation Error"),
                tr("Plate number must contain at least one dash (e.g., ABC-1234)."),
            )
            self.plate_input.setFocus()
            return

        # Plate number cannot be only numeric (excluding dashes/spaces)
        plate_alphanumeric = "".join(c for c in plate_number if c.isalnum())
        if plate_alphanumeric.isdigit():
            show_warning(
                self,
                tr("Validation Error"),
                tr("Plate number cannot contain only numbers. It must include letters."),
            )
            self.plate_input.setFocus()
            return

        # Validate VIN
        if not vin:
            show_warning(self, tr("Validation Error"), tr("VIN is required."))
            self.vin_input.setFocus()
            return

        if len(vin) != 17:
            show_warning(self, tr("Validation Error"), tr("VIN must be exactly 17 characters."))
            self.vin_input.setFocus()
            return

        # Validate model
        if not model:
            show_warning(self, tr("Validation Error"), tr("Model is required."))
            self.model_input.setFocus()
            return

        # Validate kilometers
        if not kilometers_text:
            show_warning(self, tr("Validation Error"), tr("Kilometers is required."))
            self.kilometers_input.setFocus()
            return

        kilometers_value = self.parse_kilometers(kilometers_text)
        if kilometers_value < 0:
            show_warning(self, tr("Validation Error"), tr("Kilometers must be a positive number."))
            self.kilometers_input.setFocus()
            return

        self.accept()

    def get_data(self):
        """Get the form data."""
        return {
            "client_id": self.client_combo.currentData(),
            "plate_number": self.plate_input.text().strip().upper(),
            "vin": self.vin_input.text().strip().upper(),
            "model": self.model_input.text().strip(),
            "kilometers": self.parse_kilometers(self.kilometers_input.text()),
        }


class CarsPage(QWidget):
    """Cars page content."""

    def __init__(self):
        super().__init__()
        self.all_cars = []  # Store all cars for filtering
        self.setup_ui()
        self.load_data()

    def showEvent(self, event):
        """Called when the page is shown. Reload data to reflect any changes."""
        super().showEvent(event)
        self.load_data()
        if hasattr(self, "search_input"):
            self.filter_cars(self.search_input.text())

    def setup_ui(self):
        """Setup the cars UI."""
        layout = QVBoxLayout(self)
        layout.setSpacing(20)

        # Header
        header_layout = QHBoxLayout()

        title = QLabel(tr("🚗 Cars"))
        title.setStyleSheet(theme.page_title())
        header_layout.addWidget(title)

        layout.addLayout(header_layout)

        # Toolbar: Search and Action buttons
        toolbar_layout = QHBoxLayout()

        # Search bar
        search_label = QLabel("🔍")
        search_label.setStyleSheet("font-size: 18px;")
        toolbar_layout.addWidget(search_label)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(tr("Search cars by plate, VIN, model or client..."))
        self.search_input.setStyleSheet(theme.search_input())
        self.search_input.textChanged.connect(self.filter_cars)
        toolbar_layout.addWidget(self.search_input)

        toolbar_layout.addSpacing(20)

        # Action buttons
        add_btn = QPushButton(tr("➕ Add Car"))
        add_btn.setStyleSheet(theme.button("success"))
        add_btn.clicked.connect(self.add_car)
        toolbar_layout.addWidget(add_btn)

        layout.addLayout(toolbar_layout)

        # Cars table
        self.cars_table = QTableWidget()
        self.cars_table.setStyleSheet(theme.table())
        self.cars_table.setAlternatingRowColors(True)
        self.cars_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.cars_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.cars_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.cars_table.verticalHeader().setVisible(False)
        self.cars_table.verticalHeader().setDefaultSectionSize(50)
        self.cars_table.setColumnCount(7)
        self.cars_table.setHorizontalHeaderLabels(
            [
                tr("ID"),
                tr("Client"),
                tr("Plate Number"),
                tr("VIN"),
                tr("Model"),
                tr("Kilometers"),
                tr("Actions"),
            ]
        )
        self.cars_table.doubleClicked.connect(self.edit_car)

        layout.addWidget(self.cars_table)

    def load_data(self):
        """Load cars data from the database."""
        self.all_cars = get_all_cars()
        self.display_cars(self.all_cars)

    def filter_cars(self, search_text: str):
        """Filter cars based on search text."""
        search_text = search_text.lower().strip()

        if not search_text:
            filtered = self.all_cars
        else:
            filtered = [
                car
                for car in self.all_cars
                if search_text in car["plate_number"].lower()
                or search_text in car["vin"].lower()
                or search_text in car["model"].lower()
                or search_text in (car.get("client_name") or "").lower()
            ]

        self.display_cars(filtered)

    def display_cars(self, cars: list):
        """Display cars in the table."""
        # Populate table
        self.cars_table.setRowCount(len(cars))

        for row, car in enumerate(cars):
            id_item = QTableWidgetItem(str(car["id"]))
            id_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            id_item.setData(Qt.ItemDataRole.UserRole, car["id"])  # Store ID for reference
            self.cars_table.setItem(row, 0, id_item)

            self.cars_table.setItem(row, 1, QTableWidgetItem(car.get("client_name", "")))
            self.cars_table.setItem(row, 2, QTableWidgetItem(car["plate_number"]))
            self.cars_table.setItem(row, 3, QTableWidgetItem(car["vin"]))
            self.cars_table.setItem(row, 4, QTableWidgetItem(car["model"]))

            km_item = QTableWidgetItem(f"{car.get('kilometers', 0):,} {tr('km')}")
            km_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.cars_table.setItem(row, 5, km_item)

            # Actions column with Edit and Delete buttons
            actions_widget = QWidget()
            actions_widget.setStyleSheet("background-color: transparent;")
            actions_layout = QHBoxLayout(actions_widget)
            actions_layout.setContentsMargins(5, 0, 2, 0)
            actions_layout.setSpacing(5)

            edit_btn = QPushButton("✏️")
            edit_btn.setStyleSheet(theme.button_icon("edit"))
            edit_btn.clicked.connect(lambda checked, c=car: self.edit_car_by_id(c["id"]))
            actions_layout.addWidget(edit_btn)

            delete_btn = QPushButton("🗑️")
            delete_btn.setStyleSheet(theme.button_icon("delete"))
            delete_btn.clicked.connect(lambda checked, c=car: self.delete_car_by_id(c["id"]))
            actions_layout.addWidget(delete_btn)

            documents_btn = QPushButton("📄")
            documents_btn.setStyleSheet(theme.button_icon("edit"))
            documents_btn.setToolTip(tr("Documents"))
            documents_btn.clicked.connect(lambda checked, c=car: self.open_car_documents(c))
            actions_layout.addWidget(documents_btn)

            self.cars_table.setCellWidget(row, 6, actions_widget)

        # Set column widths
        header = self.cars_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.Fixed)
        self.cars_table.setColumnWidth(6, 130)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)

    def open_car_documents(self, car):
        CarDocumentsDialog(car, self).exec()

    def get_selected_car(self):
        """Get the currently selected car."""
        selected_rows = self.cars_table.selectionModel().selectedRows()
        if not selected_rows:
            return None

        row = selected_rows[0].row()
        car_id = self.cars_table.item(row, 0).data(Qt.ItemDataRole.UserRole)

        # Find car in all_cars list
        for car in self.all_cars:
            if car["id"] == car_id:
                return car
        return None

    def add_car(self):
        """Open dialog to add a new car."""
        dialog = CarDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_data()
            try:
                car_id = add_car(
                    data["client_id"],
                    data["plate_number"],
                    data["vin"],
                    data["model"],
                    data["kilometers"],
                )
                failed = self._attach_pending_documents(car_id, dialog.pending_documents)
                self.load_data()
                self.search_input.clear()
                if failed:
                    show_warning(
                        self,
                        tr("Invalid document"),
                        tr("These documents could not be attached: {names}").format(
                            names=", ".join(failed)
                        ),
                    )
            except Exception as e:
                if "UNIQUE constraint failed" in str(e):
                    show_warning(self, tr("Error"), tr("A car with this VIN already exists."))
                else:
                    show_critical(
                        self, tr("Error"), tr("Failed to add car: {error}").format(error=str(e))
                    )

    @staticmethod
    def _attach_pending_documents(car_id: int, documents) -> list[str]:
        """Attach queued documents to a new car; return the names that failed."""
        failed = []
        for name, path in documents:
            try:
                add_car_document(car_id, name, path)
            except (ValueError, OSError, sqlite3.Error):
                failed.append(name)
        return failed

    def edit_car(self):
        """Open dialog to edit the selected car."""
        car = self.get_selected_car()
        if not car:
            show_warning(self, tr("No Selection"), tr("Please select a car to edit."))
            return

        dialog = CarDialog(self, car)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_data()
            try:
                update_car(
                    car["id"],
                    data["client_id"],
                    data["plate_number"],
                    data["vin"],
                    data["model"],
                    data["kilometers"],
                )
                self.load_data()
                self.filter_cars(self.search_input.text())
            except Exception as e:
                if "UNIQUE constraint failed" in str(e):
                    show_warning(self, tr("Error"), tr("A car with this VIN already exists."))
                else:
                    show_critical(
                        self, tr("Error"), tr("Failed to update car: {error}").format(error=str(e))
                    )

    def delete_car(self):
        """Delete the selected car."""
        car = self.get_selected_car()
        if not car:
            show_warning(self, tr("No Selection"), tr("Please select a car to delete."))
            return

        msg_box = QMessageBox(self)
        msg_box.setWindowTitle(tr("Confirm Delete"))
        msg_box.setText(
            tr("Are you sure you want to delete {model} ({plate})?").format(
                model=car["model"], plate=car["plate_number"]
            )
        )
        msg_box.setIcon(QMessageBox.Icon.Question)
        msg_box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        localize_message_box(msg_box)
        msg_box.setDefaultButton(QMessageBox.StandardButton.No)

        msg_box.setStyleSheet(theme.message_box_confirm())

        reply = msg_box.exec()

        if reply == QMessageBox.StandardButton.Yes:
            delete_car(car["id"])
            self.load_data()
            self.filter_cars(self.search_input.text())

    def edit_car_by_id(self, car_id: int):
        """Edit a car by ID (used by row action buttons)."""
        # Find the car in all_cars
        car = next((c for c in self.all_cars if c["id"] == car_id), None)
        if not car:
            return

        dialog = CarDialog(self, car)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_data()
            try:
                update_car(
                    car["id"],
                    data["client_id"],
                    data["plate_number"],
                    data["vin"],
                    data["model"],
                    data["kilometers"],
                )
                self.load_data()
                self.filter_cars(self.search_input.text())
            except Exception as e:
                if "UNIQUE constraint failed" in str(e):
                    show_warning(self, tr("Error"), tr("A car with this VIN already exists."))
                else:
                    show_critical(
                        self, tr("Error"), tr("Failed to update car: {error}").format(error=str(e))
                    )

    def delete_car_by_id(self, car_id: int):
        """Delete a car by ID (used by row action buttons)."""
        # Find the car in all_cars
        car = next((c for c in self.all_cars if c["id"] == car_id), None)
        if not car:
            return

        msg_box = QMessageBox(self)
        msg_box.setWindowTitle(tr("Confirm Delete"))
        msg_box.setText(
            tr("Are you sure you want to delete {model} ({plate})?").format(
                model=car["model"], plate=car["plate_number"]
            )
        )
        msg_box.setIcon(QMessageBox.Icon.Question)
        msg_box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        localize_message_box(msg_box)
        msg_box.setDefaultButton(QMessageBox.StandardButton.No)

        msg_box.setStyleSheet(theme.message_box_confirm())

        reply = msg_box.exec()

        if reply == QMessageBox.StandardButton.Yes:
            delete_car(car_id)
            self.load_data()
            self.filter_cars(self.search_input.text())
