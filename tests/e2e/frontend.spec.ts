import { test, expect } from '@playwright/test';
test('all report screens render without browser errors, and desktop/mobile do not overflow', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const paths = [
    ['/', 'Genel bakış'],
    ['/siparisler', 'Siparişler'],
    ['/filo', 'Araç filosu'],
    ['/rotalar', 'Rota planlama'],
    ['/yeniden-planlama', 'Değişen güne, dengeli bir plan'],
    ['/isler', 'İş takibi'],
    ['/deneyler', 'Deney laboratuvarı'],
    ['/surucu', 'Sürücü ekranı'],
    ['/ayarlar', 'Çalışma alanı ayarları'],
  ];
  for (const [path, heading] of paths) {
    await page.goto(path);
    await expect(page.getByRole('heading', { level: 1, name: heading, exact: true })).toBeVisible();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1))
      .toBeTruthy();
    await page.screenshot({
      path: `work/frontend-qa/desktop-${path.slice(1) || 'operasyon'}.png`,
      fullPage: true,
      animations: 'disabled',
    });
  }
  await page.setViewportSize({ width: 390, height: 844 });
  for (const [path, heading] of paths) {
    await page.goto(path);
    await expect(page.getByRole('heading', { level: 1, name: heading, exact: true })).toBeVisible();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1))
      .toBeTruthy();
    await page.screenshot({
      path: `work/frontend-qa/mobile-${path.slice(1) || 'operasyon'}.png`,
      fullPage: true,
      animations: 'disabled',
    });
  }
  expect(errors).toEqual([]);
});
test('create, persist, search and cancel an order with accessible modal controls', async ({
  page,
}) => {
  await page.goto('/siparisler');
  await page.getByRole('button', { name: 'Yeni sipariş', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  await dialog.getByLabel('Sipariş numarası').fill('SIP-E2E-01');
  await dialog.getByLabel('Müşteri veya işletme').fill('Test Teslimat');
  await dialog
    .getByLabel('Teslimat adresi', { exact: true })
    .fill('Hasanpaşa Mahallesi, Test Sokak 12');
  await dialog.getByLabel('Bölge / ilçe').fill('Kadıköy');
  await dialog.getByLabel('Ağırlık (kg)').fill('12');
  await dialog.getByLabel('Hacim (m³)').fill('0.12');
  await dialog.getByLabel('Enlem', { exact: true }).fill('40.995');
  await dialog.getByLabel('Boylam', { exact: true }).fill('29.043');
  await dialog.getByRole('checkbox').check();
  await dialog.getByRole('button', { name: 'Siparişi ekle', exact: true }).click();
  await expect(dialog).not.toBeVisible();
  await page.getByRole('textbox', { name: 'Siparişlerde ara' }).fill('SIP-E2E-01');
  await expect(page.getByRole('button', { name: 'SIP-E2E-01 Test Teslimat' })).toBeVisible();
  await page.reload();
  await page.getByRole('textbox', { name: 'Siparişlerde ara' }).fill('SIP-E2E-01');
  await expect(page.getByRole('button', { name: 'SIP-E2E-01 Test Teslimat' })).toBeVisible();
  await page.getByRole('button', { name: 'SIP-E2E-01 iptal et', exact: true }).click();
  await page
    .getByRole('dialog')
    .getByRole('button', { name: 'Siparişi iptal et', exact: true })
    .click();
  await expect(page.locator('tbody').getByText('İptal edildi', { exact: true })).toBeVisible();
});
test('CSV previews errors atomically and imports valid rows without silently verifying coordinates', async ({
  page,
}) => {
  await page.goto('/siparisler');
  await page.getByRole('button', { name: 'CSV içe aktar', exact: true }).click();
  const csv =
    'externalId,customer,address,district,lat,lng,weightKg,volumeM3,serviceMinutes,windowStart,windowEnd,date\nSIP-CSV-01,CSV Test,"Test, Sokak 1",Kadıköy,40.995,29.043,12,0.1,5,09:00,17:00,2026-11-28';
  await page
    .getByLabel('CSV dosyası seç')
    .setInputFiles({
      name: 'duplicate.csv',
      mimeType: 'text/csv',
      buffer: Buffer.from(csv + '\n' + csv.split('\n')[1]),
    });
  await expect(page.getByText('1 hatalı satır')).toBeVisible();
  await expect(page.getByRole('button', { name: '1 siparişi aktar' })).toBeDisabled();
  await page
    .getByLabel('CSV dosyası seç')
    .setInputFiles({ name: 'orders.csv', mimeType: 'text/csv', buffer: Buffer.from(csv) });
  await expect(page.getByText('1 geçerli satır')).toBeVisible();
  await page.getByRole('button', { name: '1 siparişi aktar' }).click();
  await page.getByRole('textbox', { name: 'Siparişlerde ara' }).fill('SIP-CSV-01');
  await expect(page.getByText('Konum doğrulaması gerekli')).toBeVisible();
});

test('MapLibre map controls load and the offline schematic remains available', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto('/rotalar');
  await page.getByRole('button', { name: 'Şema ↔', exact: true }).click();
  await expect(page.locator('.maplibregl-canvas')).toBeVisible({ timeout: 15000 });
  await page.getByRole('button', { name: 'Haritayı yakınlaştır', exact: true }).click();
  await page.getByRole('button', { name: 'Depoyu haritada göster', exact: true }).click();
  await page.getByRole('button', { name: 'Harita ↔', exact: true }).click();
  await expect(
    page.getByRole('img', {
      name: 'İstanbul teslimat noktalarının şeması. Çizgiler yol rotası değildir.',
    }),
  ).toBeVisible();
  expect(errors).toEqual([]);
});
test('plan preview completes, survives reload and publishes a draft with a new version', async ({
  page,
}) => {
  await page.goto('/rotalar');
  await page.getByRole('button', { name: 'Plan oluştur', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Plan önizlemesini başlat' }).click();
  await expect(page.getByRole('heading', { name: 'İş takibi', exact: true })).toBeVisible();
  await expect(page.getByText('Plan önizlemesi incelemeye hazır')).toBeVisible({ timeout: 15000 });
  await page.reload();
  await expect(page.getByText('Plan önizlemesi incelemeye hazır')).toBeVisible();
  await page.getByRole('link', { name: 'Planı incele', exact: true }).click();
  await page.getByRole('button', { name: 'Planı yayımla', exact: true }).click();
  await page
    .getByRole('dialog')
    .getByRole('button', { name: 'Planı yayımla', exact: true })
    .click();
  await expect(page.getByRole('button', { name: 'Yayımlanan plan v8' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Taslak', exact: true })).toBeDisabled();
});
test('data changes during a job produce a stale result instead of publishing it', async ({
  page,
}) => {
  await page.goto('/yeniden-planlama');
  await page.getByRole('button', { name: 'Plan önizlemesini başlat' }).click();
  await page.getByRole('link', { name: 'Sürücü ekranı', exact: true }).click();
  await page.getByRole('button', { name: 'Teslim edildi', exact: true }).click();
  await page
    .getByRole('dialog')
    .getByRole('button', { name: 'Teslimatı onayla', exact: true })
    .click();
  await page.getByRole('link', { name: 'İş takibi', exact: true }).click();
  await expect(
    page.getByText('Veri sürümü değişti. Güncel verilerle yeniden başlatın.'),
  ).toBeVisible({ timeout: 15000 });
  await expect(page.getByText('Plan önizlemesi incelemeye hazır')).not.toBeVisible();
});
test('global search works across navigation and modal focus returns on Escape', async ({
  page,
}) => {
  await page.goto('/');
  const trigger = page.getByRole('button', { name: /Hızlı ara/ });
  await trigger.click();
  await page.getByRole('textbox', { name: 'Genel arama' }).fill('Moda');
  await page
    .getByRole('dialog')
    .getByRole('button', { name: /Moda Kitabevi/ })
    .click();
  await expect(page.getByRole('textbox', { name: 'Siparişlerde ara' })).toHaveValue('SIP-2401');
  await page.keyboard.press('Control+k');
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).not.toBeVisible();
});
test('mobile navigation, form validation and empty date state work', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await page.getByRole('button', { name: 'Gezinme menüsünü aç' }).click();
  await page.getByRole('link', { name: 'Araç filosu', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Araç filosu', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Araç ekle', exact: true }).click();
  await page.getByLabel('Plaka', { exact: true }).fill('34 E2E 101');
  await page.getByLabel('Araç modeli').fill('Test Van');
  await page.getByLabel('Sürücü adı').fill('Test Sürücü');
  await page.getByRole('dialog').getByRole('button', { name: 'Aracı ekle', exact: true }).click();
  await expect(page.getByRole('heading', { name: '34 E2E 101', exact: true })).toBeVisible();
  await page.getByLabel('Operasyon tarihi').fill('2027-01-01');
  await page.goto('/siparisler');
  await expect(page.getByRole('heading', { name: 'Sipariş bulunamadı' })).toBeVisible();
});
