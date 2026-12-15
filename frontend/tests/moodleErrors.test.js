import test from 'node:test';
import assert from 'node:assert/strict';
import { ApiError } from '../src/lib/apiError.js';
import { sendRequest } from '../src/lib/apiTransport.js';
import { moodleErrorMessage } from '../src/lib/moodleErrors.js';

const marker = 'PRIVATE_TOKEN_MUST_NOT_BE_DISPLAYED';

test('different HTTP failures have distinct safe Hebrew messages', () => {
  const statuses = [400, 401, 403, 422, 429, 502, 503, 504, 500];
  const messages = statuses.map(status => moodleErrorMessage(new ApiError(marker, { status })));
  assert.equal(new Set(messages).size, statuses.length);
  for (const message of messages) {
    assert.match(message, /[א-ת]/);
    assert.ok(!message.includes(marker));
  }
});

test('local Firebase auth errors and unknown exceptions never expose raw messages', () => {
  assert.match(moodleErrorMessage({ code: 'auth/user-token-expired', message: marker }), /היכנס מחדש/);
  assert.ok(!moodleErrorMessage(new Error(marker)).includes(marker));
  assert.ok(!moodleErrorMessage(null).includes('undefined'));
  assert.ok(!moodleErrorMessage({ code: 17, message: marker }).includes(marker));
});

test('network failure is safe and a later retry can succeed', async t => {
  let attempts = 0;
  t.mock.method(globalThis, 'fetch', async () => {
    if (++attempts === 1) throw new TypeError(marker);
    return new Response(JSON.stringify([{ id: 123, fullname: 'Test course' }]));
  });
  await assert.rejects(sendRequest('http://example.test/courses', {}), error => {
    assert.equal(error.code, 'network');
    assert.ok(!error.message.includes(marker));
    assert.match(moodleErrorMessage(error), /שרת PortLev/);
    return true;
  });
  assert.deepEqual(await sendRequest('http://example.test/courses', {}), [
    { id: 123, fullname: 'Test course' },
  ]);
});

test('HTTP status survives transport and selects the relevant Moodle message', async t => {
  t.mock.method(globalThis, 'fetch', async () => new Response(
    JSON.stringify({ detail: marker }), { status: 503 },
  ));
  await assert.rejects(sendRequest('http://example.test/courses', {}), error => {
    assert.equal(error.status, 503);
    assert.match(moodleErrorMessage(error), /לשמור/);
    assert.ok(!moodleErrorMessage(error).includes(marker));
    return true;
  });
});

test('HTML error bodies do not hide the HTTP status', async t => {
  t.mock.method(globalThis, 'fetch', async () => new Response(marker, { status: 504 }));
  await assert.rejects(sendRequest('http://example.test/courses', {}), error => {
    assert.equal(error.status, 504);
    assert.match(moodleErrorMessage(error), /זמן ההמתנה/);
    assert.ok(!error.message.includes(marker));
    return true;
  });
});

test('a malformed success response has a separate safe error', async t => {
  t.mock.method(globalThis, 'fetch', async () => new Response(marker));
  await assert.rejects(sendRequest('http://example.test/courses', {}), error => {
    assert.equal(error.code, 'invalid_response');
    assert.match(moodleErrorMessage(error), /תשובה לא תקינה/);
    assert.ok(!error.message.includes(marker));
    return true;
  });
});

test('intentional cancellation stays cancellation', async t => {
  const cancelled = new DOMException('Cancelled', 'AbortError');
  t.mock.method(globalThis, 'fetch', async () => { throw cancelled; });
  await assert.rejects(sendRequest('http://example.test/courses', {}), error => error === cancelled);
});

test('disconnect with an empty 204 response still succeeds', async t => {
  t.mock.method(globalThis, 'fetch', async () => new Response(null, { status: 204 }));
  assert.equal(await sendRequest('http://example.test/connection', {}), null);
});
