# Moodle token storage (AB#219)

## Current implementation: plaintext storage

Encryption is explicitly deferred to the next task. The earlier encryption and
decryption implementation and its tests are preserved as `#` comments in the
Python files. The explicit cryptography dependency is also commented out.
No encryption key is required for the current implementation.

`POST /api/moodle/connect` still requires Firebase authentication. It validates
the supplied Moodle token, then saves it under `users/{verified Firebase UID}`.
The JSON field `token` accepts either a raw token or the complete
`moodlemobile://token=...` link returned by Moodle. The server decodes the mobile
link's Base64 payload and selects its web-service token. It validates that token
with Moodle and saves only the extracted token, not the link, site signature or
optional private token. Base64 decoding is not encryption or authentication.
Malformed links return 422 without contacting Moodle or writing to Firestore.
The response is JSON `true` only after the write succeeds. A rejected replacement
token leaves the old credential unchanged. Storage failures return sanitized 503
responses; callers without valid Firebase authentication are rejected.

| Field | Current value |
| --- | --- |
| `moodleToken` | The original Moodle token as plaintext |
| `moodleConnectedAt` | Firestore server timestamp |

A merged write preserves the rest of the profile. Successful reconnect clears
`moodleTokenExpiredAt`, matching the existing profile API and sidebar.
The Moodle endpoint is shared and defined in `app/moodle_client.py`, not stored
per user. Registration no longer creates `moodleUrl`. Reconnecting or disconnecting
removes the legacy field if present; no bulk database migration is performed.

`load_moodle_token(user)` loads only the verified caller's token and returns
`SecretStr`. This masks ordinary representations; it does not encrypt the token
in Firestore. Missing or empty credentials return 409; invalid stored types
return 503. No API returns the token, and `/api/auth/me` exposes connection
status only. Previously encrypted credentials must be replaced by reconnecting;
this plaintext implementation does not decrypt existing ciphertext.

## Access and disconnect

The browser must not have direct Firestore read/write access to the credential
fields. Only the server uses Firebase Admin SDK to access them. Confirm the
deployed rules; they are not changed or deployed by this implementation.

`DELETE /api/moodle/connection` requires Firebase authentication and removes only
the caller's Moodle fields, including expiry and synchronization timestamps.
It returns 204, including when repeated. The PortLev account, profile fields and
other users' connections remain. New loads cannot retrieve deleted credentials;
in-flight requests are not cancelled and the token is not revoked at Moodle.
Normal PortLev logout retains the saved connection but blocks unauthenticated
API access.

## Verification

```powershell
docker compose run --rm --build --no-deps backend pytest -q
docker compose up -d --build backend
```

Tests use fake Firebase identities and in-memory Firestore. Active tests cover
plaintext round trips without an encryption key, profile preservation, owner
isolation through verified identity, replacement, rejected tokens, storage
failures, disconnect, missing credentials and response redaction.
Encryption-specific tests are commented out and are not currently run.

## Credential redaction

Moodle tokens and mobile links are submitted in the JSON request body, never in
the API URL. The Moodle request also sends its token in a POST body. Neither
path logs those bodies. Do not enable request-body logging in proxies, debug
middleware or monitoring integrations.

Moodle routes replace FastAPI validation errors with a fixed 422 message: the
default validator can otherwise echo a credential embedded in an invalid nested
input. Upstream Moodle and storage exceptions are translated into fixed messages.
Tests capture logs for successful links, invalid nested inputs and malformed
JSON, and verify that credentials do not appear in responses or captured logs.

Browser developer tools can still display requests submitted by that browser.
Firestore currently contains plaintext by explicit project decision; response
redaction does not change storage encryption or database access rules.

Still required: real Firestore write/read and restart checks, two-user isolation,
disconnect, confirmation of deployed rules, and review. Plaintext is intentional
for this stage; encryption and the additional ciphertext owner binding belong
to the next task. Do not mark encryption as implemented or verified.
