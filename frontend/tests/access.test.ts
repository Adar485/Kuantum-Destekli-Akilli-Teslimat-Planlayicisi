import { TEST_USERS } from './fixtures/accounts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  can,
  canVisit,
  scopeState,
  validateUserChange,
  safeReturnTo,
  roles,
  userSchema,
} from '../src/lib/access';
import { createSeed } from './fixtures/operational';
import { createExperimentState } from './fixtures/experiment';
const [admin, driver] = TEST_USERS;
test('only admin and driver roles exist; admin owns planning and research permissions', () => {
  assert.deepEqual(roles, ['admin', 'driver']);
  for (const permission of [
    'orders:write',
    'fleet:write',
    'plans:run',
    'plans:publish',
    'research:run',
    'users:manage',
    'settings:write',
    'delivery:write',
  ] as const)
    assert.ok(can(admin, permission));
  assert.ok(can(driver, 'delivery:write'));
  for (const permission of [
    'orders:write',
    'fleet:write',
    'plans:run',
    'plans:publish',
    'research:run',
    'users:manage',
    'settings:write',
  ] as const)
    assert.equal(can(driver, permission), false);
  for (const role of ['planner', 'researcher'])
    assert.equal(userSchema.safeParse({ ...admin, role }).success, false);
});
test('page access grants admin every operation and limits driver to own work', () => {
  for (const path of [
    '/',
    '/siparisler',
    '/filo',
    '/rotalar',
    '/yeniden-planlama',
    '/isler',
    '/ayarlar',
    '/kullanicilar',
    '/deneyler',
  ]) {
    assert.ok(canVisit(admin, path));
    assert.equal(canVisit(driver, path), false);
  }
  assert.ok(canVisit(driver, '/surucu'));
  assert.ok(canVisit(driver, '/profil'));
  assert.equal(canVisit({ ...admin, status: 'disabled' }, '/'), false);
});

test('driver presentation contains only the assigned vehicle and its orders', () => {
  const s = scopeState(createSeed(), driver);
  assert.deepEqual(
    s.vehicles.map((v) => v.id),
    ['v1'],
  );
  assert.deepEqual(
    s.plan.routes.map((r) => r.vehicleId),
    ['v1'],
  );
  assert.equal(s.orders.length, 6);
  assert.equal(s.runs.length, 0);
  assert.equal(s.draft, null);
});
test('admin retains the entire operational state and experiment access', () => {
  const original = createSeed();
  assert.deepEqual(scopeState(original, admin), original);
});

test('user changes reject cross organization access, duplicates and last-admin removal', () => {
  assert.throws(
    () => validateUserChange({ ...driver, name: 'A B' }, TEST_USERS, driver, ['v1']),
    /yetkiniz/,
  );
  assert.throws(
    () => validateUserChange({ ...driver, orgId: 'other' }, TEST_USERS, admin, ['v1']),
    /Başka işletme/,
  );
  assert.throws(
    () => validateUserChange({ ...driver, email: admin.email }, TEST_USERS, admin, ['v1']),
    /zaten/,
  );
  assert.throws(
    () => validateUserChange({ ...admin, status: 'disabled' }, TEST_USERS, admin, ['v1']),
    /Son aktif/,
  );
  assert.throws(
    () => validateUserChange({ ...driver, vehicleId: 'unknown' }, TEST_USERS, admin, ['v1']),
    /geçerli bir araç/,
  );
});
test('only local return URLs are accepted', () => {
  for (const url of ['https://evil.test', '//evil.test', '/\\evil', '/\nunsafe'])
    assert.equal(safeReturnTo(url), '/');
  assert.equal(safeReturnTo('/rotalar?vehicle=v1'), '/rotalar?vehicle=v1');
});
test('research fixture has no live customer names and uses independent identifiers', () => {
  const s = createExperimentState();
  assert.ok(
    s.orders.every((o) => o.id.startsWith('anonymous-') && o.address.startsWith('Sentetik')),
  );
  assert.ok(s.vehicles.every((v) => v.id.startsWith('anonymous-')));
  assert.ok(
    s.plan.routes.every((r) => r.stops.every((t) => s.orders.some((o) => o.id === t.orderId))),
  );
});
