// Single place for calls to the backend. Every page uses apiGet / apiPost.
// When someone is logged in, every call carries their Firebase ID token (#93).
import { auth } from './firebase.js';
import { sendRequest } from './apiTransport.js';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

async function authHeaders() {
  const user = auth.currentUser;
  return user ? { Authorization: `Bearer ${await user.getIdToken()}` } : {};
}

export async function apiGet(path, signal) {
  return sendRequest(`${API_URL}${path}`, { headers: await authHeaders(), signal });
}

export async function apiPost(path, body, signal) {
  return sendRequest(`${API_URL}${path}`, {
    method: 'POST',
    signal,
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify(body ?? {}),
  });
}

export async function apiDelete(path) {
  return sendRequest(`${API_URL}${path}`, {
    method: 'DELETE',
    headers: await authHeaders(),
  });
}

export async function apiPatch(path, body) {
  return sendRequest(`${API_URL}${path}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json', ...(await authHeaders()) },
    body: JSON.stringify(body),
  });
}
