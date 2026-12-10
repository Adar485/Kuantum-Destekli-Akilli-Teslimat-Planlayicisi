import { test, expect } from '@playwright/test';
import { mockApi, signIn } from './api-fixture';

test('admin approves a verified registration without inviting or changing its password', async ({
  page,
}) => {
  const server = await mockApi(page, { pendingRegistration: true });
  await signIn(page);
  await page.goto('/kullanicilar');
  const requests = page.getByRole('region', { name: 'Kayıt başvuruları' });
  await expect(requests.getByText('basvuran@example.org', { exact: true })).toBeVisible();
  await page.screenshot({
    path: 'work/frontend-qa/registration-requests-desktop.png',
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(requests.getByRole('button', { name: 'Onayla', exact: true })).toBeInViewport();
  await expect(requests.getByRole('button', { name: 'Reddet', exact: true })).toBeInViewport();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
  ).toBeTruthy();
  await page.screenshot({
    path: 'work/frontend-qa/registration-requests-mobile.png',
    fullPage: true,
  });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await requests.getByRole('button', { name: 'Onayla', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect(
    dialog.getByText('Onaydan sonra kullanıcı, kaydolurken belirlediği şifreyle giriş yapabilir.', {
      exact: false,
    }),
  ).toBeVisible();
  await dialog.getByRole('button', { name: 'Başvuruyu onayla', exact: true }).click();
  await expect(dialog).not.toBeVisible();
  await expect(page.getByText('Onay bekleyen başvuru yok', { exact: true })).toBeVisible();
  expect(
    server.calls.some((call) => call.path.endsWith('/approve') && call.body.role === 'DRIVER'),
  ).toBeTruthy();
  expect(server.calls.some((call) => call.path === '/users/invitations')).toBeFalsy();
  await page.getByLabel('Başvuru durumu', { exact: true }).selectOption('approved');
  await expect(requests.getByText('Onaylandı', { exact: true })).toBeVisible();
});

test('admin rejects a registration and can inspect rejected requests', async ({ page }) => {
  const server = await mockApi(page, { pendingRegistration: true });
  await signIn(page);
  await page.goto('/kullanicilar');
  await page
    .getByRole('region', { name: 'Kayıt başvuruları' })
    .getByRole('button', { name: 'Reddet', exact: true })
    .click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Ret gerekçesi (isteğe bağlı)').fill('Başvuru uygun değil.');
  await dialog.getByRole('button', { name: 'Başvuruyu reddet' }).click();
  await expect(dialog).not.toBeVisible();
  await page.getByLabel('Başvuru durumu', { exact: true }).selectOption('rejected');
  await expect(
    page
      .getByRole('region', { name: 'Kayıt başvuruları' })
      .getByText('Başvuru uygun değil.', { exact: true }),
  ).toBeVisible();
  expect(
    server.calls.some(
      (call) => call.path.endsWith('/reject') && call.body.reason === 'Başvuru uygun değil.',
    ),
  ).toBeTruthy();
});
