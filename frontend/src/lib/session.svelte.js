// Who is logged in, plus login / logout. Owner: עמית — login #93, logout #95.
// Any page can read `session.user` (null when logged out) and `session.ready`.
import {
  onAuthStateChanged,
  signInWithEmailAndPassword,
  signOut,
} from 'firebase/auth';
import { auth, authReady } from './firebase.js';
import { apiGet, apiPost } from './api.js';

export const session = $state({ user: null, ready: false });

onAuthStateChanged(auth, (user) => {
  session.user = user ? { uid: user.uid, email: user.email } : null;
  session.ready = true;
});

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
  try {
    await signInWithEmailAndPassword(auth, email.trim(), password);
  } catch (err) {
    throw new Error(loginErrorMessage(err));
  }
  try {
    // Make sure our server accepts the login too, before opening the dashboard.
    return await apiGet('/api/auth/me');
  } catch {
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
  localStorage.clear();
  window.location.hash = '#/login';
}
