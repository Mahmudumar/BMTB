import sqlite3

from cryptography.fernet import Fernet

from BMTB_server import create_app
from scripts.api_service import ClientRegistry, VaultService


def make_database(path, key):
    connection = sqlite3.connect(path)
    connection.execute(
        "CREATE TABLE notes (id INTEGER PRIMARY KEY, title TEXT NOT NULL, "
        "content TEXT DEFAULT '', is_markdown INTEGER DEFAULT 1)"
    )
    encrypted = Fernet(key).encrypt(b"private note").decode("utf-8")
    connection.execute(
        "INSERT INTO notes(id, title, content) VALUES (?, ?, ?)",
        (1, "Secret title", encrypted),
    )
    connection.commit()
    connection.close()


def test_api_requires_authentication_and_respects_lock(tmp_path):
    key = Fernet.generate_key()
    database = tmp_path / "notes.db"
    make_database(database, key)

    service = VaultService(database)
    registry = ClientRegistry(tmp_path / "api_clients.json")
    titles_token = registry.issue_token("search-app", ["notes.titles"])
    read_token = registry.issue_token("reader-app", ["notes.titles", "notes.read"])
    client = create_app(service, registry).test_client()

    assert client.get("/v1/notes/titles").status_code == 401

    service.unlock(key)
    response = client.get(
        "/v1/notes/titles",
        headers={"Authorization": f"Bearer {titles_token}"},
    )
    assert response.status_code == 200
    assert response.get_json()["data"] == [{"id": 1, "title": "Secret title"}]

    response = client.get(
        "/v1/notes/1",
        headers={"Authorization": f"Bearer {titles_token}"},
    )
    assert response.status_code == 403

    response = client.get(
        "/v1/notes/1",
        headers={"Authorization": f"Bearer {read_token}"},
    )
    assert response.status_code == 200
    assert response.get_json()["data"]["content"] == "private note"

    service.lock()
    response = client.get(
        "/v1/notes/titles",
        headers={"Authorization": f"Bearer {titles_token}"},
    )
    assert response.status_code == 423


def test_revoked_tokens_stop_working(tmp_path):
    registry = ClientRegistry(tmp_path / "api_clients.json")
    token = registry.issue_token("temporary-app", ["notes.titles"])
    assert registry.authenticate(token) is not None
    assert registry.revoke("temporary-app") is True
    assert registry.authenticate(token) is None
