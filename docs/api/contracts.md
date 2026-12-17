# Thought Book local API contract

## Purpose and transport

The API is a local, offline-only interface for approved ecosystem applications.
It is served by the running Thought Book desktop process at:

```text
http://127.0.0.1:21320
```

The server must never bind to a wildcard or LAN interface. It is available only
after Thought Book has unlocked the vault, although the listener may remain
bound while the vault is locked so that clients receive a `423 Locked` response.

All endpoints require a valid bearer token. All responses include
`Cache-Control: no-store`.

## Authentication

Send the client token as:

```http
Authorization: Bearer <client-token>
```

Tokens are issued explicitly through the Thought Book Settings dialog. There is
no HTTP registration endpoint. Only token hashes are persisted locally, and the
raw token is displayed once when issued.

## Scopes

| Scope | Grants |
| --- | --- |
| `notes.titles` | List note IDs and titles. |
| `notes.read` | Read one decrypted note. |
| `notes.search` | Search titles and decrypted note bodies. |
| `notes.create` | Create notes. |
| `notes.update` | Update note titles and/or bodies. |
| `notes.append` | Append content to a note. |
| `vault.request_unlock` | Ask the desktop UI to show its normal unlock prompt. |

Permissions are independent. A caller must receive every scope required by its
workflow.

## Response envelope

Successful responses use:

```json
{
  "status": "success",
  "data": {}
}
```

Errors use:

```json
{
  "status": "error",
  "error": "Human-readable explanation"
}
```

## Endpoints

### `GET /v1/status`

Required scope: `notes.titles`

Returns the API lock state.

```json
{
  "status": "success",
  "data": {
    "service": "BMTB",
    "locked": false
  }
}
```

### `GET /v1/notes/titles`

Required scope: `notes.titles`

Returns notes ordered newest first. The content is not returned.

```json
{
  "status": "success",
  "data": [
    {"id": 12, "title": "Planning"}
  ]
}
```

### `GET /v1/notes/search?q=<query>`

Required scope: `notes.search`

Searches note titles and decrypted bodies using case-insensitive substring
matching. The query must be non-empty. Results contain a short body preview;
use the note endpoint to retrieve the complete note.

```json
{
  "status": "success",
  "data": [
    {
      "id": 12,
      "title": "Planning",
      "preview": "Relevant matching text..."
    }
  ]
}
```

### `GET /v1/notes/<note_id>`

Required scope: `notes.read`

Returns one decrypted note.

```json
{
  "status": "success",
  "data": {
    "id": 12,
    "title": "Planning",
    "content": "The complete note body"
  }
}
```

Stored Fernet ciphertext is never returned to API clients.

### `POST /v1/notes`

Required scope: `notes.create`

Creates a note. `title` and `content` are strings; both default to empty input,
with an empty title normalized to `Untitled`.

Request:

```json
{
  "title": "A new note",
  "content": "Note body"
}
```

Returns `201 Created` with the created note in the normal response envelope.

### `PATCH /v1/notes/<note_id>`

Required scope: `notes.update`

Updates either or both of `title` and `content`. The request must be a non-empty
JSON object containing only those fields.

```json
{
  "content": "Replaced body"
}
```

The response contains the complete updated, decrypted note.

### `POST /v1/notes/<note_id>/append`

Required scope: `notes.append`

Appends a non-empty `content` string to the existing note. If the note already
contains content, the new content is separated by one newline.

```json
{
  "content": "Additional thought"
}
```

The response contains the complete updated, decrypted note.

### `POST /v1/vault/request-unlock`

Required scope: `vault.request_unlock`

Asks the desktop UI to display its normal unlock prompt. This endpoint never
accepts a password and never unlocks the vault directly.

When a prompt is scheduled, the endpoint returns `202 Accepted`:

```json
{
  "status": "success",
  "data": {
    "locked": true,
    "requested": true
  }
}
```

If the vault is already unlocked, the response is `200` with `locked: false`.

## HTTP errors

| Status | Meaning |
| --- | --- |
| `400` | Invalid JSON, missing query, or invalid field type. |
| `401` | Missing, malformed, revoked, or invalid bearer token. |
| `403` | Request is not loopback or token lacks the endpoint scope. |
| `404` | Requested note does not exist. |
| `423` | The vault is currently locked. |
| `500` | Stored note content could not be decrypted. |
| `503` | The local database or unlock handoff is unavailable. |

## Client behavior

Clients should use short request timeouts, avoid repeated unlock requests, and
handle `401`, `403`, and `423` explicitly. Clients must not log bearer tokens,
note bodies, or decrypted search data.
