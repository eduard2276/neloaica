"""Billable parts section - Parts used in repair with units and pricing."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.database.models.parts import add_part as add_part_to_db
from src.database.models.parts import get_all_parts, get_part_by_name
from src.i18n import tr
from src.styles import theme
from src.utils import show_critical, show_info, show_warning
from src.widgets import NoScrollComboBox


class AddPartDialog(QDialog):
    """Dialog for adding a new part to the database."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Add New Part"))
        self.setup_ui()

    def setup_ui(self):
        """Set up the dialog UI."""
        self.setModal(True)
        self.setMinimumWidth(400)

        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        # Form layout
        form_layout = QFormLayout()
        form_layout.setSpacing(15)
        form_layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        # Part Name field
        self.part_name_edit = QLineEdit()
        self.part_name_edit.setPlaceholderText(tr("Enter part name"))
        self.part_name_edit.setMinimumHeight(35)
        form_layout.addRow(tr("Part:"), self.part_name_edit)

        layout.addLayout(form_layout)

        # Buttons
        button_layout = QHBoxLayout()
        button_layout.setSpacing(10)

        self.save_button = QPushButton(tr("Save"))
        self.save_button.setMinimumHeight(40)
        self.save_button.clicked.connect(self.accept)

        self.cancel_button = QPushButton(tr("Cancel"))
        self.cancel_button.setMinimumHeight(40)
        self.cancel_button.clicked.connect(self.reject)

        button_layout.addStretch()
        button_layout.addWidget(self.cancel_button)
        button_layout.addWidget(self.save_button)

        layout.addLayout(button_layout)

        # Styling
        self.setStyleSheet(theme.dialog() + theme.line_edit_dialog())
        self.save_button.setStyleSheet(theme.button("success"))
        self.cancel_button.setStyleSheet(theme.button("cancel"))

    def get_part_name(self) -> str:
        """Get the part name."""
        return self.part_name_edit.text().strip()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.accept()
        else:
            super().keyPressEvent(event)

    def accept(self):
        """Validate and accept the dialog."""
        if not self.get_part_name():
            show_warning(self, tr("Validation Error"), tr("Part name is required."))
            self.part_name_edit.setFocus()
            return

        super().accept()


