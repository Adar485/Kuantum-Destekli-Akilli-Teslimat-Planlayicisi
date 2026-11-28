'use client';
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useReducer,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import type {
  AppState,
  Order,
  PlanningRun,
  RunConfig,
  RunStatus,
  Settings,
  Vehicle,
} from '@/lib/types';
import { TERMINAL } from '@/lib/types';
import { createSeed, DEMO_DATE, COLORS } from '@/lib/seed';
import {
  buildPreviewPlan,
  recalculateRoute,
  validateOrder,
  validatePlan,
  vehicleSchema,
} from '@/lib/domain';
import { storedSchema, parseStoredState } from '@/lib/persistence';
import { api, apiRequest, DATA_MODE, watchRun } from '@/lib/api';
import { uid } from '@/lib/format';

const KEY = 'quantum-delivery.demo.v1';
type Toast = { id: string; message: string; type: 'success' | 'error' | 'info' };
type Context = {
  data: AppState;
  ready: boolean;
  loadError: string | null;
  date: string;
  setDate: (s: string) => void;
  toasts: Toast[];
  toast: (message: string, type?: Toast['type']) => void;
  dismiss: (id: string) => void;
  saveOrder: (input: unknown, id?: string) => Promise<void>;
  importOrders: (orders: unknown[]) => Promise<void>;
  cancelOrder: (id: string) => Promise<void>;
  saveVehicle: (input: unknown, id?: string) => Promise<void>;
  startRun: (config: RunConfig) => Promise<string>;
  cancelRun: (id: string) => Promise<void>;
  publish: () => Promise<void>;
  reorder: (vehicleId: string, index: number, direction: number) => void;
  deliver: (id: string) => Promise<void>;
  saveSettings: (settings: Settings) => Promise<void>;
  reset: () => void;
  reload: () => Promise<void>;
};
const Ctx = createContext<Context | null>(null);
const reducer = (_: AppState, next: AppState) => next;
const now = () => new Date().toISOString();
export function AppProvider({ children }: { children: ReactNode }) {
  const [data, dispatch] = useReducer(reducer, undefined, createSeed);
  const ref = useRef(data);
  const [date, setDateState] = useState(DEMO_DATE);
  const setDate = useCallback((value: string) => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return;
    setDateState(value);
    try {
      sessionStorage.setItem(KEY + '.date', value);
    } catch {}
  }, []);
  const [ready, setReady] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const toast = useCallback((message: string, type: Toast['type'] = 'success') => {
    const id = uid('toast');
    setToasts((t) => [...t.slice(-3), { id, message, type }]);
  }, []);
  const commit = useCallback(
    (transform: (s: AppState) => AppState) => {
      const next = transform(ref.current);
      ref.current = next;
      dispatch(next);
      if (DATA_MODE === 'demo') {
        try {
          localStorage.setItem(KEY, JSON.stringify(next));
        } catch {
          toast('Tarayıcıya kayıt yapılamadı. Dışa aktararak verinizi saklayın.', 'error');
        }
      }
    },
    [toast],
  );
  const reload = useCallback(async () => {
    if (DATA_MODE === 'demo') return;
    try {
      const next = await api.snapshot();
      const parsed = storedSchema.safeParse(next);
      if (!parsed.success) throw new Error('Sunucudan gelen veri sözleşmeyle eşleşmiyor.');
      commit(() => next);
      setLoadError(null);
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : 'Sunucuya ulaşılamadı.');
    }
  }, [commit]);
  useEffect(() => {
    let cancelled = false;
    async function hydrate() {
      try {
        const savedDate = sessionStorage.getItem(KEY + '.date');
        if (savedDate) setDate(savedDate);
      } catch {}
      if (DATA_MODE === 'api') {
        await reload();
        if (!cancelled) setReady(true);
        return;
      }
      try {
        const raw = localStorage.getItem(KEY);
        if (raw) {
          const stored = parseStoredState(raw);
          if (stored) {
            ref.current = stored;
            dispatch(stored);
          } else toast('Kaydedilmiş veri uyumsuz. Örnek veri yüklendi.', 'info');
        }
      } catch {
        toast('Kayıt okunamadı. Örnek veri yüklendi.', 'info');
      }
      if (!cancelled) setReady(true);
    }
    void hydrate();
    return () => {
      cancelled = true;
    };
  }, [reload, toast, setDate]);
  useEffect(() => {
    if (!toasts.length) return;
    const timer = setTimeout(() => setToasts((t) => t.slice(1)), 5000);
    return () => clearTimeout(timer);
  }, [toasts]);
  useEffect(() => {
    if (DATA_MODE !== 'demo' || !ready) return;
    const listener = (e: StorageEvent) => {
      if (e.key !== KEY || !e.newValue) return;
      const s = parseStoredState(e.newValue);
      if (s) {
        ref.current = s;
        dispatch(s);
        toast('Plan başka bir sekmede güncellendi.', 'info');
      }
    };
    window.addEventListener('storage', listener);
    return () => window.removeEventListener('storage', listener);
  }, [ready, toast]);
  const activeRun = data.runs.find((r) => !TERMINAL.has(r.status));
  const activeRunId = activeRun?.id;
  useEffect(() => {
    if (DATA_MODE !== 'api' || !activeRunId) return;
    return watchRun(
      activeRunId,
      (run) => {
        const previous = ref.current.runs.find((r) => r.id === run.id);
        if (previous && TERMINAL.has(previous.status)) return;
        commit((s) => ({
          ...s,
          runs: s.runs.map((r) => (r.id === run.id ? run : r)),
          draft: run.status === 'COMPLETED' && run.result ? run.result : s.draft,
        }));
        if (TERMINAL.has(run.status)) void reload();
      },
      (message) => toast(message, 'info'),
    );
  }, [activeRunId, commit, reload, toast]);
  useEffect(() => {
    if (!activeRun || DATA_MODE !== 'demo') return;
    const statuses: RunStatus[] =
      activeRun.mode === 'classical'
        ? ['QUEUED', 'PREPARING', 'SOLVING_CLASSICAL', 'VALIDATING', 'COMPLETED']
        : [
            'QUEUED',
            'PREPARING',
            'SOLVING_CLASSICAL',
            'BUILDING_QUBO',
            'SOLVING_QUANTUM',
            'VALIDATING',
            'COMPLETED',
          ];
    const timer = setTimeout(() => {
      const current = ref.current.runs.find((r) => r.id === activeRun.id);
      if (!current || TERMINAL.has(current.status)) return;
      const next = statuses[statuses.indexOf(current.status) + 1] ?? 'COMPLETED';
      if (next === 'COMPLETED') {
        if (current.baseVersion !== ref.current.revision) {
          commit((s) => ({
            ...s,
            runs: s.runs.map((r) =>
              r.id === current.id
                ? {
                    ...r,
                    status: 'STALE',
                    diagnostics: ['Veri sürümü değişti. Güncel verilerle yeniden başlatın.'],
                  }
                : r,
            ),
          }));
          toast('Veriler değişti; eski sonuç yayımlanmadı.', 'info');
          return;
        }
        const { plan, validation } = buildPreviewPlan(ref.current, current.config);
        commit((s) => ({
          ...s,
          draft: validation.valid ? plan : null,
          runs: s.runs.map((r) =>
            r.id === current.id
              ? {
                  ...r,
                  status: validation.valid ? 'COMPLETED' : 'FAILED',
                  result: validation.valid ? plan : undefined,
                  diagnostics: validation.issues,
                  elapsedSeconds: (Date.now() - new Date(r.createdAt).getTime()) / 1000,
                  events: [
                    ...r.events,
                    {
                      status: validation.valid ? 'COMPLETED' : 'FAILED',
                      at: now(),
                      message: validation.valid
                        ? 'Arayüz önizlemesi hazır. Gerçek çözücü çalıştırılmadı.'
                        : 'Demo kontrolünde plan oluşturulamadı.',
                    },
                  ],
                }
              : r,
          ),
        }));
        toast(
          validation.valid
            ? 'Plan önizlemesi hazır. Yayımlamadan önce inceleyin.'
            : 'Plan kontrolü başarısız. İş ayrıntılarını inceleyin.',
          validation.valid ? 'success' : 'error',
        );
      } else
        commit((s) => ({
          ...s,
          runs: s.runs.map((r) =>
            r.id === current.id
              ? {
                  ...r,
                  status: next,
                  events: [
                    ...r.events,
                    {
                      status: next,
                      at: now(),
                      message:
                        next === 'BUILDING_QUBO' || next === 'SOLVING_QUANTUM'
                          ? 'Demo aşama gösterimi; kuantum hesaplama yapılmıyor.'
                          : 'Arayüz akışı önizlemesi.',
                    },
                  ],
                }
              : r,
          ),
        }));
    }, 850);
    return () => clearTimeout(timer);
  }, [activeRun, commit, toast]);
  async function mutation(
    path: string,
    method: string,
    body: unknown,
    local: (s: AppState) => AppState,
  ) {
    if (DATA_MODE === 'api') {
      await apiRequest(path, { method, body: JSON.stringify(body) });
      await reload();
    } else commit(local);
  }
  const record = (s: AppState, title: string, detail: string): AppState => ({
    ...s,
    revision: s.revision + 1,
    activity: [
      { id: uid('event'), title, detail, at: now(), type: 'success' as const },
      ...s.activity,
    ].slice(0, 40),
  });
  async function saveOrder(input: unknown, id?: string) {
    const parsed = validateOrder(input, ref.current.orders, id);
    if (!parsed.success) throw new Error(parsed.errors.join(' '));
    const old = ref.current.orders.find((o) => o.id === id);
    if (old && old.status !== 'pending')
      throw new Error('Yalnız plan bekleyen siparişler düzenlenebilir.');
    const order: Order = {
      ...parsed.data,
      id: id ?? uid('order'),
      status: 'pending',
      packageLocation: 'depot',
    };
    await mutation(`/orders${id ? '/' + id : ''}`, id ? 'PATCH' : 'POST', order, (s) =>
      record(
        {
          ...s,
          orders: id ? s.orders.map((o) => (o.id === id ? order : o)) : [order, ...s.orders],
        },
        id ? 'Sipariş güncellendi' : 'Yeni sipariş eklendi',
        order.externalId,
      ),
    );
    toast(id ? 'Sipariş güncellendi.' : 'Sipariş planlama listesine eklendi.');
  }
  async function importOrders(inputs: unknown[]) {
    const orders = [...ref.current.orders];
    const additions: Order[] = [];
    for (const input of inputs) {
      const p = validateOrder(input, orders);
      if (!p.success) throw new Error(p.errors.join(' '));
      const o: Order = { ...p.data, id: uid('order'), status: 'pending', packageLocation: 'depot' };
      orders.push(o);
      additions.push(o);
    }
    await mutation('/order-imports', 'POST', { orders: additions }, (s) =>
      record(
        { ...s, orders: [...additions, ...s.orders] },
        'CSV içe aktarıldı',
        `${additions.length} yeni sipariş; konum kontrolü bekliyor`,
      ),
    );
    toast(`${additions.length} sipariş aktarıldı. Konumlarını doğrulayın.`);
  }
  async function cancelOrder(id: string) {
    const order = ref.current.orders.find((o) => o.id === id);
    if (!order || order.status !== 'pending')
      throw new Error('Yalnız plan bekleyen sipariş iptal edilebilir.');
    await mutation(
      '/events',
      'POST',
      { event_id: uid('event'), type: 'ORDER_CANCELLED', order_id: id },
      (s) =>
        record(
          { ...s, orders: s.orders.map((o) => (o.id === id ? { ...o, status: 'cancelled' } : o)) },
          'Sipariş iptal edildi',
          order.externalId,
        ),
    );
    toast('Sipariş iptal edildi.');
  }
  async function saveVehicle(input: unknown, id?: string) {
    const p = vehicleSchema.safeParse(input);
    if (!p.success) throw new Error(p.error.issues.map((i) => i.message).join(' '));
    if (
      ref.current.vehicles.some(
        (v) => v.id !== id && v.plate.toUpperCase() === p.data.plate.toUpperCase(),
      )
    )
      throw new Error('Bu plaka zaten kayıtlı.');
    const current = ref.current.vehicles.find((v) => v.id === id);
    if (current && ref.current.plan.routes.some((r) => r.vehicleId === id) && !p.data.available)
      throw new Error('Aktif rotası olan araç kullanıma kapatılamaz.');
    const vehicle: Vehicle = {
      ...p.data,
      id: id ?? uid('vehicle'),
      color: current?.color ?? COLORS[ref.current.vehicles.length % COLORS.length],
    };
    await mutation(`/vehicles${id ? '/' + id : ''}`, id ? 'PATCH' : 'POST', vehicle, (s) =>
      record(
        {
          ...s,
          vehicles: id
            ? s.vehicles.map((v) => (v.id === id ? vehicle : v))
            : [...s.vehicles, vehicle],
        },
        'Filo güncellendi',
        vehicle.plate,
      ),
    );
    toast('Araç bilgileri kaydedildi.');
  }
  async function startRun(config: RunConfig) {
    if (ref.current.runs.some((r) => !TERMINAL.has(r.status)))
      throw new Error('Önce devam eden planlama işini tamamlayın veya iptal edin.');
    if (config.mode === 'qpu' && DATA_MODE === 'demo')
      throw new Error('Gerçek cihaz için backend ve sağlayıcı bağlantısı gerekiyor.');
    if (!ref.current.orders.some((o) => o.date === config.date && o.status !== 'cancelled'))
      throw new Error('Seçilen gün için sipariş bulunamadı.');
    const invalid = ref.current.orders.filter(
      (o) => o.date === config.date && o.status !== 'cancelled' && !o.locationVerified,
    );
    if (invalid.length) throw new Error(`${invalid.length} siparişin konumunu önce doğrulayın.`);
    if (!ref.current.vehicles.some((v) => v.available))
      throw new Error('Kullanılabilir araç bulunamadı.');
    let run: PlanningRun;
    if (DATA_MODE === 'api') run = await api.startRun(config, ref.current);
    else
      run = {
        id: uid('run'),
        status: 'QUEUED',
        mode: config.mode,
        baseVersion: ref.current.revision,
        createdAt: now(),
        config,
        events: [{ status: 'QUEUED', at: now(), message: 'Demo akışı başlatıldı.' }],
        diagnostics: [],
        elapsedSeconds: 0,
        demo: true,
      };
    commit((s) => ({ ...s, runs: [run, ...s.runs] }));
    toast('Planlama işi başlatıldı.', 'info');
    return run.id;
  }
  async function cancelRun(id: string) {
    await mutation(`/planning-runs/${id}/cancel`, 'POST', {}, (s) => ({
      ...s,
      runs: s.runs.map((r) =>
        r.id === id && !TERMINAL.has(r.status)
          ? {
              ...r,
              status: 'CANCELLED',
              events: [
                ...r.events,
                { status: 'CANCELLED', at: now(), message: 'Kullanıcı iptal etti.' },
              ],
            }
          : r,
      ),
    }));
    toast('İptal isteği işlendi.');
  }
  async function publish() {
    const s = ref.current;
    if (!s.draft) throw new Error('Yayımlanacak taslak bulunamadı.');
    if (s.draft.baseVersion !== s.revision)
      throw new Error('Veriler güncellendi. Yeni bir planlama başlatın.');
    const run = s.runs.find((r) => r.result?.version === s.draft?.version);
    const result = validatePlan(
      s.draft,
      s,
      run?.config.date ?? date,
      run?.config.changeBudget ?? s.settings.defaultBudget,
    );
    if (!result.valid) throw new Error(result.issues.join(' '));
    if (DATA_MODE === 'api') {
      await api.publish(s);
      await reload();
    } else
      commit((current) =>
        record(
          {
            ...current,
            plan: { ...current.draft!, validated: true },
            draft: null,
            orders: current.orders.map((o) =>
              current.draft!.routes.some((r) => r.stops.some((t) => t.orderId === o.id)) &&
              o.status === 'pending'
                ? { ...o, status: 'planned' }
                : o,
            ),
          },
          'Yeni plan yayımlandı',
          `Plan v${current.draft!.version}`,
        ),
      );
    toast('Plan yayımlandı; sürücü ekranları güncellendi.');
  }
  function reorder(vehicleId: string, index: number, direction: number) {
    if (DATA_MODE === 'api')
      throw new Error(
        'Sunucuda taslak revizyon uç noktası bağlanmalıdır. Bu sürümde elle sıralama demo kipinde kullanılabilir.',
      );
    const s = ref.current;
    if (!s.draft) throw new Error('Önce bir plan taslağı oluşturun.');
    const draft = structuredClone(s.draft);
    const route = draft.routes.find((r) => r.vehicleId === vehicleId);
    if (!route) return;
    const other = index + direction;
    if (other < 0 || other >= route.stops.length) return;
    const a = route.stops[index],
      b = route.stops[other];
    if (
      a.locked ||
      b.locked ||
      [a, b].some((t) => s.orders.find((o) => o.id === t.orderId)?.status === 'delivered')
    )
      throw new Error('Kilitli veya teslim edilmiş durak taşınamaz.');
    [route.stops[index], route.stops[other]] = [b, a];
    draft.routes = draft.routes.map((r) =>
      r.vehicleId === vehicleId ? recalculateRoute(route, s) : r,
    );
    const validation = validatePlan(draft, s, date, s.settings.defaultBudget);
    draft.validated = validation.valid;
    commit((c) => ({ ...c, draft }));
    toast(
      validation.valid
        ? 'Taslak sırası güncellendi.'
        : 'Taslak kısıtları ihlal ediyor; yayımlanamaz.',
      validation.valid ? 'success' : 'error',
    );
  }
  async function deliver(id: string) {
    const s = ref.current;
    const o = s.orders.find((o) => o.id === id);
    if (!o || o.status !== 'planned') throw new Error('Bu sipariş teslimata açık değil.');
    const route = s.plan.routes.find((r) => r.stops.some((t) => t.orderId === id));
    const next = route?.stops.find(
      (t) => s.orders.find((o) => o.id === t.orderId)?.status !== 'delivered',
    );
    if (next?.orderId !== id) throw new Error('Önce rotadaki sıradaki teslimatı tamamlayın.');
    await mutation(
      '/events',
      'POST',
      { event_id: uid('event'), type: 'ORDER_DELIVERED', order_id: id, occurred_at: now() },
      (current) =>
        record(
          {
            ...current,
            orders: current.orders.map((o) => (o.id === id ? { ...o, status: 'delivered' } : o)),
            plan: {
              ...current.plan,
              routes: current.plan.routes.map((r) => ({
                ...r,
                stops: r.stops.map((t) => ({ ...t, locked: t.orderId === id ? false : t.locked })),
              })),
            },
          },
          'Teslimat tamamlandı',
          o.externalId,
        ),
    );
    toast('Teslimat kaydedildi.');
  }
  async function saveSettings(settings: Settings) {
    await mutation('/settings', 'PATCH', settings, (s) =>
      record({ ...s, settings }, 'Çalışma alanı ayarları güncellendi', settings.organization),
    );
    toast('Ayarlar kaydedildi.');
  }
  function reset() {
    if (DATA_MODE !== 'demo') return;
    commit(() => createSeed());
    setDate(DEMO_DATE);
    toast('Örnek çalışma alanı sıfırlandı.');
  }
  return (
    <Ctx.Provider
      value={{
        data,
        ready,
        loadError,
        date,
        setDate,
        toasts,
        toast,
        dismiss: (id) => setToasts((t) => t.filter((x) => x.id !== id)),
        saveOrder,
        importOrders,
        cancelOrder,
        saveVehicle,
        startRun,
        cancelRun,
        publish,
        reorder,
        deliver,
        saveSettings,
        reset,
        reload,
      }}
    >
      {children}
    </Ctx.Provider>
  );
}
export function useApp() {
  const c = useContext(Ctx);
  if (!c) throw new Error('AppProvider gerekli.');
  return c;
}
