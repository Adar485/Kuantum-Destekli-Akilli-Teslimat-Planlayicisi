import { test, expect } from '@playwright/test';
import { mockApi, signIn } from './api-fixture';
test('all operational screens render with cohesive desktop and mobile layouts', async ({
  page,
}) => {
  await mockApi(page);
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await signIn(page);
  const paths = [
    '',
    'siparisler',
    'filo',
    'rotalar',
    'yeniden-planlama',
    'isler',
    'deneyler',
    'surucu',
    'ayarlar',
    'kullanicilar',
    'profil',
  ];
  for (const [width, height] of [
    [1440, 1000],
    [390, 844],
  ]) {
    await page.setViewportSize({ width, height });
    for (const path of paths) {
      await page.goto('/' + path);
      await expect(page.locator('main h1')).toBeVisible();
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
      ).toBeTruthy();
      await expect(page.getByText('Yerel demo', { exact: true })).toHaveCount(0);
      await page.screenshot({
        animations: 'disabled',
        path: 'work/frontend-qa/workspace-' + (path || 'operasyon') + '-' + width + '.png',
        fullPage: true,
      });
    }
  }
  expect(errors).toEqual([]);
});
test('empty server state never loads sample vehicles, customers or plans', async ({ page }) => {
  await mockApi(page, { empty: true });
  await signIn(page);
  await page.goto('/siparisler');
  await expect(page.getByText('Moda Kitabevi', { exact: true })).toHaveCount(0);
  await expect(page.locator('tbody tr')).toHaveCount(0);
  await page.goto('/filo');
  await expect(page.getByText('34 QD 101', { exact: true })).toHaveCount(0);
});
test('order form keeps the translucent warm glass theme and persists through the API', async ({
  page,
}) => {
  const server = await mockApi(page);
  await signIn(page);
  await page.goto('/siparisler');
  await page.getByRole('button', { name: 'Yeni sipariş', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  const background = await dialog.evaluate((el) => getComputedStyle(el).backgroundColor);
  expect(background).toBe('rgba(247, 245, 240, 0.65)');
  await page.screenshot({
    animations: 'disabled',
    path: 'work/frontend-qa/straw-modal.png',
    fullPage: true,
  });
  await dialog.getByLabel('Sipariş numarası').fill('123456789012');
  await dialog.getByLabel('Müşteri veya işletme').fill('API Müşteri');
  await dialog.getByLabel('Teslimat adresi', { exact: true }).fill('Yeni teslimat adresi 10');
  await dialog.getByLabel('İl', { exact: true }).selectOption('İstanbul');
  await dialog.getByLabel('İlçe', { exact: true }).selectOption('Kadıköy');
  await dialog.getByLabel('Ağırlık (kg)').fill('12');
  await dialog.getByLabel('Hacim (m³)').fill('0.2');
  await dialog.getByRole('button', { name: 'Alıcı adresini haritadan seç' }).click();
  const picker = page.getByRole('dialog', { name: 'Haritadan konum seç', exact: true });
  await picker.getByRole('button', { name: 'Adresi ara', exact: true }).click();
  await picker
    .getByRole('button', { name: 'Seçilen sokak, Kadıköy, İstanbul', exact: true })
    .click();
  await expect(picker.getByRole('button', { name: 'Bu konumu kullan' })).toBeEnabled();
  await picker.getByRole('button', { name: 'Bu konumu kullan' }).click();
  await dialog.getByRole('button', { name: 'Siparişi ekle', exact: true }).click();
  await expect(dialog).not.toBeVisible();
  expect(
    server.calls.some(
      (c) => c.path === '/orders' && c.method === 'POST' && c.body.externalId === '123456789012',
    ),
  ).toBeTruthy();
  await page.reload();
  await expect(page.getByText('123456789012', { exact: true })).toBeVisible();
});
test('driver receives only the assigned route and reports departure, delay and delivery to API', async ({
  page,
}) => {
  const server = await mockApi(page, { role: 'driver' });
  await signIn(page);
  await expect(page.getByText('34 QD 102', { exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Yola çıktım', exact: true }).click();
  await expect(page.getByText('Yola çıkış bildirildi', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Gecikme bildir', exact: true }).click();
  await page.getByRole('dialog').getByLabel('Tahmini gecikme (dakika)').fill('20');
  await page.getByRole('dialog').getByRole('button', { name: 'Bildirimi kaydet' }).click();
  await expect(page.getByRole('dialog')).not.toBeVisible();
  await page.getByRole('button', { name: 'Teslim edildi', exact: true }).click();
  await page
    .getByRole('dialog')
    .getByRole('button', { name: 'Teslimatı onayla', exact: true })
    .click();
  await expect.poll(() => server.calls.filter((c) => c.path === '/events').length).toBe(3);
  expect(server.calls.filter((c) => c.body.type === 'VEHICLE_DELAYED')[0].body.vehicle_id).toBe(
    'v1',
  );
});
