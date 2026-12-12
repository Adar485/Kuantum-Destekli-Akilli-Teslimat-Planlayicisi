import { z } from 'zod';
import type { AppState, Order, Plan, Route, RunConfig, ValidationResult, Vehicle } from './types';
import { clockMinutes, clockText } from './format';
const clock = z.string().regex(/^([01]\d|2[0-3]):[0-5]\d$/, 'Geçerli bir saat girin.');
export const orderSchema = z
  .object({
    externalId: z.string().trim().min(1, 'Sipariş numarası gerekli.').max(50),
    customer: z.string().trim().min(2, 'Müşteri adı gerekli.').max(100),
    address: z.string().trim().min(5, 'Teslimat adresini girin.').max(250),
    city: z.string().default(''),
    district: z.string().trim().min(2, 'İlçe gerekli.').max(80),
    lat: z.number().min(-90).max(90),
    lng: z.number().min(-180).max(180),
    weightKg: z.number().positive('Ağırlık sıfırdan büyük olmalı.').max(100000),
    volumeM3: z.number().positive('Hacim sıfırdan büyük olmalı.').max(10000),
    serviceMinutes: z.number().int().min(1).max(240),
    windowStart: clock,
    windowEnd: clock,
    date: z.iso.date(),
    locationVerified: z.boolean(),
    priority: z.enum(['normal', 'high']),
  })
  .refine((d) => d.windowStart < d.windowEnd, {
    message: 'Bitiş saati başlangıçtan sonra olmalı.',
    path: ['windowEnd'],
  });
export const vehicleSchema = z
  .object({
    plate: z.string().trim().min(5, 'Plaka gerekli.').max(20),
    name: z.string().trim().min(2),
    driver: z.string().trim().min(2, 'Sürücü adı gerekli.'),
    capacityKg: z.number().positive().max(100000),
    capacityM3: z.number().positive().max(1000),
    shiftStart: clock,
    shiftEnd: clock,
    available: z.boolean(),
  })
  .refine((d) => d.shiftStart < d.shiftEnd, {
    message: 'Vardiya bitişi başlangıçtan sonra olmalı.',
    path: ['shiftEnd'],
  });
