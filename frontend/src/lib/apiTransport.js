// HTTP transport with safe network errors and structured status metadata.
import { ApiError } from './apiError.js';

async function extractError(res, fallback) {
  try {
    const body = await res.json();
    if (body && typeof body.detail === 'string' && body.detail.trim()) {
      const code = ['schedule_conflict', 'request_id_reused'].includes(body.code) ? body.code : 'http';
      const conflicts = code === 'schedule_conflict' && Array.isArray(body.conflicts)
        ? body.conflicts.filter(item => typeof item?.id === 'string' && typeof item.course_name === 'string'
          && /^\d{4}-\d{2}-\d{2}$/.test(item.date)
          && /^([01]\d|2[0-3]):[0-5]\d$/.test(item.start_time)
          && /^([01]\d|2[0-3]):[0-5]\d$/.test(item.end_time))
        : [];
      return { message: body.detail, code, conflicts };
    }
  } catch {
    // Response had no JSON body.
  }
  return { message: fallback, code: 'http', conflicts: [] };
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
    const error = await extractError(res, `Request failed: ${res.status}`);
    throw new ApiError(error.message, { status: res.status, code: error.code, conflicts: error.conflicts });
  }
  if (res.status === 204) return null;
  try {
    return await res.json();
  } catch (error) {
    if (error?.name === 'AbortError') throw error;
    throw new ApiError('השרת החזיר תשובה לא תקינה', { code: 'invalid_response' });
  }
}

