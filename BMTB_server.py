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
