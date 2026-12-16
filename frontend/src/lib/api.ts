import type { AppState, PlanningRun, RunConfig } from './types';
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}
// Keep local frontend/API requests on the same site so Strict cookies are sent.
const localApiHost =
  typeof window !== 'undefined' && window.location.hostname === 'localhost'
    ? 'localhost'
    : '127.0.0.1';
export const API_BASE = (
  process.env.NEXT_PUBLIC_API_BASE_URL?.trim() ||
  (process.env.NODE_ENV === 'production' ? '/api/v1' : `http://${localApiHost}:8000/api/v1`)
).replace(/\/$/, '');
const BASE = API_BASE;
let csrfToken: string | null = null;
export function setCsrfToken(value: string | null) {
  csrfToken = value;
}
export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const method = options.method ?? 'GET';
  if (method !== 'GET' && !csrfToken)
    throw new ApiError(401, 'Oturumunuz doğrulanamadı. Yeniden giriş yapın.');
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      ...options,
      credentials: 'include',
      cache: 'no-store',
      headers: {
        'Content-Type': 'application/json',
        ...(method !== 'GET' ? { 'Idempotency-Key': crypto.randomUUID() } : {}),
        ...(method !== 'GET' && csrfToken ? { 'X-CSRF-Token': csrfToken } : {}),
        ...options.headers,
      },
      signal: options.signal ?? AbortSignal.timeout(20000),
    });
  } catch {
    throw new ApiError(0, 'Sunucuya ulaşılamadı. Lütfen daha sonra yeniden deneyin.');
  }
  if (!res.ok) {
    if (
      res.status === 401 &&
      ![
        '/auth/session',
        '/auth/csrf',
        '/auth/login',
        '/auth/register',
        '/auth/forgot-password',
        '/auth/reset-password',
      ].includes(path) &&
      typeof window !== 'undefined'
    )
      window.dispatchEvent(new Event('auth:expired'));
    let message = 'İstek tamamlanamadı.';
    try {
      const body = await res.json();
      message =
        typeof body.error?.message === 'string'
          ? body.error.message
          : typeof body.detail === 'string'
            ? body.detail
            : message;
    } catch {}
    throw new ApiError(res.status, message);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}
/** Public forms still use a server-issued CSRF token and a cookie-bound request. */
export async function authRequest<T = unknown>(path: string, body: unknown): Promise<T> {
  const bootstrap = await apiRequest<{ csrfToken: string }>('/auth/csrf');
  if (!bootstrap || typeof bootstrap.csrfToken !== 'string' || !bootstrap.csrfToken)
    throw new ApiError(0, 'Oturum başlatılamadı. Lütfen yeniden deneyin.');
  setCsrfToken(bootstrap.csrfToken);
  return apiRequest<T>(path, { method: 'POST', body: JSON.stringify(body) });
}
/** Karayolu uzunluklu rota grafiklerini içeren PDF raporu (klasik + kuantum çalıştırma). */
export async function fetchRouteReportPdf(classicalRunId: string, quantumRunId: string) {
  let res: Response;
  try {
    res = await fetch(
      `${BASE}/route-report.pdf?classical_run_id=${encodeURIComponent(classicalRunId)}&quantum_run_id=${encodeURIComponent(quantumRunId)}`,
      { credentials: 'include', cache: 'no-store', signal: AbortSignal.timeout(120000) },
    );
  } catch {
    throw new ApiError(0, 'Sunucuya ulaşılamadı. Lütfen daha sonra yeniden deneyin.');
  }
  if (!res.ok) {
    let message = 'PDF raporu oluşturulamadı.';
    try {
      const body = await res.json();
      if (typeof body.error?.message === 'string') message = body.error.message;
    } catch {}
    throw new ApiError(res.status, message);
  }
  return res.blob();
}
export const api = {
  snapshot: (date?: string) =>
    apiRequest<AppState>('/frontend-state' + (date ? '?date=' + encodeURIComponent(date) : '')),
  startRun: (config: RunConfig, state: AppState) =>
    apiRequest<PlanningRun>(
      config.purpose === 'experiment' ? '/experiments/runs' : '/planning-runs',
      {
        method: 'POST',
        body: JSON.stringify(
          config.purpose === 'experiment'
            ? {
                dataset_id: config.datasetId,
                solver_mode: config.mode,
                compute_budget: {
                  wall_clock_seconds: config.seconds,
                  max_logical_qubits: config.qubits,
                  max_total_shots: config.shots,
                },
                qaoa: { p: config.p, warm_start: config.warmStart ?? false },
              }
            : {
                base_plan_version: state.plan.version,
                snapshot_id: `revision-${state.revision}`,
                vehicle_ids: config.vehicleIds,
                order_ids: config.orderIds,
                solver_mode: config.mode,
                stability: {
                  reference_plan_version: state.plan.version,
                  max_changed_existing_assignments: config.changeBudget,
                },
                compute_budget: {
                  wall_clock_seconds: config.seconds,
                  max_logical_qubits: config.qubits,
                  max_total_shots: config.shots,
                },
                qaoa: { p: config.p, warm_start: config.warmStart ?? false },
                date: config.date,
                distribution_start_time: config.distributionStartTime,
              },
        ),
      },
    ),
  publish: (state: AppState) =>
    apiRequest('/plan-versions/' + state.draft?.version + '/publish', {
      method: 'POST',
      headers: { 'If-Match': String(state.revision) },
      body: JSON.stringify({ base_plan_version: state.draft?.baseVersion }),
    }),
};
/** Native SSE reconnects with Last-Event-ID. On a connection error poll THIS run, never POST another run. */
export function watchRun(
  id: string,
  onUpdate: (run: PlanningRun) => void,
  onError: (message: string) => void,
  purpose: 'planning' | 'experiment' = 'planning',
) {
  let closed = false;
  let poll: ReturnType<typeof setInterval> | undefined;
  const runPath = purpose === 'experiment' ? '/experiments/runs' : '/planning-runs';
  const stream = new EventSource(`${BASE}${runPath}/${encodeURIComponent(id)}/events`, {
    withCredentials: true,
  });
  stream.onmessage = (e) => {
    try {
      onUpdate(JSON.parse(e.data));
    } catch {
      onError('İş bildirimi okunamadı.');
    }
  };
  stream.onerror = () => {
    if (poll || closed) return;
    poll = setInterval(async () => {
      try {
        const run = await apiRequest<PlanningRun>(`${runPath}/${encodeURIComponent(id)}`);
        if (!closed) onUpdate(run);
      } catch {
        if (!closed) onError('Bağlantı kesildi. Aynı iş yeniden sorgulanıyor.');
      }
    }, 3000);
  };
  stream.onopen = () => {
    if (poll) clearInterval(poll);
    poll = undefined;
  };
  return () => {
    closed = true;
    stream.close();
    if (poll) clearInterval(poll);
  };
}
