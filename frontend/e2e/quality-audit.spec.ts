import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { mkdir, writeFile } from 'node:fs/promises';

test.use({ trace: 'off', screenshot: 'off' });

const reportPath = '../reports/quality/accessibility_report.json';
const screenshotDir = '../reports/quality/screenshots';
const navigation = [
  ['Overview', /overview/i],
  ['Skill assessment', /skill assessment/i],
  ['Career explorer', /career explorer/i],
  ['Skill gap analysis', /skill gap analysis/i],
  ['Recommendations', /recommendations/i],
  ['Learning roadmap', /learning roadmap/i],
  ['Progress tracker', /progress tracker/i],
  ['Explainable AI', /explainable ai/i],
  ['Settings', /^settings$/i],
] as const;

async function scan(page: Page, label: string) {
  await page.locator('main').first().waitFor({ state: 'visible' });
  await page.waitForTimeout(400);
  const result = await new AxeBuilder({ page }).analyze();
  return {
    page: label,
    violations: result.violations.map((violation) => ({
      id: violation.id,
      impact: violation.impact,
      description: violation.description,
      nodes: violation.nodes.map((node) => ({
        target: node.target,
        failingChecks: [...node.any, ...node.all, ...node.none].filter((check) => check.result === false).map((check) => check.id),
      })),
    })),
  };
}

