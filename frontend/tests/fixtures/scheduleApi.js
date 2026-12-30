import { lessons, weekStart } from './scheduleDisplay.js';

let failedSchedule = false;

export async function apiGet(path) {
  const scenario = typeof window === 'undefined' ? '' : new URLSearchParams(window.location.search).get('scenario');
  if (path === '/api/schedule/courses') return { courses: [] };
  if (path === `/api/schedule?week_start=${weekStart}`) {
    // Fail the initial calendar request only. The real retry button must then
    // fetch the lessons successfully without a page reload or a scenario switch.
    if (scenario === 'error' && !failedSchedule) {
      failedSchedule = true;
      throw new Error('Synthetic loading failure');
    }
    return { lessons: scenario === 'empty' ? [] : structuredClone(lessons), week_start: weekStart, week_end: '2027-01-02', schedule_version: 'fixture' };
  }
  throw new Error(`Unexpected request in display fixture: ${path}`);
}

const rejectWrite = () => { throw new Error('Writes are disabled in the display fixture'); };
export const apiPost = rejectWrite;
export const apiPatch = rejectWrite;
export const apiDelete = rejectWrite;
