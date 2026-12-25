import { test, expect } from '@playwright/test';
import { mockApi, signIn } from './api-fixture';
test('public account screens have real forms and no prepared identities on desktop and mobile', async ({
  page,
}) => {
  await mockApi(page);
  await page.goto('/siparisler');
  await expect(page.getByRole('heading', { name: 'Operasyon paneline giriş yapın' })).toBeVisible();
  await expect(page.getByRole('radio')).toHaveCount(0);
  await expect(page.getByText('Yerel demo')).toHaveCount(0);
  for (const [path, heading] of [
    ['giris', 'Operasyon paneline giriş yapın'],
    ['kaydol', 'Hesabınızı oluşturun'],
    ['sifremi-unuttum', 'Şifreni mi unuttun?'],
    ['sifre-sifirla?token=test-link', 'Yeni şifre belirleyin'],
  ]) {
    for (const [width, height] of [
      [1440, 1000],
      [390, 844],
    ]) {
      await page.setViewportSize({ width, height });
      await page.goto('/' + path);
      await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible();
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
      ).toBeTruthy();
      await page.screenshot({
        animations: 'disabled',
        path: 'work/frontend-qa/account-' + path.split('?')[0] + '-' + width + '.png',
        fullPage: true,
      });
    }
  }
});
test('email login uses CSRF, preserves server identity and keeps credentials out of storage', async ({
  page,
}) => {
  const server = await mockApi(page, { role: 'driver' });
  await signIn(page);
  const login = server.calls.find((c) => c.path === '/auth/login')!;
  expect(login.body).toEqual({ email: 'test@isletme.test', password: 'Testing-Password-2026' });
  expect(login.csrf).toBe('test-csrf-token');
  await expect(page.getByRole('link', { name: 'Kullanıcılar ve roller', exact: true })).toHaveCount(
    0,
  );
  await page.goto('/kullanicilar');
  await expect(page.getByRole('heading', { name: 'Bu ekran için yetkiniz yok' })).toBeVisible();
  expect(
    await page.evaluate(
      () => Object.keys(localStorage).length + Object.keys(sessionStorage).length,
    ),
  ).toBe(0);
});
test('invalid credentials remain on login with a useful error', async ({ page }) => {
  await mockApi(page, { loginFails: true });
  await page.goto('/giris');
  await page.getByLabel('E-posta adresi').fill('wrong@isletme.test');
  await page.getByLabel('Şifre', { exact: true }).fill('Wrong-Password-2026');
  await page.getByRole('button', { name: 'Giriş yap', exact: true }).click();
  await expect(page.locator('main').getByRole('alert')).toContainText('E-posta veya şifre hatalı.');
  await expect(page.getByRole('heading', { name: 'Operasyon paneline giriş yapın' })).toBeVisible();
  await expect(page.getByText('Oturumunuzun süresi doldu.', { exact: true })).toHaveCount(0);
});
test('signup selects a requested role, checks confirmation and never grants an admin session', async ({
  page,
}) => {
  const server = await mockApi(page);
  await page.goto('/giris');
  await page.getByRole('link', { name: 'Kaydol', exact: true }).click();
  const role = page.getByLabel('Hesap rolü');
  await expect(role.locator('option')).toHaveCount(3);
  await expect(role.locator('option[value="planner"], option[value="researcher"]')).toHaveCount(0);
  await page.getByLabel('Ad soyad').fill('Yeni Kullanıcı');
  await page.getByLabel('E-posta adresi').fill('yeni@isletme.test');
  await role.selectOption('admin');
  await page.getByLabel('Şifre', { exact: true }).fill('Strong-Password-2026');
  await page.getByLabel('Şifre tekrar', { exact: true }).fill('Different-Password-2026');
  await page.getByRole('button', { name: 'Kaydol', exact: true }).click();
  await expect(page.locator('main').getByRole('alert')).toContainText('Şifreler eşleşmiyor.');
  expect(server.calls.filter((c) => c.path === '/auth/register')).toHaveLength(0);
  await page.getByLabel('Şifre tekrar', { exact: true }).fill('Strong-Password-2026');
  await page.getByRole('button', { name: 'Kaydol', exact: true }).click();
  await expect(page.getByRole('status')).toContainText('Kayıt talebiniz alındı');
  expect(server.calls.find((c) => c.path === '/auth/register')!.body.requested_role).toBe('admin');
  await page.goto('/kullanicilar');
  await expect(page.getByRole('heading', { name: 'Operasyon paneline giriş yapın' })).toBeVisible();
});
test('forgot password submits email and gives an account-neutral confirmation', async ({
  page,
}) => {
  const server = await mockApi(page);
  await page.goto('/giris');
  await page.getByRole('link', { name: 'Şifreni mi unuttun?', exact: true }).click();
  await expect(
    page.getByRole('heading', { name: 'Şifreni mi unuttun?', exact: true }),
  ).toBeVisible();
  await page.getByLabel('E-posta adresi').fill('unknown@isletme.test');
  await page.getByRole('button', { name: 'Sıfırlama bağlantısı gönder' }).click();
  await expect(page.getByRole('status')).toContainText('Bu adresle bir hesap bulunuyorsa');
  expect(server.calls.find((c) => c.path === '/auth/forgot-password')!.body).toEqual({
    email: 'unknown@isletme.test',
  });
});
test('reset handles absent and expired links, then sends a new password with the token', async ({
  page,
}) => {
  const server = await mockApi(page);
  await page.goto('/sifre-sifirla');
  await expect(page.locator('main').getByRole('alert')).toContainText('bağlantısı eksik');
  await expect(page.getByRole('button', { name: 'Şifremi güncelle' })).toHaveCount(0);
  await page.goto('/sifre-sifirla?token=expired');
  await page.getByLabel('Yeni şifre', { exact: true }).fill('Replacement-Password-2026');
  await page.getByLabel('Yeni şifre tekrar', { exact: true }).fill('Replacement-Password-2026');
  await page.getByRole('button', { name: 'Şifremi güncelle' }).click();
  await expect(page.locator('main').getByRole('alert')).toContainText('süresi dolmuş');
  await page.goto('/sifre-sifirla?token=single-use-test-token');
  await page.getByLabel('Yeni şifre', { exact: true }).fill('Replacement-Password-2026');
  await page.getByLabel('Yeni şifre tekrar', { exact: true }).fill('Replacement-Password-2026');
  await page.getByRole('button', { name: 'Şifremi güncelle' }).click();
  await expect(page.getByRole('status')).toContainText('Şifreniz güncellendi.');
  expect(page.url()).not.toContain('token=');
  expect(server.calls.filter((c) => c.path === '/auth/reset-password').at(-1)!.body).toEqual({
    token: 'single-use-test-token',
    new_password: 'Replacement-Password-2026',
  });
});
test('unavailable API cannot create a browser-local authenticated session', async ({ page }) => {
  await page.route('**/api/v1/**', (route) => route.abort('connectionrefused'));
  await page.goto('/giris');
  await page.getByLabel('E-posta adresi').fill('user@isletme.test');
  await page.getByLabel('Şifre', { exact: true }).fill('Some-Password-2026');
  await page.getByRole('button', { name: 'Giriş yap', exact: true }).click();
  await expect(page.locator('main').getByRole('alert')).toContainText('Sunucuya ulaşılamadı.');
  await expect(page.getByRole('button', { name: 'Oturumu kapat', exact: true })).toHaveCount(0);
});
test('server expiry, renewal and logout use the authenticated session', async ({ page }) => {
  await page.clock.install();
  const server = await mockApi(page, { role: 'admin' });
  await signIn(page);
  await page.goto('/profil');
  await page.getByRole('button', { name: 'Oturumu yenile', exact: true }).click();
  await expect(page.getByRole('status')).toContainText('Oturumunuz yenilendi.');
  expect(
    server.calls.some((c) => c.path === '/auth/refresh' && c.csrf === 'test-csrf-token'),
  ).toBeTruthy();
  await page.getByRole('button', { name: 'Oturumu kapat', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Operasyon paneline giriş yapın' })).toBeVisible();
  expect(server.calls.some((c) => c.path === '/auth/logout')).toBeTruthy();
  await signIn(page);
  await page.clock.fastForward(61 * 60 * 1000);
  await expect(
    page.locator('main').getByRole('alert').filter({ hasText: 'Oturumunuzun süresi doldu.' }),
  ).toBeVisible();
});

test('browser session stays signed in after a day and supports permissions and logout', async ({ page }) => {
  await page.clock.install();
  await mockApi(page, { browserSession: true });
  await signIn(page);
  await page.goto('/profil');
  await expect(page.getByText('Tarayıcı oturumu boyunca')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Oturumu yenile', exact: true })).toBeHidden();
  await page.clock.fastForward(25 * 60 * 60 * 1000);
  await expect(page.getByText('Tarayıcı oturumu boyunca')).toBeVisible();
  await page.getByRole('button', { name: 'Profil ekranından oturumu kapat' }).click();
  await expect(page.getByRole('heading', { name: 'Operasyon paneline giriş yapın' })).toBeVisible();
});
