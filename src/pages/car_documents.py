"""Document list and preview for a single car (see :mod:`entity_documents`)."""

from src.database.models.car_documents import (
    add_car_document,
    delete_car_document,
    get_car_document,
    list_car_documents,
    update_car_document,
)
from src.i18n import tr
from src.pages.entity_documents import (
    AddDocumentDialog,
    DocumentsDialog,
    DocumentStore,
    EditDocumentDialog,
    to_romania_time,
)

# Names the rest of the app (and the tests) already use for the vehicle documents UI.
AddCarDocumentDialog = AddDocumentDialog
EditCarDocumentDialog = EditDocumentDialog
_to_romania_time = to_romania_time

_CAR_DOCUMENTS = DocumentStore(
    list_documents=list_car_documents,
    get_document=get_car_document,
    add_document=add_car_document,
    update_document=update_car_document,
    delete_document=delete_car_document,
)


class CarDocumentsDialog(DocumentsDialog):
    def __init__(self, car: dict, parent=None):
        super().__init__(
            car["id"],
            _CAR_DOCUMENTS,
            window_title=tr("Vehicle documents"),
            heading=tr("Documents · {plate}").format(plate=car["plate_number"]),
            empty_text=tr("This vehicle has no documents yet."),
            parent=parent,
        )

    @property
    def car_id(self) -> int:
        return self.owner_id
