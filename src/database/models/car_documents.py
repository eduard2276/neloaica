"""Documents attached to cars."""

from io import BytesIO
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtPdf import QPdfDocument

from src.i18n import tr

from ..connection import DatabaseConnection

MAX_DOCUMENT_SIZE = 10 * 1024 * 1024
DOCUMENT_FORMATS = {
    ".pdf": ("application/pdf", (b"%PDF-",)),
    ".jpg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".jpeg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".png": ("image/png", (b"\x89PNG\r\n\x1a\n",)),
}


def create_car_documents_table():
    db = DatabaseConnection()
    db.execute("""
        CREATE TABLE IF NOT EXISTS car_documents (
            id INTEGER PRIMARY KEY,
            car_id INTEGER NOT NULL REFERENCES cars(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            original_filename TEXT NOT NULL,
            media_type TEXT NOT NULL,
            content BLOB NOT NULL,
            added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """)
    db.execute("CREATE INDEX IF NOT EXISTS idx_car_documents_car_id ON car_documents(car_id)")
    db.commit()


def _document_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise ValueError(tr("Enter a name for the document."))
    return name


def _read_document(path: Path) -> tuple[str, bytes]:
    file_format = DOCUMENT_FORMATS.get(path.suffix.lower())
    if file_format is None:
        raise ValueError(tr("Choose a PDF, JPG, or PNG file."))

    with path.open("rb") as source:
        content = source.read(MAX_DOCUMENT_SIZE + 1)
    if len(content) > MAX_DOCUMENT_SIZE:
        raise ValueError(tr("The file exceeds the 10 MB limit."))
    media_type, signatures = file_format
    if not content.startswith(signatures):
        raise ValueError(tr("The file contents do not match the selected format."))

    if media_type == "application/pdf":
        buffer = QBuffer()
        buffer.setData(content)
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        pdf = QPdfDocument()
        pdf.load(buffer)
        readable = pdf.status() == QPdfDocument.Status.Ready and pdf.pageCount() > 0
        pdf.close()
        if not readable:
            raise ValueError(tr("The PDF is damaged or cannot be opened."))
    else:
        try:
            with Image.open(BytesIO(content)) as picture:
                picture.verify()
        except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
            raise ValueError(tr("The image is damaged or cannot be read.")) from exc

    return media_type, content


def validate_car_document(path: Path) -> None:
    """Raise ValueError/OSError when the file cannot be attached as a car document."""
    _read_document(path)


def add_car_document(car_id: int, name: str, path: Path) -> int:
    name = _document_name(name)
    media_type, content = _read_document(path)
    db = DatabaseConnection()
    with db.connection:
        cursor = db.execute(
            """
            INSERT INTO car_documents (car_id, name, original_filename, media_type, content)
            VALUES (?, ?, ?, ?, ?)
            """,
            (car_id, name, path.name, media_type, content),
        )
        return cursor.lastrowid


def list_car_documents(car_id: int) -> list[dict]:
    return DatabaseConnection().fetchall(
        """
        SELECT id, name, original_filename, added_at
        FROM car_documents WHERE car_id = ? ORDER BY id DESC
        """,
        (car_id,),
    )


def get_car_document(car_id: int, document_id: int) -> dict | None:
    return DatabaseConnection().fetchone(
        """
        SELECT id, name, original_filename, media_type, content
        FROM car_documents WHERE car_id = ? AND id = ?
        """,
        (car_id, document_id),
    )


def update_car_document(
    car_id: int, document_id: int, name: str, replacement: Path | None = None
) -> bool:
    name = _document_name(name)
    db = DatabaseConnection()
    if replacement is None:
        query = "UPDATE car_documents SET name = ? WHERE car_id = ? AND id = ?"
        params = (name, car_id, document_id)
    else:
        media_type, content = _read_document(replacement)
        query = """
            UPDATE car_documents SET name = ?, original_filename = ?, media_type = ?, content = ?
            WHERE car_id = ? AND id = ?
        """
        params = (name, replacement.name, media_type, content, car_id, document_id)
    with db.connection:
        return db.execute(query, params).rowcount == 1


def delete_car_document(car_id: int, document_id: int) -> bool:
    db = DatabaseConnection()
    with db.connection:
        return (
            db.execute(
                "DELETE FROM car_documents WHERE car_id = ? AND id = ?", (car_id, document_id)
            ).rowcount
            == 1
        )
