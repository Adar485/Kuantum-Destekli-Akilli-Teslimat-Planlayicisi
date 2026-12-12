import { test, expect, type Page } from '@playwright/test';
import { mockApi, signIn } from './api-fixture';
test.setTimeout(90000);

async function openPicker(page: Page, label: string) {
  await page.getByRole('button', { name: label, exact: true }).click();
  const picker = page.getByRole('dialog', { name: 'Haritadan konum seç', exact: true });
  try {
    await expect(picker.getByRole('button', { name: 'Haritanın merkezini seç' })).toBeEnabled({
      timeout: 20000,
    });
  } catch (error) {
    console.log('Picker status:', await picker.innerText());
    await page.screenshot({ path: 'work/frontend-qa/location-failure.png', fullPage: false });
    throw error;
  }
  return picker;
}

test('order map click and marker drag persist coordinates without coordinate fields', async ({
  page,
}) => {
  const server = await mockApi(page);
  await signIn(page);
  await page.goto('/siparisler');
  await page.getByRole('button', { name: 'Yeni sipariş', exact: true }).click();
  const order = page.getByRole('dialog', { name: 'Yeni sipariş', exact: true });
  await order.getByLabel('Sipariş numarası').fill('987654321012');
  await order.getByLabel('Müşteri veya işletme').fill('Harita alıcısı');
  await order
    .getByRole('textbox', { name: 'Teslimat adresi', exact: true })
    .fill('Bağdat Caddesi, bina 10, kat 2');
  await order.getByLabel('İl', { exact: true }).selectOption('İstanbul');
  await order.getByLabel('İlçe', { exact: true }).selectOption('Kadıköy');
  await order.getByLabel('Ağırlık (kg)').fill('12');
  await order.getByLabel('Hacim (m³)').fill('0.2');
  await expect(order.getByLabel('Enlem', { exact: true })).toHaveCount(0);
  await order.getByRole('button', { name: 'Siparişi ekle', exact: true }).click();
  await expect(order.getByRole('alert')).toContainText('haritadan seçip onaylayın');
  let picker = await openPicker(page, 'Alıcı adresini haritadan seç');
  await page.keyboard.press('Escape');
  await expect(picker).not.toBeVisible();
  await expect(order).toBeVisible();
  await expect(order.getByLabel('Sipariş numarası')).toHaveValue('987654321012');
  picker = await openPicker(page, 'Alıcı adresini haritadan seç');
  await picker.getByRole('button', { name: 'Adresi ara', exact: true }).click();
  await picker
    .getByRole('button', { name: 'Seçilen sokak, Kadıköy, İstanbul', exact: true })
    .click();
  const canvas = picker.locator('canvas');
  await canvas.click({ position: { x: 220, y: 150 } });
  const pin = picker.locator('.maplibregl-marker');
  await expect(pin).toBeVisible();
  const box = await pin.boundingBox();
  expect(box).toBeTruthy();
  await page.mouse.move(box!.x + box!.width / 2, box!.y + box!.height / 2);
  await page.mouse.down();
  await page.mouse.move(box!.x + 65, box!.y + 30, { steps: 8 });
  await page.mouse.up();
  await page.screenshot({ path: 'work/frontend-qa/location-order-desktop.png', fullPage: true });
  await picker.getByRole('button', { name: 'Bu konumu kullan' }).click();
  await expect(order.getByRole('textbox', { name: 'Teslimat adresi', exact: true })).toHaveValue(
    'Bağdat Caddesi, bina 10, kat 2',
  );
  await order.getByRole('button', { name: 'Siparişi ekle', exact: true }).click();
  await expect(order).not.toBeVisible();
  const saved = server.calls.find((c) => c.path === '/orders' && c.method === 'POST')!.body;
  expect(saved.locationVerified).toBe(true);
  expect(typeof saved.lat).toBe('number');
  expect(typeof saved.lng).toBe('number');
  expect(saved.lat).not.toBe(40.99);
  expect(saved.address).toBe('Bağdat Caddesi, bina 10, kat 2');
  await page.reload();
  await expect(page.getByText('987654321012', { exact: true })).toBeVisible();
});

test('depot search selection saves and editing address requires a new map confirmation', async ({
  page,
}) => {
  const server = await mockApi(page);
  await signIn(page);
  await page.goto('/ayarlar');
  await expect(page.getByLabel('Depo enlemi')).toHaveCount(0);
  await expect(page.getByLabel('Depo boylamı')).toHaveCount(0);
  const address = 'Yeni dağıtım deposu, giriş B';
  await page.getByLabel('Depo adresi').fill(address);
  await page.getByRole('button', { name: 'Ayarları kaydet', exact: true }).click();
  await expect(page.locator('.error-note')).toContainText(
    'Depo noktasını haritadan seçip onaylayın',
  );
  const picker = await openPicker(page, 'Depoyu haritadan seç');
  await picker.getByRole('button', { name: 'Adresi ara', exact: true }).click();
  await picker
    .getByRole('button', { name: 'Seçilen sokak, Kadıköy, İstanbul', exact: true })
    .click();
  await picker.getByRole('button', { name: 'Bu konumu kullan' }).click();
  await page.getByRole('button', { name: 'Ayarları kaydet', exact: true }).click();
  await expect
    .poll(() => server.calls.filter((c) => c.path === '/settings' && c.method === 'PATCH').length)
    .toBe(1);
  const saved = server.calls.find((c) => c.path === '/settings' && c.method === 'PATCH')!.body;
  expect(saved.depotLat).toBe(40.99);
  expect(saved.depotLng).toBe(29.04);
  expect(saved.depotAddress).toBe(address);
  await page.reload();
  await expect(page.getByLabel('Depo adresi')).toHaveValue(address);
  await expect(page.getByText('Harita konumu seçildi', { exact: true })).toBeVisible();
});

test('mobile picker permits manual selection when geocoding is unavailable', async ({ page }) => {
  await mockApi(page);
  await page.route('**/api/v1/locations/search?**', (route) =>
    route.fulfill({
      status: 503,
      contentType: 'application/json',
      body: JSON.stringify({ detail: 'Adres arama servisi şu anda kullanılamıyor.' }),
    }),
  );
  await page.route('**/api/v1/locations/reverse?**', (route) =>
    route.fulfill({
      status: 503,
      contentType: 'application/json',
      body: JSON.stringify({ detail: 'Adres arama servisi şu anda kullanılamıyor.' }),
    }),
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page);
  await page.goto('/ayarlar');
  const picker = await openPicker(page, 'Depoyu haritadan seç');
  await picker.getByRole('button', { name: 'Adresi ara', exact: true }).click();
  await expect(picker.getByRole('alert')).toContainText('kullanılamıyor');
  await picker.getByRole('button', { name: 'Haritanın merkezini seç' }).click();
  await expect(picker.getByRole('button', { name: 'Bu konumu kullan' })).toBeEnabled();
  await picker.getByRole('button', { name: 'Bu konumu kullan' }).scrollIntoViewIfNeeded();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
  ).toBeTruthy();
  await page.screenshot({ path: 'work/frontend-qa/location-depot-mobile.png', fullPage: true });
  await picker.getByRole('button', { name: 'Bu konumu kullan' }).click();
  await expect(page.getByText('Harita konumu seçildi', { exact: true })).toBeVisible();
});
