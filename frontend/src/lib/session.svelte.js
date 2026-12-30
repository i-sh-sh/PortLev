// Who is logged in, plus login / logout. Owner: עמית — login #93, logout #95.
// Any page can read `session.user` (null when logged out) and `session.ready`.
// `session.moodle` is the Moodle connection state from the server: 'unknown' until it
// loads, then 'none' | 'connected' | 'expired'. It drives the sidebar button and banner.
import {
  onAuthStateChanged,
  signInWithEmailAndPassword,
  signOut,
} from 'firebase/auth';
import { auth, authReady } from './firebase.js';
import { apiGet, apiPost } from './api.js';
import { clearMoodleHandoff } from './moodleHandoff.js';
import { resetPortalData } from './portalData.svelte.js';

// `session.freshLogin` is true from a login in this tab until the page frame has seen it (#223).
export const session = $state({ user: null, ready: false, moodle: 'unknown', freshLogin: false });

onAuthStateChanged(auth, (user) => {
  if (session.user?.uid !== user?.uid) resetPortalData(user?.uid ?? null);
  session.user = user ? { uid: user.uid, email: user.email, name: user.displayName || '' } : null;
  session.ready = true;
  if (user) refreshMoodleStatus();
  else session.moodle = 'unknown';
});

function applyProfile(profile) {
  if (session.user?.uid !== profile?.uid) return profile;
  session.user.name = profile.name || session.user.name;
  session.moodle = ['none', 'connected', 'expired'].includes(profile?.moodle) ? profile.moodle : 'unknown';
  return profile;
}

// Ask the server again for the Moodle state. The Moodle page (אוראל, #224) calls this
// after a successful connect or disconnect, so the sidebar and banner update at once.
export async function refreshMoodleStatus() {
  try {
    applyProfile(await apiGet('/api/auth/me'));
  } catch {
    // Keep the last known state; the login check handles a server that is down.
  }
  return session.moodle;
}

// Firebase error codes → one Hebrew message. Wrong email and wrong password get the
// same text, so the screen never reveals whether an account exists (#93).
function loginErrorMessage(err) {
  switch (err?.code) {
    case 'auth/invalid-credential':
    case 'auth/invalid-login-credentials':
    case 'auth/user-not-found':
    case 'auth/wrong-password':
    case 'auth/invalid-email':
      return 'הדוא"ל או הסיסמה שגויים';
    case 'auth/user-disabled':
      return 'החשבון הזה הושבת. פנו לצוות PortLev';
    case 'auth/too-many-requests':
      return 'יותר מדי ניסיונות. נסו שוב בעוד כמה דקות';
    case 'auth/network-request-failed':
      return 'אין חיבור לרשת. בדקו את החיבור ונסו שוב';
    default:
      return 'ההתחברות נכשלה. נסו שוב';
  }
}

export async function login(email, password) {
  await authReady;
  // Set before signing in: the internal pages open the moment Firebase reports the login.
  session.freshLogin = true;
  try {
    await signInWithEmailAndPassword(auth, email.trim(), password);
  } catch (err) {
    session.freshLogin = false;
    throw new Error(loginErrorMessage(err));
  }
  try {
    // Make sure our server accepts the login too, before opening the dashboard.
    return applyProfile(await apiGet('/api/auth/me'));
  } catch {
    session.freshLogin = false;
    await signOut(auth);
    throw new Error('השרת לא זמין כרגע. נסו שוב בעוד רגע');
  }
}

export async function register(name, email, password) {
  await authReady;
  const cleanName = name.trim();
  const cleanEmail = email.trim().toLowerCase();
  await apiPost('/api/auth/register', {
    name: cleanName,
    email: cleanEmail,
    password,
  });
  return login(cleanEmail, password);
}

export async function logout() {
  try {
    // Revoke the tokens on the server first, so a copied token stops working.
    if (auth.currentUser) await apiPost('/api/auth/logout');
  } catch {
    // Still log out locally even if the server can't be reached.
  }
  await signOut(auth);
  // Clear anything the app kept in this browser (#95).
  sessionStorage.clear();
  clearMoodleHandoff();
  // Moodle snapshots persist per user across logout.
  window.location.hash = '#/login';
}
