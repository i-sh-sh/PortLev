/**
 * TC02 (Azure DevOps Test Case #275)
 * Linked User Stories: AB#93 (כניסה למשתמש), AB#95 (התנתקות מאובטחת וניקוי Session)
 */
import { test, expect } from '@playwright/test';
import { uniqueTestUser, registerViaUI } from '../helpers/testData.js';
import { cleanupTestUser } from '../helpers/firebaseAdmin.js';

test.describe('TC02 (#275): התחברות, פרטים שגויים, התנתקות והגנת נתיבים', () => {
  const user = uniqueTestUser('TC02');

  test.afterAll(async () => {
    await cleanupTestUser(user.email);
  });

  test('מגן על נתיבים פנימיים, חוסם סיסמה שגויה, מאפשר התחברות ומנקה Session בהתנתקות', async ({ page }) => {
    // Prepare a real registered account and log out cleanly first
    await registerViaUI(page, user);
    await page.getByRole('button', { name: 'התנתקות' }).click();
    await expect(page).toHaveURL(/#\/login/, { timeout: 15_000 });

    // Step 1: Protected routes redirect unauthenticated user to #/login
    for (const route of ['/#/dashboard', '/#/schedule', '/#/assistant']) {
      await page.goto(route);
      await expect(page).toHaveURL(/#\/login/, { timeout: 10_000 });
    }

    const emailInput = page.locator('input[autocomplete="username"]');
    const passInput = page.locator('input[autocomplete="current-password"]');
    const loginBtn = page.getByRole('button', { name: 'התחברות' });
    const alert = page.locator('p.form-error[role="alert"]');

    // Step 2: Wrong password -> uniform Hebrew error
    await emailInput.fill(user.email);
    await passInput.fill('WrongPass999!');
    await loginBtn.click();
    await expect(alert).toContainText('הדוא"ל או הסיסמה שגויים', { timeout: 15_000 });

    // Step 3: Valid credentials -> opens #/dashboard and displays sidebar email & backend connected
    await passInput.fill(user.password);
    await loginBtn.click();
    await expect(page).toHaveURL(/#\/dashboard/, { timeout: 25_000 });
    await expect(page.locator('.sidebar .user')).toContainText(user.email);
    await expect(page.locator('.sidebar .user')).toContainText('שרת: מחובר');

    // Seed a dummy sessionStorage item to verify logout clears sessionStorage
    await page.evaluate(() => sessionStorage.setItem('e2e-session-marker', 'active'));

    // Step 4: Logout clears sessionStorage and redirects to #/login
    await page.getByRole('button', { name: 'התנתקות' }).click();
    await expect(page).toHaveURL(/#\/login/, { timeout: 15_000 });
    const markerAfterLogout = await page.evaluate(() => sessionStorage.getItem('e2e-session-marker'));
    expect(markerAfterLogout).toBeNull();

    // Step 5: Re-visiting #/dashboard redirects back to #/login
    await page.goto('/#/dashboard');
    await expect(page).toHaveURL(/#\/login/, { timeout: 10_000 });
  });
});
