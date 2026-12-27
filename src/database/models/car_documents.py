"""Documents attached to cars."""

from pathlib import Path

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
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS car_documents (
            id INTEGER PRIMARY KEY,
            car_id INTEGER NOT NULL REFERENCES cars(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            original_filename TEXT NOT NULL,
            media_type TEXT NOT NULL,
            content BLOB NOT NULL,
            added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    db.execute("CREATE INDEX IF NOT EXISTS idx_car_documents_car_id ON car_documents(car_id)")
    db.commit()


def add_car_document(car_id: int, name: str, path: Path) -> int:
    name = name.strip()
    if not name:
        raise ValueError("Introdu un nume pentru document.")
    file_format = DOCUMENT_FORMATS.get(path.suffix.lower())
    if file_format is None:
        raise ValueError("Alege un fișier PDF, JPG sau PNG.")

    with path.open("rb") as source:
        content = source.read(MAX_DOCUMENT_SIZE + 1)
    if len(content) > MAX_DOCUMENT_SIZE:
        raise ValueError("Fișierul depășește limita de 10 MB.")
    media_type, signatures = file_format
    if not content.startswith(signatures):
        raise ValueError("Conținutul fișierului nu corespunde formatului ales.")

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
        SELECT name, original_filename, media_type, content
        FROM car_documents WHERE car_id = ? AND id = ?
        """,
        (car_id, document_id),
    )
