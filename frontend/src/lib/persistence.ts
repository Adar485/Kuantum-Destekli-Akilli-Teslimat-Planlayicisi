import { z } from 'zod';
import { orderSchema, vehicleSchema } from './domain';
import type { AppState } from './types';
const status = z.enum([
  'QUEUED',
  'PREPARING',
  'SOLVING_CLASSICAL',
  'BUILDING_QUBO',
  'WAITING_QPU',
  'SOLVING_QUANTUM',
  'VALIDATING',
  'COMPLETED',
  'STALE',
  'FAILED',
  'CANCELLED',
]);
const mode = z.enum(['classical', 'qaoa_statevector', 'qaoa_noisy_simulator', 'qpu']);
const plan = z.object({
  version: z.number().int().nonnegative(),
  baseVersion: z.number().int().nonnegative(),
  createdAt: z.iso.datetime(),
  routes: z.array(
    z.object({
      vehicleId: z.string(),
      stops: z.array(z.object({ orderId: z.string(), eta: z.string(), locked: z.boolean() })),
      distanceKm: z.number().nonnegative(),
      durationMinutes: z.number().nonnegative(),
      vehicleColorIndex: z.number().int().nonnegative().nullish(),
      startAt: z.iso.datetime().optional(),
      endAt: z.iso.datetime().optional(),
      remainingFrom: z.iso.datetime().optional(),
      remainingDurationMinutes: z.number().nonnegative().optional(),
      geometry: z.array(z.tuple([z.number(), z.number()])).optional(),
    }),
  ),
  validated: z.boolean(),
  source: z.enum(['example', 'frontend_preview', 'api']),
  changedAssignments: z.number().int().nonnegative(),
});
const config = z.object({
  vehicleIds: z.array(z.string()).optional(),
  orderIds: z.array(z.string()).optional(),
  purpose: z.enum(['planning', 'experiment']).optional(),
  warmStart: z.boolean().optional(),
  datasetId: z.string().optional(),
  mode,
  changeBudget: z.number().int().min(0),
  seconds: z.number().nonnegative(),
  qubits: z.number().int().positive(),
  shots: z.number().int().positive(),
  p: z.number().int().min(1).max(3),
  date: z.iso.date(),
});
export const storedSchema: z.ZodType<AppState> = z
  .object({
    schemaVersion: z.literal(1),
    revision: z.number().int().nonnegative(),
    orders: z.array(
      z.object({
        ...orderSchema.shape,
        district: z.string(),
        serviceMinutes: z.number().nonnegative(),
        id: z.string(),
        status: z.enum([
          'pending',
          'planned',
          'loaded',
          'delivered',
          'cancelled',
          'deferred',
          'unserviceable',
        ]),
        packageLocation: z.string(),
      }),
    ),
    vehicles: z.array(
      vehicleSchema.safeExtend({
        deleted: z.boolean().optional(),
        id: z.string(),
        plate: z.string().min(2),
        color: z.string().regex(/^#[0-9a-f]{6}$/i),
      }),
    ),
    plan,
    draft: plan.nullable(),
    runs: z.array(
      z.object({
        id: z.string(),
        status,
        mode,
        baseVersion: z.number().int().nonnegative(),
        createdAt: z.iso.datetime(),
        config,
        events: z.array(z.object({ status, at: z.iso.datetime(), message: z.string() })),
        result: plan.optional(),
        diagnostics: z.array(z.string()),
        elapsedSeconds: z.number().nonnegative(),
        metrics: z
          .object({
            raw_feasible_rate: z.number().optional(),
            total_shots: z.number().optional(),
            sample_count: z.number().optional(),
            logical_qubits: z.number().optional(),
            objective: z.number().optional(),
            best_energy: z.number().optional(),
            pool_hash: z.string().optional(),
          })
          .catchall(z.unknown())
          .optional(),
      }),
    ),
    activity: z.array(
      z.object({
        id: z.string(),
        title: z.string(),
        vehicleId: z.string().optional(),
        planVersion: z.number().optional(),
        eventType: z.enum(['VEHICLE_DEPARTED', 'VEHICLE_DELAYED']).optional(),
        detail: z.string(),
        at: z.iso.datetime(),
        type: z.enum(['success', 'info', 'warning']),
      }),
    ),
    settings: z.object({
      organization: z.string(),
      depotName: z.string(),
      depotAddress: z.string(),
      depotLat: z.number().min(-90).max(90),
      depotLng: z.number().min(-180).max(180),
      defaultBudget: z.number().int().nonnegative(),
      defaultMode: mode,
      notifications: z.boolean(),
    }),
  })
  .superRefine((s, ctx) => {
    const os = new Set(s.orders.map((o) => o.id)),
      vs = new Set(s.vehicles.map((v) => v.id));
    if (os.size !== s.orders.length || vs.size !== s.vehicles.length)
      ctx.addIssue({ code: 'custom', message: 'Yinelenen kimlik.' });
    for (const p of [s.plan, s.draft].filter((p) => p !== null))
      for (const r of p.routes)
        if (!vs.has(r.vehicleId) || r.stops.some((t) => !os.has(t.orderId)))
          ctx.addIssue({ code: 'custom', message: 'Geçersiz rota referansı.' });
  });
export function parseStoredState(raw: string): AppState | null {
  try {
    const parsed = storedSchema.safeParse(JSON.parse(raw));
    return parsed.success ? parsed.data : null;
  } catch {
    return null;
  }
}
