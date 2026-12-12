import { test, expect } from '@playwright/test';
import { mockApi, signIn } from './api-fixture';
import type { PlanningRun } from '../../src/lib/types';

for (const mode of ['qaoa_statevector', 'qaoa_noisy_simulator'] as const) {
  test(`first plan submits ${mode} without a classical base`, async ({ page }) => {
    const server = await mockApi(page);
    const template: PlanningRun = {
      id: 'initial-run',
      status: 'COMPLETED',
      mode,
      baseVersion: 0,
      createdAt: new Date().toISOString(),
      events: [],
      diagnostics: [],
      elapsedSeconds: 1,
      config: {
        mode,
        changeBudget: 0,
        seconds: 60,
        qubits: 16,
        shots: 45056,
        p: 2,
        date: server.state.orders[0].date,
      },
    };
    server.state.plan = { ...server.state.plan, version: 0, routes: [] };
    server.state.draft = null;
    server.state.runs = [];
    server.state.orders = server.state.orders
      .slice(0, 2)
      .map((o, i) => ({ ...o, status: 'pending', locationVerified: i === 0 }));
    await page.route('**/api/v1/planning-runs', async (route) => {
      if (route.request().method() !== 'POST') return route.fallback();
      const body = route.request().postDataJSON();
      expect(body.base_plan_version).toBe(0);
      expect(body.solver_mode).toBe(mode);
      expect(body.qaoa.warm_start).toBe(false);
      expect(body.vehicle_ids).toEqual([server.state.vehicles[1].id]);
      expect(body.order_ids).toEqual([server.state.orders[0].id]);
      const run = {
        ...template,
        id: `first-${mode}`,
        status: 'COMPLETED',
        result: undefined,
        config: { ...template.config, purpose: 'planning', mode },
        diagnostics: ['NO_FEASIBLE_SELECTION'],
        metrics: { logical_qubits: 4 },
      };
      server.state.runs = [run as typeof template];
      await route.fulfill({
        status: 202,
        contentType: 'application/json',
        body: JSON.stringify(run),
      });
    });
    await signIn(page);
    await page.goto('/rotalar');
    await page.getByRole('button', { name: 'Plan oluştur', exact: true }).first().click();
    const dialog = page.getByRole('dialog');
    const start = dialog.getByRole('button', { name: 'Planlamayı başlat' });
    await expect(start).toBeDisabled();
    const vehicles = dialog.getByRole('group', { name: 'Araç seçimi' });
    const orders = dialog.getByRole('group', { name: 'Sipariş seçimi' });
    await vehicles.getByLabel(server.state.vehicles[1].plate, { exact: false }).check();
    await expect(start).toBeDisabled();
    await expect(
      orders.getByLabel(server.state.orders[1].customer, { exact: false }),
    ).toBeDisabled();
    await orders.getByLabel(server.state.orders[0].customer, { exact: false }).check();
    await expect(dialog.locator('input[value="qpu"]')).toBeDisabled();
    await dialog.locator(`input[value="${mode}"]`).check();
    await expect(dialog).toContainText('klasik başlangıç planı gerekmez');
    await expect(dialog.getByLabel('Plan değişikliği bütçesi')).toHaveCount(0);
    await dialog.getByRole('button', { name: 'Planlamayı başlat' }).click();
    await expect(page).toHaveURL(/\/isler/);
    await expect(page.getByRole('heading', { name: 'İş takibi' })).toBeVisible();
    await expect(page.getByText('Plan önizlemesi incelemeye hazır')).toHaveCount(0);
    await expect(
      page.getByText('Çalıştırma tamamlandı; yeni bir plan taslağı oluşturulmadı.'),
    ).toBeVisible();
  });
}

test('replanning retains the change budget control', async ({ page }) => {
  const server = await mockApi(page);
  server.state.plan.routes[1].stops.forEach((stop) => { stop.locked = false; });
  await signIn(page);
  await page.goto('/rotalar');
  await page.getByRole('button', { name: 'Plan oluştur', exact: true }).first().click();
  await expect(page.getByRole('dialog').getByLabel('Plan değişikliği bütçesi')).toBeVisible();
  const dialog = page.getByRole('dialog');
  const vehicles = dialog.getByRole('group', { name: 'Araç seçimi' });
  const retained = vehicles.getByLabel(server.state.vehicles[0].plate, { exact: false });
  await expect(retained).toBeChecked();
  await expect(retained).toBeDisabled();
  const optionalVehicle = vehicles.getByLabel(server.state.vehicles[1].plate, { exact: false });
  await expect(optionalVehicle).toBeEnabled();
  await optionalVehicle.check();
  await optionalVehicle.uncheck();
  const unlockedOrder = server.state.orders.find((o) =>
    o.status === 'planned' && server.state.plan.routes.some((r) =>
      r.stops.some((s) => s.orderId === o.id && !s.locked)))!;
  const unlocked = dialog.getByRole('group', { name: 'Sipariş seçimi' }).getByLabel(unlockedOrder.customer, { exact: false });
  await expect(unlocked).toBeEnabled();
  await unlocked.check();
  await unlocked.uncheck();
  const orders = dialog.getByRole('group', { name: 'Sipariş seçimi' });
  const pending = server.state.orders.find((o) => o.status === 'pending')!;
  await expect(orders.getByLabel(pending.customer, { exact: false })).not.toBeChecked();
  await orders.getByRole('button', { name: 'Tümünü seç' }).click();
  await expect(orders.getByLabel(pending.customer, { exact: false })).toBeChecked();
  await orders.getByRole('button', { name: 'Seçimi temizle' }).click();
  await expect(orders.getByLabel(pending.customer, { exact: false })).not.toBeChecked();
});

test('partitioned QAOA reports aggregate resources and a genuine plan preview', async ({
  page,
}) => {
  const server = await mockApi(page);
  server.state.runs = [
    {
      id: 'partitioned-quantum',
      status: 'COMPLETED',
      mode: 'qaoa_statevector',
      baseVersion: server.state.revision,
      createdAt: new Date().toISOString(),
      events: [],
      diagnostics: [],
      elapsedSeconds: 30,
      config: {
        mode: 'qaoa_statevector',
        changeBudget: 0,
        seconds: 60,
        qubits: 16,
        shots: 45056,
        p: 1,
        date: server.state.orders[0].date,
      },
      result: { ...server.state.plan, version: server.state.plan.version + 1 },
      metrics: {
        formulation: 'DECOMPOSED_DIRECT_QAOA',
        partition_count: 3,
        max_logical_qubits: 9,
        total_shots: 12288,
        completed_partitions: 3,
      },
    },
  ];
  await signIn(page);
  await page.goto('/isler');
  await expect(page.getByLabel('Kuantum hesaplama özeti')).toContainText('12.288');
  await expect(page.getByLabel('Kuantum hesaplama özeti')).toContainText(
    'küresel optimum garantisi yok',
  );
  await expect(page.getByText('Plan önizlemesi incelemeye hazır')).toBeVisible();
});
