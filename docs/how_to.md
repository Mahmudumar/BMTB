# How to use and back up Thought Book data

## Local data location

Thought Book stores its data under:

```text
%APPDATA%\BM\Thought Book\
```

The primary database is `BMTbnotes.db`. API client metadata is stored separately
under the hidden `.bmtb` directory.

## Backing up the vault

1. Close Thought Book completely.
2. Copy the entire `Thought Book` directory to a trusted backup location.
3. Protect the backup location with the same care as the original machine.
4. Restore the entire directory together when recovering the application.

Do not copy only selected rows or edit the SQLite file manually. The database
contains the encrypted DEK configuration required to decrypt note bodies.

## Backup security

The database is not a substitute for a protected backup location. Anyone who
obtains the database and can attack the user's password may attempt offline
password guessing. Use a strong, unique password and protect backup copies with
Windows account and disk encryption controls.

The current schema encrypts note bodies with Fernet. Note titles and some
metadata remain readable SQLite values. Treat the complete database as
sensitive.

## API client tokens

Client tokens are not stored in the notes database. They are managed in the
Thought Book Settings dialog and persisted as hashes in `.bmtb\api_clients.json`.
The raw token is shown once. If it is lost, revoke or replace the client entry
and issue a new token.

Never place a client token in source control, a public log, an issue, or a
shared backup that is not intended for the client application.

## Recovery limitation

The application does not provide a server-side password recovery mechanism. If
the vault password is forgotten, encrypted note bodies cannot be recovered
through the local API. Keep backups and password hints secure and useful.
