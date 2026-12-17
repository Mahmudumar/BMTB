# Security model

## Security goals

The local API is designed to provide controlled communication between Thought
Book and other applications running on the same Windows machine.

Its security goals are:

1. Never expose the API on the network or LAN.
2. Require authentication for every API endpoint.
3. Limit each client to explicit scopes.
4. Keep the DEK in memory only while the vault is unlocked.
5. Prevent API calls from bypassing the desktop lock state.
6. Never return the master password, password hash, DEK, or raw SQLite
   configuration.
7. Encrypt note bodies before API-created or API-updated data reaches SQLite.

## Localhost is a boundary, not authentication

The listener binds explicitly to `127.0.0.1`. It must never be changed to
`0.0.0.0`, a LAN address, or a wildcard interface.

Loopback binding prevents remote network clients from connecting, but it does
not identify a local process. Therefore every endpoint also requires:

```http
Authorization: Bearer <client-token>
```

A missing or invalid token returns `401`. A valid token without the required
scope returns `403`.

## Client tokens

Tokens are issued explicitly from the Thought Book Settings dialog. The local
API has no open registration route.

When a token is issued:

1. A cryptographically secure random token is generated.
2. Only its SHA-256 hash is persisted.
3. The raw token is shown to the user once.
4. The client receives only the scopes selected by the user.

Issuing another token for the same client ID replaces the previous token.
Revoking a client removes its registry entry. Existing client applications must
therefore handle `401` and obtain a replacement token through the user.

## Scopes

| Scope | Permission |
| --- | --- |
| `notes.titles` | List note IDs and titles. |
| `notes.read` | Read and decrypt one note. |
| `notes.search` | Search note titles and decrypted bodies. |
| `notes.create` | Create a note. |
| `notes.update` | Replace a note title and/or body. |
| `notes.append` | Append content to a note. |
| `vault.request_unlock` | Ask the UI to display its normal unlock prompt. |

Scopes are checked before a handler runs. A client with `notes.create` does not
automatically receive `notes.update`, `notes.append`, or any other permission.

## Lock state

The API server may remain bound to loopback while the vault is locked so that a
client can receive a meaningful response. Any operation that needs the vault
returns:

```http
423 Locked
```

Locking clears the DEK reference held by `VaultService`. The unlock-request
endpoint can ask the Qt application to start its normal password dialog, but it
cannot supply or verify a password itself.

## Encryption model

The current application uses envelope encryption:

```text
User password + random salt
        |
        v
PBKDF2-HMAC-SHA256, 600,000 iterations
        |
        v
KEK encrypts/decrypts the DEK
        |
        v
DEK encrypts/decrypts note bodies with Fernet
```

Note titles are stored as SQLite text and are not encrypted by the current
vault format. The API therefore treats titles as protected application data and
does not expose them without `notes.titles` authentication.

## API write safety

API note writes must follow these rules:

- validate JSON types at the HTTP boundary;
- use parameterized SQLite statements;
- encrypt note bodies before persistence;
- never accept a caller-supplied encrypted value as trusted ciphertext;
- return the decrypted result only to an authorized caller;
- return `423` if the vault is locked;
- do not log note content or authorization headers.

## Threat-model limitation

This design protects against unauthorized remote access and accidental local
access by an unregistered client. A fully malicious process running as the same
Windows user may be able to inspect process memory, interact with the desktop,
or interfere with local files. No Python-level bearer-token design can provide
complete isolation from that threat. A stronger future boundary would require
Windows IPC with carefully managed OS ACLs and a stricter process trust model.

## Offline boundary

The BMTB local API itself makes no outbound network requests. The repository's
licensing, feedback, and auto-update modules are separate optional online
features and are not part of the local API's transport.
