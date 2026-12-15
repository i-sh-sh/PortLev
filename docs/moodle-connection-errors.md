# Moodle connection errors (AB#217)

The connection page uses `moodleErrorMessage` to display a fixed Hebrew message
for each supported error category. It does not display raw exception messages.

| Category | UI behavior |
| --- | --- |
| Invalid input (422) | Ask for the full Moodle login link again |
| Moodle access rejected (400) | Ask for a new login link |
| PortLev authentication (401 or Firebase auth error) | Ask the user to sign in again |
| Permission denied (403) | Explain that access is not permitted |
| Rate limit (429) | Ask the user to wait before retrying |
| Moodle communication/response failure (502) | Explain that a valid Moodle response could not be obtained |
| Credential storage unavailable (503) | Explain that the connection could not be saved |
| Moodle timeout (504) | Explain that the wait for Moodle expired |
| Browser-to-PortLev network failure | Ask the user to check connectivity and retry |
| Malformed successful server response | Explain that the server response was invalid |
| Unknown error | Use a fixed generic fallback |

The current backend groups several Moodle failures under 502. The UI does not
claim to distinguish an unavailable Moodle server from a malformed Moodle reply.
A browser network error does not prove that the user's internet is disconnected.

`ApiError` carries status/code metadata. `apiTransport.js` distinguishes HTTP
errors, network failures, invalid JSON and deliberate cancellation. Shared API
call signatures are unchanged, including the optional AbortSignal for POST and
empty 204 responses. Existing callers outside Moodle still receive the backend's
detail message when available.

After a failed connection attempt the page remains at the login step, preserves
existing course data, and releases the input and submit button in `finally`.
The user can replace the input or retry the same request. A cancelled request
does not show an error, and errors belonging to a previous signed-in user are
not shown to the current user. No token or link is written to logs by this code.

## Automated checks

From the repository root:

```powershell
node --test frontend/tests/moodleErrors.test.js
docker compose run --rm --no-deps backend pytest -q
```

Frontend tests use Node's built-in test runner and mocked fetch responses. They
cover distinct messages, raw error redaction, network failure followed by retry,
HTTP metadata, HTML errors, invalid JSON, cancellation and empty 204 replies.
These checks do not automate the Svelte page itself.

## Manual checks before closing

On the connection page, submit a malformed link and then a valid one. Verify a
Hebrew error, an enabled input/button after failure, and successful retry.
Test a Moodle-rejected token, an unavailable PortLev server and an actual Moodle
timeout when available. Verify cancellation does not show a failure and that an
existing connection is not replaced by a rejected credential. Do not include
tokens or login links in screenshots or copied logs.
