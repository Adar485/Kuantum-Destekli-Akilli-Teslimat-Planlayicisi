import { expect, test } from '@playwright/test';
import { mockApi, signIn } from './api-fixture';

test('shows the replan estimate from its snapshot to the final depot return', async ({ page }) => {
  const { state } = await mockApi(page);
  const initialRoute = state.plan.routes[0];
  Object.assign(initialRoute, {
    startAt: '2026-12-12T05:40:00Z',
    endAt: '2026-12-12T07:00:00Z',
    durationMinutes: 80,
  });
  state.draft = {
    ...state.plan,
    version: state.plan.version + 1,
    baseVersion: state.revision,
    routes: [
      {
        ...initialRoute,
        distanceKm: 28.9,
        durationMinutes: 397,
        startAt: '2026-12-12T05:00:00Z',
        endAt: '2026-12-12T11:37:00Z',
        remainingFrom: '2026-12-12T10:46:00Z',
        remainingDurationMinutes: 51,
      },
      {
        ...state.plan.routes[1],
        startAt: '2026-12-12T05:00:00Z',
        endAt: '2026-12-12T07:00:00Z',
        remainingFrom: '2026-12-12T10:46:00Z',
        remainingDurationMinutes: 0,
      },
    ],
  };

  await signIn(page);
  await page.goto('/rotalar');
  await page.getByRole('button', { name: /Yayımlanan plan/ }).click();
  const statistics = page.locator('.route-mini-stats');
  await expect(statistics).toContainText('1 sa 20 dk');
  await expect(statistics).toContainText('Tahmini süre');
  await expect(page.getByText('Planlanan başlangıç · 08:40')).toBeVisible();

  await page.getByRole('button', { name: /^Taslak v/ }).click();
  await expect(statistics).toContainText('28,9 km');
  await expect(statistics).toContainText('51 dk');
  await expect(statistics).toContainText('Kalan süre · 13:46 itibarıyla');
  await expect(page.getByText('Tahmini dönüş · 14:37')).toBeVisible();

  await page.getByLabel('Araç rotası').selectOption(state.plan.routes[1].vehicleId);
  await expect(statistics).toContainText('Tahmin güncel değil');
  await expect(statistics).toContainText('Planlanan dönüş geçti');
});
