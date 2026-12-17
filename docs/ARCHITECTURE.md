# Architecture

## System overview

```text
main.py
  |
  v
note_app.py : NoteApp (PyQt5 desktop UI)
  |
  +--> DatabaseManager ----------------------> SQLite vault
  |
  +--> PasswordManager / Cryptography --------> Fernet DEK and password KEK
  |
  +--> BMTBServer ----------------------------> 127.0.0.1 local HTTP API
          |
          +--> VaultService ------------------> note operations
          |
          +--> ClientRegistry ----------------> token hashes and scopes
```

The API layer is separate from the Qt UI. `BMTB_server.py` owns HTTP routing
and server lifecycle. `scripts/api_service.py` owns vault access, encryption
for API writes, lock state, and client credentials. The service does not import
Qt.

## Application entry point

`main.py` imports `note_app.main`. The `main()` function creates a
`QApplication`, creates `NoteApp`, and starts the Qt event loop.

`NoteApp.__init__` creates the database manager, API server, settings manager,
license manager, updater, timers, and main window. The API server object is
created early, but the HTTP listener starts only after the vault is unlocked.

## Vault lifecycle

```text
Application starts
        |
        v
API object exists; listener may not yet exist
        |
        v
User unlocks vault
        |
        +--> DEK copied into VaultService memory
        +--> loopback listener starts
        |
        v
Vault is available to authorized API clients
        |
        v
User locks vault
        |
        +--> VaultService clears its DEK reference
        +--> API remains local; note operations return 423
        |
        v
Application exits
        |
        +--> listener stops
        +--> VaultService clears its DEK reference
```

The `request-unlock` API does not receive a password. It emits a Qt signal,
which asks the desktop application to display its normal unlock flow. Password
verification remains inside `PasswordManager` and the Qt thread.

## Storage layers

The main database is defined by `scripts.constants.NOTES_DB` and normally lives
at:

```text
%APPDATA%\BM\Thought Book\BMTbnotes.db
```

The database contains:

- `notes`: note IDs, titles, encrypted content, and the markdown flag;
- `config`: vault encryption configuration such as the encrypted DEK, salt,
  password hash, and password hint.

The API client registry is separate from the notes tables. It is stored under
the hidden application directory as `api_clients.json`. Only token hashes are
persisted there.

## Database access paths

The desktop UI uses `scripts.database_manager.DatabaseManager`, which owns a
normal SQLite connection and implements existing UI operations.

The API uses `VaultService` instead of calling UI methods. Reads use a
connection configured with `PRAGMA query_only = ON`. API writes use parameterized
SQL and encrypt note content before persistence. This prevents request handlers
from importing or manipulating Qt widgets.

## API server layers

### Transport: `BMTB_server.py`

This module provides:

- `create_app(service, registry)`, the Flask application factory;
- loopback enforcement for every request;
- bearer-token parsing and scope checks;
- JSON responses and HTTP error mapping;
- `BMTBServer`, the threaded Werkzeug WSGI lifecycle wrapper.

The server is not a standalone command-line service. Running the module
directly exits because the service must be owned by the desktop application's
lifecycle.

### Service: `scripts/api_service.py`

`VaultService` owns the current DEK reference, lock/unlock state, note reads,
search, encrypted writes, and pending unlock requests.

`ClientRegistry` owns secure token generation, token hashes, constant-time token
comparison, client scopes, atomic registry-file replacement, listing, and
revocation.

## UI/API boundary

The UI may issue or revoke client tokens through the Settings dialog. The raw
token is displayed once. The API never accepts an arbitrary registration
request over HTTP.

The API may request a UI action, such as unlocking, but it cannot directly
operate Qt widgets from a server thread. Requests cross that boundary through a
Qt signal.
