# Thought Book developer documentation

Thought Book is a Windows desktop note-taking application. It keeps the notes
vault on the local machine while providing a controlled, loopback-only API for
other approved applications in the ecosystem.

This documentation describes the code currently in this repository. It is
intended for developers maintaining Thought Book, integrating another local
application, or packaging the application for Windows.

## Start here

- [Developer guide](DEVELOPER_GUIDE.md): repository map, runtime flow, and
  maintenance workflow.
- [Architecture](ARCHITECTURE.md): application layers and the relationship
  between the Qt UI, vault, database, and local API.
- [Security model](SECURITY_MODEL.md): encryption, lock state, API tokens,
  trust boundaries, and security rules.
- [API contracts](api/contracts.md): current endpoints, scopes, request bodies,
  response shapes, and errors.
- [Backup guide](how_to.md): local backup guidance and limitations.
- [Deployment guide](PROJECT_DOCUMENTATION.md#deployment): packaging notes.

## Important terminology

| Term | Meaning |
| --- | --- |
| Vault | The local Thought Book notes database and its encryption configuration. |
| DEK | The Fernet data-encryption key used to encrypt note bodies. |
| KEK | The key-encryption key derived from the user password and salt. |
| Local API | The loopback-only HTTP service served by `BMTB_server.py`. |
| Client token | A bearer credential issued by the Thought Book settings UI to an approved local app. |
| Scope | A permission attached to a client token. |

## Current boundaries

The local API is read/write for the explicitly scoped note operations documented
in [API contracts](api/contracts.md). It is not a general database API. It does
not expose the master password, DEK, password hash, SQLite configuration, or
arbitrary SQL.

The API is local-only. It binds to `127.0.0.1`, and every endpoint requires a
bearer token with the required scope. “Offline” describes this API transport;
the desktop application still contains separate optional online functionality
for licensing, feedback, and software updates.
