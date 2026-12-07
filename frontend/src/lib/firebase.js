// Firebase client setup (Auth). Owner: עמית — Firebase setup, login #93, logout #95.
// Values come from .env (VITE_FIREBASE_*), which עמית shares privately.
import { initializeApp } from 'firebase/app';
import { getAuth, setPersistence, browserSessionPersistence } from 'firebase/auth';

const app = initializeApp({
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
  appId: import.meta.env.VITE_FIREBASE_APP_ID,
});

export const auth = getAuth(app);

// Keep the login only for this browser tab (#95: students on shared campus computers).
// Closing the tab logs the user out; the login is not saved to disk.
export const authReady = setPersistence(auth, browserSessionPersistence);