export function validateOrder(input: unknown, existing: Order[], excludeId?: string) {
  const result = orderSchema.safeParse(input);
  if (!result.success)
    return { success: false as const, errors: result.error.issues.map((i) => i.message) };
  if (!/^[0-9]{12}$/.test(result.data.externalId))
    return { success: false as const, errors: ['Sipariş numarası tam 12 rakamdan oluşmalı.'] };
  if (
    existing.some(
      (o) =>
        o.id !== excludeId &&
        o.externalId.toLocaleLowerCase('tr-TR') ===
          result.data.externalId.toLocaleLowerCase('tr-TR'),
    )
  )
    return { success: false as const, errors: ['Bu sipariş numarası zaten kullanılıyor.'] };
  return { success: true as const, data: result.data };
}
export function distance(a: { lat: number; lng: number }, b: { lat: number; lng: number }) {
  const rad = Math.PI / 180,
    dlat = (b.lat - a.lat) * rad,
    dlng = (b.lng - a.lng) * rad;
  const s =
    Math.sin(dlat / 2) ** 2 +
    Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dlng / 2) ** 2;
  return 6371 * 2 * Math.atan2(Math.sqrt(s), Math.sqrt(1 - s));
}
const active = (o: Order) => o.status !== 'cancelled';
export function validatePlan(
  plan: Plan,
  state: AppState,
  date: string,
  budget: number,
): ValidationResult {
  const issues: string[] = [];
  const seen = new Set<string>();
  const assignments = new Map<string, string>();
  for (const r of state.plan.routes)
    for (const s of r.stops) assignments.set(s.orderId, r.vehicleId);
  let changes = 0;
  for (const r of plan.routes) {
    const v = state.vehicles.find((v) => v.id === r.vehicleId);
    if (!v) {
      issues.push('Plan içinde bulunamayan araç var.');
      continue;
    }
    if (!v.available) issues.push(`${v.plate} kullanıma kapalı.`);
    let weight = 0,
      volume = 0;
    let time = clockMinutes(v.shiftStart);
    let pos = { lat: state.settings.depotLat, lng: state.settings.depotLng };
    for (const s of r.stops) {
      const o = state.orders.find((o) => o.id === s.orderId);
      if (!o || !active(o) || o.date !== date) {
        issues.push('Geçersiz veya farklı güne ait durak.');
        continue;
      }
      if (seen.has(o.id)) issues.push(`${o.externalId} birden fazla rotada.`);
      seen.add(o.id);
      if (!o.locationVerified) issues.push(`${o.externalId} konumu doğrulanmadı.`);
      if (o.packageLocation !== 'depot' && o.packageLocation !== v.id && o.status !== 'delivered')
        issues.push(`${o.externalId} paketi başka araçta.`);
      if (o.status !== 'delivered') {
        weight += o.weightKg;
        volume += o.volumeM3;
      }
      time = Math.max(time + ((distance(pos, o) * 1.3) / 25) * 60, clockMinutes(o.windowStart));
      if (time > clockMinutes(o.windowEnd))
        issues.push(`${o.externalId} zaman penceresi aşılıyor.`);
      time += o.serviceMinutes;
      pos = o;
      if (assignments.has(o.id) && assignments.get(o.id) !== v.id) changes++;
    }
    time +=
      ((distance(pos, { lat: state.settings.depotLat, lng: state.settings.depotLng }) * 1.3) / 25) *
      60;
    if (time > clockMinutes(v.shiftEnd)) issues.push(`${v.plate} vardiyası aşılıyor.`);
    if (weight > v.capacityKg + 1e-6) issues.push(`${v.plate} ağırlık kapasitesi aşılıyor.`);
    if (volume > v.capacityM3 + 1e-6) issues.push(`${v.plate} hacim kapasitesi aşılıyor.`);
  }
  for (const o of state.orders.filter((o) => active(o) && o.date === date))
    if (!seen.has(o.id)) issues.push(`${o.externalId} için rota bulunamadı.`);
  for (const r of state.plan.routes) {
    if (!r.stops.some((s) => state.orders.some((o) => o.id === s.orderId && o.date === date)))
      continue;
    const locked = r.stops.filter(
      (s) => s.locked || state.orders.find((o) => o.id === s.orderId)?.status === 'delivered',
    );
    const nr = plan.routes.find((n) => n.vehicleId === r.vehicleId);
    for (const s of locked) {
      const idx = r.stops.findIndex((t) => t.orderId === s.orderId);
      if (nr?.stops[idx]?.orderId !== s.orderId)
        issues.push('Kilitli veya teslim edilmiş durak değiştirilemez.');
    }
  }
  if (changes > budget)
    issues.push(`Araç ataması değişikliği ${changes}; izin verilen bütçe ${budget}.`);
  if (!plan.routes.length) issues.push('Planlanabilir araç veya sipariş bulunamadı.');
  return { valid: issues.length === 0, issues: [...new Set(issues)] };
}
export function recalculateRoute(route: Route, state: AppState): Route {
  const v = state.vehicles.find((v) => v.id === route.vehicleId)!;
  let pos = { lat: state.settings.depotLat, lng: state.settings.depotLng };
  let time = clockMinutes(v.shiftStart),
    total = 0;
  const stops = route.stops.map((s) => {
    const o = state.orders.find((o) => o.id === s.orderId)!;
    const d = distance(pos, o) * 1.3;
    total += d;
    time = Math.max(time + (d / 25) * 60, clockMinutes(o.windowStart));
    const eta = clockText(Math.ceil(time));
    time += o.serviceMinutes;
    pos = o;
    return { ...s, eta };
  });
  const back = distance(pos, { lat: state.settings.depotLat, lng: state.settings.depotLng }) * 1.3;
  total += back;
  time += (back / 25) * 60;
  return {
    ...route,
    stops,
    geometry: undefined,
    distanceKm: Math.round(total * 10) / 10,
    durationMinutes: Math.ceil(time - clockMinutes(v.shiftStart)),
  };
}
/** Local, deterministic UI preview. This is NOT a VRP solver, QUBO or QAOA implementation. */
export function buildPreviewPlan(
  state: AppState,
  config: RunConfig,
): { plan: Plan; validation: ValidationResult } {
  const orders = state.orders.filter((o) => active(o) && o.date === config.date);
  const enabled = state.vehicles.filter((v) => v.available);
  const routes: Route[] = enabled.map((v) => ({
    vehicleId: v.id,
    stops: (state.plan.routes.find((r) => r.vehicleId === v.id)?.stops ?? []).filter((s) =>
      orders.some((o) => o.id === s.orderId),
    ),
    distanceKm: 0,
    durationMinutes: 0,
  }));
  const assigned = new Set(routes.flatMap((r) => r.stops.map((s) => s.orderId)));
  for (const o of orders.filter((o) => !assigned.has(o.id))) {
    const fits = routes.filter((r) => {
      const v = enabled.find((v) => v.id === r.vehicleId)!;
      const os = r.stops
        .map((s) => orders.find((o) => o.id === s.orderId)!)
        .filter((o) => o.status !== 'delivered');
      return (
        os.reduce((a, o) => a + o.weightKg, 0) + o.weightKg <= v.capacityKg &&
        os.reduce((a, o) => a + o.volumeM3, 0) + o.volumeM3 <= v.capacityM3 &&
        (o.packageLocation === 'depot' || o.packageLocation === v.id)
      );
    });
    fits.sort(
      (a, b) =>
        distance(
          orders.find((o) => o.id === a.stops.at(-1)?.orderId) ?? {
            lat: state.settings.depotLat,
            lng: state.settings.depotLng,
          },
          o,
        ) -
        distance(
          orders.find((o) => o.id === b.stops.at(-1)?.orderId) ?? {
            lat: state.settings.depotLat,
            lng: state.settings.depotLng,
          },
          o,
        ),
    );
    fits[0]?.stops.push({ orderId: o.id, eta: '09:00', locked: false });
  }
  const plan: Plan = {
    version: state.plan.version + 1,
    baseVersion: state.revision,
    createdAt: new Date().toISOString(),
    routes: routes.filter((r) => r.stops.length).map((r) => recalculateRoute(r, state)),
    validated: false,
    source: 'frontend_preview',
    changedAssignments: 0,
  };
  const validation = validatePlan(plan, state, config.date, config.changeBudget);
  plan.validated = validation.valid;
  return { plan, validation };
}
export const routeOrders = (route: Route | undefined, orders: Order[]) =>
  route?.stops.flatMap((s) => {
    const o = orders.find((o) => o.id === s.orderId);
    return o ? [o] : [];
  }) ?? [];
export const routeLoad = (route: Route | undefined, orders: Order[]) =>
  routeOrders(route, orders)
    .filter((o) => o.status !== 'delivered')
    .reduce((a, o) => ({ kg: a.kg + o.weightKg, m3: a.m3 + o.volumeM3 }), { kg: 0, m3: 0 });
export const vehicleLoad = (v: Vehicle, state: AppState) =>
  routeLoad(
    state.plan.routes.find((r) => r.vehicleId === v.id),
    state.orders,
  );
