/**
 * TC06 (Azure DevOps Test Case #279)
 * Linked User Stories: AB#79 (מערכת שעות שבועית), AB#80 (ציר זמן דינמי),
 *                      AB#82 (עריכת זמני שיעור), AB#83 (עריכת חדר),
 *                      AB#88 (עריכת שם קורס), AB#89 (מחיקת שיעור)
 */
import { test, expect } from '@playwright/test';
import { uniqueTestUser, registerViaUI, SAMPLE_COURSES } from '../helpers/testData.js';
import { cleanupTestUser, getUidByEmail, seedSelectedCourses } from '../helpers/firebaseAdmin.js';

test.describe('TC06 (#279): מערכת שעות שבועית — הוספה, עריכה ומחיקת שיעור', () => {
  const user = uniqueTestUser('TC06');

  test.afterAll(async () => {
    await cleanupTestUser(user.email);
  });

  test('מוסיף שיעור שבועי, מעדכן שם קורס/שעות/חדר עם שמירה בשרת, ומוחק אותו', async ({ page }) => {
    await registerViaUI(page, user);
    const uid = await getUidByEmail(user.email);
    await seedSelectedCourses(uid, SAMPLE_COURSES);

    // Step 1: Open #/schedule (reload so portalData preloads seeded Firestore courses) and click '+ הוספת שיעור' -> Sunday
    await page.goto('/#/schedule');
    await page.reload();
    await expect(page.locator('#schedule-title')).toContainText('מערכת השעות שלי');

    const addBtn = page.locator('button.add-lesson');
    await expect(addBtn).toBeEnabled({ timeout: 15_000 });
    await addBtn.click();
    await page.locator('button[aria-label="הוספת שיעור ביום ראשון"]').click();

    // Step 2: Fill new lesson details and submit
    const dialog = page.locator('dialog[open]');
    await expect(dialog).toBeVisible();
    await dialog.locator('label', { hasText: 'קורס' }).locator('select').selectOption('101');
    await dialog.locator('label', { hasText: 'משעה' }).locator('input[type="time"]').fill('09:00');
    await dialog.locator('label', { hasText: 'עד שעה' }).locator('input[type="time"]').fill('11:00');
    await dialog.locator('label', { hasText: 'בניין וחדר' }).locator('input').fill('ישראל 304');
    await dialog.getByRole('button', { name: 'הוסף שיעור' }).click();
    await expect(dialog).toHaveCount(0, { timeout: 15_000 });

    const lessonBlock = page.locator('button.lesson-block');
    await expect(lessonBlock).toHaveCount(1, { timeout: 15_000 });
    await expect(lessonBlock.first()).toContainText('מבני נתונים ב');
    await expect(lessonBlock.first()).toContainText('ישראל 304');

    // Step 3: Reload page and verify Firestore persistence
    await page.reload();
    await expect(page.locator('button.lesson-block')).toHaveCount(1, { timeout: 15_000 });
    await expect(page.locator('button.lesson-block').first()).toContainText('ישראל 304');

    // Step 4: Click lesson block -> edit course name, time, room -> save and verify persistence
    await page.locator('button.lesson-block').first().click();
    await expect(dialog).toBeVisible();
    await dialog.locator('label', { hasText: 'שם הקורס' }).locator('input').fill('מבני נתונים ב - מורחב');
    await dialog.locator('label', { hasText: 'משעה' }).locator('input[type="time"]').fill('10:00');
    await dialog.locator('label', { hasText: 'עד שעה' }).locator('input[type="time"]').fill('12:00');
    await dialog.locator('label', { hasText: 'בניין וחדר' }).locator('input').fill('לב 102');
    await dialog.getByRole('button', { name: 'שמירת שינויים' }).click();
    await expect(dialog).toHaveCount(0, { timeout: 15_000 });

    await expect(page.locator('button.lesson-block').first()).toContainText('מבני נתונים ב - מורחב');
    await expect(page.locator('button.lesson-block').first()).toContainText('לב 102');

    await page.reload();
    await expect(page.locator('button.lesson-block').first()).toContainText('מבני נתונים ב - מורחב', { timeout: 15_000 });
    await expect(page.locator('button.lesson-block').first()).toContainText('לב 102');

    // Step 5: Delete lesson with confirmation and verify removal after reload
    await page.locator('button.lesson-block').first().click();
    await expect(dialog).toBeVisible();
    await dialog.locator('button.delete-lesson').click();
    await dialog.locator('button.confirm-delete').click();
    await expect(dialog).toHaveCount(0, { timeout: 15_000 });
    await expect(page.locator('button.lesson-block')).toHaveCount(0, { timeout: 15_000 });

    await page.reload();
    await expect(page.locator('button.lesson-block')).toHaveCount(0);
  });
});
