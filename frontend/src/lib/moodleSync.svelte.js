// Shared state of the "refresh Moodle" buttons (sidebar and assignments), so both show
// the same progress and only one refresh runs at a time (עמית, #222).
import { apiPost } from './api.js';
import { session } from './session.svelte.js';
import { moodleErrorMessage } from './moodleErrors.js';
import { refreshImport } from './moodleRefresh.js';

// Do not leave the button spinning when the server or the network is stuck.
const TIMEOUT_MS = 60_000;
const post = (path, body) => apiPost(path, body, AbortSignal.timeout(TIMEOUT_MS));

const idle = { busy: false, message: '', error: '', reconnect: false };
export const moodleSync = $state({ ...idle });

export function clearMoodleSync() {
  if (!moodleSync.busy) Object.assign(moodleSync, idle);
}

export async function refreshMoodle() {
  const uid = session.user?.uid;
  if (!uid || moodleSync.busy) return;
  const isCurrent = () => session.user?.uid === uid;
  Object.assign(moodleSync, idle, { busy: true });
  const next = { ...idle };
  try {
    if (await refreshImport(uid, post, isCurrent)) next.message = 'הנתונים עודכנו';
  } catch (e) {
    // 400: Moodle rejected the saved token or a course. 409: no saved token.
    next.reconnect = e?.status === 400 || e?.status === 409;
    next.error = next.reconnect ? 'צריך להתחבר מחדש ל-Moodle. הנתונים הקודמים נשמרו.'
      : e?.name === 'QuotaExceededError' ? 'לא ניתן לשמור את הנתונים בדפדפן.'
      : moodleErrorMessage(e);
  }
  Object.assign(moodleSync, isCurrent() ? next : idle);
}
