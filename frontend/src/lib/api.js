// Single place for calls to the backend. Every page uses apiGet / apiPost.
// When someone is logged in, every call carries their Firebase ID token (#93).
import { auth } from './firebase.js';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

async function authHeaders() {
  const user = auth.currentUser;
  return user ? { Authorization: `Bearer ${await user.getIdToken()}` } : {};
}

async function extractError(res, fallback) {
  try {
    const body = await res.json();
    if (body && typeof body.detail === 'string' && body.detail.trim()) {
      return body.detail;
    }
  } catch {
    // Response had no JSON body.
  }
  return fallback;
}

export async function apiGet(path) {
  const res = await fetch(`${API_URL}${path}`, { headers: await authHeaders() });
  if (!res.ok) throw new Error(await extractError(res, `GET ${path} failed: ${res.status}`));
  return res.json();
}

export async function apiPost(path, body, signal) {
  const res = await fetch(`${API_URL}${path}`, {
    method: 'POST',
    signal,
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify(body ?? {}),
  });
  if (!res.ok) throw new Error(await extractError(res, `POST ${path} failed: ${res.status}`));
  // Some routes (logout) answer 204 with no body.
  return res.status === 204 ? null : res.json();
}
