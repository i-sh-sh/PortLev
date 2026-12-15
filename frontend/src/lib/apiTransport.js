// HTTP transport with safe network errors and structured status metadata.
import { ApiError } from './apiError.js';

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

export async function sendRequest(url, options) {
  let res;
  try {
    res = await fetch(url, options);
  } catch (error) {
    // Cancellation is intentional; callers must not display it as a failure.
    if (error?.name === 'AbortError') throw error;
    throw new ApiError('לא ניתן להתחבר לשרת', { code: 'network' });
  }
  if (!res.ok) {
    throw new ApiError(
      await extractError(res, `Request failed: ${res.status}`),
      { status: res.status }
    );
  }
  if (res.status === 204) return null;
  try {
    return await res.json();
  } catch (error) {
    if (error?.name === 'AbortError') throw error;
    throw new ApiError('השרת החזיר תשובה לא תקינה', { code: 'invalid_response' });
  }
}

