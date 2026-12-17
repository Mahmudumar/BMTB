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


API_SCOPES = frozenset(("notes.titles", "notes.read"))
API_CLIENTS_FILE = HIDDEN_FOLDER / "api_clients.json"


class VaultLockedError(Exception):
    """Raised when an API operation needs an unlocked vault."""


class NoteNotFoundError(Exception):
    """Raised when a requested note does not exist."""


class NoteDecryptionError(Exception):
    """Raised when stored note content cannot be decrypted."""


class VaultService:
    """Thread-safe, read-only access to the unlocked notes vault."""

    def __init__(self, db_path: Path | str = NOTES_DB) -> None:
        self.db_path = Path(db_path)
        self._state_lock = RLock()
        self._dek: bytes | None = None

    @property
    def is_unlocked(self) -> bool:
        with self._state_lock:
            return self._dek is not None

    def unlock(self, dek: bytes) -> None:
        if not dek:
            raise ValueError("A non-empty data encryption key is required")
        with self._state_lock:
            self._dek = bytes(dek)

    def lock(self) -> None:
        with self._state_lock:
            self._dek = None

    def _connect_read_only(self) -> sqlite3.Connection:
        if not self.db_path.exists():
            raise FileNotFoundError(str(self.db_path))

        connection = sqlite3.connect(str(self.db_path))
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only = ON")
        return connection

    def list_titles(self) -> list[dict[str, object]]:
        with self._state_lock:
            if self._dek is None:
                raise VaultLockedError

            with self._connect_read_only() as connection:
                rows = connection.execute(
                    "SELECT id, title FROM notes ORDER BY id DESC"
                ).fetchall()

            return [{"id": row["id"], "title": row["title"]} for row in rows]

    def get_note(self, note_id: int) -> dict[str, object]:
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
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def _read(self) -> dict[str, dict[str, object]]:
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
        if self._clients is None:
            self._clients = self._read()
        return self._clients

    def _write(self, clients: dict[str, dict[str, object]]) -> None:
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
        normalised = sorted({str(scope).strip() for scope in scopes if str(scope).strip()})
        if not normalised or not set(normalised).issubset(API_SCOPES):
            raise ValueError("Unsupported or empty API scope")
        return normalised

    def issue_token(self, client_id: str, scopes: Iterable[str]) -> str:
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
        with self._lock:
            clients = self._loaded_clients()
            return [
                {"client_id": client_id, "scopes": list(client.get("scopes", []))}
                for client_id, client in sorted(clients.items())
            ]

    def revoke(self, client_id: str) -> bool:
        with self._lock:
            clients = self._loaded_clients()
            if client_id not in clients:
                return False
            updated_clients = dict(clients)
            del updated_clients[client_id]
            self._write(updated_clients)
            self._clients = updated_clients
            return True
