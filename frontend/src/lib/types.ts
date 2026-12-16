export type Section =
  | 'operasyon'
  | 'siparisler'
  | 'filo'
  | 'rotalar'
  | 'yeniden-planlama'
  | 'isler'
  | 'deneyler'
  | 'surucu'
  | 'ayarlar';
export type OrderStatus =
  'pending' | 'planned' | 'loaded' | 'delivered' | 'cancelled' | 'unserviceable';
export type SolverMode = 'classical' | 'qaoa_statevector' | 'qaoa_noisy_simulator' | 'qpu';
export type RunStatus =
  | 'QUEUED'
  | 'PREPARING'
  | 'SOLVING_CLASSICAL'
  | 'BUILDING_QUBO'
  | 'WAITING_QPU'
  | 'SOLVING_QUANTUM'
  | 'VALIDATING'
  | 'COMPLETED'
  | 'STALE'
  | 'FAILED'
  | 'CANCELLED';
export interface Order {
  id: string;
  externalId: string;
  customer: string;
  address: string;
  district: string;
  city?: string;
  lat: number;
  lng: number;
  weightKg: number;
  volumeM3: number;
  serviceMinutes: number;
  windowStart: string;
  windowEnd: string;
  date: string;
  status: OrderStatus;
  locationVerified: boolean;
  packageLocation: 'depot' | string;
  priority: 'normal' | 'high';
}
export interface Vehicle {
  deleted?: boolean;
  id: string;
  plate: string;
  name: string;
  driver: string;
  capacityKg: number;
  capacityM3: number;
  shiftStart: string;
  shiftEnd: string;
  available: boolean;
  color: string;
}
export interface Stop {
  orderId: string;
  eta: string;
  locked: boolean;
}
export interface Route {
  vehicleId: string;
  vehicleColorIndex?: number | null;
  startAt?: string;
  endAt?: string;
  remainingFrom?: string;
  remainingDurationMinutes?: number;
  stops: Stop[];
  distanceKm: number;
  durationMinutes: number;
  geometry?: [number, number][];
}
export interface Plan {
  version: number;
  baseVersion: number;
  createdAt: string;
  routes: Route[];
  validated: boolean;
  source: 'example' | 'frontend_preview' | 'api';
  changedAssignments: number;
}
export interface RunConfig {
  vehicleIds?: string[];
  orderIds?: string[];
  purpose?: 'planning' | 'experiment';
  datasetId?: string;
  warmStart?: boolean;
  mode: SolverMode;
  changeBudget: number;
  seconds: number;
  qubits: number;
  shots: number;
  p: number;
  date: string;
  /** Dağıtımın başladığı saat (SS:DD). Planın yapıldığı an başlangıç sayılmaz. */
  distributionStartTime?: string;
}
export interface PlanningRun {
  id: string;
  status: RunStatus;
  mode: SolverMode;
  baseVersion: number;
  createdAt: string;
  config: RunConfig;
  events: { status: RunStatus; at: string; message: string }[];
  result?: Plan;
  diagnostics: string[];
  elapsedSeconds: number;
  metrics?: {
    raw_feasible_rate?: number;
    total_shots?: number;
    sample_count?: number;
    logical_qubits?: number;
    objective?: number;
    best_energy?: number;
    pool_hash?: string;
    [key: string]: unknown;
  };
}
export interface Activity {
  vehicleId?: string;
  planVersion?: number;
  eventType?: 'VEHICLE_DEPARTED' | 'VEHICLE_DELAYED';
  id: string;
  title: string;
  detail: string;
  at: string;
  type: 'success' | 'info' | 'warning';
}
export interface Settings {
  organization: string;
  depotName: string;
  depotAddress: string;
  depotLat: number;
  depotLng: number;
  defaultBudget: number;
  defaultMode: SolverMode;
  notifications: boolean;
}
export interface AppState {
  schemaVersion: 1;
  revision: number;
  orders: Order[];
  vehicles: Vehicle[];
  plan: Plan;
  draft: Plan | null;
  runs: PlanningRun[];
  activity: Activity[];
  settings: Settings;
}
export interface ValidationResult {
  valid: boolean;
  issues: string[];
}
export const MODE_LABELS: Record<SolverMode, string> = {
  classical: 'Klasik çözüm',
  qaoa_statevector: 'İdeal QAOA simülasyonu',
  qaoa_noisy_simulator: 'Gürültülü QAOA simülasyonu',
  qpu: 'Gerçek kuantum cihazı',
};
export const STATUS_LABELS: Record<RunStatus, string> = {
  QUEUED: 'Kuyrukta',
  PREPARING: 'Veriler hazırlanıyor',
  SOLVING_CLASSICAL: 'Klasik plan hazırlanıyor',
  BUILDING_QUBO: 'QUBO aşaması',
  WAITING_QPU: 'Cihaz bekleniyor',
  SOLVING_QUANTUM: 'Kuantum aşaması',
  VALIDATING: 'Plan kontrol ediliyor',
  COMPLETED: 'Tamamlandı',
  STALE: 'Sürüm güncel değil',
  FAILED: 'Başarısız',
  CANCELLED: 'İptal edildi',
};
export const TERMINAL = new Set<RunStatus>(['COMPLETED', 'STALE', 'FAILED', 'CANCELLED']);
