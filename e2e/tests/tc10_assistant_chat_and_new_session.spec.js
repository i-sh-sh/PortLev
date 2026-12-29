/**
 * TC10 (Azure DevOps Test Case #283)
 * Linked User Stories: AB#7 (פתיחת שיחה חדשה בעוזר), AB#13 (עמידות ובידוד הקשר בשיחה חופשית)
 */
import { test, expect } from '@playwright/test';
import { uniqueTestUser, registerViaUI } from '../helpers/testData.js';
import { cleanupTestUser } from '../helpers/firebaseAdmin.js';

test.describe('TC10 (#283): העוזר האקדמי — שיחה חופשית, רצף הודעות ואיפוס שיחה חדשה', () => {
  const user = uniqueTestUser('TC10');

  test.afterAll(async () => {
    await cleanupTestUser(user.email);
  });

  test('מנהל שיחה חופשית רב-שלבית ומאפס את השיחה בלחיצה אחת על "שיחה חדשה"', async ({ page }) => {
    await registerViaUI(page, user);
    await page.goto('/#/assistant');

    const input = page.locator('#assistant-input');
    const sendBtn = page.locator('button.send-btn');
    const newChatBtn = page.locator('button.new-chat');
    const userBubbles = page.locator('.bubble.user');
    const botBubbles = page.locator('.bubble.bot:not(.loading-bubble)');

    await expect(newChatBtn).toBeDisabled();

    // Step 1: Send first free-text academic question
    await input.fill('שלום, תן לי טיפ קצר לארגון זמן לפני תקופת מבחנים');
    await sendBtn.click();

    await expect(userBubbles).toHaveCount(1);
    await expect(botBubbles).toHaveCount(1, { timeout: 25_000 });
    await expect(botBubbles.first().locator('.summary')).not.toBeEmpty();

    // Step 2: Send follow-up question in the same thread
    await input.fill('איך לשלב הפסקות קצרות בין שעות למידה?');
    await sendBtn.click();

    await expect(userBubbles).toHaveCount(2);
    await expect(botBubbles).toHaveCount(2, { timeout: 25_000 });
    await expect(botBubbles.nth(1).locator('.summary')).not.toBeEmpty();

    // Step 3: Click 'שיחה חדשה' -> clears entire conversation back to welcome screen
    await expect(newChatBtn).toBeEnabled();
    await newChatBtn.click();

    await expect(page.locator('.welcome h2')).toContainText('במה אוכל לעזור עכשיו?');
    await expect(page.locator('.bubble')).toHaveCount(0);

    // Step 4: Verify reset state of button and composer input
    await expect(newChatBtn).toBeDisabled();
    await expect(input).toHaveValue('');
  });
});
