import { TEST_USERS } from './fixtures/accounts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { can, canVisit, scopeState, validateUserChange, safeReturnTo } from '../src/lib/access';
import { createSeed } from './fixtures/operational';
import { createExperimentState } from './fixtures/experiment';
const [admin, planner, driver, researcher] = TEST_USERS;
test('roles grant the documented tasks, never user management to planners or drivers', () => {
  assert.ok(can(admin, 'users:manage'));
  assert.ok(can(planner, 'plans:publish'));
  assert.equal(can(planner, 'fleet:write'), false);
  assert.equal(can(planner, 'users:manage'), false);
  assert.equal(can(driver, 'plans:run'), false);
  assert.ok(can(driver, 'delivery:write'));
  assert.equal(can(researcher, 'plans:publish'), false);
  assert.ok(can(researcher, 'research:run'));
});
test('direct page access is restricted and explicit researcher publishing grant is separate', () => {
  for (const path of ['/siparisler', '/filo', '/ayarlar', '/kullanicilar', '/deneyler'])
    assert.equal(canVisit(driver, path), false);
  assert.ok(canVisit(driver, '/surucu'));
  assert.ok(canVisit(researcher, '/deneyler'));
  assert.equal(canVisit(researcher, '/rotalar'), false);
  assert.ok(canVisit({ ...researcher, publishPermission: true }, '/rotalar'));
  assert.ok(can({ ...researcher, publishPermission: true }, 'plans:publish'));
  assert.equal(canVisit({ ...planner, status: 'disabled' }, '/'), false);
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
test('researcher presentation excludes customer names, addresses, fleet and live plans', () => {
  const s = scopeState(createSeed(), researcher);
  assert.equal(s.orders.length, 0);
  assert.equal(s.vehicles.length, 0);
  assert.equal(s.plan.routes.length, 0);
  assert.equal(s.draft, null);
  assert.equal(s.activity.length, 0);
});
test('user changes reject cross organization access, duplicates and last-admin removal', () => {
  assert.throws(
    () => validateUserChange({ ...planner, name: 'A B' }, TEST_USERS, planner, ['v1']),
    /yetkiniz/,
  );
  assert.throws(
    () => validateUserChange({ ...planner, orgId: 'other' }, TEST_USERS, admin, ['v1']),
    /Başka işletme/,
  );
  assert.throws(
    () => validateUserChange({ ...planner, email: admin.email }, TEST_USERS, admin, ['v1']),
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
