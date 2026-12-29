// Backend client for Academic Assistant recommendations (AB#177).
import { apiPost } from './api.js';

export async function requestRecommendations(payload, signal) {
  return apiPost('/api/assistant/recommend', payload, signal);
}