test('WCAG-oriented axe scans cover all implemented workspace views and sanitized screenshots', async ({ page, request }) => {
  test.setTimeout(120_000);
  await mkdir(screenshotDir, { recursive: true });
  const scans = [] as Awaited<ReturnType<typeof scan>>[];
  const responsive = [] as { width: number; documentWidth: number; viewportWidth: number; route: string; offscreenControls: string[]; overlappingControls: string[] }[];
  let profileCredentials: { profile_id: string; access_token: string } | null = null;
  let profileCleanupStatus: number | null = null;
  let responsiveStatus = 'not_run';
  let reducedMotionResult: { preferenceHonored: boolean; buttonTransitionSeconds: number } | null = null;
  let touchTargetResult: { count: number; targetsMeet24Px: boolean } | null = null;
  await page.goto('/');
  await expect(page.getByRole('heading', { name: /make your next/i })).toBeVisible();
  await expect(page.locator('.hero')).toHaveCSS('opacity', '1');
  scans.push(await scan(page, 'landing'));
  await page.screenshot({ path: `${screenshotDir}/landing.png`, fullPage: true });

  await page.getByRole('link', { name: /create a private profile/i }).click();
  scans.push(await scan(page, 'onboarding'));
  await page.screenshot({ path: `${screenshotDir}/onboarding.png`, fullPage: true });
  await page.getByLabel(/display name/i).fill('Phase 11 synthetic learner');
  const createResponse = page.waitForResponse((response) =>
    response.url().endsWith('/api/v1/profiles') && response.request().method() === 'POST');
  await page.getByRole('button', { name: /create my profile/i }).click();
  const created = await createResponse;
  if (created.status() === 201) profileCredentials = await created.json() as { profile_id: string; access_token: string };
  expect(created.status()).toBe(201);
  await page.getByRole('button', { name: /continue to assessment/i }).click();
  await expect(page.getByRole('heading', { name: /how comfortable are you today/i })).toBeVisible();

  try {
    for (const [label, name] of navigation) {
      await page.getByRole('link', { name, exact: true }).click();
      await expect(page.locator('main').first()).toBeVisible();
      if (label === 'Learning roadmap') {
        const generate = page.getByRole('button', { name: /generate roadmap/i });
        if (await generate.isVisible()) await generate.click();
      }
      scans.push(await scan(page, label.toLowerCase()));
      if (['overview', 'skill gap analysis', 'learning roadmap'].includes(label.toLowerCase())) {
        await page.screenshot({ path: `${screenshotDir}/${label.toLowerCase().replaceAll(' ', '-')}.png`, fullPage: true });
      }
    }

    const appearancePanel = page.locator('section.panel').filter({
      has: page.getByRole('heading', { name: 'Appearance' }),
    });
    await appearancePanel.getByRole('button', { name: /switch to dark theme/i }).click();
    scans.push(await scan(page, 'settings-dark-theme'));
    await appearancePanel.getByRole('button', { name: /switch to light theme/i }).click();

    await page.setViewportSize({ width: 360, height: 800 });
    await page.getByRole('button', { name: 'Open navigation' }).click();
    const mobileNavigation = page.getByRole('navigation', { name: 'Main navigation' });
    await expect(mobileNavigation).toBeVisible();
    const touchTargets = await mobileNavigation.getByRole('link').evaluateAll((links) =>
      links.map((link) => {
        const rect = link.getBoundingClientRect();
        return { width: rect.width, height: rect.height };
      }));
    touchTargetResult = { count: touchTargets.length,
      targetsMeet24Px: touchTargets.every(({ width, height }) => width >= 24 && height >= 24) };
    expect(touchTargetResult.targetsMeet24Px).toBeTruthy();
    await page.keyboard.press('Escape');
    await expect(page.getByRole('button', { name: 'Open navigation' })).toHaveAttribute('aria-expanded', 'false');
    await expect(page.getByRole('button', { name: 'Open navigation' })).toBeFocused();

    for (const width of [360, 390, 768, 1024, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      for (const [label, name] of navigation) {
        if (width <= 760) await page.getByRole('button', { name: 'Open navigation' }).click();
        await page.getByRole('link', { name, exact: true }).click();
        if (width <= 760) {
          await expect(page.getByRole('button', { name: 'Open navigation' })).toHaveAttribute('aria-expanded', 'false');
        }
        if (label === 'Career explorer') {
          await expect(page.getByRole('button', { name: 'Choose this career' }).first()).toBeVisible();
        }
        if (label === 'Explainable AI') {
          await expect(page.getByRole('heading', { name: 'Model and explanation capability' })).toBeVisible();
        }
        const dimensions = await page.evaluate(() => {
          const controls = [...document.querySelectorAll<HTMLElement>(
            'main button, main a, main input, main select, main textarea',
          )].filter((element) => {
            const rect = element.getBoundingClientRect();
            return rect.width > 0 && rect.height > 0;
          });
          const label = (element: HTMLElement) => element.getAttribute('aria-label') ||
            element.textContent?.trim().slice(0, 40) || element.tagName.toLowerCase();
          const offscreenControls = controls.filter((element) => {
            const rect = element.getBoundingClientRect();
            return rect.left < -1 || rect.right > document.documentElement.clientWidth + 1;
          }).map(label);
          const overlappingControls: string[] = [];
          controls.forEach((left, index) => {
            const a = left.getBoundingClientRect();
            for (const right of controls.slice(index + 1)) {
              const b = right.getBoundingClientRect();
              if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 &&
                  Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) {
                overlappingControls.push(`${label(left)} / ${label(right)}`);
              }
            }
          });
          return { documentWidth: document.documentElement.scrollWidth,
            viewportWidth: document.documentElement.clientWidth, offscreenControls, overlappingControls };
        });
        responsive.push({ width, ...dimensions, route: label.toLowerCase() });
        expect(dimensions.documentWidth).toBeLessThanOrEqual(dimensions.viewportWidth);
        expect(dimensions.offscreenControls).toEqual([]);
        expect(dimensions.overlappingControls).toEqual([]);
      }
    }
    responsiveStatus = 'passed';
    await writeFile('../reports/quality/responsive_validation.json', JSON.stringify({ status: 'passed', viewports: [360, 390, 768, 1024, 1440], routes: responsive }, null, 2));

    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.goto('/');
    await expect(page.locator('.hero')).toHaveCSS('opacity', '1');
    reducedMotionResult = await page.evaluate(() => ({
      preferenceHonored: matchMedia('(prefers-reduced-motion: reduce)').matches,
      buttonTransitionSeconds: Number.parseFloat(getComputedStyle(document.querySelector('.button')!).transitionDuration),
    }));
    expect(reducedMotionResult.preferenceHonored).toBeTruthy();
    expect(reducedMotionResult.buttonTransitionSeconds).toBeLessThanOrEqual(0.001);
  } finally {
    if (profileCredentials) {
      try {
        const deletion = await request.delete(`/api/v1/profiles/${profileCredentials.profile_id}`, {
          headers: { 'X-Profile-Token': profileCredentials.access_token },
        });
        profileCleanupStatus = deletion.status();
      } catch {
        profileCleanupStatus = 0;
      }
      profileCredentials = null;
    }
    if (responsiveStatus !== 'passed') {
      await writeFile('../reports/quality/responsive_validation.json', JSON.stringify({
        status: responsive.length ? 'incomplete_after_failed_assertion' : 'not_run', routes: responsive,
      }, null, 2));
    }
    const content = { method: 'axe-core @axe-core/playwright; defaults unchanged', pages: scans,
      totalViolations: scans.reduce((count, entry) => count + entry.violations.length, 0),
      responsive: { status: responsiveStatus, checkedRoutes: responsive.length }, reducedMotion: reducedMotionResult,
      manualChecks: {
        screenReader: 'not performed by automated CI',
        modalDialogFocusTrap: 'not applicable; profile deletion uses inline confirmation, no modal dialog is implemented',
        focusOrder: 'keyboard can focus onboarding controls; manual full-page review remains outstanding',
        contrast: 'axe-core color-contrast rule ran with default configuration',
      },
      touchTargets: touchTargetResult,
      syntheticProfileCleanupStatus: profileCleanupStatus };
    await writeFile(reportPath, JSON.stringify(content, null, 2));
  }

  expect(profileCleanupStatus).toBe(204);
  expect(scans.flatMap((entry) => entry.violations.map((violation) => `${entry.page}: ${violation.id}`))).toEqual([]);
});

