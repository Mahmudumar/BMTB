
import sqlite3

# Markdown rendering is not currently used by the database layer.
from scripts.constants import NOTES_DB


class DatabaseManager:
    """Own the desktop UI's SQLite connection and note CRUD operations."""

    def __init__(self, db_name=f"{NOTES_DB}"):
        """Open the configured database and ensure its base tables exist."""
        self.conn = sqlite3.connect(db_name)
        self.conn.row_factory = sqlite3.Row
        self.cursor = self.conn.cursor()
        # first check if the file is there

        self.create_tables()

    def create_tables(self):
        """Create the notes and key/value configuration tables if absent."""
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT DEFAULT '',
                is_markdown INTEGER DEFAULT 1
            )
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS config (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)

        self.conn.commit()

    # ------------------------
    # Configuration
    # ------------------------

    def get_config(self, key):
        """Return one configuration value or an empty string when unset."""
        self.cursor.execute(
            "SELECT value FROM config WHERE key=?",
            (key,)
        )

        row = self.cursor.fetchone()
        return str(row["value"]) if row else ""

    def set_config(self, key, value):
        """Insert or replace one configuration value and commit it."""
        self.cursor.execute("""
            INSERT INTO config(key, value)
            VALUES(?, ?)
            ON CONFLICT(key)
            DO UPDATE SET value=excluded.value
        """, (key, value))

        self.conn.commit()

    # ------------------------
    # Notes
    # ------------------------

    def get_all_notes_with_content(self):
        """Return newest-first note rows including encrypted content."""
        self.cursor.execute("""
            SELECT id, title, content
            FROM notes
            ORDER BY id DESC
        """)

        return self.cursor.fetchall()

    def get_all_notes(self):
        """Return newest-first note IDs and titles without bodies."""
        self.cursor.execute("""
            SELECT id, title
            FROM notes
            ORDER BY id DESC
        """)

        return self.cursor.fetchall()

    def get_note_content(self, note_id):
        """Return ``(title, content)`` for a note or an empty string if absent."""
        self.cursor.execute("""
            SELECT content, title
            FROM notes
            WHERE id=?
        """, (note_id,))

        row = self.cursor.fetchone()
        return (row["title"], row["content"]) if row else ""

    def create_note(self, title, content):
        """Insert a note and return SQLite's generated integer ID."""
        self.cursor.execute("""
            INSERT INTO notes(title, content, is_markdown)
            VALUES(?, ?, 1)
        """, (title, content,))

        self.conn.commit()
        return self.cursor.lastrowid

    def save_note_content(self, note_id, title, content):
        """Replace a note's stored title and content, then commit."""
        self.cursor.execute("""
            UPDATE notes
            SET content=?, title=?
            WHERE id=?
        """, (content, title, note_id))

        self.conn.commit()

    def rename_note(self, note_id, new_title):
        """Replace only a note title and commit the change."""
        self.cursor.execute("""
            UPDATE notes
            SET title=?
            WHERE id=?
        """, (new_title, note_id))

        self.conn.commit()

    def delete_note(self, note_id):
        """Delete one note by ID and commit the change."""
        self.cursor.execute("""
            DELETE FROM notes
            WHERE id=?
        """, (note_id,))

        self.conn.commit()

    def clear_database_notes(self):
        """Delete every note while retaining the vault configuration."""
        self.cursor.execute("DELETE FROM notes")
        self.conn.commit()

    # ------------------------
    # Cleanup
    # ------------------------

    def close(self):
        """Close the underlying SQLite connection."""
        self.conn.close()
