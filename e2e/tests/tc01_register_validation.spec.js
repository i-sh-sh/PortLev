/**
 * TC01 (Azure DevOps Test Case #274)
 * Linked User Stories: AB#92 (הרשמה), AB#94 (אימות תקינות שדות הרשמה ומניעת כפילות חשבונות)
 */
import { test, expect } from '@playwright/test';
import { uniqueTestUser } from '../helpers/testData.js';
import { cleanupTestUser } from '../helpers/firebaseAdmin.js';

test.describe('TC01 (#274): אימות שדות הרשמה, יצירת חשבון ומניעת כפילות', () => {
  const user = uniqueTestUser('TC01');

  test.afterAll(async () => {
    await cleanupTestUser(user.email);
  });

  test('בודק ולידציות טופס, יוצר חשבון חדש וחוסם הרשמה כפולה', async ({ page }) => {
    await page.goto('/#/register');

    const nameInput = page.locator('input[autocomplete="name"]');
    const emailInput = page.locator('input[autocomplete="email"]');
    const passInput = page.locator('input[autocomplete="new-password"]');
    const submitBtn = page.getByRole('button', { name: 'יצירת חשבון' });
    const alert = page.locator('p.form-error[role="alert"]');

    // Step 1: Short name (< 2 chars)
    await nameInput.fill('א');
    await emailInput.fill(user.email);
    await passInput.fill(user.password);
    await submitBtn.click();
    await expect(alert).toContainText('יש להזין שם מלא (לפחות 2 תווים)');

    // Step 2: Invalid email format
    await nameInput.fill(user.name);
    await emailInput.fill('not-an-email');
    await submitBtn.click();
    await expect(alert).toContainText('יש להזין כתובת דוא"ל תקינה');

    // Step 3: Short password (< 8 chars)
    await emailInput.fill(user.email);
    await passInput.fill('1234567');
    await submitBtn.click();
    await expect(alert).toContainText('הסיסמה חייבת להכיל לפחות 8 תווים');

    // Step 4: Valid registration -> redirects to #/dashboard
    await passInput.fill(user.password);
    await submitBtn.click();
    await expect(page).toHaveURL(/#\/dashboard/, { timeout: 25_000 });
    await expect(page.locator('main h1')).toContainText(user.name);

    // Step 5: Logout and attempt duplicate registration with the exact same email
    await page.getByRole('button', { name: 'התנתקות' }).click();
    await expect(page).toHaveURL(/#\/login/, { timeout: 15_000 });

    await page.goto('/#/register');
    await nameInput.fill('משתמש כפול');
    await emailInput.fill(user.email);
    await passInput.fill(user.password);
    await submitBtn.click();

    await expect(alert).toBeVisible({ timeout: 15_000 });
    await expect(page).toHaveURL(/#\/register/);
  });
});