test('keyboard users can navigate onboarding and receive field validation feedback', async ({ page }) => {
  await page.goto('/start');
  await page.keyboard.press('Tab');
  const focused = page.locator(':focus');
  await expect(focused).toBeVisible();
  const outlineWidth = await focused.evaluate((element) => Number.parseFloat(getComputedStyle(element).outlineWidth));
  expect(outlineWidth).toBeGreaterThan(0);
  await page.getByLabel(/display name/i).fill('x'.repeat(101));
  await page.getByRole('button', { name: /create my profile/i }).click();
  await expect(page.getByText(/100 characters or fewer/i)).toBeVisible();
});

test('network errors are announced and failed profile writes do not create a session', async ({ page }) => {
  await page.route('**/api/v1/profiles', (route) => route.abort('failed'));
  await page.goto('/start');
  await page.getByLabel(/display name/i).fill('Phase 11 synthetic network failure');
  await page.getByRole('button', { name: /create my profile/i }).click();
  await expect(page.getByRole('alert')).toContainText(/could not be reached|try again/i);
  await expect(page.getByRole('button', { name: /continue to assessment/i })).toHaveCount(0);
});

test('records bounded frontend startup and route navigation timings', async ({ page }) => {
  await mkdir('../reports/quality', { recursive: true });
  const navigation = [] as { route: string; elapsedMs: number }[];
  const started = Date.now();
  await page.goto('/');
  await expect(page.getByRole('heading', { name: /make your next/i })).toBeVisible();
  await page.getByRole('link', { name: /open workspace/i }).click();
  await expect(page.getByRole('heading', { name: 'Overview', exact: true })).toBeVisible();
  const initial = await page.evaluate(() => {
    const entry = performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming | undefined;
    const firstContentfulPaint = performance.getEntriesByName('first-contentful-paint')[0]?.startTime ?? null;
    return { domInteractiveMs: entry?.domInteractive ?? null, loadEventMs: entry?.loadEventEnd ?? null, firstContentfulPaintMs: firstContentfulPaint };
  });
  for (const [label, name] of navigationLinks) {
    const routeStarted = Date.now();
    await page.getByRole('link', { name, exact: true }).click();
    await expect(page.getByRole('heading', { name, exact: true })).toBeVisible();
    navigation.push({ route: label, elapsedMs: Date.now() - routeStarted });
  }
  await writeFile('../reports/quality/browser_performance_baseline.json', JSON.stringify({
    status: 'measured', initialPageLoadElapsedMs: Date.now() - started, ...initial,
    routeNavigation: navigation, environment: 'Chromium on GitHub Actions; serial route smoke measurements',
  }, null, 2));
});

const navigationLinks = [
  ['overview', /overview/i], ['assessment', /skill assessment/i], ['careers', /career explorer/i],
  ['skill-gap', /skill gap analysis/i], ['recommendations', /recommendations/i],
  ['roadmap', /learning roadmap/i], ['progress', /progress tracker/i], ['explainability', /explainable ai/i],
  ['settings', /^settings$/i],
] as const;
