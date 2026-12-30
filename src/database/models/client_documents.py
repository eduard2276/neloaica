"""Documents attached to clients.

Same rules as the vehicle documents (PDF / JPG / PNG, 10 MB, content checked against the
extension), so the validation is shared with :mod:`car_documents` instead of copied.
"""

from pathlib import Path

from ..connection import DatabaseConnection
from .car_documents import _document_name, _read_document


def create_client_documents_table():
    db = DatabaseConnection()
    db.execute("""
        CREATE TABLE IF NOT EXISTS client_documents (
            id INTEGER PRIMARY KEY,
            client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            original_filename TEXT NOT NULL,
            media_type TEXT NOT NULL,
            content BLOB NOT NULL,
            added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """)
    db.execute(
        "CREATE INDEX IF NOT EXISTS idx_client_documents_client_id ON client_documents(client_id)"
    )
    db.commit()


def validate_client_document(path: Path) -> None:
    """Raise ValueError/OSError when the file cannot be attached as a client document."""
    _read_document(path)


def add_client_document(client_id: int, name: str, path: Path) -> int:
    name = _document_name(name)
    media_type, content = _read_document(path)
    db = DatabaseConnection()
    with db.connection:
        cursor = db.execute(
            """
            INSERT INTO client_documents (client_id, name, original_filename, media_type, content)
            VALUES (?, ?, ?, ?, ?)
            """,
            (client_id, name, path.name, media_type, content),
        )
        return cursor.lastrowid


def list_client_documents(client_id: int) -> list[dict]:
    return DatabaseConnection().fetchall(
        """
        SELECT id, name, original_filename, added_at
        FROM client_documents WHERE client_id = ? ORDER BY id DESC
        """,
        (client_id,),
    )


def get_client_document(client_id: int, document_id: int) -> dict | None:
    return DatabaseConnection().fetchone(
        """
        SELECT id, name, original_filename, media_type, content
        FROM client_documents WHERE client_id = ? AND id = ?
        """,
        (client_id, document_id),
    )


def update_client_document(
    client_id: int, document_id: int, name: str, replacement: Path | None = None
) -> bool:
    name = _document_name(name)
    db = DatabaseConnection()
    if replacement is None:
        query = "UPDATE client_documents SET name = ? WHERE client_id = ? AND id = ?"
        params = (name, client_id, document_id)
    else:
        media_type, content = _read_document(replacement)
        query = """
            UPDATE client_documents
            SET name = ?, original_filename = ?, media_type = ?, content = ?
            WHERE client_id = ? AND id = ?
        """
        params = (name, replacement.name, media_type, content, client_id, document_id)
    with db.connection:
        return db.execute(query, params).rowcount == 1


def delete_client_document(client_id: int, document_id: int) -> bool:
    db = DatabaseConnection()
    with db.connection:
        return (
            db.execute(
                "DELETE FROM client_documents WHERE client_id = ? AND id = ?",
                (client_id, document_id),
            ).rowcount
            == 1
        )
