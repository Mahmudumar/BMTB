"""Core services used by the local Thought Book API.

This module deliberately has no Qt or Flask imports.  It owns the small
amount of state the API needs and reads the notes database in read-only mode.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import tempfile
from pathlib import Path
from threading import RLock
from typing import Iterable

from cryptography.fernet import Fernet, InvalidToken

from scripts.constants import HIDDEN_FOLDER, NOTES_DB


API_SCOPES = frozenset(
    (
        "notes.titles",
        "notes.read",
        "notes.search",
        "notes.create",
        "notes.update",
        "notes.append",
        "vault.request_unlock",
    )
)
API_CLIENTS_FILE = HIDDEN_FOLDER / "api_clients.json"


class VaultLockedError(Exception):
    """Raised when an API operation needs an unlocked vault."""


class NoteNotFoundError(Exception):
    """Raised when a requested note does not exist."""


class NoteDecryptionError(Exception):
    """Raised when stored note content cannot be decrypted."""


class VaultService:
    """Thread-safe access to the unlocked vault for API reads and writes."""

    def __init__(self, db_path: Path | str = NOTES_DB) -> None:
        self.db_path = Path(db_path)
        self._state_lock = RLock()
        self._dek: bytes | None = None
        self._unlock_request_handler = None
        self._unlock_request_pending = False

    @property
    def is_unlocked(self) -> bool:
        """Return whether an in-memory DEK is currently available."""
        with self._state_lock:
            return self._dek is not None

    def unlock(self, dek: bytes) -> None:
        """Install the DEK supplied by the already-authenticated Qt session."""
        if not dek:
            raise ValueError("A non-empty data encryption key is required")
        with self._state_lock:
            self._dek = bytes(dek)
            self._unlock_request_pending = False

    def lock(self) -> None:
        """Drop the service's DEK reference so API note access is suspended."""
        with self._state_lock:
            self._dek = None

    def set_unlock_request_handler(self, handler) -> None:
        """Set the callback that hands an unlock request back to the Qt thread."""
        self._unlock_request_handler = handler

    def request_unlock(self) -> bool:
        """Schedule one UI unlock prompt, returning whether it was accepted."""
        with self._state_lock:
            if self._dek is not None or self._unlock_request_pending:
                return False
            handler = self._unlock_request_handler
            if handler is None:
                return False
            self._unlock_request_pending = True

        handler()
        return True

    def _connect_read_only(self) -> sqlite3.Connection:
        """Open a query-only connection without creating a missing database."""
        if not self.db_path.exists():
            raise FileNotFoundError(str(self.db_path))

        connection = sqlite3.connect(str(self.db_path))
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only = ON")
        return connection

    def list_titles(self) -> list[dict[str, object]]:
        """Return newest-first note IDs and titles while the vault is unlocked."""
        with self._state_lock:
            if self._dek is None:
                raise VaultLockedError

            with self._connect_read_only() as connection:
                rows = connection.execute(
                    "SELECT id, title FROM notes ORDER BY id DESC"
                ).fetchall()

            return [{"id": row["id"], "title": row["title"]} for row in rows]

    def get_note(self, note_id: int) -> dict[str, object]:
        """Load and decrypt one note, raising typed errors for API mapping."""
        with self._state_lock:
            if self._dek is None:
                raise VaultLockedError

            with self._connect_read_only() as connection:
                row = connection.execute(
                    "SELECT id, title, content FROM notes WHERE id=?",
                    (note_id,),
                ).fetchone()

            if row is None:
                raise NoteNotFoundError

            encrypted_content = row["content"] or ""
            content = ""
            if encrypted_content:
                try:
                    content = Fernet(self._dek).decrypt(
                        str(encrypted_content).encode("utf-8")
                    ).decode("utf-8")
                except (InvalidToken, UnicodeDecodeError, ValueError) as error:
                    raise NoteDecryptionError from error

            return {
                "id": row["id"],
                "title": row["title"],
                "content": content,
            }

    def search_notes(self, query: str) -> list[dict[str, object]]:
        """Search titles and decrypted bodies using case-insensitive matching."""
        query = query.strip().casefold()
        with self._state_lock:
            if self._dek is None:
                raise VaultLockedError

            with self._connect_read_only() as connection:
                rows = connection.execute(
                    "SELECT id, title, content FROM notes ORDER BY id DESC"
                ).fetchall()

            cipher = Fernet(self._dek)
            results = []
            for row in rows:
                encrypted_content = row["content"] or ""
                content = ""
                if encrypted_content:
                    try:
                        content = cipher.decrypt(
                            str(encrypted_content).encode("utf-8")
                        ).decode("utf-8")
                    except (InvalidToken, UnicodeDecodeError, ValueError) as error:
                        raise NoteDecryptionError from error

                title = str(row["title"] or "")
                if query in title.casefold() or query in content.casefold():
                    results.append({
                        "id": row["id"],
                        "title": title,
                        "preview": content[:240],
                    })
            return results

    def _require_unlocked(self) -> bytes:
        """Return the active DEK or stop the operation with a lock error."""
        if self._dek is None:
            raise VaultLockedError
        return self._dek

    def _connect_writable(self) -> sqlite3.Connection:
        """Open a write connection for parameterized API note mutations."""
        if not self.db_path.exists():
            raise FileNotFoundError(str(self.db_path))
        connection = sqlite3.connect(str(self.db_path))
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def create_note(self, title: str, content: str) -> dict[str, object]:
        """Encrypt and insert a new note, returning its decrypted API shape."""
        with self._state_lock:
            dek = self._require_unlocked()
            encrypted_content = (
                Fernet(dek).encrypt(content.encode("utf-8")).decode("utf-8")
                if content
                else ""
            )
            with self._connect_writable() as connection:
                cursor = connection.execute(
                    "INSERT INTO notes(title, content, is_markdown) VALUES (?, ?, 1)",
                    (title, encrypted_content),
                )
                note_id = cursor.lastrowid
            return {"id": note_id, "title": title, "content": content}

    def update_note(
        self,
        note_id: int,
        title: str | None = None,
        content: str | None = None,
    ) -> dict[str, object]:
        """Replace whichever supplied fields are present and return the note."""
        with self._state_lock:
            dek = self._require_unlocked()
            with self._connect_writable() as connection:
                row = connection.execute(
                    "SELECT title, content FROM notes WHERE id=?", (note_id,)
                ).fetchone()
                if row is None:
                    raise NoteNotFoundError

                next_title = row["title"] if title is None else title
                next_content = row["content"] or ""
                if content is not None:
                    next_content = (
                        Fernet(dek).encrypt(content.encode("utf-8")).decode("utf-8")
                        if content
                        else ""
                    )
                connection.execute(
                    "UPDATE notes SET title=?, content=? WHERE id=?",
                    (next_title, next_content, note_id),
                )

            return self.get_note(note_id)

    def append_note(self, note_id: int, content: str) -> dict[str, object]:
        """Decrypt, newline-append, re-encrypt, and return one note."""
        with self._state_lock:
            dek = self._require_unlocked()
            with self._connect_writable() as connection:
                row = connection.execute(
                    "SELECT title, content FROM notes WHERE id=?", (note_id,)
                ).fetchone()
                if row is None:
                    raise NoteNotFoundError

                existing = ""
                if row["content"]:
                    try:
                        existing = Fernet(dek).decrypt(
                            str(row["content"]).encode("utf-8")
                        ).decode("utf-8")
                    except (InvalidToken, UnicodeDecodeError, ValueError) as error:
                        raise NoteDecryptionError from error

                combined = f"{existing}\n{content}" if existing else content
                encrypted = Fernet(dek).encrypt(
                    combined.encode("utf-8")
                ).decode("utf-8")
                connection.execute(
                    "UPDATE notes SET content=? WHERE id=?",
                    (encrypted, note_id),
                )

            return self.get_note(note_id)


