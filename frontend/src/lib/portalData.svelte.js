import { apiGet } from './api.js';
import { currentSunday } from './scheduleLessons.js';
import { createUserDataCache } from './userDataCache.js';

export const portalData = $state({ uid: null, initialized: false, week: currentSunday(), resources: {} });
const cache = createUserDataCache(path => apiGet(path, AbortSignal.timeout(20_000)), snapshot => {
  portalData.uid = snapshot.uid;
  portalData.resources = snapshot.resources;
});
let startup;
export function resetPortalData(uid = null) {
  startup = null;
  portalData.initialized = false;
  cache.reset(uid);
}
export function loadPortalData(uid, key, path, force = false) {
  return cache.load(uid, key, path, force);
}
export function savePortalData(uid, key, data) { cache.set(uid, key, data); }
export const scheduleKey = week => `schedule:${week}`;
export function loadPortalSchedule(uid, week = currentSunday(), force = false) {
  if (portalData.uid === uid && week === currentSunday()) portalData.week = week;
  return cache.load(uid, scheduleKey(week), `/api/schedule?week_start=${week}`, force);
}
export function initializePortalData(uid) {
  if (portalData.uid !== uid) resetPortalData(uid);
  if (startup) return startup;
  const initialization = Promise.allSettled([
    loadPortalSchedule(uid),
    cache.load(uid, 'courses', '/api/schedule/courses'),
    cache.load(uid, 'overrides', '/api/moodle/preferences/overrides'),
    cache.load(uid, 'hidden', '/api/moodle/preferences/hidden'),
  ]).then(async () => {
    // A Moodle import may replace a preload while startup is still running.
    while (startup === initialization && portalData.uid === uid) {
      const pending = Object.values(portalData.resources).filter(item => item.loading).map(item => item.promise);
      if (!pending.length) { portalData.initialized = true; break; }
      await Promise.allSettled(pending);
    }
  });
  startup = initialization;
  return startup;
}
