/**
 * Shared E2E test data builders and browser flow helpers.
 * Uses dynamic dates relative to "now" (Asia/Jerusalem) so all tests pass on any calendar date.
 */
import crypto from 'node:crypto';
import { expect } from '@playwright/test';

export function uniqueTestUser(prefix) {
  const tag = `${Date.now()}-${crypto.randomBytes(3).toString('hex')}`;
  return {
    name: `סטודנט ${prefix}`,
    email: `e2e-${prefix.toLowerCase()}-${tag}@test.portlev.local`,
    password: 'PortLev2026!',
  };
}

/**
 * Returns today's weekday in Asia/Jerusalem: 0 = Sunday ... 5 = Friday, 6 = Saturday.
 */
export function jerusalemWeekday() {
  const nowStr = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Jerusalem',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date());
  const [y, m, d] = nowStr.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d)).getUTCDay();
}

export const SAMPLE_COURSES = [
  { id: 101, fullname: '120132.1.5787 - מבני נתונים ב', shortname: 'DS2' },
  { id: 102, fullname: '120145.1.5787 - אוטומטים ושפות פורמליות', shortname: 'AUTO' },
  { id: 103, fullname: '120210.1.5787 - רשתות מחשבים מתקדמות', shortname: 'NET' },
];

/**
 * Builds a realistic Moodle snapshot with:
 * - 2 urgent open assignments (tomorrow, +3 days)
 * - 1 later open assignment (+18 days)
 * - 1 already submitted assignment (+2 days)
 */
export function buildSampleMoodleSnapshot() {
  const nowSec = Math.floor(Date.now() / 1000);
  const DAY = 86_400;
  return {
    importedAt: new Date().toISOString(),
    partial: false,
    courses: SAMPLE_COURSES,
    assignments: [
      {
        id: 5001,
        courseId: 102,
        name: 'תרגיל בית 8 - אוטומטים',
        due: nowSec + 1 * DAY,
        status: 'new',
        url: 'https://moodle.jct.ac.il/mod/assign/view.php?id=5001',
      },
      {
        id: 5002,
        courseId: 103,
        name: 'מעבדת רשתות TLS',
        due: nowSec + 3 * DAY,
        status: 'new',
        url: 'https://moodle.jct.ac.il/mod/assign/view.php?id=5002',
      },
      {
        id: 5003,
        courseId: 101,
        name: 'פרויקט עצים מאוזנים',
        due: nowSec + 18 * DAY,
        status: 'new',
        url: 'https://moodle.jct.ac.il/mod/assign/view.php?id=5003',
      },
      {
        id: 5004,
        courseId: 101,
        name: 'מטלה שהוגשה כבר',
        due: nowSec + 2 * DAY,
        status: 'submitted',
        url: 'https://moodle.jct.ac.il/mod/assign/view.php?id=5004',
      },
    ],
  };
}

/**
 * Registers a brand new user through the real UI (#/register) and waits until #/dashboard loads.
 */
export async function registerViaUI(page, user) {
  await page.goto('/#/register');
  await page.locator('input[autocomplete="name"]').fill(user.name);
  await page.locator('input[autocomplete="email"]').fill(user.email);
  await page.locator('input[autocomplete="new-password"]').fill(user.password);
  await page.getByRole('button', { name: 'יצירת חשבון' }).click();
  await expect(page).toHaveURL(/#\/dashboard/, { timeout: 25_000 });
  await expect(page.locator('main h1')).toContainText(user.name);
}

/**
 * Saves a Moodle snapshot into the browser's localStorage under the logged-in user's key
 * and dispatches the app's `moodle-changed` event so Svelte updates reactively.
 */
export async function seedBrowserMoodleSnapshot(page, uid, snapshot) {
  await page.evaluate(
    ({ userUid, data }) => {
      localStorage.setItem(`portlev:moodle:${userUid}`, JSON.stringify(data));
      window.dispatchEvent(new Event('moodle-changed'));
    },
    { userUid: uid, data: snapshot },
  );
}