class ClientRegistry:
    """Persistent registry of scoped API clients.

    Only token hashes are persisted.  The raw token is returned once to the
    user from the settings UI and is never recoverable from this file.
    """

    def __init__(self, path: Path | str = API_CLIENTS_FILE) -> None:
        self.path = Path(path)
        self._lock = RLock()
        self._clients: dict[str, dict[str, object]] | None = None

    @staticmethod
    def _hash_token(token: str) -> str:
        """Hash a random bearer token so the raw credential is never persisted."""
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def _read(self) -> dict[str, dict[str, object]]:
        """Read and structurally filter the local client registry file."""
        if not self.path.exists():
            return {}
        try:
            with self.path.open("r", encoding="utf-8") as source:
                data = json.load(source)
            if not isinstance(data, dict):
                return {}
            return {
                str(client_id): client
                for client_id, client in data.items()
                if isinstance(client, dict)
            }
        except (OSError, json.JSONDecodeError):
            return {}

    def _loaded_clients(self) -> dict[str, dict[str, object]]:
        """Load the registry once for stable in-process authentication state."""
        if self._clients is None:
            self._clients = self._read()
        return self._clients

    def _write(self, clients: dict[str, dict[str, object]]) -> None:
        """Atomically replace the registry file after a client change."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary_name = tempfile.mkstemp(
            prefix="api_clients_",
            suffix=".tmp",
            dir=str(self.path.parent),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as target:
                json.dump(clients, target, indent=2, sort_keys=True)
                target.flush()
                os.fsync(target.fileno())
            os.replace(temporary_name, self.path)
        finally:
            if os.path.exists(temporary_name):
                os.remove(temporary_name)

    @staticmethod
    def _normalise_scopes(scopes: Iterable[str]) -> list[str]:
        """Validate and deterministically order the requested permissions."""
        normalised = sorted({str(scope).strip() for scope in scopes if str(scope).strip()})
        if not normalised or not set(normalised).issubset(API_SCOPES):
            raise ValueError("Unsupported or empty API scope")
        return normalised

    def issue_token(self, client_id: str, scopes: Iterable[str]) -> str:
        """Create a random token and persist only its hash and scopes."""
        client_id = client_id.strip()
        if not client_id or len(client_id) > 100:
            raise ValueError("Client ID must be between 1 and 100 characters")
        normalised_scopes = self._normalise_scopes(scopes)
        token = secrets.token_urlsafe(32)

        with self._lock:
            clients = self._loaded_clients()
            updated_clients = dict(clients)
            updated_clients[client_id] = {
                "token_hash": self._hash_token(token),
                "scopes": normalised_scopes,
            }
            self._write(updated_clients)
            self._clients = updated_clients
        return token

    def authenticate(self, token: str) -> dict[str, object] | None:
        """Resolve a presented bearer token without exposing stored hashes."""
        if not token:
            return None
        token_hash = self._hash_token(token)
        with self._lock:
            clients = self._loaded_clients()
            for client_id, client in clients.items():
                stored_hash = str(client.get("token_hash", ""))
                if hmac.compare_digest(token_hash, stored_hash):
                    return {
                        "client_id": client_id,
                        "scopes": list(client.get("scopes", [])),
                    }
        return None

    def list_clients(self) -> list[dict[str, object]]:
        """Return client metadata without returning token material."""
        with self._lock:
            clients = self._loaded_clients()
            return [
                {"client_id": client_id, "scopes": list(client.get("scopes", []))}
                for client_id, client in sorted(clients.items())
            ]

    def revoke(self, client_id: str) -> bool:
        """Remove a client token and report whether that client existed."""
        with self._lock:
            clients = self._loaded_clients()
            if client_id not in clients:
                return False
            updated_clients = dict(clients)
            del updated_clients[client_id]
            self._write(updated_clients)
            self._clients = updated_clients
            return True
