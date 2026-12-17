# Thought Book project documentation

This file is a concise project reference. For the detailed maintenance guide,
see [DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md).

## Product purpose

Thought Book is an offline-first Windows notes application. Its primary data is
kept in a local SQLite vault. The desktop UI provides note creation, editing,
autosave, searching, deletion, password protection, and optional autolock.

The project also contains a local API for approved ecosystem applications. The
API is not a cloud service: it listens only on `127.0.0.1`, requires scoped
bearer tokens, and follows the desktop vault lock state.

## Components

- PyQt5 desktop interface in `note_app.py`.
- SQLite persistence in `scripts/database_manager.py`.
- Fernet encryption and password-derived key wrapping in
  `scripts/password_manager.py`.
- API transport in `BMTB_server.py`.
- API vault service and token registry in `scripts/api_service.py`.
- Windows deployment scripts in `deploy.py` and `installer_template.py`.

## Data locations

The normal data directory is:

```text
%APPDATA%\BM\Thought Book\
```

The main files include:

- `BMTbnotes.db`: notes and vault configuration;
- `app.log`: rotating application log;
- `.bmtb\api_clients.json`: hashes and scopes for approved local API clients;
- license and deployment metadata under `.bmtb`.

## Encryption summary

The user's password is processed with PBKDF2-HMAC-SHA256 and a stored random
salt to derive a KEK. The KEK wraps a randomly generated Fernet DEK. The DEK
encrypts note bodies. Note titles remain SQLite text in the current schema.

The API receives the DEK only after the desktop application unlocks the vault.
It clears its DEK reference when the application locks or exits.

## API summary

The current API is documented in [api/contracts.md](api/contracts.md). The
available operations are:

- authenticated service status;
- list note titles;
- search notes;
- read one decrypted note;
- create a note;
- update a note;
- append to a note;
- request that the desktop UI display its unlock prompt.

All operations require loopback access and a suitable client scope.

## Deployment

### Development

Run the desktop application from the repository root:

```cmd
python main.py
```

### Build

The deployment script asks for a version change, builds the PyInstaller
application, writes an NSIS installer script, compiles the installer, and moves
the result to the configured finished-apps directory.

```cmd
python deploy.py
```

Deployment is Windows-specific and expects PyInstaller plus the NSIS compiler.

## Online features are separate

The local API does not make outbound network requests. The repository also
contains separate modules for licensing, feedback, and auto-updates that may
contact the configured remote service. Those features are separate from the
offline local API transport.
