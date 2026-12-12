import { test, expect } from '@playwright/test';
import { mockApi, signIn } from './api-fixture';

test('published plan loads road geometry without changing stop order', async ({ page }) => {
  const server = await mockApi(page);
  server.state.plan.source = 'api';
  const before = JSON.stringify(server.state.plan.routes.map((r) => r.stops));
  await signIn(page);
  await expect(page.locator('.map-disclaimer')).toContainText('Yolları izleyen rota');
  expect(server.calls.some((c) => c.path.endsWith('/road-geometry'))).toBeTruthy();
  expect(JSON.stringify(server.state.plan.routes.map((r) => r.stops))).toBe(before);
  await expect(page.locator('.map-disclaimer')).not.toContainText('Kesikli');
  await page.goto('/rotalar');
  await expect(page.locator('.map-disclaimer')).toContainText('Yolları izleyen rota');
});

test('road provider failure shows retry and recovers without straight-line fallback', async ({
  page,
}) => {
  const server = await mockApi(page);
  server.state.plan.source = 'api';
  let failing = true;
  await page.route('**/plan-versions/*/road-geometry?*', (route) =>
    failing
      ? route.fulfill({
          status: 503,
          contentType: 'application/json',
          body: JSON.stringify({ detail: 'Yol servisi kullanılamıyor.' }),
        })
      : route.fallback(),
  );
  await signIn(page);
  await expect(page.locator('.map-disclaimer')).toContainText('Yol rotası alınamadı.');
  await expect(page.locator('.map-marker').first()).toBeVisible();
  failing = false;
  await page.getByRole('button', { name: 'Yeniden dene', exact: true }).click();
  await expect(page.locator('.map-disclaimer')).toContainText('Yolları izleyen rota');
});

test('multi-leg road geometry reports approximate planning metrics honestly', async ({ page }) => {
  const server = await mockApi(page);
  server.state.plan.source = 'api';
  await page.route('**/plan-versions/*/road-geometry?*', (route) => {
    const id = new URL(route.request().url()).searchParams.get('vehicle_id');
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        plan_version: server.state.plan.version,
        matrix_provider: 'FALLBACK_POSTGIS',
        routes: [
          {
            route_id: 'multi-leg-road',
            vehicle_id: id,
            wave_no: 1,
            provider: 'GEOAPIFY',
            error: null,
            geometry: {
              type: 'MultiLineString',
              coordinates: [
                [
                  [29.03, 40.99],
                  [29.035, 40.99],
                  [29.04, 40.995],
                ],
                [
                  [29.04, 40.995],
                  [29.04, 40.99],
                  [29.03, 40.99],
                ],
              ],
            },
          },
        ],
      }),
    });
  });
  await signIn(page);
  await expect(page.locator('.map-disclaimer')).toContainText('Yolları izleyen rota');
  await expect(page.locator('.road-matrix-note')).toContainText('yaklaşık verilere');
});

test('each order road has a distinct color matching its marker and survives navigation', async ({
  page,
}) => {
  const server = await mockApi(page);
  server.state.plan.source = 'api';
  server.state.plan.routes = server.state.plan.routes.slice(0, 1);
  await signIn(page);
  await expect(page.locator('.map-disclaimer')).toContainText('Yolları izleyen rota');
  const summary = page.locator('.map-order-colors summary');
  await expect(page.locator('.order-road-legend').first()).not.toBeVisible();
  await summary.click();
  await expect(page.locator('.order-road-legend').first()).toBeVisible();
  const legend = page.locator('.order-road-legend');
  const items = await legend.evaluateAll((elements) =>
    elements.map((e) => ({
      id: (e as HTMLElement).dataset.orderId!,
      color: (e as HTMLElement).dataset.routeColor!,
    })),
  );
  expect(items.length).toBeGreaterThan(1);
  expect(new Set(items.map((item) => item.color)).size).toBe(items.length);
  for (const item of items) {
    await expect(page.locator(`.map-marker[data-order-id="${item.id}"]`)).toHaveAttribute(
      'data-route-color',
      item.color,
    );
  }
  await summary.click();
  await expect(page.locator('.order-road-legend').first()).not.toBeVisible();
  await page.screenshot({ path: test.info().outputPath('order-road-colors.png'), fullPage: true });
  await page.goto('/rotalar');
  await expect(page.locator('.map-disclaimer')).toContainText('Yolları izleyen rota');
  for (const item of items) {
    const visible = page.locator(`.order-road-legend[data-order-id="${item.id}"]`);
    if (await visible.count())
      await expect(visible).toHaveAttribute('data-route-color', item.color);
  }
});

