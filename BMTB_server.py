"""Offline-only, authenticated API server for Thought Book.

The server is intentionally loopback-only.  It does not expose registration
over HTTP; client tokens are issued explicitly by the Thought Book settings
UI through :class:`BMTBServer.issue_client_token`.
"""

from __future__ import annotations

from functools import wraps
from threading import RLock, Thread, current_thread
from typing import Callable

from flask import Flask, jsonify, request
from werkzeug.serving import make_server

from scripts.api_service import (
    ClientRegistry,
    NoteDecryptionError,
    NoteNotFoundError,
    VaultLockedError,
    VaultService,
)
from scripts.constants import NOTES_DB


HOST = "127.0.0.1"
PORT = 21320


def _error(message: str, status_code: int):
    return jsonify({"status": "error", "error": message}), status_code


def create_app(service: VaultService, registry: ClientRegistry) -> Flask:
    app = Flask(__name__)

    @app.before_request
    def require_loopback():
        if request.remote_addr not in {"127.0.0.1", "::1"}:
            return _error("Local access only", 403)
        return None

    def require_scope(scope: str) -> Callable:
        def decorator(handler: Callable) -> Callable:
            @wraps(handler)
            def wrapped(*args, **kwargs):
                authorization = request.headers.get("Authorization", "")
                scheme, _, token = authorization.partition(" ")
                if scheme.lower() != "bearer" or not token:
                    return _error("Authentication required", 401)

                client = registry.authenticate(token.strip())
                if client is None:
                    return _error("Invalid credentials", 401)
                if scope not in client["scopes"]:
                    return _error("Insufficient scope", 403)

                request.api_client = client
                return handler(*args, **kwargs)

            return wrapped

        return decorator

    @app.after_request
    def prevent_caching(response):
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/v1/status")
    @require_scope("notes.titles")
    def status():
        return jsonify({
            "status": "success",
            "data": {
                "service": "BMTB",
                "locked": not service.is_unlocked,
            },
        })

    @app.get("/v1/notes/titles")
    @require_scope("notes.titles")
    def get_all_note_titles():
        try:
            return jsonify({"status": "success", "data": service.list_titles()})
        except VaultLockedError:
            return _error("Vault is locked", 423)
        except FileNotFoundError:
            return _error("Notes database is unavailable", 503)

    @app.get("/v1/notes/search")
    @require_scope("notes.search")
    def search_notes():
        query = request.args.get("q", "").strip()
        if not query:
            return _error("A non-empty q parameter is required", 400)
        try:
            return jsonify({
                "status": "success",
                "data": service.search_notes(query),
            })
        except VaultLockedError:
            return _error("Vault is locked", 423)
        except FileNotFoundError:
            return _error("Notes database is unavailable", 503)
        except NoteDecryptionError:
            return _error("Note content could not be decrypted", 500)

    @app.get("/v1/notes/<int:note_id>")
    @require_scope("notes.read")
    def get_note_content_by_id(note_id: int):
        try:
            return jsonify({"status": "success", "data": service.get_note(note_id)})
        except VaultLockedError:
            return _error("Vault is locked", 423)
        except NoteNotFoundError:
            return _error("Note not found", 404)
        except FileNotFoundError:
            return _error("Notes database is unavailable", 503)
        except NoteDecryptionError:
            return _error("Note content could not be decrypted", 500)

    @app.post("/v1/notes")
    @require_scope("notes.create")
    def create_note():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return _error("A JSON object is required", 400)

        title = data.get("title", "Untitled")
        content = data.get("content", "")
        if not isinstance(title, str) or not isinstance(content, str):
            return _error("title and content must be strings", 400)
        title = title.strip() or "Untitled"

        try:
            note = service.create_note(title, content)
            return jsonify({"status": "success", "data": note}), 201
        except VaultLockedError:
            return _error("Vault is locked", 423)
        except FileNotFoundError:
            return _error("Notes database is unavailable", 503)

    @app.patch("/v1/notes/<int:note_id>")
    @require_scope("notes.update")
    def update_note(note_id: int):
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not data:
            return _error("A non-empty JSON object is required", 400)
        if any(key not in {"title", "content"} for key in data):
            return _error("Only title and content may be updated", 400)
        if any(not isinstance(value, str) for value in data.values()):
            return _error("title and content must be strings", 400)

        title = data.get("title")
        if title is not None:
            title = title.strip() or "Untitled"
        try:
            note = service.update_note(
                note_id,
                title=title,
                content=data.get("content"),
            )
            return jsonify({"status": "success", "data": note})
        except VaultLockedError:
            return _error("Vault is locked", 423)
        except NoteNotFoundError:
            return _error("Note not found", 404)
        except FileNotFoundError:
            return _error("Notes database is unavailable", 503)

    @app.post("/v1/notes/<int:note_id>/append")
    @require_scope("notes.append")
    def append_note(note_id: int):
        data = request.get_json(silent=True)
        content = data.get("content") if isinstance(data, dict) else None
        if not isinstance(content, str) or not content:
            return _error("A non-empty content string is required", 400)

        try:
            note = service.append_note(note_id, content)
            return jsonify({"status": "success", "data": note})
        except VaultLockedError:
            return _error("Vault is locked", 423)
        except NoteNotFoundError:
            return _error("Note not found", 404)
        except FileNotFoundError:
            return _error("Notes database is unavailable", 503)
        except NoteDecryptionError:
            return _error("Note content could not be decrypted", 500)

    @app.post("/v1/vault/request-unlock")
    @require_scope("vault.request_unlock")
    def request_unlock():
        if service.is_unlocked:
            return jsonify({
                "status": "success",
                "data": {"locked": False, "requested": False},
            })
        try:
            requested = service.request_unlock()
        except Exception:
            return _error("Unlock request could not be delivered", 503)
        if not requested:
            return _error("Unlock request is unavailable", 503)
        return jsonify({
            "status": "success",
            "data": {"locked": True, "requested": True},
        }), 202

    return app


