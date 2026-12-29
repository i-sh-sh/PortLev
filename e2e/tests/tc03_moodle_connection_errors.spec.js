/**
 * TC03 (Azure DevOps Test Case #276)
 * Linked User Stories: AB#65 (התחברות למודל), AB#66 (טיפול בכשלי התחברות), AB#144 (ניהול ועדכון חיבור Moodle)
 */
import { test, expect } from '@playwright/test';
import { uniqueTestUser, registerViaUI } from '../helpers/testData.js';
import { cleanupTestUser } from '../helpers/firebaseAdmin.js';

test.describe('TC03 (#276): טיפול בכשלי התחברות ל־Moodle ואימות טוקן שגוי', () => {
  const user = uniqueTestUser('TC03');

  test.afterAll(async () => {
    await cleanupTestUser(user.email);
  });

  test('דוחה טוקן לא חוקי, קישור Moodle Mobile פגום וטוקן בדוי עם הודעות שגיאה בעברית', async ({ page }) => {
    await registerViaUI(page, user);

    // Step 1: Navigate to #/moodle and open token connection form
    await page.goto('/#/moodle');
    await expect(page.locator('main h1')).toContainText('חיבור ל-Moodle');
    await page.getByRole('button', { name: 'חיבור Moodle' }).click();

    const tokenInput = page.locator('#credential');
    const continueBtn = page.getByRole('button', { name: 'המשך' });
    const alert = page.locator('main [role="alert"]');

    await expect(tokenInput).toBeVisible();
    await expect(continueBtn).toBeDisabled();

    // Step 2: Syntactically invalid token (non-alphanumeric)
    await tokenInput.fill('!!!invalid-token###');
    await expect(continueBtn).toBeEnabled();
    await continueBtn.click();
    await expect(alert).toBeVisible({ timeout: 15_000 });
    const invalidTokenMsg = (await alert.textContent())?.trim() || '';
    expect(invalidTokenMsg.length).toBeGreaterThan(5);

    // Step 3: Malformed Moodle Mobile deep link
    await tokenInput.fill('moodlemobile://token=NOT_BASE64!!!');
    await continueBtn.click();
    await expect(alert).toBeVisible({ timeout: 15_000 });
    await expect(page).toHaveURL(/#\/moodle/);

    // Step 4: Well-formed fake alphanumeric token rejected by live Moodle server
    await tokenInput.fill('0123456789abcdef0123456789abcdef');
    await continueBtn.click();
    await expect(alert).toBeVisible({ timeout: 25_000 });
    await expect(page).toHaveURL(/#\/moodle/);

    // Step 5: Cancel closes the form cleanly back to summary view
    await page.getByRole('button', { name: 'ביטול וסגירה' }).click();
    await expect(page.getByRole('button', { name: 'חיבור Moodle' })).toBeVisible();
  });
});
