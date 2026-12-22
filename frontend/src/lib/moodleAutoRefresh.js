// When the Moodle data should refresh by itself: at login, and every half hour while the
// site is open and visible (עמית, #223). Each refresh sends Moodle dozens of requests,
// so reloading the page or opening more tabs does not start another one.
export const REFRESH_EVERY_MS = 30 * 60 * 1000;

const key = uid => `portlev:moodle-refresh:${uid}`;
// Also kept in memory, so a full browser storage cannot cause a refresh every minute.
const memory = new Map();

// { attemptedAt, succeededAt } in milliseconds. succeededAt changes only after a success.
export function refreshTimes(uid) {
  let stored = null;
  try { stored = JSON.parse(localStorage.getItem(key(uid))); } catch { /* use the copy in memory */ }
  const own = memory.get(uid);
  return { attemptedAt: 0, succeededAt: 0, ...((own?.attemptedAt ?? 0) > (stored?.attemptedAt ?? 0) ? own : stored) };
}

function save(uid, times) {
  memory.set(uid, times);
  try { localStorage.setItem(key(uid), JSON.stringify(times)); } catch { /* memory is enough for this tab */ }
}

// Written before the request, so other open tabs see it and wait.
export const noteAttempt = (uid, now = Date.now()) => save(uid, { ...refreshTimes(uid), attemptedAt: now });
export const noteSuccess = (uid, now = Date.now()) => save(uid, { attemptedAt: now, succeededAt: now });

// 'היום ב-17:30' for the "last updated" line (#229). Empty when there was no success yet.
export function lastUpdatedLabel(succeededAt, now = new Date()) {
  if (!succeededAt) return '';
  const time = new Date(succeededAt);
  const yesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1);
  const clock = time.toLocaleTimeString('he-IL', { hour: '2-digit', minute: '2-digit' });
  const day = time.toDateString() === now.toDateString() ? 'היום'
    : time.toDateString() === yesterday.toDateString() ? 'אתמול'
    : `ב-${time.toLocaleDateString('he-IL', { day: 'numeric', month: 'numeric', year: 'numeric' })}`;
  return `${day} ב-${clock}`;
}

// A new login always refreshes, even if the last refresh was a minute ago.
export function requestRefresh(uid) {
  const { succeededAt } = refreshTimes(uid);
  memory.delete(uid);
  try { localStorage.setItem(key(uid), JSON.stringify({ attemptedAt: 0, succeededAt })); } catch { /* nothing to reset */ }
}

export function isDue(uid, now = Date.now()) {
  const { attemptedAt } = refreshTimes(uid);
  // A time in the future means the computer clock was moved back.
  return attemptedAt > now || now - attemptedAt >= REFRESH_EVERY_MS;
}

export function shouldAutoRefresh({ uid, connected, imported, busy, visible, online, now = Date.now() }) {
  return Boolean(uid && connected && imported && !busy && visible && online) && isDue(uid, now);
}
