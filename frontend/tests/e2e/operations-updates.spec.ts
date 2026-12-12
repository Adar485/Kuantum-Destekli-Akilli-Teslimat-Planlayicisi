import { test, expect } from '@playwright/test';
import { mockApi, signIn } from './api-fixture';

test('order number is exactly 12 digits and province controls district options', async ({
  page,
}) => {
  await mockApi(page);
  await signIn(page);
  await page.goto('/siparisler');
  await page.getByRole('button', { name: 'Yeni sipariş', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Yeni sipariş', exact: true });
  const number = dialog.getByLabel('Sipariş numarası', { exact: true });
  await number.fill('12345678901');
  expect(await number.evaluate((input) => (input as HTMLInputElement).checkValidity())).toBe(false);
  await number.fill('12345678901A');
  await expect(number).toHaveValue('12345678901');
  await number.fill('');
  await number.pressSequentially('a1B2-3.4 5ç6');
  await expect(number).toHaveValue('123456');
  await number.fill('12A34-56.78!?');
  await expect(number).toHaveValue('12345678');
  expect(await number.evaluate((input) => (input as HTMLInputElement).checkValidity())).toBe(false);
  await number.fill('');
  await number.evaluate((input: HTMLInputElement) => {
    const data = new DataTransfer();
    data.setData('text/plain', 'AB000123456789!?');
    input.dispatchEvent(
      new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }),
    );
  });
  await expect(number).toHaveValue('000123456789');
  await number.fill('000123456789');
  expect(await number.evaluate((input) => (input as HTMLInputElement).checkValidity())).toBe(true);
  const city = dialog.getByLabel('İl', { exact: true });
  const district = dialog.getByLabel('İlçe', { exact: true });
  await expect(district).toBeDisabled();
  await city.selectOption('İstanbul');
  await district.selectOption('Kadıköy');
  await city.selectOption('Elazığ');
  await expect(district).toHaveValue('');
  await expect(district.getByRole('option', { name: 'Kadıköy', exact: true })).toHaveCount(0);
  await district.selectOption('Merkez');
});

test('cancelled order disappears from the order list after reload', async ({ page }) => {
  const server = await mockApi(page);
  const order = server.state.orders.find((o) => o.status === 'pending')!;
  await signIn(page);
  await page.goto('/siparisler');
  await page.getByRole('button', { name: /^Plan bekliyor/ }).click();
  await page.getByRole('button', { name: `${order.externalId} iptal et`, exact: true }).click();
  await page
    .getByRole('dialog')
    .getByRole('button', { name: 'Siparişi iptal et', exact: true })
    .click();
  await expect(page.getByText(order.externalId, { exact: true })).toHaveCount(0);
  await page.reload();
  await expect(page.getByText(order.externalId, { exact: true })).toHaveCount(0);
  expect(
    server.calls.some((c) => c.method === 'DELETE' && c.path === '/orders/' + order.id),
  ).toBeTruthy();
});

test('vehicle deletion and completed job deletion persist via API', async ({ page }) => {
  const server = await mockApi(page);
  server.state.runs.push({
    id: 'old-test-run',
    status: 'COMPLETED',
    mode: 'classical',
    baseVersion: server.state.plan.version,
    createdAt: new Date().toISOString(),
    config: {
      mode: 'classical',
      changeBudget: 2,
      seconds: 30,
      qubits: 8,
      shots: 1024,
      p: 1,
      date: server.state.orders[0].date,
    },
    events: [],
    diagnostics: [],
    elapsedSeconds: 1,
  });
  await signIn(page);
  await page.goto('/filo');
  const vehicle = server.state.vehicles[0];
  await page
    .locator('.vehicle-card')
    .filter({ hasText: vehicle.plate })
    .getByRole('button', { name: 'Aracı sil', exact: true })
    .click();
  await page.getByRole('dialog').getByRole('button', { name: 'Aracı sil', exact: true }).click();
  await expect(page.locator('.vehicle-card').filter({ hasText: vehicle.plate })).toHaveCount(0);
  await page.reload();
  await expect(page.locator('.vehicle-card').filter({ hasText: vehicle.plate })).toHaveCount(0);
  await page.goto('/isler');
  const run = server.state.runs[0];
  await page.getByRole('button', { name: 'İşi sil', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'İşi sil', exact: true }).click();
  await expect(page.getByText(run.id, { exact: true })).toHaveCount(0);
  expect(
    server.calls.some((c) => c.method === 'DELETE' && c.path === '/runs/' + run.id),
  ).toBeTruthy();
});

test('profile password confirmation and settings cleanup', async ({ page }) => {
  const server = await mockApi(page);
  await signIn(page);
  await page.goto('/profil');
  await page.getByLabel('Mevcut şifre', { exact: true }).fill('Old-password-123456');
  await page.getByLabel('Yeni şifre', { exact: true }).fill('New-password-123456');
  await page.getByLabel('Yeni şifre tekrar', { exact: true }).fill('Other-password-123456');
  await page.getByRole('button', { name: 'Şifremi değiştir', exact: true }).click();
  await expect(page.getByText('Yeni şifreler eşleşmiyor.', { exact: true })).toBeVisible();
  expect(server.calls.filter((c) => c.path === '/auth/change-password')).toHaveLength(0);
  await page.getByLabel('Yeni şifre tekrar', { exact: true }).fill('New-password-123456');
  await page.getByRole('button', { name: 'Şifremi değiştir', exact: true }).click();
  await expect(
    page.getByText('Şifreniz değiştirildi. Diğer oturumlarınız kapatıldı.', { exact: true }),
  ).toBeVisible();
  await page.goto('/ayarlar');
  await expect(page.getByRole('heading', { name: 'Veri bağlantısı', exact: true })).toHaveCount(0);
});

test('overview map uses actual depot and order coordinates without the Istanbul schematic', async ({
  page,
}) => {
  const server = await mockApi(page);
  server.state.settings.depotName = 'Elazığ Dağıtım Merkezi';
  server.state.settings.depotLat = 38.67;
  server.state.settings.depotLng = 39.17;
  server.state.orders.forEach((o, i) => {
    o.lat = 38.67 + i * 0.001;
    o.lng = 39.17 + i * 0.001;
  });
  await signIn(page);
  await expect(
    page.getByRole('region', { name: 'Depo ve teslimat noktaları haritası' }),
  ).toBeVisible();
  await expect(page.locator('.map-marker').first()).toBeVisible();
  await expect(page.locator('.schematic-map')).toHaveCount(0);
  await expect(page.locator('.map-location')).toHaveText('Elazığ Dağıtım Merkezi');
  const sources = server.calls.filter((c) => c.path.startsWith('/locations/tiles/'));
  expect(sources.length).toBeGreaterThan(0);
});