test('fleet markers and legend keep their vehicle colors when filtering routes', async ({
  page,
}) => {
  const server = await mockApi(page);
  server.state.plan.source = 'api';
  await signIn(page);
  await page.goto('/rotalar');
  await expect(page.locator('.map-disclaimer')).toContainText('Yolları izleyen rota');
  await page.locator('.map-order-colors summary').click();
  const legend = page.locator('.vehicle-road-legend');
  const colors = await legend.evaluateAll((entries) =>
    entries.map((entry) => (entry as HTMLElement).dataset.routeColor!),
  );
  expect(colors).toHaveLength(server.state.plan.routes.length);
  expect(new Set(colors).size).toBe(colors.length);
  for (const route of server.state.plan.routes) {
    const entry = page.locator(`.vehicle-road-legend[data-vehicle-id="${route.vehicleId}"]`);
    const color = await entry.getAttribute('data-route-color');
    for (const stop of route.stops) {
      await expect(page.locator(`.map-marker[data-order-id="${stop.orderId}"]`)).toHaveAttribute(
        'data-route-color',
        color!,
      );
    }
  }
  const selected = server.state.plan.routes[1];
  const color = await legend.nth(1).getAttribute('data-route-color');
  await page.locator('#route-vehicle').selectOption(selected.vehicleId);
  await expect(legend).toHaveCount(1);
  await expect(legend).toHaveAttribute('data-vehicle-id', selected.vehicleId);
  await expect(legend).toHaveAttribute('data-route-color', color!);
  await expect(page.locator('.map-marker')).toHaveCount(selected.stops.length);
  await expect(page.locator('.map-marker').first()).toHaveAttribute('data-route-color', color!);
  await page.getByRole('button', { name: 'Tüm rotaları göster' }).click();
  await expect(legend).toHaveCount(colors.length);
  await expect(legend.nth(1)).toHaveAttribute('data-route-color', color!);
});

test('a single active vehicle keeps its fleet color when the plan selected more vehicles', async ({
  page,
}) => {
  const server = await mockApi(page);
  server.state.plan.source = 'api';
  const selected = server.state.plan.routes[1];
  server.state.plan.routes = [{ ...selected, vehicleColorIndex: 1 }];
  await signIn(page);
  await expect(page.locator('.map-disclaimer')).toContainText('Yolları izleyen rota');
  await page.locator('.map-order-colors summary').click();
  const legend = page.locator('.vehicle-road-legend');
  await expect(legend).toHaveCount(1);
  await expect(legend).toHaveAttribute('data-vehicle-id', selected.vehicleId);
  await expect(legend).toHaveAttribute('data-route-color', '#b4482c');
  for (const stop of selected.stops) {
    await expect(page.locator(`.map-marker[data-order-id="${stop.orderId}"]`)).toHaveAttribute(
      'data-route-color',
      '#b4482c',
    );
  }
});

test('server order colors remain authoritative in single-vehicle mode', async ({ page }) => {
  const server = await mockApi(page);
  server.state.plan.source = 'api';
  server.state.plan.routes = server.state.plan.routes.slice(0, 1);
  const ids = server.state.plan.routes[0].stops.slice(0, 2).map((stop) => stop.orderId);
  await page.route('**/plan-versions/*/road-geometry?*', async (route) => {
    const vehicle = new URL(route.request().url()).searchParams.get('vehicle_id');
    const coordinates = [
      [29.03, 40.99],
      [29.035, 40.995],
    ];
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        plan_version: server.state.plan.version,
        matrix_provider: 'OSRM',
        routes: [
          {
            route_id: 'scoped-color',
            vehicle_id: vehicle,
            wave_no: 1,
            provider: 'OSRM',
            error: null,
            geometry: { type: 'LineString', coordinates },
            legs: ids.map((id, index) => ({
              from_sequence: index,
              to_sequence: index + 1,
              order_id: id,
              color_index: index ? 15 : 7,
              stop_type: 'DELIVERY',
              geometry: { type: 'LineString', coordinates },
            })),
          },
        ],
      }),
    });
  });
  await signIn(page);
  await expect(page.locator('.map-disclaimer')).toContainText('Yolları izleyen rota');
  await page.locator('.map-order-colors summary').click();
  for (const id of ids) {
    const legend = page.locator(`.order-road-legend[data-order-id="${id}"]`);
    const color = await legend.getAttribute('data-route-color');
    await expect(page.locator(`.map-marker[data-order-id="${id}"]`)).toHaveAttribute(
      'data-route-color',
      color!,
    );
  }
  await expect(page.locator(`.order-road-legend[data-order-id="${ids[0]}"]`)).toHaveAttribute(
    'data-route-color',
    '#ad3d43',
  );
  await expect(page.locator(`.order-road-legend[data-order-id="${ids[1]}"]`)).toHaveAttribute(
    'data-route-color',
    /^hsl\(/,
  );
});
