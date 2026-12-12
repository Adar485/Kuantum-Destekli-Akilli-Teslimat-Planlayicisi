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
import type { AppState, Order, RunConfig, Settings, Vehicle } from '@/lib/types';
import { TERMINAL } from '@/lib/types';
import { createEmptyState, today, COLORS } from '@/lib/initial-state';
import { validateOrder, vehicleSchema } from '@/lib/domain';
import { storedSchema } from '@/lib/persistence';
import { api, apiRequest, watchRun } from '@/lib/api';
import { uid } from '@/lib/format';
import { useAuth } from './auth-provider';
import { scopeState } from '@/lib/access';
type Toast = { id: string; message: string; type: 'success' | 'error' | 'info' };
type Context = {
  data: AppState;
  ready: boolean;
  loadError: string | null;
  date: string;
  setDate: (date: string) => void;
  toasts: Toast[];
  toast: (message: string, type?: Toast['type']) => void;
  dismiss: (id: string) => void;
  saveOrder: (input: unknown, id?: string) => Promise<void>;
  importOrders: (orders: unknown[]) => Promise<void>;
  cancelOrder: (id: string) => Promise<void>;
  deleteVehicle: (id: string) => Promise<void>;
  deleteRun: (id: string) => Promise<void>;
  saveVehicle: (input: unknown, id?: string) => Promise<void>;
  startRun: (config: RunConfig) => Promise<string>;
  cancelRun: (id: string) => Promise<void>;
  publish: () => Promise<void>;
  reorder: (vehicleId: string, index: number, direction: number) => Promise<void>;
  deliver: (id: string) => Promise<void>;
  routeEvent: (
    vehicleId: string,
    eventType: 'VEHICLE_DEPARTED' | 'VEHICLE_DELAYED',
    minutes?: number,
  ) => Promise<void>;
  saveSettings: (settings: Settings) => Promise<void>;
  reload: () => Promise<void>;
};
const Ctx = createContext<Context | null>(null);
const reducer = (_: AppState, next: AppState) => next;
export function AppProvider({ children }: { children: ReactNode }) {
  const auth = useAuth();
  const [data, dispatch] = useReducer(reducer, undefined, createEmptyState),
    ref = useRef(data);
  const [date, setDateState] = useState(today),
    [ready, setReady] = useState(false),
    [loadError, setLoadError] = useState<string | null>(null),
    [toasts, setToasts] = useState<Toast[]>([]);
  const setDate = useCallback((value: string) => {
    if (/^\d{4}-\d{2}-\d{2}$/.test(value)) setDateState(value);
  }, []);
  const toast = useCallback((message: string, type: Toast['type'] = 'success') => {
    setToasts((t) => [...t.slice(-3), { id: uid('toast'), message, type }]);
  }, []);
  const commit = useCallback((transform: (s: AppState) => AppState) => {
    const next = transform(ref.current);
    ref.current = next;
    dispatch(next);
  }, []);
  const reload = useCallback(async () => {
    try {
      const next = storedSchema.parse(await api.snapshot(date));
      commit(() => next);
      setLoadError(null);
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : 'Veriler yüklenemedi.');
    }
  }, [commit, date]);
  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(() => {
      void reload().finally(() => {
        if (!cancelled) setReady(true);
      });
    }, 0);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [reload]);
  useEffect(() => {
    if (!toasts.length) return;
    const timer = setTimeout(() => setToasts((t) => t.slice(1)), 5000);
    return () => clearTimeout(timer);
  }, [toasts]);
  const active = data.runs.find((r) => !TERMINAL.has(r.status)),
    activeId = active?.id,
    purpose = active?.config.purpose ?? 'planning';
  useEffect(() => {
    if (!activeId) return;
    return watchRun(
      activeId,
      (run) => {
        const previous = ref.current.runs.find((r) => r.id === run.id);
        if (previous && TERMINAL.has(previous.status)) return;
        commit((s) => ({
          ...s,
          runs: s.runs.map((r) => (r.id === run.id ? run : r)),
          draft:
            run.config.purpose !== 'experiment' && run.status === 'COMPLETED' && run.result
              ? run.result
              : s.draft,
        }));
        if (TERMINAL.has(run.status)) void reload();
      },
      (message) => toast(message, 'info'),
      purpose,
    );
  }, [activeId, purpose, commit, reload, toast]);
  async function mutation(path: string, method: string, body: unknown) {
    await apiRequest(path, { method, body: JSON.stringify(body) });
    await reload();
  }
  async function saveOrder(input: unknown, id?: string) {
    auth.requirePermission('orders:write');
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
    await mutation(
      '/orders' + (id ? '/' + encodeURIComponent(id) : ''),
      id ? 'PATCH' : 'POST',
      order,
    );
    toast(id ? 'Sipariş güncellendi.' : 'Sipariş planlama listesine eklendi.');
  }
  async function importOrders(inputs: unknown[]) {
    auth.requirePermission('orders:write');
    const orders = [...ref.current.orders],
      additions: Order[] = [];
    for (const input of inputs) {
      const parsed = validateOrder(input, orders);
      if (!parsed.success) throw new Error(parsed.errors.join(' '));
      const order: Order = {
        ...parsed.data,
        id: uid('order'),
        status: 'pending',
        packageLocation: 'depot',
      };
      orders.push(order);
      additions.push(order);
    }
    await mutation('/order-imports', 'POST', { orders: additions });
    toast(additions.length + ' sipariş aktarıldı. Konumlarını doğrulayın.');
  }
  async function cancelOrder(id: string) {
    auth.requirePermission('orders:write');
    const order = ref.current.orders.find((o) => o.id === id);
    if (!order || !['pending', 'planned', 'deferred'].includes(order.status))
      throw new Error('Yalnız henüz araca yüklenmemiş sipariş iptal edilebilir.');
    await mutation('/orders/' + encodeURIComponent(id), 'DELETE', {});
    toast('Sipariş iptal edildi ve listeden silindi.');
  }
  async function deleteVehicle(id: string) {
    auth.requirePermission('fleet:write');
    await mutation('/vehicles/' + encodeURIComponent(id), 'DELETE', {});
    toast('Araç silindi.');
  }
  async function deleteRun(id: string) {
    auth.requirePermission('plans:run');
    await mutation('/runs/' + encodeURIComponent(id), 'DELETE', {});
    toast('İş geçmişten silindi.');
  }
  async function saveVehicle(input: unknown, id?: string) {
    auth.requirePermission('fleet:write');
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
    await mutation(
      '/vehicles' + (id ? '/' + encodeURIComponent(id) : ''),
      id ? 'PATCH' : 'POST',
      vehicle,
    );
    toast('Araç bilgileri kaydedildi.');
  }
  async function startRun(config: RunConfig) {
    auth.requirePermission(config.purpose === 'experiment' ? 'research:run' : 'plans:run');
    if (ref.current.runs.some((r) => !TERMINAL.has(r.status)))
      throw new Error('Önce devam eden planlama işini tamamlayın veya iptal edin.');
    if (config.purpose !== 'experiment') {
      const orders = ref.current.orders.filter(
        (o) =>
          o.date === config.date &&
          o.status !== 'cancelled' &&
          (config.orderIds === undefined || config.orderIds.includes(o.id)),
      );
      if (!orders.length && !ref.current.plan.routes.length)
        throw new Error('Plana en az bir sipariş ekleyin.');
      if (orders.some((o) => !o.locationVerified))
        throw new Error('Sipariş konumlarını önce doğrulayın.');
      if (
        !ref.current.vehicles.some(
          (v) =>
            v.available &&
            !v.deleted &&
            (config.vehicleIds === undefined || config.vehicleIds.includes(v.id)),
        )
      )
        throw new Error('Plan için en az bir kullanılabilir araç seçin.');
    }
    const run = await api.startRun(config, ref.current);
    commit((s) => ({ ...s, runs: [run, ...s.runs] }));
    toast('Planlama işi başlatıldı.', 'info');
    return run.id;
  }
  async function cancelRun(id: string) {
    const run = ref.current.runs.find((r) => r.id === id);
    auth.requirePermission(run?.config.purpose === 'experiment' ? 'research:run' : 'plans:run');
    if (!run || TERMINAL.has(run.status)) throw new Error('İptal edilebilir iş bulunamadı.');
    await mutation(
      (run.config.purpose === 'experiment' ? '/experiments/runs/' : '/planning-runs/') +
        encodeURIComponent(id) +
        '/cancel',
      'POST',
      {},
    );
    toast('İptal isteği iletildi.');
  }
  async function publish() {
    auth.requirePermission('plans:publish');
    const s = ref.current;
    if (!s.draft || !s.draft.validated) throw new Error('Doğrulanmış bir plan taslağı gerekli.');
    if (s.draft.baseVersion !== s.revision)
      throw new Error('Veriler güncellendi. Yeni bir planlama başlatın.');
    await api.publish(s);
    await reload();
    toast('Plan yayımlandı; sürücü ekranları güncellendi.');
  }
  async function reorder(vehicleId: string, index: number, direction: number) {
    auth.requirePermission('plans:run');
    const s = ref.current,
      route = s.draft?.routes.find((r) => r.vehicleId === vehicleId),
      other = index + direction;
    if (!s.draft || !route) throw new Error('Önce bir plan taslağı oluşturun.');
    if (![1, -1].includes(direction) || other < 0 || other >= route.stops.length) return;
    const stops = [route.stops[index], route.stops[other]];
    if (
      stops.some(
        (t) => t.locked || s.orders.find((o) => o.id === t.orderId)?.status === 'delivered',
      )
    )
      throw new Error('Kilitli veya teslim edilmiş durak taşınamaz.');
    await apiRequest('/plan-versions/' + s.draft.version + '/route-stops', {
      method: 'PATCH',
      headers: { 'If-Match': String(s.revision) },
      body: JSON.stringify({ vehicle_id: vehicleId, from_index: index, to_index: other }),
    });
    await reload();
    toast('Taslak sırası güncellendi.');
  }
  async function deliver(id: string) {
    auth.requirePermission('delivery:write');
    const s = ref.current,
      o = s.orders.find((o) => o.id === id);
    if (!o || !['planned', 'loaded'].includes(o.status))
      throw new Error('Bu sipariş teslimata açık değil.');
    const route = s.plan.routes.find((r) => r.stops.some((t) => t.orderId === id));
    if (auth.user?.role === 'driver' && route?.vehicleId !== auth.user.vehicleId)
      throw new Error('Bu teslimat size atanmış araca ait değil.');
    if (
      route?.stops.find((t) => s.orders.find((o) => o.id === t.orderId)?.status !== 'delivered')
        ?.orderId !== id
    )
      throw new Error('Önce rotadaki sıradaki teslimatı tamamlayın.');
    await mutation('/events', 'POST', {
      event_id: uid('event'),
      type: 'ORDER_DELIVERED',
      order_id: id,
      occurred_at: new Date().toISOString(),
    });
    toast('Teslimat kaydedildi.');
  }
  async function saveSettings(settings: Settings) {
    auth.requirePermission('settings:write');
    await mutation('/settings', 'PATCH', settings);
    toast('Ayarlar kaydedildi.');
  }
  async function routeEvent(
    vehicleId: string,
    eventType: 'VEHICLE_DEPARTED' | 'VEHICLE_DELAYED',
    minutes?: number,
  ) {
    auth.requirePermission('delivery:write');
    if (auth.user?.role === 'driver' && auth.user.vehicleId !== vehicleId)
      throw new Error('Yalnız size atanmış araç için bildirim yapabilirsiniz.');
    const s = ref.current;
    if (
      !s.vehicles.some((v) => v.id === vehicleId) ||
      !s.plan.routes.some((r) => r.vehicleId === vehicleId)
    )
      throw new Error('Araca ait yayımlanmış rota bulunamadı.');
    if (
      eventType === 'VEHICLE_DELAYED' &&
      (!Number.isInteger(minutes) || minutes! < 1 || minutes! > 240)
    )
      throw new Error('Gecikme 1 ile 240 dakika arasında olmalı.');
    if (
      eventType === 'VEHICLE_DEPARTED' &&
      s.activity.some(
        (a) =>
          a.vehicleId === vehicleId &&
          a.planVersion === s.plan.version &&
          a.eventType === eventType,
      )
    )
      throw new Error('Bu rota için yola çıkış zaten bildirildi.');
    await mutation('/events', 'POST', {
      event_id: uid('event'),
      type: eventType,
      vehicle_id: vehicleId,
      delay_minutes: minutes,
      occurred_at: new Date().toISOString(),
    });
    toast(eventType === 'VEHICLE_DELAYED' ? 'Gecikme kaydedildi.' : 'Yola çıkış kaydedildi.');
  }
  return (
    <Ctx.Provider
      value={{
        data: auth.user ? scopeState(data, auth.user) : data,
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
        deleteVehicle,
        deleteRun,
        startRun,
        cancelRun,
        publish,
        reorder,
        deliver,
        routeEvent,
        saveSettings,
        reload,
      }}
    >
      {children}
    </Ctx.Provider>
  );
}
export function useApp() {
  const value = useContext(Ctx);
  if (!value) throw new Error('AppProvider gerekli.');
  return value;
}