class BillablePartsSectionWidget(QWidget):
    """Widget for billable parts section with units and pricing."""

    # Signal to notify parent when parts list changes
    # Emits tuple: (parts_list: list, total_parts_cost: float)
    # parts_list format: [{"part_id": int, "part_name": str, "units": int, "price_per_unit": float}, ...]
    parts_changed = Signal(list, float)

    def __init__(self, title=None):
        super().__init__()
        if title is None:
            title = tr("Parts Used")
        self.title = title
        self.all_parts = []
        self.selected_parts = (
            []
        )  # List of dicts with part_id, part_name, units, price_per_unit, row_id
        self._row_seq = 0
        self.setup_ui()
        self.load_data()

    def setup_ui(self):
        """Setup the billable parts section UI."""
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        # Group box for parts
        parts_group = QGroupBox(self.title)
        parts_group.setStyleSheet(theme.groupbox())
        parts_layout = QVBoxLayout(parts_group)
        parts_layout.setSpacing(15)

        # Top row: Combo box and Add button
        top_layout = QHBoxLayout()

        # Part combo box
        self.part_combo = NoScrollComboBox()
        self.part_combo.setStyleSheet(theme.combobox())
        self.part_combo.currentIndexChanged.connect(self.on_part_changed)
        top_layout.addWidget(self.part_combo, 1)

        # Add new part button (➕)
        add_new_part_btn = QPushButton("➕")
        add_new_part_btn.setStyleSheet(theme.button_add())
        add_new_part_btn.setFixedSize(40, 40)
        add_new_part_btn.setToolTip(tr("Add a new part to the database"))
        add_new_part_btn.clicked.connect(self.add_new_part_to_database)
        top_layout.addWidget(add_new_part_btn)

        parts_layout.addLayout(top_layout)

        # Selected parts list
        self.parts_list = QListWidget()
        self.parts_list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.parts_list.setStyleSheet(theme.list_widget())
        self.update_list_style()
        parts_layout.addWidget(self.parts_list)

        # Total parts cost section
        total_layout = QHBoxLayout()
        total_layout.setSpacing(10)

        total_label = QLabel(tr("Total Parts Cost:"))
        total_label.setStyleSheet(theme.form_label())
        total_layout.addWidget(total_label)

        self.total_cost_label = QLabel(tr("0.00 Lei"))
        self.total_cost_label.setStyleSheet(theme.form_label())
        total_layout.addWidget(self.total_cost_label)

        total_layout.addStretch()

        parts_layout.addLayout(total_layout)

        main_layout.addWidget(parts_group)

    def load_data(self, restore_state=False):
        """Load parts from database."""
        # Store current selections if restoring
        if restore_state:
            current_parts = self.selected_parts.copy()
        else:
            self.selected_parts = []
            self.parts_list.clear()

        # Load parts
        self.all_parts = get_all_parts()

        # Block signals during update
        self.part_combo.blockSignals(True)
        self.part_combo.clear()
        self.part_combo.addItem(tr("-- Select Part --"), None)

        # Every catalog part stays selectable, including ones already on
        # the receipt, so the same part can be added on more than one line.
        for part in self.all_parts:
            self.part_combo.addItem(part["part_name"], part["id"])

        self.part_combo.blockSignals(False)

        if restore_state and current_parts:
            self.parts_list.clear()
            self.selected_parts = []
            for part_item in current_parts:
                part_id = part_item["part_id"]
                part = next((p for p in self.all_parts if p["id"] == part_id), None)
                if part:
                    self.add_part(
                        part_id,
                        part["part_name"],
                        part_item.get("units", 0),
                        part_item.get("price_per_unit", 0.0),
                    )
        elif not restore_state:
            self.update_list_style()
            self.emit_parts_changed()

    def on_part_changed(self, index):
        """Handle part combo box selection."""
        part_id = self.part_combo.currentData()

        if part_id is None:
            return

        # Get part name
        part = next((p for p in self.all_parts if p["id"] == part_id), None)
        if not part:
            return

        # Add to list with default values (empty units) and move the
        # caret straight into the new row's Units field so the user can
        # type the quantity immediately after picking the part.
        self.add_part(part_id, part["part_name"], 0.0, 0.0, focus_units=True)

        # Reset combo box
        self.part_combo.blockSignals(True)
        self.part_combo.setCurrentIndex(0)
        self.part_combo.blockSignals(False)

    def add_part(
        self,
        part_id: int,
        part_name: str,
        units: float = 0.0,
        price_per_unit: float = 0.0,
        focus_units: bool = False,
    ):
        """Add a part to the list.

        When ``focus_units`` is True (a fresh user-initiated add) the
        keyboard focus is moved to the new row's Units input so the
        quantity can be entered right away. It stays False for bulk
        population (``set_data`` / restore) so loading a receipt does
        not yank focus around.

        The same catalog part may appear on several lines. Each line gets
        its own ``row_id`` so units, price and removal stay independent.
        The part is left in the dropdown.
        """
        row_id = self._next_row_id()

        # Create list item
        list_item = QListWidgetItem()
        self.parts_list.addItem(list_item)

        # Create widget for the item
        item_widget = QWidget()
        item_widget.setObjectName("billablePartItem")
        item_widget.setStyleSheet(
            "#billablePartItem, #billablePartItem * { background-color: white; }"
            " #billablePartItem { border-bottom: 1px solid #bdc3c7; }"
        )
        item_widget.setProperty("row_id", row_id)
        item_widget.setProperty("part_id", part_id)
        item_layout = QHBoxLayout(item_widget)
        item_layout.setContentsMargins(10, 8, 10, 8)
        item_layout.setSpacing(10)

        # Part name - far left
        part_label = QLabel(part_name)
        part_label.setStyleSheet(theme.label_item())
        item_layout.addWidget(part_label, 2)

        # Units section
        units_group = QWidget()
        units_group.setStyleSheet("background-color: white;")
        units_group_layout = QHBoxLayout(units_group)
        units_group_layout.setContentsMargins(0, 0, 0, 0)
        units_group_layout.setSpacing(5)
        units_label = QLabel(tr("Units:"))
        units_label.setStyleSheet(theme.form_label())
        units_group_layout.addWidget(units_label)
        units_input = QLineEdit()
        units_input.setPlaceholderText("1")
        units_input.setFixedWidth(60)
        units_input.setStyleSheet(theme.line_edit())
        if units > 0:
            units_input.setText(str(int(units)) if units == int(units) else str(units))
        units_input.setProperty("row_id", row_id)
        units_input.textChanged.connect(
            lambda text, rid=row_id, inp=units_input: self.on_units_text_changed(rid, text, inp)
        )
        units_group_layout.addWidget(units_input)
        units_group_layout.addStretch()
        item_layout.addWidget(units_group, 2)

        # Price/Unit section
        price_group = QWidget()
        price_group.setStyleSheet("background-color: white;")
        price_group_layout = QHBoxLayout(price_group)
        price_group_layout.setContentsMargins(0, 0, 0, 0)
        price_group_layout.setSpacing(5)
        price_label = QLabel(tr("Price/Unit:"))
        price_label.setStyleSheet(theme.form_label())
        price_group_layout.addWidget(price_label)
        price_input = QLineEdit()
        price_input.setPlaceholderText(tr("e.g. 150 Lei"))
        price_input.setFixedWidth(100)
        price_input.setStyleSheet(theme.line_edit())
        if price_per_unit > 0:
            price_input.setText(self.format_price(price_per_unit))
        price_input.setProperty("row_id", row_id)
        price_input.textChanged.connect(
            lambda text, rid=row_id, inp=price_input: self.on_price_text_changed(rid, text, inp)
        )
        price_group_layout.addWidget(price_input)
        price_group_layout.addStretch()
        item_layout.addWidget(price_group, 2)

        # Total section
        subtotal = units * price_per_unit
        subtotal_label = QLabel(
            f"{self.format_price(subtotal)} {tr('Lei')}" if subtotal > 0 else tr("0.00 Lei")
        )
        subtotal_label.setStyleSheet(theme.form_label())
        item_layout.addWidget(subtotal_label, 2)

        # Remove button - far right
        remove_btn = QPushButton("🗑️")
        remove_btn.setStyleSheet(theme.button_icon("delete"))
        remove_btn.setFixedSize(30, 30)
        remove_btn.clicked.connect(lambda checked, rid=row_id: self.remove_row(rid))
        item_layout.addWidget(remove_btn)

        # Set the widget to the list item
        list_item.setSizeHint(QSize(0, 50))
        self.parts_list.setItemWidget(list_item, item_widget)

        # Add to selected parts
        self.selected_parts.append(
            {
                "row_id": row_id,
                "part_id": part_id,
                "part_name": part_name,
                "units": float(units),
                "price_per_unit": price_per_unit,
            }
        )

        # Update list style
        self.update_list_style()

        # Emit signal
        self.emit_parts_changed()

        # Move focus into the Units field of the row we just created.
        if focus_units:
            units_input.setFocus()
            units_input.selectAll()

    def _next_row_id(self) -> int:
        """Return a new id that identifies one line, not the catalog part."""
        self._row_seq += 1
        return self._row_seq

    def update_subtotal_label(self, row_id: int):
        """Update the subtotal label for one line."""
        part_item = next((p for p in self.selected_parts if p["row_id"] == row_id), None)
        if not part_item:
            return

        # Calculate subtotal
        subtotal = part_item["units"] * part_item["price_per_unit"]

        # Find the list widget item with matching row_id and update the subtotal label
        for i in range(self.parts_list.count()):
            item = self.parts_list.item(i)
            item_widget = self.parts_list.itemWidget(item)
            if item_widget and item_widget.property("row_id") == row_id:
                # Get the layout and find the subtotal label (index 3: name, units_group, price_group, subtotal, delete)
                layout = item_widget.layout()
                if layout and layout.count() > 3:
                    subtotal_label = layout.itemAt(3).widget()
                    if isinstance(subtotal_label, QLabel):
                        subtotal_label.setText(f"{self.format_price(subtotal)} {tr('Lei')}")
                        break

    def remove_part(self, part_id: int):
        """Remove the first line that uses this catalog part."""
        part_item = next((p for p in self.selected_parts if p["part_id"] == part_id), None)
        if not part_item:
            return
        self.remove_row(part_item["row_id"])

    def remove_row(self, row_id: int):
        """Remove one line. The catalog part stays in the dropdown."""
        part_item = next((p for p in self.selected_parts if p["row_id"] == row_id), None)
        if not part_item:
            return

        self.selected_parts.remove(part_item)

        for i in range(self.parts_list.count()):
            item = self.parts_list.item(i)
            item_widget = self.parts_list.itemWidget(item)
            if item_widget and item_widget.property("row_id") == row_id:
                self.parts_list.takeItem(i)
                break

        self.update_list_style()
        self.emit_parts_changed()

    def add_new_part_to_database(self):
        """Open dialog to add new part to the database."""
        dialog = AddPartDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            part_name = dialog.get_part_name()

            existing = get_part_by_name(part_name)
            if existing:
                show_warning(
                    self,
                    tr("Duplicate Entry"),
                    tr("A part named '{name}' already exists.").format(name=existing["part_name"]),
                )
                return

            try:
                add_part_to_db(part_name)

                self.load_data(restore_state=True)

                show_info(
                    self,
                    tr("Success"),
                    tr("Part '{name}' added successfully!").format(name=part_name),
                )
            except Exception as e:
                show_critical(
                    self, tr("Error"), tr("Failed to add part: {error}").format(error=str(e))
                )

    def update_list_style(self):
        """Update list widget background and height based on item count."""
        if len(self.selected_parts) > 0:
            self.parts_list.setStyleSheet(theme.list_widget_with_items())
        else:
            self.parts_list.setStyleSheet(theme.list_widget())
        self._resize_list()

    def _resize_list(self):
        """Resize list widget height to fit all items without scrollbar."""
        count = self.parts_list.count()
        if count == 0:
            self.parts_list.setFixedHeight(0)
            return
        total = sum(self.parts_list.sizeHintForRow(i) for i in range(count))
        margins = self.parts_list.contentsMargins()
        total += margins.top() + margins.bottom() + 4
        self.parts_list.setFixedHeight(total)

    def format_price(self, value) -> str:
        """Format a number with thousand separators."""
        try:
            num = float(value)
        except (ValueError, TypeError):
            return "0.00"

        # Split integer and decimal
        integer_part = int(num)
        decimal_part = f"{num:.2f}".split(".")[1]

        # Format integer with thousand separators
        formatted = ""
        int_str = str(integer_part)
        for i, d in enumerate(reversed(int_str)):
            if i > 0 and i % 3 == 0:
                formatted = " " + formatted
            formatted = d + formatted

        return f"{formatted}.{decimal_part}"

    def parse_price(self, text: str) -> float:
        """Parse a formatted price string to float."""
        cleaned = text.replace(" ", "").strip()
        try:
            return float(cleaned) if cleaned else 0.0
        except ValueError:
            return 0.0

    def on_units_text_changed(self, row_id: int, text: str, units_input: QLineEdit):
        """Validate units input (decimals allowed; comma treated as decimal separator)."""
        if getattr(self, "_units_updating", False):
            return
        self._units_updating = True

        cursor_pos = units_input.cursorPosition()
        old_len = len(text)

        # Normalize: treat comma as decimal separator (Romanian convention)
        normalized = text.replace(",", ".")

        # Keep only digits and the first decimal point
        result = ""
        has_dot = False
        for c in normalized:
            if c.isdigit():
                result += c
            elif c == "." and not has_dot:
                result += c
                has_dot = True

        # Remove leading zeros before decimal point
        if "." in result:
            int_part, dec_part = result.split(".", 1)
            if int_part and len(int_part) > 1:
                int_part = int_part.lstrip("0") or "0"
            result = int_part + "." + dec_part
        else:
            if result and len(result) > 1:
                result = result.lstrip("0") or "0"

        new_len = len(result)
        new_cursor = max(0, min(cursor_pos + (new_len - old_len), new_len))

        units_input.setText(result)
        units_input.setCursorPosition(new_cursor)

        # Update units in selected_parts
        try:
            units_value = float(result) if result and result != "." else 0.0
        except ValueError:
            units_value = 0.0
        for part_item in self.selected_parts:
            if part_item["row_id"] == row_id:
                part_item["units"] = units_value
                break

        self.update_subtotal_label(row_id)

        self._units_updating = False
        self.emit_parts_changed()

    def on_price_text_changed(self, row_id: int, text: str, price_input: QLineEdit):
        """Format price input and update part price."""
        if getattr(self, "_price_updating", False):
            return
        self._price_updating = True

        cursor_pos = price_input.cursorPosition()
        old_len = len(text)

        # Split on decimal point
        parts = text.split(".")
        integer_part = parts[0]
        decimal_part = parts[1] if len(parts) > 1 else None

        # Keep only digits in integer part
        digits = "".join(c for c in integer_part if c.isdigit())

        # Format with thousand separators
        if digits:
            formatted = ""
            for i, d in enumerate(reversed(digits)):
                if i > 0 and i % 3 == 0:
                    formatted = " " + formatted
                formatted = d + formatted
        else:
            formatted = ""

        # Re-add decimal part if present
        if decimal_part is not None:
            dec_digits = "".join(c for c in decimal_part if c.isdigit())[:2]
            formatted = formatted + "." + dec_digits

        new_len = len(formatted)
        new_cursor = cursor_pos + (new_len - old_len)
        new_cursor = max(0, min(new_cursor, new_len))

        price_input.setText(formatted)
        price_input.setCursorPosition(new_cursor)

        # Update price in selected_parts
        price_value = self.parse_price(formatted)
        for part_item in self.selected_parts:
            if part_item["row_id"] == row_id:
                part_item["price_per_unit"] = price_value
                break

        self.update_subtotal_label(row_id)

        self._price_updating = False
        self.emit_parts_changed()

    def emit_parts_changed(self):
        """Emit the parts_changed signal with current parts list and total cost."""
        self.parts_changed.emit(self.get_selected_parts(), self.get_total_parts_cost())
        self.update_total_cost_label()

    def get_selected_parts(self) -> list:
        """Get list of selected parts with units and pricing.

        ``row_id`` is only a UI handle and is omitted from the payload that
        gets saved on the receipt.
        """
        return [
            {key: value for key, value in item.items() if key != "row_id"}
            for item in self.selected_parts
        ]

    def get_total_parts_cost(self) -> float:
        """Calculate and return the total cost of all parts."""
        return sum(item["units"] * item["price_per_unit"] for item in self.selected_parts)

    def set_data(self, parts_list: list):
        """Populate with existing billable parts data."""
        self.load_data(restore_state=False)
        for item in parts_list:
            part_id = item.get("part_id")
            part = next((p for p in self.all_parts if p["id"] == part_id), None)
            if part:
                self.add_part(
                    part_id,
                    part["part_name"],
                    item.get("units", 0.0),
                    item.get("price_per_unit", 0.0),
                )

    def update_total_cost_label(self):
        """Update the total cost label."""
        total = self.get_total_parts_cost()
        self.total_cost_label.setText(f"{self.format_price(total)} {tr('Lei')}")
