"""Document list and preview for a single client (see :mod:`entity_documents`)."""

from src.database.models.client_documents import (
    add_client_document,
    delete_client_document,
    get_client_document,
    list_client_documents,
    update_client_document,
)
from src.i18n import tr
from src.pages.entity_documents import DocumentsDialog, DocumentStore

_CLIENT_DOCUMENTS = DocumentStore(
    list_documents=list_client_documents,
    get_document=get_client_document,
    add_document=add_client_document,
    update_document=update_client_document,
    delete_document=delete_client_document,
)


class ClientDocumentsDialog(DocumentsDialog):
    def __init__(self, client: dict, parent=None):
        name = f"{client['first_name']} {client['last_name']}".strip()
        super().__init__(
            client["id"],
            _CLIENT_DOCUMENTS,
            window_title=tr("Client documents"),
            heading=tr("Documents · {name}").format(name=name),
            empty_text=tr("This client has no documents yet."),
            parent=parent,
        )

    @property
    def client_id(self) -> int:
        return self.owner_id
