import { expect, type Page } from '@playwright/test';
import { createSeed } from '../fixtures/operational';
import { TEST_USERS } from '../fixtures/accounts';
import { createEmptyState, today } from '../../src/lib/initial-state';
import { scopeState, type Role } from '../../src/lib/access';
import type { AppState } from '../../src/lib/types';
export async function mockApi(
  page: Page,
  options: {
    role?: Role;
    empty?: boolean;
    loginFails?: boolean;
    pendingRegistration?: boolean;
    browserSession?: boolean;
  } = {},
) {
  const user = { ...TEST_USERS.find((u) => u.role === (options.role ?? 'admin'))! };
  const users = TEST_USERS.map((user) => ({ ...user }));
  const registrations = options.pendingRegistration
    ? [
        {
          id: 'registration-test',
          org_id: user.orgId,
          user_id: 'applicant-test',
          full_name: 'Başvuran Kullanıcı',
          email: 'basvuran@example.org',
          requested_role: 'DRIVER',
          status: 'pending',
          resolved_role: null as string | null,
          created_at: new Date().toISOString(),
          reviewed_at: null as string | null,
          rejection_reason: null as string | null,
        },
      ]
    : [];
  const calls: { path: string; method: string; body: Record<string, unknown>; csrf?: string }[] =
    [];
  const state: AppState = options.empty ? createEmptyState() : createSeed();
  state.orders.forEach((o) => {
    o.date = today();
  });
  let authenticated = false;
  let expiry = new Date(Date.now() + 30 * 60 * 1000).toISOString();
  const session = () => ({ user, expiresAt: options.browserSession ? null : expiry, csrfToken: 'test-csrf-token' });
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
    if (path === '/auth/registration-organizations')
      return send([{ id: user.orgId, name: user.orgName }]);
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
    if (path === '/users') return send(users);
    if (path === '/registration-requests') {
      const status = new URL(request.url()).searchParams.get('status') ?? 'pending';
      const items = registrations.filter((row) => row.status === status);
      return send({ items, total: items.length, page: 1, page_size: 200 });
    }
    if (path.startsWith('/registration-requests/') && method === 'POST') {
      const row = registrations.find((row) => row.id === path.split('/')[2]);
      if (!row) return send({ detail: 'Başvuru yok.' }, 404);
      row.status = path.endsWith('/approve') ? 'approved' : 'rejected';
      row.reviewed_at = new Date().toISOString();
      row.resolved_role =
        row.status === 'approved' ? String(body.role ?? row.requested_role) : null;
      row.rejection_reason = row.status === 'rejected' ? String(body.reason ?? '') || null : null;
      if (row.status === 'approved')
        users.push({
          id: row.user_id,
          name: row.full_name,
          email: row.email,
          role: row.resolved_role!.toLowerCase() as Role,
          status: 'active',
          orgId: user.orgId,
          orgName: user.orgName,
        });
      return send(row);
    }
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
    if (path.startsWith('/locations/tiles/')) {
      return route.fulfill({
        status: 200,
        contentType: 'image/png',
        body: Buffer.from(
          'iVBORw0KGgoAAAANSUhEUgAAAQAAAAEACAIAAADTED8xAAACwElEQVR4nO3TMQ0AMAzAsPLHuHfPUAxGj1gygDyZdw9kzXoBLDIAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANIMQJoBSDMAaQYgzQCkGYA0A5BmANI+ClAoBtv/omYAAAAASUVORK5CYII=',
          'base64',
        ),
      });
    }
    if (method === 'DELETE' && path.startsWith('/orders/')) {
      state.orders.forEach((o) => {
        if (o.id === path.split('/').pop()) o.status = 'cancelled';
      });
      return send({ status: 'deleted' });
    }
    if (method === 'DELETE' && path.startsWith('/vehicles/')) {
      const vehicle = state.vehicles.find((v) => v.id === path.split('/').pop());
      if (vehicle) {
        vehicle.deleted = true;
        vehicle.available = false;
      }
      return send({ status: 'deleted' });
    }
    if (method === 'DELETE' && path.startsWith('/runs/')) {
      state.runs = state.runs.filter((r) => r.id !== path.split('/').pop());
      return send({ status: 'deleted' });
    }
    if (path === '/auth/change-password') return send({ status: 'password_changed' });
    if (path === '/locations/search') {
      return send([
        { lat: 40.99, lng: 29.04, label: 'Seçilen sokak, Kadıköy, İstanbul', district: 'Kadıköy' },
      ]);
    }
    if (path === '/locations/reverse') {
      return send([
        { lat: 40.99, lng: 29.04, label: 'Haritada seçilen bina girişi', district: 'Kadıköy' },
      ]);
    }
    if (/^\/plan-versions\/[^/]+\/road-geometry$/.test(path)) {
      const vehicleId = new URL(request.url()).searchParams.get('vehicle_id');
      return send({
        plan_version: state.plan.version,
        matrix_provider: 'OSRM',
        routes: state.plan.routes
          .filter((r) => !vehicleId || r.vehicleId === vehicleId)
          .map((r, i) => ({
            route_id: 'test-road-' + i,
            vehicle_id: r.vehicleId,
            wave_no: 1,
            provider: 'OSRM',
            error: null,
            legs: [
              ...r.stops.map((stop, index) => {
                const order = state.orders.find((o) => o.id === stop.orderId)!;
                const previous = index
                  ? state.orders.find((o) => o.id === r.stops[index - 1].orderId)!
                  : null;
                return {
                  from_sequence: index,
                  to_sequence: index + 1,
                  order_id: order.id,
                  color_index: [
                    ...new Set(
                      state.plan.routes.flatMap((route) => route.stops.map((s) => s.orderId)),
                    ),
                  ]
                    .sort()
                    .indexOf(order.id),
                  stop_type: 'DELIVERY',
                  geometry: {
                    type: 'LineString',
                    coordinates: [
                      [
                        previous?.lng ?? state.settings.depotLng,
                        previous?.lat ?? state.settings.depotLat,
                      ],
                      [order.lng, order.lat],
                    ],
                  },
                };
              }),
              {
                from_sequence: r.stops.length,
                to_sequence: r.stops.length + 1,
                order_id: null,
                stop_type: 'DEPOT_RETURN',
                geometry: {
                  type: 'LineString',
                  coordinates: [
                    [
                      state.orders.find((o) => o.id === r.stops.at(-1)?.orderId)?.lng ??
                        state.settings.depotLng,
                      state.orders.find((o) => o.id === r.stops.at(-1)?.orderId)?.lat ??
                        state.settings.depotLat,
                    ],
                    [state.settings.depotLng, state.settings.depotLat],
                  ],
                },
              },
            ],
            geometry: {
              type: 'LineString',
              coordinates: [
                [state.settings.depotLng, state.settings.depotLat],
                ...r.stops.flatMap((stop) => {
                  const order = state.orders.find((o) => o.id === stop.orderId);
                  return order ? [[order.lng, order.lat]] : [];
                }),
                [state.settings.depotLng, state.settings.depotLat],
              ],
            },
          })),
      });
    }
    if (path === '/quantum/capabilities')
      return send({
        simulator_available: true,
        qpu_configured: false,
        qpu_state: 'NOT_CONFIGURED',
        qpu_message: 'Gerçek cihaz için sunucuda IBM erişimi ve cihaz ayarları gerekli.',
        max_logical_qubits: 16,
        real_hardware_verified: false,
      });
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
