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
export const DATA_MODE = process.env.NEXT_PUBLIC_DATA_MODE === 'api' ? 'api' : 'demo';
const BASE = (process.env.NEXT_PUBLIC_API_BASE_URL ?? 'http://localhost:8000/api/v1').replace(
  /\/$/,
  '',
);
export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const method = options.method ?? 'GET';
  const res = await fetch(`${BASE}${path}`, {
    ...options,
    credentials: 'include',
    cache: 'no-store',
    headers: {
      'Content-Type': 'application/json',
      ...(method !== 'GET' ? { 'Idempotency-Key': crypto.randomUUID() } : {}),
      ...options.headers,
    },
    signal: options.signal ?? AbortSignal.timeout(20000),
  });
  if (!res.ok) {
    let message = 'İstek tamamlanamadı.';
    try {
      const body = await res.json();
      message = typeof body.detail === 'string' ? body.detail : message;
    } catch {}
    throw new ApiError(
      res.status,
      res.status === 409 ? 'Plan siz çalışırken güncellendi. Verileri yenileyin.' : message,
    );
  }
  return res.status === 204 ? (undefined as T) : res.json();
}
export const api = {
  snapshot: () => apiRequest<AppState>('/frontend-state'),
  startRun: (config: RunConfig, state: AppState) =>
    apiRequest<PlanningRun>('/planning-runs', {
      method: 'POST',
      body: JSON.stringify({
        base_plan_version: state.plan.version,
        snapshot_id: `revision-${state.revision}`,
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
        qaoa: { p: config.p },
        date: config.date,
      }),
    }),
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
) {
  let closed = false;
  let poll: ReturnType<typeof setInterval> | undefined;
  const stream = new EventSource(`${BASE}/planning-runs/${encodeURIComponent(id)}/events`, {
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
        const run = await apiRequest<PlanningRun>(`/planning-runs/${encodeURIComponent(id)}`);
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
