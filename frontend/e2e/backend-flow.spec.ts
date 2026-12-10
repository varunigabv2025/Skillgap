import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

const screenshots = '../reports/frontend/screenshots';
// The profile-flow tests send access keys in request headers; keep automatic failure
// screenshots/traces disabled for those tests and save only the explicitly sanitized views.
test.use({ trace: 'off', screenshot: 'off' });

test('real API workflow remains profile scoped from assessment through deletion', async ({ page, request }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: /make your next/i })).toBeVisible();
  await mkdir(screenshots, { recursive: true });
  await page.screenshot({ path: `${screenshots}/landing.png`, fullPage: true });
  await page.getByRole('link', { name: /create a private profile/i }).click();
  await page.screenshot({ path: `${screenshots}/onboarding.png`, fullPage: true });
  const profileResponsePromise = page.waitForResponse((response) => response.url().endsWith('/api/v1/profiles') && response.request().method() === 'POST');
  await page.getByRole('button', { name: /create my profile/i }).click();
  const profileResponse = await profileResponsePromise;
  expect(profileResponse.status()).toBe(201);
  const fromUi = await profileResponse.json() as { profile_id: string; access_token: string };
  await expect(page.getByLabel('Profile access key')).not.toHaveValue('');
  await page.getByRole('button', { name: /continue to assessment/i }).click();
  const root = 'http://127.0.0.1:4173';
  const firstSkill = (await (await request.get(`${root}/api/v1/skills`)).json() as { items: string[] }).items[0];
  await expect(page.getByRole('heading', { name: /how comfortable are you today/i })).toBeVisible();
  await page.getByLabel(`${firstSkill.replaceAll('_', ' ')} proficiency`).selectOption('0');
  await expect(page.getByRole('button', { name: /save assessment/i })).toBeEnabled();
  await page.getByRole('button', { name: /save assessment/i }).click();
  await expect(page.getByText('Assessment saved to your profile.')).toBeVisible();
  await page.screenshot({ path: `${screenshots}/assessment.png`, fullPage: true });
  const profile = fromUi;
  const headers = { 'X-Profile-Token': profile.access_token };
  const catalogResponse = await request.get(`${root}/api/v1/skills`);
  expect(catalogResponse.ok()).toBeTruthy();
  const skills = (await catalogResponse.json() as { items: string[] }).items;
  expect(skills.length).toBeGreaterThan(0);
  const assessment = Object.fromEntries(skills.map((skill, index) => [skill, index === 0 ? 0 : index < 4 ? 35 : null]));
  expect((await request.put(`${root}/api/v1/profiles/${profile.profile_id}/assessments`, { headers, data: { skills: assessment } })).ok()).toBeTruthy();

  const careers = (await (await request.get(`${root}/api/v1/careers`)).json() as { items: string[] }).items;
  const career = careers[0];
  await page.getByRole('link', { name: 'Overview' }).click();
  await expect(page.getByRole('heading', { name: /overview/i }).first()).toBeVisible();
  await page.screenshot({ path: `${screenshots}/dashboard.png`, fullPage: true });
  await page.getByRole('link', { name: 'Career explorer' }).click();
  await page.getByRole('button', { name: /choose this career/i }).first().click();
  await expect(page.getByText(/your choice is held in session memory/i)).toBeVisible();
  await page.screenshot({ path: `${screenshots}/careers.png`, fullPage: true });
  await page.getByRole('link', { name: 'Skill gap analysis' }).click();
  await page.getByRole('button', { name: /analyze selected career/i }).click();
  await expect(page.getByText(/weighted skill coverage/i)).toBeVisible();
  await page.screenshot({ path: `${screenshots}/skill-gap.png`, fullPage: true });
  await page.getByRole('link', { name: 'Recommendations' }).click();
  await page.getByRole('button', { name: /get recommendations/i }).click();
  await expect(page.getByRole('heading', { name: /resources and practical projects/i })).toBeVisible();
  await page.waitForTimeout(500);
  await page.screenshot({ path: `${screenshots}/recommendations.png`, fullPage: true });
  expect((await request.post(`${root}/api/v1/predictions`, { headers, data: { profile_id: profile.profile_id } })).ok()).toBeTruthy();
  expect((await request.post(`${root}/api/v1/skill-gap/compare`, { headers, data: { profile_id: profile.profile_id } })).ok()).toBeTruthy();
  expect((await request.post(`${root}/api/v1/skill-gap/analyze`, { headers, data: { profile_id: profile.profile_id, career } })).ok()).toBeTruthy();
  expect((await request.post(`${root}/api/v1/recommendations/combined`, { headers, data: { profile_id: profile.profile_id, career, top_k: 3 } })).ok()).toBeTruthy();

  const createdRoadmap = await request.post(`${root}/api/v1/roadmaps`, { headers, data: { profile_id: profile.profile_id, career, weekly_hours: 6 } });
  expect(createdRoadmap.status()).toBe(201);
  const roadmap = await createdRoadmap.json() as { roadmap_id: string; tasks: { task_id: string; status: string; skill?: string }[] };
  expect(roadmap.roadmap_id).toBeTruthy();
  await page.getByRole('link', { name: 'Learning roadmap' }).click();
  await page.getByRole('button', { name: /generate roadmap/i }).click();
  await expect(page.getByRole('heading', { name: /prerequisite sequence/i })).toBeVisible();
  await page.screenshot({ path: `${screenshots}/roadmap-graph.png`, fullPage: true });
  await page.screenshot({ path: `${screenshots}/weekly-schedule.png`, fullPage: true });
  await page.getByRole('link', { name: 'Progress tracker' }).click();
  await expect(page.getByRole('heading', { name: /progress tracker/i, level: 1 })).toBeVisible();
  await page.screenshot({ path: `${screenshots}/progress.png`, fullPage: true });
  await page.getByRole('link', { name: 'Explainable AI' }).click();
  await expect(page.getByRole('heading', { name: /inspect the model/i })).toBeVisible();
  await expect(page.locator('.data-panel pre.json-data')).toHaveCount(3);
  await page.screenshot({ path: `${screenshots}/explainability.png`, fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole('button', { name: 'Open navigation' }).click();
  await page.getByRole('link', { name: 'Overview' }).click();
  await page.screenshot({ path: `${screenshots}/mobile-dashboard.png`, fullPage: true });
  await page.getByRole('button', { name: /switch to dark theme/i }).click();
  await page.screenshot({ path: `${screenshots}/dark-dashboard.png`, fullPage: true });
  expect((await request.get(`${root}/api/v1/roadmaps/${roadmap.roadmap_id}/schedule`, { headers })).ok()).toBeTruthy();
  const available = roadmap.tasks.find((task) => task.status === 'available');
  if (available) expect((await request.patch(`${root}/api/v1/roadmaps/${roadmap.roadmap_id}/tasks/${available.task_id}`, { headers, data: { status: 'in_progress' } })).ok()).toBeTruthy();

  expect((await request.post(`${root}/api/v1/roadmaps/${roadmap.roadmap_id}/reassessments`, { headers, data: { skill_id: skills[0], proficiency: 15 } })).ok()).toBeTruthy();
  expect((await request.post(`${root}/api/v1/roadmaps/${roadmap.roadmap_id}/revise`, { headers, data: { skill_id: skills[0], proficiency: 15 } })).ok()).toBeTruthy();
  expect((await request.get(`${root}/api/v1/roadmaps/${roadmap.roadmap_id}/progress` , { headers })).ok()).toBeTruthy();
  expect((await request.get(`${root}/api/v1/roadmaps/${roadmap.roadmap_id}/progress-history`, { headers })).ok()).toBeTruthy();
  expect((await request.post(`${root}/api/v1/explainability/prediction`, { headers, data: { profile_id: profile.profile_id } })).ok()).toBeTruthy();

  const denied = await request.get(`${root}/api/v1/profiles/${profile.profile_id}`, { headers: { 'X-Profile-Token': 'invalid-profile-token' } });
  expect([401, 404]).toContain(denied.status());
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.getByRole('link', { name: 'Settings', exact: true }).click();
  await page.getByRole('button', { name: /delete profile/i }).click();
  await page.getByRole('button', { name: /confirm deletion/i }).click();
  await expect(page.getByRole('heading', { name: /make your next/i })).toBeVisible();
  expect((await request.get(`${root}/api/v1/profiles/${profile.profile_id}`, { headers })).status()).toBe(404);
});

