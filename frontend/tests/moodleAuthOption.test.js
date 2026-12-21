// Moodle option in the login / register forms (עמית): the handoff to the Moodle page
// and the Moodle sign-in link.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  handOffMoodleToken, hasMoodleHandoff, takeMoodleToken, clearMoodleHandoff,
} from '../src/lib/moodleHandoff.js';
import { MOODLE_SITE, moodleLoginUrl, openMoodleLogin, closeMoodleLogin } from '../src/lib/moodleLogin.js';

const link = '  moodlemobile://token=SECRET_LINK_VALUE  ';

test('the handed-over link is trimmed and can be taken only once', () => {
  handOffMoodleToken(link);
  assert.equal(hasMoodleHandoff(), true);
  assert.equal(takeMoodleToken(), link.trim());
  assert.equal(hasMoodleHandoff(), false);
  assert.equal(takeMoodleToken(), '');
});

test('an empty field or a non-text value means no Moodle step', () => {
  handOffMoodleToken('   ');
  assert.equal(hasMoodleHandoff(), false);
  handOffMoodleToken(undefined);
  assert.equal(hasMoodleHandoff(), false);
  handOffMoodleToken({ token: 'x' });
  assert.equal(takeMoodleToken(), '');
});

test('a failed login or a logout clears the link', () => {
  handOffMoodleToken(link);
  clearMoodleHandoff();
  assert.equal(hasMoodleHandoff(), false);
  assert.equal(takeMoodleToken(), '');
});

test('the link is kept in memory only, never in browser storage', () => {
  const written = [];
  const storage = { setItem: (key, value) => written.push([key, value]) };
  globalThis.localStorage = storage;
  globalThis.sessionStorage = storage;
  try {
    handOffMoodleToken(link);
    takeMoodleToken();
    assert.deepEqual(written, []);
  } finally {
    delete globalThis.localStorage;
    delete globalThis.sessionStorage;
  }
});

test('the Moodle sign-in link goes to the college Moodle and asks for the mobile token', () => {
  const url = new URL(moodleLoginUrl(1234));
  assert.equal(url.origin, MOODLE_SITE);
  assert.equal(url.pathname, '/admin/tool/mobile/launch.php');
  assert.equal(url.searchParams.get('service'), 'moodle_mobile_app');
  assert.equal(url.searchParams.get('urlscheme'), 'moodlemobile');
  assert.equal(url.searchParams.get('passport'), '1234');
  assert.match(new URL(moodleLoginUrl()).searchParams.get('passport'), /^\d+$/);
});

test('one shared popup: a blocked popup falls back to a new tab, and close() closes it', () => {
  const opened = [];
  let closed = 0;
  globalThis.window = {
    open: (url, target) => {
      opened.push(target);
      return target === '_blank' ? { close: () => closed++ } : null;
    },
  };
  try {
    openMoodleLogin();
    assert.deepEqual(opened, ['portlev-moodle', '_blank']);
    closeMoodleLogin();
    closeMoodleLogin();
    assert.equal(closed, 1);
  } finally {
    delete globalThis.window;
  }
});
