import { expect, type Page } from '@playwright/test';
import { createSeed } from '../fixtures/operational';
import { TEST_USERS } from '../fixtures/accounts';
import { createEmptyState, today } from '../../src/lib/initial-state';
import { scopeState, type Role } from '../../src/lib/access';
import type { AppState } from '../../src/lib/types';
export async function mockApi(
  page: Page,
  options: { role?: Role; empty?: boolean; loginFails?: boolean } = {},
) {
  const user = { ...TEST_USERS.find((u) => u.role === (options.role ?? 'admin'))! };
  const calls: { path: string; method: string; body: Record<string, unknown>; csrf?: string }[] =
    [];
  const state: AppState = options.empty ? createEmptyState() : createSeed();
  state.orders.forEach((o) => {
    o.date = today();
  });
  let authenticated = false;
  let expiry = new Date(Date.now() + 30 * 60 * 1000).toISOString();
  const session = () => ({ user, expiresAt: expiry, csrfToken: 'test-csrf-token' });
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request(),
      path = new URL(request.url()).pathname.replace('/api/v1', ''),
      method = request.method();
    if (method === 'OPTIONS') {
      await route.fulfill({
        status: 204,
        headers: {
          'Access-Control-Allow-Origin': 'http://127.0.0.1:3100',
          'Access-Control-Allow-Credentials': 'true',
          'Access-Control-Allow-Headers': '*',
          'Access-Control-Allow-Methods': 'GET,POST,PATCH,OPTIONS',
        },
      });
      return;
    }
    const body = request.postDataJSON() ?? {};
    calls.push({ path, method, body, csrf: request.headers()['x-csrf-token'] });
    const send = async (data: unknown, status = 200) =>
      route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(data) });
    if (path === '/auth/csrf') return send({ csrfToken: 'test-csrf-token' });
    if (path === '/auth/session')
      return authenticated ? send(session()) : send({ detail: 'Giriş gerekli.' }, 401);
    if (path === '/auth/login') {
      if (options.loginFails) return send({ detail: 'E-posta veya şifre hatalı.' }, 401);
      authenticated = true;
      return send(session());
    }
    if (['/auth/register', '/auth/forgot-password'].includes(path))
      return send({ status: 'accepted' }, 202);
    if (path === '/auth/reset-password')
      return body.token === 'expired'
        ? send({ detail: 'Bağlantının süresi dolmuş.' }, 400)
        : send({ status: 'updated' });
    if (!authenticated) return send({ detail: 'Giriş gerekli.' }, 401);
    if (path === '/auth/logout') {
      authenticated = false;
      return send({ status: 'signed_out' });
    }
    if (path === '/auth/refresh') {
      expiry = new Date(Date.parse(expiry) + 30 * 60 * 1000).toISOString();
      return send({ status: 'renewed' });
    }
    if (path === '/auth/profile') {
      user.name = String(body.name);
      return send({ status: 'updated' });
    }
    if (path === '/frontend-state') return send(scopeState(state, user));
    if (path === '/users') return send(TEST_USERS);
    if (path === '/orders' && method === 'POST') {
      state.orders.unshift(body as unknown as AppState['orders'][number]);
      state.revision++;
      return send(body, 201);
    }
    if (path.startsWith('/orders/') && method === 'PATCH') {
      const id = path.split('/').pop();
      state.orders = state.orders.map((o) => (o.id === id ? { ...o, ...body } : o));
      state.revision++;
      return send(body);
    }
    if (path === '/vehicles' && method === 'POST') {
      state.vehicles.push(body as unknown as AppState['vehicles'][number]);
      return send(body, 201);
    }
    if (path === '/events') {
      if (body.type === 'ORDER_CANCELLED' || body.type === 'ORDER_DELIVERED') {
        state.orders = state.orders.map((o) =>
          o.id === body.order_id
            ? { ...o, status: body.type === 'ORDER_CANCELLED' ? 'cancelled' : 'delivered' }
            : o,
        );
      } else
        state.activity.unshift({
          id: String(body.event_id),
          title: body.type === 'VEHICLE_DEPARTED' ? 'Araç yola çıktı' : 'Gecikme bildirildi',
          detail: String(body.vehicle_id),
          at: new Date().toISOString(),
          type: 'info',
          vehicleId: String(body.vehicle_id),
          planVersion: state.plan.version,
          eventType: body.type as 'VEHICLE_DEPARTED' | 'VEHICLE_DELAYED',
        });
      state.revision++;
      return send({ status: 'saved' });
    }
    if (path === '/settings') {
      Object.assign(state.settings, body);
      return send(state.settings);
    }
    return send({ detail: 'Test API sözleşmesinde tanımlı değil: ' + path }, 404);
  });
  return { user, calls, state };
}
export async function signIn(page: Page) {
  await page.goto('/giris');
  await page.getByLabel('E-posta adresi', { exact: true }).fill('test@isletme.test');
  await page.getByLabel('Şifre', { exact: true }).fill('Testing-Password-2026');
  await page.getByRole('button', { name: 'Giriş yap', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Oturumu kapat', exact: true })).toBeVisible();
}