test('landing page has no automated accessibility violations', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('.hero')).toHaveCSS('opacity', '1');
  const result = await new AxeBuilder({ page }).analyze();
  expect(result.violations).toEqual([]);
});

test('profile access can be restored using the saved ID and key', async ({ page, request }) => {
  const root = 'http://127.0.0.1:4173';
  const created = await request.post(`${root}/api/v1/profiles`, { data: { display_name: 'Restored learner' } });
  expect(created.status()).toBe(201);
  const profile = await created.json() as { profile_id: string; access_token: string };
  await page.goto('/start');
  await page.getByRole('button', { name: /restore a saved profile/i }).click();
  await page.getByLabel('Profile ID').fill(profile.profile_id);
  await page.getByLabel('Profile access key').fill(profile.access_token);
  await page.getByRole('button', { name: /restore profile session/i }).click();
  await expect(page.getByRole('heading', { name: /welcome, restored learner/i })).toBeVisible();
  await page.getByRole('link', { name: 'Settings', exact: true }).click();
  await page.getByRole('button', { name: /delete profile/i }).click();
  await page.getByRole('button', { name: /confirm deletion/i }).click();
  await expect(page.getByRole('heading', { name: /make your next/i })).toBeVisible();
  expect((await request.get(`${root}/api/v1/profiles/${profile.profile_id}`, { headers: { 'X-Profile-Token': profile.access_token } })).status()).toBe(404);
});

for (const width of [360, 390, 768, 1024, 1440]) {
  test(`landing page fits a ${width}px viewport`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/');
    const dimensions = await page.evaluate(() => ({ document: document.documentElement.scrollWidth, viewport: document.documentElement.clientWidth }));
    expect(dimensions.document).toBeLessThanOrEqual(dimensions.viewport);
  });
}
