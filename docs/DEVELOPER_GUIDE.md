# Developer guide

## Repository map

| Path | Responsibility |
| --- | --- |
| `main.py` | Minimal desktop entry point. |
| `note_app.py` | Main PyQt5 window, note editing, autosave, onboarding, lock lifecycle, and API integration. |
| `BMTB_server.py` | Loopback Flask application factory and server lifecycle wrapper. |
| `scripts/api_service.py` | Qt-free vault service and API client registry. |
| `scripts/database_manager.py` | SQLite schema creation and desktop UI database operations. |
| `scripts/password_manager.py` | Password dialog, PBKDF2 key derivation, DEK wrapping, and Fernet note encryption. |
| `scripts/constants.py` | Paths, application metadata, logging, and deployment constants. |
| `scripts/settings_manager.py` | Settings dialog, including local API client-token management. |
| `scripts/license_manager.py` | Optional license validation and purchase flow. |
| `scripts/auto_updater.py` | Optional update checking and installer download flow. |
| `deploy.py` | PyInstaller/NSIS deployment workflow. |
| `tests/test_bmtb_server.py` | Focused API service and endpoint tests. |
| `docs/api/contracts.md` | Machine-facing API contract. |

## Runtime flow

1. `main.py` calls `note_app.main()`.
2. `NoteApp` creates the database manager and `BMTBServer` object.
3. The UI determines whether onboarding or password unlock is required.
4. After successful unlock, `NoteApp._unlock_internal_api()` passes the active
   DEK to `BMTBServer.unlock()`.
5. `BMTBServer` starts the listener on `127.0.0.1:21320`.
6. API requests authenticate against the client registry and invoke
   `VaultService` methods.
7. Locking clears the service DEK, so note operations return `423`.
8. Application exit calls `BMTBServer.stop()`.

## Working with notes

The desktop UI stores note body content as a Fernet token encoded as text. API
callers send ordinary UTF-8 text. `VaultService` performs encryption for
creates, updates, and appends, and decryption for reads and search.

The API deliberately does not expose the `DatabaseManager` object. This keeps
the HTTP layer independent of Qt and prevents request handlers from using UI
state as a database service.

## Adding or changing an API endpoint

When an endpoint is necessary:

1. Define the service operation in `VaultService` first.
2. Decide the smallest dedicated scope.
3. Validate request types and required fields in `BMTB_server.py`.
4. Use the existing error conventions:
   - `400` invalid request;
   - `401` missing or invalid token;
   - `403` insufficient scope or non-loopback request;
   - `404` missing note;
   - `423` locked vault;
   - `503` unavailable local service.
5. Keep note content out of logs and error messages.
6. Add a focused test covering authentication, scope enforcement, lock state,
   and the successful operation.
7. Update `docs/api/contracts.md` in the same change.

Do not add a public registration route. Client credentials must continue to be
issued through an explicit local user action.

## API client integration

An ecosystem application should:

1. Ask the Thought Book user to issue a token for that application.
2. Store the token in its own local secure configuration.
3. Send it in the `Authorization` header.
4. Treat `401` as revoked or invalid credentials.
5. Treat `403` as a missing permission.
6. Treat `423` as a locked vault.
7. Use `POST /v1/vault/request-unlock` only when the user has granted
   `vault.request_unlock`.
8. Re-fetch note content after a successful create/update/append response rather
   than assuming local state is authoritative.

The current API is synchronous request/response HTTP. Clients should use short
timeouts and avoid retry loops that repeatedly trigger user-visible actions.

## Development setup

The repository is Windows-oriented and uses PyQt5. Install the dependencies
needed by the application and server in the active environment before running
the application or tests. The server-specific dependency is Flask; the local
server uses Werkzeug's WSGI server through Flask's dependency set.

Useful commands from the repository root are:

```cmd
python main.py
pytest tests\test_bmtb_server.py
```

The API tests use temporary SQLite databases and do not require a real user
vault or a running desktop window.

## Deployment

`deploy.py` builds the desktop executable with PyInstaller and creates the NSIS
installer. Because `main.py` imports `note_app.py`, and `note_app.py` imports
`BMTB_server.py`, the API code is included through the normal application
import graph.

The deployed application still needs its runtime resources and the user's
`%APPDATA%` directory. Do not copy the user's database into the installation
directory.

## Change discipline

- Keep UI code in `note_app.py` and `scripts/settings_manager.py`.
- Keep API transport code in `BMTB_server.py`.
- Keep database and encryption operations in `scripts/api_service.py`.
- Do not call Qt widgets from an API worker thread.
- Do not bypass `VaultService` to query or mutate notes from a route.
- Keep API changes, tests, and contract documentation in the same commit when
  possible.
- Treat the notes database as user data; never reset, migrate, or delete it
  implicitly during an API request.
