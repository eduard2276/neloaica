"""Clients page."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.database.models import (
    add_client,
    delete_client,
    get_all_clients,
    update_client,
)
from src.database.models.client_documents import add_client_document, validate_client_document
from src.i18n import tr
from src.pages.client_documents import ClientDocumentsDialog
from src.pages.entity_documents import PendingDocumentsMixin, attach_pending_documents
from src.styles import theme
from src.utils import localize_message_box, show_warning


class ClientDialog(PendingDocumentsMixin, QDialog):
    """Dialog for adding or editing a client."""

    validate_document = staticmethod(validate_client_document)

    def __init__(self, parent=None, client=None):
        super().__init__(parent)
        self.client = client
        self._init_pending_documents()
        self.setup_ui()

        if client:
            self.setWindowTitle(tr("Edit Client"))
            self.first_name_input.setText(client["first_name"])
            self.last_name_input.setText(client["last_name"])
            self.address_input.setText(client.get("address", ""))
        else:
            self.setWindowTitle(tr("Add Client"))

    def setup_ui(self):
        """Setup the dialog UI."""
        self.setMinimumWidth(350)
        self.setStyleSheet(theme.dialog() + theme.line_edit_dialog())

        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        # Form
        form_layout = QFormLayout()
        form_layout.setSpacing(10)

        self.first_name_input = QLineEdit()
        self.first_name_input.setPlaceholderText(tr("Enter first name"))
        form_layout.addRow(tr("First Name:"), self.first_name_input)

        self.last_name_input = QLineEdit()
        self.last_name_input.setPlaceholderText(tr("Enter last name"))
        form_layout.addRow(tr("Last Name:"), self.last_name_input)

        self.address_input = QLineEdit()
        self.address_input.setPlaceholderText(tr("Enter address"))
        form_layout.addRow(tr("Address:"), self.address_input)

        layout.addLayout(form_layout)

        # Documents are attached when the client is created; existing clients use the
        # Documents button in the clients table.
        if self.client is None:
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

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.validate_and_accept()
        else:
            super().keyPressEvent(event)

    def validate_and_accept(self):
        """Validate input and accept dialog."""
        first_name = self.first_name_input.text().strip()
        last_name = self.last_name_input.text().strip()
        address = self.address_input.text().strip()

        if not first_name:
            show_warning(self, tr("Validation Error"), tr("First name is required."))
            self.first_name_input.setFocus()
            return

        if not last_name:
            show_warning(self, tr("Validation Error"), tr("Last name is required."))
            self.last_name_input.setFocus()
            return

        if not address:
            show_warning(self, tr("Validation Error"), tr("Address is required."))
            self.address_input.setFocus()
            return

        self.accept()

    def get_data(self):
        """Get the form data."""
        return {
            "first_name": self.first_name_input.text().strip(),
            "last_name": self.last_name_input.text().strip(),
            "address": self.address_input.text().strip(),
        }


class ClientsPage(QWidget):
    """Clients page content."""

    def __init__(self):
        super().__init__()
        self.all_clients = []  # Store all clients for filtering
        self.setup_ui()
        self.load_data()

    def showEvent(self, event):
        """Called when the page is shown. Reload data to reflect any changes."""
        super().showEvent(event)
        self.load_data()
        self.filter_clients(self.search_input.text())

    def setup_ui(self):
        """Setup the clients UI."""
        layout = QVBoxLayout(self)
        layout.setSpacing(20)

        # Header
        header_layout = QHBoxLayout()

        title = QLabel(tr("👥 Clients"))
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
        self.search_input.setPlaceholderText(tr("Search clients by name..."))
        self.search_input.setStyleSheet(theme.search_input())
        self.search_input.textChanged.connect(self.filter_clients)
        toolbar_layout.addWidget(self.search_input)

        toolbar_layout.addSpacing(20)

        # Action buttons
        add_btn = QPushButton(tr("➕ Add Client"))
        add_btn.setStyleSheet(theme.button("success"))
        add_btn.clicked.connect(self.add_client)
        toolbar_layout.addWidget(add_btn)

        layout.addLayout(toolbar_layout)

        # Clients table
        self.clients_table = QTableWidget()
        self.clients_table.setStyleSheet(theme.table())
        self.clients_table.setAlternatingRowColors(True)
        self.clients_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.clients_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.clients_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.clients_table.verticalHeader().setVisible(False)
        self.clients_table.verticalHeader().setDefaultSectionSize(50)
        self.clients_table.setColumnCount(5)
        self.clients_table.setHorizontalHeaderLabels(
            [tr("ID"), tr("First Name"), tr("Last Name"), tr("Address"), tr("Actions")]
        )
        self.clients_table.doubleClicked.connect(self.edit_client)

        layout.addWidget(self.clients_table)

    def load_data(self):
        """Load clients data from the database."""
        self.all_clients = get_all_clients()
        self.display_clients(self.all_clients)

    def filter_clients(self, search_text: str):
        """Filter clients based on search text."""
        search_text = search_text.lower().strip()

        if not search_text:
            filtered = self.all_clients
        else:
            filtered = [
                client
                for client in self.all_clients
                if search_text in client["first_name"].lower()
                or search_text in client["last_name"].lower()
                or search_text in f"{client['first_name']} {client['last_name']}".lower()
            ]

        self.display_clients(filtered)

    def display_clients(self, clients: list):
        """Display clients in the table."""
        # Populate table
        self.clients_table.setRowCount(len(clients))

        for row, client in enumerate(clients):
            id_item = QTableWidgetItem(str(client["id"]))
            id_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            id_item.setData(Qt.ItemDataRole.UserRole, client["id"])  # Store ID for reference
            self.clients_table.setItem(row, 0, id_item)

            self.clients_table.setItem(row, 1, QTableWidgetItem(client["first_name"]))
            self.clients_table.setItem(row, 2, QTableWidgetItem(client["last_name"]))
            self.clients_table.setItem(row, 3, QTableWidgetItem(client.get("address", "")))

            # Actions column with Edit and Delete buttons
            actions_widget = QWidget()
            actions_widget.setStyleSheet("background-color: transparent;")
            actions_layout = QHBoxLayout(actions_widget)
            actions_layout.setContentsMargins(5, 0, 2, 0)
            actions_layout.setSpacing(5)

            edit_btn = QPushButton("✏️")
            edit_btn.setStyleSheet(theme.button_icon("edit"))
            edit_btn.clicked.connect(lambda checked, c=client: self.edit_client_by_id(c["id"]))
            actions_layout.addWidget(edit_btn)

            delete_btn = QPushButton("🗑️")
            delete_btn.setStyleSheet(theme.button_icon("delete"))
            delete_btn.clicked.connect(lambda checked, c=client: self.delete_client_by_id(c["id"]))
            actions_layout.addWidget(delete_btn)

            documents_btn = QPushButton("📄")
            documents_btn.setStyleSheet(theme.button_icon("edit"))
            documents_btn.setToolTip(tr("Documents"))
            documents_btn.clicked.connect(lambda checked, c=client: self.open_client_documents(c))
            actions_layout.addWidget(documents_btn)

            self.clients_table.setCellWidget(row, 4, actions_widget)

        # Set column widths
        header = self.clients_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.clients_table.setColumnWidth(4, 130)

    def open_client_documents(self, client):
        ClientDocumentsDialog(client, self).exec()

    def get_selected_client(self):
        """Get the currently selected client."""
        selected_rows = self.clients_table.selectionModel().selectedRows()
        if not selected_rows:
            return None

        row = selected_rows[0].row()
        client_id = self.clients_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        first_name = self.clients_table.item(row, 1).text()
        last_name = self.clients_table.item(row, 2).text()
        address = self.clients_table.item(row, 3).text() if self.clients_table.item(row, 3) else ""

        return {
            "id": client_id,
            "first_name": first_name,
            "last_name": last_name,
            "address": address,
        }

    def add_client(self):
        """Open dialog to add a new client."""
        dialog = ClientDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_data()
            client_id = add_client(data["first_name"], data["last_name"], data["address"])
            failed = self._attach_pending_documents(client_id, dialog.pending_documents)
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

    @staticmethod
    def _attach_pending_documents(client_id: int, documents) -> list[str]:
        """Attach queued documents to a new client; return the names that failed."""
        return attach_pending_documents(add_client_document, client_id, documents)

    def edit_client(self):
        """Open dialog to edit the selected client."""
        client = self.get_selected_client()
        if not client:
            show_warning(self, tr("No Selection"), tr("Please select a client to edit."))
            return

        dialog = ClientDialog(self, client)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_data()
            update_client(client["id"], data["first_name"], data["last_name"], data["address"])
            self.load_data()
            self.filter_clients(self.search_input.text())

    def delete_client(self):
        """Delete the selected client."""
        client = self.get_selected_client()
        if not client:
            show_warning(self, tr("No Selection"), tr("Please select a client to delete."))
            return

        msg_box = QMessageBox(self)
        msg_box.setWindowTitle(tr("Confirm Delete"))
        msg_box.setText(
            tr("Are you sure you want to delete {name}?").format(
                name=f"{client['first_name']} {client['last_name']}"
            )
        )
        msg_box.setIcon(QMessageBox.Icon.Question)
        msg_box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        localize_message_box(msg_box)
        msg_box.setDefaultButton(QMessageBox.StandardButton.No)

        msg_box.setStyleSheet(theme.message_box_confirm())

        reply = msg_box.exec()

        if reply == QMessageBox.StandardButton.Yes:
            delete_client(client["id"])
            self.load_data()
            self.filter_clients(self.search_input.text())

    def edit_client_by_id(self, client_id: int):
        """Edit a client by ID (used by row action buttons)."""
        # Find the client in all_clients
        client = next((c for c in self.all_clients if c["id"] == client_id), None)
        if not client:
            return

        dialog = ClientDialog(self, client)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_data()
            update_client(client["id"], data["first_name"], data["last_name"], data["address"])
            self.load_data()
            self.filter_clients(self.search_input.text())

    def delete_client_by_id(self, client_id: int):
        """Delete a client by ID (used by row action buttons)."""
        # Find the client in all_clients
        client = next((c for c in self.all_clients if c["id"] == client_id), None)
        if not client:
            return

        msg_box = QMessageBox(self)
        msg_box.setWindowTitle(tr("Confirm Delete"))
        msg_box.setText(
            tr("Are you sure you want to delete {name}?").format(
                name=f"{client['first_name']} {client['last_name']}"
            )
        )
        msg_box.setIcon(QMessageBox.Icon.Question)
        msg_box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        localize_message_box(msg_box)
        msg_box.setDefaultButton(QMessageBox.StandardButton.No)

        msg_box.setStyleSheet(theme.message_box_confirm())

        reply = msg_box.exec()

        if reply == QMessageBox.StandardButton.Yes:
            delete_client(client_id)
            self.load_data()
            self.filter_clients(self.search_input.text())
