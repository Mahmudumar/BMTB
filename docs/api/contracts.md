The Thought Book API is an offline-only, read-only service for approved local
apps. It binds to `127.0.0.1` and is available only while Thought Book has an
unlocked vault. Every endpoint requires a scoped bearer token issued explicitly
from the Thought Book settings window. There is no HTTP registration endpoint.

## Authentication

Send the token as:

```http
Authorization: Bearer <client-token>
```

Tokens are shown once when issued. Only token hashes are stored locally. A
client can be granted `notes.titles` or both `notes.titles` and `notes.read`.

## Endpoints

### Service status

`GET /v1/status` requires `notes.titles` and returns whether the vault is
currently locked.

### Get note titles

`GET /v1/notes/titles` requires `notes.titles`.

### Get a note

`GET /v1/notes/<note_id>` requires `notes.read` and returns the decrypted note
content. Stored Fernet ciphertext is never returned to clients.

## Errors

- `401`: missing or invalid credentials
- `403`: the client lacks the required scope or the request is not local
- `404`: note does not exist
- `423`: the Thought Book vault is locked
- `503`: the notes database is unavailable

