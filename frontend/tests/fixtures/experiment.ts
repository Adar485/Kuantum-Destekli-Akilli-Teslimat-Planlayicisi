import { createSeed } from './operational';
/** Synthetic, independent research fixture. No live customer address is used. */
export function createExperimentState() {
  const state = createSeed();
  const ids = new Map(state.orders.map((o, i) => [o.id, 'anonymous-order-' + (i + 1)]));
  const vehicles = new Map(state.vehicles.map((v, i) => [v.id, 'anonymous-vehicle-' + (i + 1)]));
  state.orders = state.orders.map((o, i) => ({
    ...o,
    id: ids.get(o.id)!,
    externalId: String(9000 + i).padStart(12, '0'),
    customer: 'Müşteri ' + (i + 1),
    address: 'Sentetik nokta ' + (i + 1),
    district: 'Anonim veri kümesi',
    lat: 40.98 + (i % 5) * 0.002,
    lng: 29.04 + Math.floor(i / 5) * 0.003,
    date: '2026-11-28',
  }));
  state.vehicles = state.vehicles.map((v, i) => ({
    ...v,
    id: vehicles.get(v.id)!,
    plate: 'ARAÇ-' + (i + 1),
    driver: 'Anonim sürücü ' + (i + 1),
  }));
  state.plan.routes = state.plan.routes.map((r) => ({
    ...r,
    vehicleId: vehicles.get(r.vehicleId)!,
    stops: r.stops.map((s) => ({ ...s, orderId: ids.get(s.orderId)! })),
  }));
  state.settings = {
    ...state.settings,
    organization: 'Sentetik deney',
    depotName: 'Sentetik depo',
    depotAddress: 'Anonim',
    depotLat: 40.98,
    depotLng: 29.04,
  };
  state.plan.version = 1;
  state.revision = 1;
  state.activity = [];
  state.runs = [];
  state.draft = null;
  return state;
}
