/**
 * TC07 (Azure DevOps Test Case #280)
 * Linked User Stories: AB#85 (חסימת שמירת שיעור חופף), AB#86 (תצוגת הודעת שגיאה בהתנגשות זמנים)
 */
import { test, expect } from '@playwright/test';
import { uniqueTestUser, registerViaUI, SAMPLE_COURSES } from '../helpers/testData.js';
import { cleanupTestUser, getUidByEmail, seedSelectedCourses } from '../helpers/firebaseAdmin.js';

test.describe('TC07 (#280): מערכת שעות — חסימת שיעור חופף והצגת הודעת התנגשות', () => {
  const user = uniqueTestUser('TC07');

  test.afterAll(async () => {
    await cleanupTestUser(user.email);
  });

  test('חוסם שמירת שיעור חופף ב־409, מציג פאנל התנגשות ומאפשר שמירה לאחר תיקון השעות', async ({ page }) => {
    await registerViaUI(page, user);
    const uid = await getUidByEmail(user.email);
    await seedSelectedCourses(uid, SAMPLE_COURSES);

    await page.goto('/#/schedule');
    await page.reload();
    const addBtn = page.locator('button.add-lesson');
    await expect(addBtn).toBeEnabled({ timeout: 15_000 });

    // Step 1: Add first lesson on Monday 10:00–12:00
    await addBtn.click();
    await page.locator('button[aria-label="הוספת שיעור ביום שני"]').click();
    const dialog = page.locator('dialog[open]');
    await dialog.locator('label', { hasText: 'קורס' }).locator('select').selectOption('101');
    await dialog.locator('label', { hasText: 'משעה' }).locator('input[type="time"]').fill('10:00');
    await dialog.locator('label', { hasText: 'עד שעה' }).locator('input[type="time"]').fill('12:00');
    await dialog.locator('label', { hasText: 'בניין וחדר' }).locator('input').fill('לב 201');
    await dialog.getByRole('button', { name: 'הוסף שיעור' }).click();
    await expect(dialog).toHaveCount(0, { timeout: 15_000 });
    await expect(page.locator('button.lesson-block')).toHaveCount(1, { timeout: 15_000 });

    // Step 2: Attempt overlapping lesson on Monday 11:00–13:00
    await addBtn.click();
    await page.locator('button[aria-label="הוספת שיעור ביום שני"]').click();
    await expect(dialog).toBeVisible();
    await dialog.locator('label', { hasText: 'קורס' }).locator('select').selectOption('102');
    await dialog.locator('label', { hasText: 'משעה' }).locator('input[type="time"]').fill('11:00');
    await dialog.locator('label', { hasText: 'עד שעה' }).locator('input[type="time"]').fill('13:00');
    await dialog.locator('label', { hasText: 'בניין וחדר' }).locator('input').fill('לב 305');
    await dialog.getByRole('button', { name: 'הוסף שיעור' }).click();

    // Conflict panel must appear and dialog must stay open
    const conflictPanel = dialog.locator('#lesson-conflicts.conflict-panel[role="alert"]');
    await expect(conflictPanel).toBeVisible({ timeout: 15_000 });
    await expect(conflictPanel).toContainText('השיעור חופף לשיעורים הבאים');
    await expect(conflictPanel).toContainText('10:00–12:00');

    // Step 3: Time inputs are flagged aria-invalid="true"
    await expect(dialog.locator('label', { hasText: 'משעה' }).locator('input[type="time"]')).toHaveAttribute('aria-invalid', 'true');
    await expect(dialog.locator('label', { hasText: 'עד שעה' }).locator('input[type="time"]')).toHaveAttribute('aria-invalid', 'true');

    // Step 4: Shift time to non-overlapping 12:00–14:00 -> conflict clears and save succeeds
    await dialog.locator('label', { hasText: 'משעה' }).locator('input[type="time"]').fill('12:00');
    await dialog.locator('label', { hasText: 'עד שעה' }).locator('input[type="time"]').fill('14:00');
    await expect(conflictPanel).toHaveCount(0);

    await dialog.getByRole('button', { name: 'הוסף שיעור' }).click();
    await expect(dialog).toHaveCount(0, { timeout: 15_000 });
    await expect(page.locator('button.lesson-block')).toHaveCount(2, { timeout: 15_000 });
  });
});
