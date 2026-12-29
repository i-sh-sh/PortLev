/**
 * TC04 (Azure DevOps Test Case #277)
 * Linked User Stories: AB#30 (סיכום כמותי בלוח הבקרה), AB#31 (הדגשה חזותית לפי דחיפות), AB#32 (פרטי מטלה מלאים)
 */
import { test, expect } from '@playwright/test';
import {
  uniqueTestUser,
  registerViaUI,
  buildSampleMoodleSnapshot,
  seedBrowserMoodleSnapshot,
  jerusalemWeekday,
} from '../helpers/testData.js';
import {
  cleanupTestUser,
  getUidByEmail,
  seedWeeklyLesson,
} from '../helpers/firebaseAdmin.js';

test.describe('TC04 (#277): לוח הבקרה — מונים כמותיים, מטלות דחופות וקיצורים', () => {
  const user = uniqueTestUser('TC04');

  test.afterAll(async () => {
    await cleanupTestUser(user.email);
  });

  test('מציג מונים מדויקים, מטלות דחופות בלבד, שיעורי היום וקישור לעוזר האקדמי', async ({ page }) => {
    await registerViaUI(page, user);
    const uid = await getUidByEmail(user.email);

    const todayWeekday = jerusalemWeekday();
    const isShabbat = todayWeekday === 6;
    await seedWeeklyLesson(uid, {
      courseId: 101,
      courseName: '120132.1.5787 - מבני נתונים ב',
      weekday: isShabbat ? 0 : todayWeekday,
      startTime: '10:00',
      endTime: '12:00',
      room: 'לב 204',
    });

    const snapshot = buildSampleMoodleSnapshot();
    await seedBrowserMoodleSnapshot(page, uid, snapshot);

    // Reload #/dashboard so it fetches the seeded Firestore schedule + browser snapshot
    await page.reload();
    await expect(page).toHaveURL(/#\/dashboard/);

    // Step 1: Verify the 4 quantitative KPI counters
    const statValue = (label) =>
      page.locator('article.stat', { hasText: label }).locator('strong');

    await expect(statValue('שיעורים היום')).toHaveText(isShabbat ? '0' : '1', { timeout: 15_000 });
    await expect(statValue('מטלות פתוחות')).toHaveText('3');
    await expect(statValue('מטלות דחופות')).toHaveText('2');
    await expect(statValue('מטלות שהוגשו')).toHaveText('1');

    // Step 2: Urgent assignments section shows only the 2 urgent open items with details
    const urgentSection = page.locator('section.imported');
    await expect(urgentSection.locator('article.assignment-card')).toHaveCount(2, { timeout: 15_000 });
    await expect(urgentSection).toContainText('תרגיל בית 8 - אוטומטים');
    await expect(urgentSection).toContainText('מעבדת רשתות TLS');
    await expect(urgentSection).not.toContainText('פרויקט עצים מאוזנים');
    await expect(urgentSection).not.toContainText('מטלה שהוגשה כבר');
    await expect(urgentSection.locator('.days').first()).toBeVisible();
    await expect(urgentSection.locator('.status').first()).toContainText('לא הוגשה');

    // Step 3: Today's schedule panel
    const schedulePanel = page.locator('article.panel', { hasText: 'המערכת להיום' });
    if (isShabbat) {
      await expect(schedulePanel).toContainText('אין לך שיעורים מתוכננים להיום');
    } else {
      await expect(schedulePanel).toContainText('מבני נתונים ב');
      await expect(schedulePanel).toContainText('10:00–12:00');
      await expect(schedulePanel).toContainText('לב 204');
    }

    // Step 4: Academic Assistant shortcut navigates to #/assistant
    await page.getByRole('link', { name: 'התייעצות עם העוזר האקדמי' }).click();
    await expect(page).toHaveURL(/#\/assistant/);
    await expect(page.locator('main h1')).toContainText('העוזר האקדמי');
  });
});
