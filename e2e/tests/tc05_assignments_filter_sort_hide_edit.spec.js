/**
 * TC05 (Azure DevOps Test Case #278)
 * Linked User Stories: AB#34 (סינון טווחי זמן), AB#35 (חיפוש וסינון קורס), AB#36 (מיון),
 *                      AB#40 (עריכה אישית של מטלה), AB#230 (הסתרת מטלות)
 */
import { test, expect } from '@playwright/test';
import {
  uniqueTestUser,
  registerViaUI,
  buildSampleMoodleSnapshot,
  seedBrowserMoodleSnapshot,
} from '../helpers/testData.js';
import { cleanupTestUser, getUidByEmail } from '../helpers/firebaseAdmin.js';

test.describe('TC05 (#278): מטלות והגשות — חיפוש, סינון, מיון, הסתרה ועריכה אישית', () => {
  const user = uniqueTestUser('TC05');

  test.afterAll(async () => {
    await cleanupTestUser(user.email);
  });

  test('מסנן ומחפש מטלות, מסתיר ומשחזר עם שמירה בשרת, ועורך שם מטלה אישית', async ({ page }) => {
    await registerViaUI(page, user);
    const uid = await getUidByEmail(user.email);
    await seedBrowserMoodleSnapshot(page, uid, buildSampleMoodleSnapshot());

    // Step 1: Open #/assignments and expand filter panel
    await page.goto('/#/assignments');
    await expect(page.locator('main h2')).toContainText('מטלות והגשות');
    await expect(page.locator('article.assignment-card').first()).toBeVisible({ timeout: 15_000 });

    await page.getByRole('button', { name: /סינון ומיון/ }).click();
    await expect(page.locator('#assignment-filters')).toBeVisible();

    // Step 2: Free-text search for 'רשתות'
    const searchInput = page.locator('#assignment-filters input[type="search"]');
    await searchInput.fill('רשתות');
    await expect(page.locator('article.assignment-card')).toHaveCount(1);
    await expect(page.locator('article.assignment-card')).toContainText('מעבדת רשתות TLS');

    // Step 3: Clear filters, then filter by next 7 days + urgent only
    await page.getByRole('button', { name: 'ניקוי הסינון' }).click();
    await page.locator('#assignment-filters label', { hasText: 'מועד הגשה' }).locator('select').selectOption('7');
    await page.getByRole('button', { name: 'דחופות בלבד' }).click();
    await expect(page.locator('article.assignment-card')).toHaveCount(2);

    // Clear filters to work on full list
    await page.getByRole('button', { name: 'ניקוי הסינון' }).click();

    // Step 4: Hide 'מעבדת רשתות TLS' and verify persistence across reload (Firestore /api/moodle/preferences/hidden)
    const targetCard = page.locator('article.assignment-card', { hasText: 'מעבדת רשתות TLS' });
    await targetCard.locator('button.hide').click();
    await expect(targetCard).toHaveCount(0, { timeout: 15_000 });

    await page.reload();
    await expect(page.locator('article.assignment-card', { hasText: 'תרגיל בית 8 - אוטומטים' })).toBeVisible({ timeout: 15_000 });
    await expect(page.locator('article.assignment-card', { hasText: 'מעבדת רשתות TLS' })).toHaveCount(0);

    // Step 5: Expand 'מוסתרות' section and restore the hidden assignment
    await page.locator('section.group button', { hasText: 'מוסתרות' }).click();
    const hiddenCard = page.locator('article.assignment-card', { hasText: 'מעבדת רשתות TLS' });
    await expect(hiddenCard).toBeVisible();
    await hiddenCard.locator('button.restore').click();
    await expect(page.locator('article.assignment-card', { hasText: 'מעבדת רשתות TLS' }).locator('button.hide')).toBeVisible({ timeout: 15_000 });

    // Step 6: Edit assignment name personally and verify persistence across reload (Firestore /api/moodle/preferences/overrides)
    const restoredCard = page.locator('article.assignment-card', { hasText: 'מעבדת רשתות TLS' });
    await restoredCard.locator('details.assignment-menu summary').click();
    await restoredCard.getByRole('button', { name: 'עריכה' }).click();

    const dialog = page.locator('dialog[open]');
    await expect(dialog).toBeVisible();
    await dialog.locator('label', { hasText: 'שם המטלה' }).locator('input').fill('מעבדת TLS — גרסה ערוכה');
    await dialog.getByRole('button', { name: 'שמירה' }).click();
    await expect(dialog).toHaveCount(0, { timeout: 15_000 });

    const editedCard = page.locator('article.assignment-card', { hasText: 'מעבדת TLS — גרסה ערוכה' });
    await expect(editedCard).toBeVisible();
    await expect(editedCard).toContainText('נערכה אישית');

    await page.reload();
    await expect(page.locator('article.assignment-card', { hasText: 'מעבדת TLS — גרסה ערוכה' })).toBeVisible({ timeout: 15_000 });
    await expect(page.locator('article.assignment-card', { hasText: 'מעבדת TLS — גרסה ערוכה' })).toContainText('נערכה אישית');
  });
});
