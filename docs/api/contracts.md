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

### Search notes

`GET /v1/notes/search?q=<query>` requires `notes.search` and searches note
titles and decrypted content.

### Get a note

`GET /v1/notes/<note_id>` requires `notes.read` and returns the decrypted note
content. Stored Fernet ciphertext is never returned to clients.

### Create a note

`POST /v1/notes` requires `notes.create` and accepts a JSON object containing
`title` and `content`.

### Update a note

`PATCH /v1/notes/<note_id>` requires `notes.update` and accepts `title`,
`content`, or both.

### Append to a note

`POST /v1/notes/<note_id>/append` requires `notes.append` and accepts a JSON
object containing `content`.

### Request an unlock

`POST /v1/vault/request-unlock` requires `vault.request_unlock`. It asks the
desktop UI to display its normal unlock prompt; it never unlocks the vault by
itself.

## Errors

- `401`: missing or invalid credentials
- `403`: the client lacks the required scope or the request is not local
- `404`: note does not exist
- `423`: the Thought Book vault is locked
- `503`: the notes database is unavailable

