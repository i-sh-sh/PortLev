// Passes the Moodle link or token typed in the login / register form to the Moodle page,
// which checks it with the server and opens the course step.
// Memory only: never written to localStorage, sessionStorage or the address bar,
// and read once: the Moodle page takes it, and logout or a failed login clears it.
let pending = '';

export function handOffMoodleToken(value) {
  pending = typeof value === 'string' ? value.trim() : '';
}

export function hasMoodleHandoff() {
  return pending !== '';
}

export function takeMoodleToken() {
  const value = pending;
  pending = '';
  return value;
}

export function clearMoodleHandoff() {
  pending = '';
}
