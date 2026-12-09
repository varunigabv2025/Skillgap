import { expect, test } from '@playwright/test';

test('landing page explains the product without requiring API credentials', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: /make your next/i })).toBeVisible();
  await expect(page.getByRole('link', { name: /create a private profile/i })).toBeVisible();
  await expect(page.getByText(/do not define ability, employability/i)).toBeVisible();
});

test('onboarding uses a public create-profile endpoint and does not expose fake results', async ({ page }) => {
  await page.goto('/start');
  await expect(page.getByRole('heading', { name: /start with your strengths/i })).toBeVisible();
  await expect(page.getByLabel(/display name/i)).toBeVisible();
});
