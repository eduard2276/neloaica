"""Parts section - Parts received from client."""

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
    """Dialog for adding a new part."""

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


class PartsSectionWidget(QWidget):
    """Widget for parts received from client section."""

    # Signal to notify parent when parts list changes
    parts_changed = Signal(list)  # Emits list of selected part IDs

    def __init__(self, title=None):
        super().__init__()
        if title is None:
            title = tr("Parts received from client")
        self.title = title
        self.all_parts = []
        self.selected_parts = []
        self._row_seq = 0
        self.setup_ui()
        self.load_data()

    def setup_ui(self):
        """Setup the parts section UI."""
        layout = QVBoxLayout(self)
        layout.setSpacing(0)
        layout.setContentsMargins(0, 0, 0, 0)

        # Parts section
        parts_group = QGroupBox(self.title)
        parts_group.setStyleSheet(theme.groupbox())

        parts_layout = QVBoxLayout()
        parts_layout.setSpacing(15)

        # Part selection row with add button
        part_selection_layout = QHBoxLayout()

        self.part_combo = NoScrollComboBox()
        self.part_combo.setPlaceholderText(tr("Select a part"))
        self.part_combo.currentIndexChanged.connect(self.on_part_changed)
        self.part_combo.setStyleSheet(theme.combobox())

        # Add new part button
        self.add_new_part_btn = QPushButton("➕")
        self.add_new_part_btn.setToolTip(tr("Add new part to database"))
        self.add_new_part_btn.setFixedSize(44, 44)
        self.add_new_part_btn.clicked.connect(self.add_new_part_to_database)
        self.add_new_part_btn.setStyleSheet(theme.button_add())

        part_selection_layout.addWidget(self.part_combo)
        part_selection_layout.addWidget(self.add_new_part_btn)
        parts_layout.addLayout(part_selection_layout)

        # List of selected parts
        self.parts_list = QListWidget()
        self.parts_list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.parts_list.setStyleSheet(theme.list_widget())
        self.update_list_style()
        parts_layout.addWidget(self.parts_list)

        parts_group.setLayout(parts_layout)
        layout.addWidget(parts_group)

    def load_data(self, restore_state=False):
        """Load parts from database."""
        if not restore_state:
            self.selected_parts = []
            self.parts_list.clear()

        # Get all parts
        self.all_parts = get_all_parts()

        # Clear and repopulate combo
        self.part_combo.clear()
        self.part_combo.addItem(tr("Select a part"), None)

        # Every catalog part stays in the dropdown so it can be added again.
        for part in self.all_parts:
            self.part_combo.addItem(part["part_name"], part["id"])

        if not restore_state:
            self.update_list_style()
            self.parts_changed.emit([])

    def on_part_changed(self, index):
        """Handle part selection change."""
        if index <= 0:  # Skip placeholder
            return

        part_id = self.part_combo.itemData(index)
        if part_id is not None:
            # Find the part
            part = next((p for p in self.all_parts if p["id"] == part_id), None)
            if part:
                # Block signals to prevent triggering during manipulation
                self.part_combo.blockSignals(True)
                self.add_part(part)
                # Reset combo to placeholder
                self.part_combo.setCurrentIndex(0)
                self.part_combo.blockSignals(False)

    def _next_row_id(self) -> int:
        """Return a new id that identifies one line, not the catalog part."""
        self._row_seq += 1
        return self._row_seq

    def add_part(self, part: dict):
        """Add a part to the selected list.

        The same catalog part may be added more than once. It stays in the
        dropdown. Each line has its own ``row_id`` so removing one line does
        not remove the other copies.
        """
        row_id = self._next_row_id()
        self.selected_parts.append(part["id"])

        # Create list item
        item_widget = QWidget()
        item_widget.setObjectName("partItem")
        item_widget.setStyleSheet(
            "#partItem, #partItem * { background-color: white; } #partItem { border-bottom: 1px solid #bdc3c7; }"
        )
        item_widget.setProperty("row_id", row_id)
        item_widget.setProperty("part_id", part["id"])
        item_layout = QHBoxLayout(item_widget)
        item_layout.setContentsMargins(10, 8, 10, 8)

        part_label = QLabel(part["part_name"])
        part_label.setStyleSheet(theme.label_item())

        remove_btn = QPushButton("🗑️")
        remove_btn.setFixedSize(30, 30)
        remove_btn.setStyleSheet(theme.button_icon("delete"))
        remove_btn.clicked.connect(lambda checked, rid=row_id: self.remove_row(rid))

        item_layout.addWidget(part_label)
        item_layout.addStretch()
        item_layout.addWidget(remove_btn)

        list_item = QListWidgetItem(self.parts_list)
        list_item.setSizeHint(QSize(0, 46))
        self.parts_list.addItem(list_item)
        self.parts_list.setItemWidget(list_item, item_widget)

        # Update list style based on item count
        self.update_list_style()

        # Emit signal
        self.parts_changed.emit(self.selected_parts.copy())

    def remove_part(self, part_id: int):
        """Remove the first line that uses this catalog part."""
        for i in range(self.parts_list.count()):
            widget = self.parts_list.itemWidget(self.parts_list.item(i))
            if widget and widget.property("part_id") == part_id:
                self.remove_row(widget.property("row_id"))
                return

    def remove_row(self, row_id: int):
        """Remove one line. The catalog part stays in the dropdown."""
        for i in range(self.parts_list.count()):
            item = self.parts_list.item(i)
            widget = self.parts_list.itemWidget(item)
            if widget and widget.property("row_id") == row_id:
                # Drop the id at the same index so a later copy of the same
                # part is not removed instead of this line.
                if i < len(self.selected_parts):
                    self.selected_parts.pop(i)
                self.parts_list.takeItem(i)
                break

        self.update_list_style()
        self.parts_changed.emit(self.selected_parts.copy())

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

    def add_new_part_to_database(self):
        """Open dialog to add a new part to the database."""
        dialog = AddPartDialog(self)
        if dialog.exec():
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

                self.load_data()

                show_info(
                    self,
                    tr("Success"),
                    tr("Part '{name}' has been added to the database.").format(name=part_name),
                )
            except Exception as e:
                show_critical(
                    self, tr("Error"), tr("Failed to add part: {error}").format(error=str(e))
                )

    def set_data(self, part_ids: list):
        """Populate with existing part IDs."""
        self.load_data(restore_state=False)
        for part_id in part_ids:
            part = next((p for p in self.all_parts if p["id"] == part_id), None)
            if part:
                self.add_part(part)

    def get_selected_parts(self) -> list:
        """Get the list of selected part IDs."""
        return self.selected_parts.copy()
