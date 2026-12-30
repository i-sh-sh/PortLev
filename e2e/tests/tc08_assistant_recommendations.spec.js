/**
 * TC08 (Azure DevOps Test Case #281)
 * Linked User Stories: AB#5 (המלצה מתועדפת למטלות), AB#7 (שאלות מהירות), AB#13 (בידוד ומניעת הזיות)
 */
import { test, expect } from '@playwright/test';
import {
  uniqueTestUser,
  registerViaUI,
  buildSampleMoodleSnapshot,
  seedBrowserMoodleSnapshot,
} from '../helpers/testData.js';
import { cleanupTestUser, getUidByEmail, seedAssignmentPreferences } from '../helpers/firebaseAdmin.js';

test.describe('TC08 (#281): העוזר האקדמי — המלצות מתועדפות למטלות ומניעת הזיות', () => {
  const user = uniqueTestUser('TC08');

  test.afterAll(async () => {
    await cleanupTestUser(user.email);
  });

  test('מחזיר המלצות מדורגות מהדחופה ביותר, משקף עריכות והסתרות מהשרת ואינו ממציא מטלות', async ({ page }) => {
    await registerViaUI(page, user);
    const uid = await getUidByEmail(user.email);
    const snapshot = buildSampleMoodleSnapshot();
    await seedBrowserMoodleSnapshot(page, uid, snapshot);

    // Regression checks for Bug #284 (server override) and Bug #285 (server-side hidden assignment)
    await seedAssignmentPreferences(uid, {
      overrides: { 5001: { name: 'תרגיל בית 8 - אוטומטים (מעודכן)' } },
      hiddenIds: [5003],
    });

    // Step 1: Open #/assistant and check welcome state
    await page.goto('/#/assistant');
    await expect(page.locator('main h1')).toContainText('העוזר האקדמי');
    await expect(page.locator('.quick-list .quick-btn')).toHaveCount(3);
    await expect(page.locator('button.new-chat')).toBeDisabled();

    // Step 2: Click quick question 'במה כדאי להתמקד השבוע?'
    await page.getByRole('button', { name: 'במה כדאי להתמקד השבוע?' }).click();

    await expect(page.locator('.bubble.user')).toContainText('במה כדאי להתמקד השבוע?');
    const botBubble = page.locator('.bubble.bot:not(.loading-bubble)');
    await expect(botBubble).toBeVisible({ timeout: 25_000 });

    // Step 3: Verify ranked recommendation cards (#1 reflects override, submitted & server-hidden excluded)
    const recCards = botBubble.locator('.rec-card');
    await expect(recCards).toHaveCount(2);

    const firstCard = recCards.first();
    await expect(firstCard.locator('.rank')).toHaveText('#1');
    await expect(firstCard).toContainText('תרגיל בית 8 - אוטומטים (מעודכן)');
    await expect(firstCard.locator('.pill')).toContainText('דחוף מאוד');
    await expect(firstCard.locator('.reason')).not.toBeEmpty();

    await expect(botBubble).not.toContainText('מטלה שהוגשה כבר');
    await expect(botBubble).not.toContainText('פרויקט עצים מאוזנים');

    // Step 4: Anti-hallucination check — every returned title belongs strictly to the user's active assignments
    const allowedTitles = new Set([
      'תרגיל בית 8 - אוטומטים (מעודכן)',
      'מעבדת רשתות TLS',
    ]);
    const returnedTitles = await recCards.locator('.rec-title strong').allTextContents();
    for (const title of returnedTitles) {
      expect(allowedTitles.has(title.trim())).toBe(true);
    }
  });
});
