// Shared state of every Moodle refresh: the buttons (sidebar and assignments, #222) and the
// automatic one (#223). All show the same progress and only one runs at a time (עמית).
import { apiPost } from './api.js';
import { session } from './session.svelte.js';
import { moodleErrorMessage } from './moodleErrors.js';
import { canRefresh, refreshImport } from './moodleRefresh.js';
import { loadMoodle } from './moodleData.js';
import { noteAttempt, noteSuccess, shouldAutoRefresh } from './moodleAutoRefresh.js';

// Do not leave the button spinning when the server or the network is stuck.
const TIMEOUT_MS = 60_000;
const post = (path, body) => apiPost(path, body, AbortSignal.timeout(TIMEOUT_MS));

const idle = { busy: false, message: '', error: '', reconnect: false };
export const moodleSync = $state({ ...idle });

export function clearMoodleSync() {
  if (!moodleSync.busy) Object.assign(moodleSync, idle);
}

async function run({ quiet }) {
  const uid = session.user?.uid;
  if (!uid || moodleSync.busy) return;
  const isCurrent = () => session.user?.uid === uid;
  Object.assign(moodleSync, idle, { busy: true });
  noteAttempt(uid);
  const next = { ...idle };
  try {
    if (await refreshImport(uid, post, isCurrent)) {
      noteSuccess(uid);
      next.message = 'הנתונים עודכנו';
    }
  } catch (e) {
    // 400: Moodle rejected the saved token or a course. 409: no saved token.
    next.reconnect = e?.status === 400 || e?.status === 409;
    // Nobody asked for an automatic refresh, so a passing network problem stays silent.
    if (!quiet || next.reconnect) next.error = next.reconnect ? 'צריך להתחבר מחדש ל-Moodle. הנתונים הקודמים נשמרו.'
      : e?.name === 'QuotaExceededError' ? 'לא ניתן לשמור את הנתונים בדפדפן.'
      : moodleErrorMessage(e);
  }
  Object.assign(moodleSync, isCurrent() ? next : idle);
}

export const refreshMoodle = () => run({ quiet: false });

// Safe to call often: it starts a refresh only when one is due.
export function autoRefreshMoodle() {
  const uid = session.user?.uid;
  if (shouldAutoRefresh({
    uid,
    connected: session.moodle === 'connected',
    imported: canRefresh(loadMoodle(uid)),
    busy: moodleSync.busy,
    visible: !document.hidden,
    online: navigator.onLine,
  })) void run({ quiet: true });
}
