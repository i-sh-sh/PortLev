/**
 * TC09 (Azure DevOps Test Case #282)
 * Linked User Stories: AB#8 (איתור חלונות זמן פנויים ללמידה), AB#9 (התאמה לשינויים אישיים במערכת),
 *                      AB#10 (מענה ממוקד לשאלות על שיעורי היום)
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

test.describe('TC09 (#282): העוזר האקדמי — שיעורי היום ואיתור חלונות למידה פנויים', () => {
  const user = uniqueTestUser('TC09');

  test.afterAll(async () => {
    await cleanupTestUser(user.email);
  });

  test('שולף את שיעורי היום האמיתיים מ־Firestore וממליץ על חלון למידה פנוי', async ({ page }) => {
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

    await seedBrowserMoodleSnapshot(page, uid, buildSampleMoodleSnapshot());
    await page.goto('/#/assistant');

    // Step 1: Click 'אילו שיעורים יש לי היום?'
    await page.getByRole('button', { name: 'אילו שיעורים יש לי היום?' }).click();
    const botBubbles = page.locator('.bubble.bot:not(.loading-bubble)');
    await expect(botBubbles).toHaveCount(1, { timeout: 25_000 });

    if (!isShabbat) {
      const lessonCard = botBubbles.first().locator('.lesson-card');
      await expect(lessonCard).toHaveCount(1);
      await expect(lessonCard).toContainText('מבני נתונים ב');
      await expect(lessonCard).toContainText('10:00–12:00');
      await expect(lessonCard).toContainText('לב 204');
    } else {
      await expect(botBubbles.first().locator('.summary')).not.toBeEmpty();
    }

    // Step 2: Click 'מתי כדאי לי ללמוד השבוע?'
    await page.getByRole('button', { name: 'מתי כדאי לי ללמוד השבוע?' }).click();
    await expect(botBubbles).toHaveCount(2, { timeout: 25_000 });

    // Step 3: Verify study window card & study plan
    const studyBubble = botBubbles.nth(1);
    const studyCard = studyBubble.locator('.study-card');
    await expect(studyCard).toBeVisible();
    await expect(studyCard.locator('.lesson-time')).toContainText(/\d{2}:\d{2}–\d{2}:\d{2}/);
    await expect(studyCard.locator('.study-plan')).toContainText('הצעה ללימוד:');
  });
});
