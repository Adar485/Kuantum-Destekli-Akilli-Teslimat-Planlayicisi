import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createSeed, TEST_DATE } from './fixtures/operational';
import { buildPreviewPlan, validateOrder, validatePlan, vehicleSchema } from '../src/lib/domain';
import Papa from 'papaparse';
import { CSV_COLUMNS, parseOrderCsv } from '../src/lib/csv';
import type { Order } from '../src/lib/types';
import { parseStoredState } from '../src/lib/persistence';
import type { RunConfig } from '../src/lib/types';
// Sample input for the CSV import parser (export was removed from the app).
const exportOrdersCsv = (orders: Order[]) =>
  '\uFEFF' +
  Papa.unparse(
    orders.map((o) => Object.fromEntries(CSV_COLUMNS.map((k) => [k, o[k]]))),
    { escapeFormulae: true },
  );
const config: RunConfig = {
  mode: 'classical',
  changeBudget: 0,
  seconds: 60,
  qubits: 16,
  shots: 45056,
  p: 2,
  date: TEST_DATE,
};
test('preview includes all active orders exactly once and preserves locked positions with B=0', () => {
  const s = createSeed();
  const { plan, validation } = buildPreviewPlan(s, config);
  assert.deepEqual(validation.issues, []);
  assert.equal(validation.valid, true);
  assert.equal(new Set(plan.routes.flatMap((r) => r.stops.map((t) => t.orderId))).size, 24);
  for (const r of s.plan.routes)
    for (const [i, t] of r.stops.entries())
      if (t.locked || s.orders.find((o) => o.id === t.orderId)?.status === 'delivered')
        assert.equal(
          plan.routes.find((p) => p.vehicleId === r.vehicleId)?.stops[i].orderId,
          t.orderId,
        );
  assert.equal(plan.source, 'frontend_preview');
  assert.equal(plan.changedAssignments, 0);
});
test('duplicate external IDs and invalid windows are rejected', () => {
  const s = createSeed();
  assert.equal(validateOrder({ ...s.orders[0] }, s.orders).success, false);
  assert.equal(
    validateOrder(
      { ...s.orders[0], externalId: 'NEW', windowStart: '18:00', windowEnd: '09:00' },
      [],
    ).success,
    false,
  );
});
test('invalid capacities are rejected; shift hours are optional and no longer limit a vehicle', () => {
  const v = createSeed().vehicles[0];
  assert.equal(vehicleSchema.safeParse({ ...v, capacityM3: 0 }).success, false);
  const { shiftStart: _start, shiftEnd: _end, ...withoutShift } = v;
  void _start;
  void _end;
  const parsed = vehicleSchema.safeParse(withoutShift);
  assert.equal(parsed.success, true);
});
test('missing, duplicate, unverified and cross-vehicle packages cannot pass plan control', () => {
  const s = createSeed();
  const { plan } = buildPreviewPlan(s, config);
  plan.routes[0].stops.push(plan.routes[0].stops[0]);
  s.orders[0].locationVerified = false;
  s.orders[4].packageLocation = 'v2';
  const issues = validatePlan(plan, s, TEST_DATE, 0).issues.join(' ');
  assert.match(issues, /birden fazla/);
  assert.match(issues, /doğrulanmadı/);
  assert.match(issues, /başka araçta/);
});
test('capacity violations result in failure rather than dropped required orders', () => {
  const s = createSeed();
  for (const v of s.vehicles) v.capacityKg = 1;
  const result = buildPreviewPlan(s, config);
  assert.equal(result.validation.valid, false);
  assert.ok(result.validation.issues.some((m) => m.includes('kapasitesi')));
});
test('locked positions and change budget are checked separately', () => {
  const s = createSeed();
  const { plan } = buildPreviewPlan(s, config);
  const a = plan.routes[0].stops.shift()!;
  const b = plan.routes[1].stops.shift()!;
  plan.routes[0].stops.unshift(b);
  plan.routes[1].stops.unshift(a);
  const issues = validatePlan(plan, s, TEST_DATE, 0).issues.join(' ');
  assert.match(issues, /Kilitli/);
  assert.match(issues, /izin verilen bütçe 0/);
});
test('quoted CSV fields with commas round-trip and remain unverified', () => {
  const csv = exportOrdersCsv([
    { ...createSeed().orders[0], address: 'Hasanpaşa Mahallesi, Kadıköy' },
  ]);
  const p = parseOrderCsv(csv, []);
  assert.equal(p.errors.length, 0);
  assert.equal(p.rows.length, 1);
  assert.equal(p.rows[0].data.success, true);
  if (p.rows[0].data.success) {
    assert.equal(p.rows[0].data.data.address, 'Hasanpaşa Mahallesi, Kadıköy');
    assert.equal(p.rows[0].data.data.locationVerified, false);
  }
});
test('CSV reports missing headers and duplicate rows before import', () => {
  assert.match(parseOrderCsv('foo,bar\n1,2', []).errors[0], /Eksik sütunlar/);
  const csv = exportOrdersCsv([
    { ...createSeed().orders[0], address: 'Hasanpaşa Mahallesi, Kadıköy' },
  ]);
  const lines = csv.split(/\r?\n/);
  const p = parseOrderCsv(csv + '\r\n' + lines[1], []);
  assert.equal(p.rows[0].data.success, true);
  assert.equal(p.rows[1].data.success, false);
});
test('state persistence rejects corruption and broken references', () => {
  const s = createSeed();
  assert.ok(parseStoredState(JSON.stringify(s)));
  assert.equal(parseStoredState('{invalid'), null);
  s.plan.routes[0].stops[0].orderId = 'does-not-exist';
  assert.equal(parseStoredState(JSON.stringify(s)), null);
});
test('state persistence keeps the fleet color of a single visible route', () => {
  const s = createSeed();
  s.plan.routes = [{ ...s.plan.routes[0], vehicleColorIndex: 1 }];
  assert.equal(parseStoredState(JSON.stringify(s))?.plan.routes[0].vehicleColorIndex, 1);
});
test('drafts and run history survive a validated storage round trip', () => {
  const s = createSeed();
  s.draft = buildPreviewPlan(s, config).plan;
  s.runs = [
    {
      id: 'test',
      status: 'COMPLETED',
      mode: 'classical',
      baseVersion: s.revision,
      createdAt: new Date().toISOString(),
      config,
      events: [],
      result: s.draft,
      diagnostics: [],
      elapsedSeconds: 5,
    },
  ];
  const restored = parseStoredState(JSON.stringify(s));
  assert.ok(restored?.draft);
  assert.equal(restored?.runs[0].id, 'test');
});