class BMTBServer:
    """Lifecycle wrapper for the loopback WSGI server."""

    def __init__(
        self,
        host: str = HOST,
        port: int = PORT,
        db_path=NOTES_DB,
    ) -> None:
        if host not in {"127.0.0.1", "::1"}:
            raise ValueError("BMTBServer may only bind to loopback")

        self.host = host
        self.port = port
        self.service = VaultService(db_path)
        self.registry = ClientRegistry()
        self.app = create_app(self.service, self.registry)
        self._server = None
        self._thread: Thread | None = None
        self._lifecycle_lock = RLock()

    def start(self) -> None:
        with self._lifecycle_lock:
            if self._thread and self._thread.is_alive():
                return
            self._server = make_server(
                self.host,
                self.port,
                self.app,
                threaded=True,
            )
            self._thread = Thread(
                target=self._server.serve_forever,
                name="bmtb-local-api",
                daemon=True,
            )
            self._thread.start()

    def unlock(self, dek: bytes) -> None:
        self.service.unlock(dek)
        self.start()

    def lock(self) -> None:
        self.service.lock()

    def set_unlock_request_handler(self, handler) -> None:
        self.service.set_unlock_request_handler(handler)

    def stop(self) -> None:
        with self._lifecycle_lock:
            self.service.lock()
            server = self._server
            thread = self._thread
            self._server = None
            self._thread = None

        if server is not None:
            server.shutdown()
            server.server_close()
        if thread is not None and thread is not current_thread():
            thread.join(timeout=3)

    def issue_client_token(self, client_id: str, scopes) -> str:
        return self.registry.issue_token(client_id, scopes)

    def list_clients(self):
        return self.registry.list_clients()

    def revoke_client(self, client_id: str) -> bool:
        return self.registry.revoke(client_id)


if __name__ == "__main__":
    raise SystemExit(
        "BMTB_server is embedded in Thought Book and cannot be started standalone"
    )
