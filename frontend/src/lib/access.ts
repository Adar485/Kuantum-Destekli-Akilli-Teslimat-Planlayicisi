import { z } from 'zod';
import type { AppState } from './types';
export const roles = ['admin', 'driver'] as const;
export type Role = (typeof roles)[number];
export const ROLE_LABELS: Record<Role, string> = {
  admin: 'İşletme yöneticisi',
  driver: 'Sürücü',
};
export const ROLE_DESCRIPTIONS: Record<Role, string> = {
  admin:
    'İşletme, kullanıcılar, siparişler, filo, rota planlama, yayımlama ve kuantum deneylerinin tamamı.',
  driver: 'Yalnız atanmış aracın rotası ve teslimat bildirimleri.',
};
export const userSchema = z.object({
  id: z.string().min(1),
  name: z.string().trim().min(2).max(100),
  email: z.union([z.email(), z.literal('')]),
  role: z.enum(roles),
  status: z.enum(['active', 'invited', 'disabled']),
  orgId: z.string().min(1),
  orgName: z.string().min(1),
  vehicleId: z.string().optional(),
  // Read-only visitor session ("Giriş yapmadan devam edin"); the server refuses every change.
  guest: z.boolean().optional(),
});
export type AppUser = z.infer<typeof userSchema>;
export const sessionSchema = z.object({
  user: userSchema,
  expiresAt: z.iso.datetime().nullable(),
  csrfToken: z.string().min(1),
});
export type Permission =
  | 'orders:write'
  | 'fleet:write'
  | 'plans:run'
  | 'plans:publish'
  | 'delivery:write'
  | 'research:run'
  | 'users:manage'
  | 'settings:write';
const permissions: Record<Role, Permission[]> = {
  admin: [
    'orders:write',
    'fleet:write',
    'plans:run',
    'plans:publish',
    'delivery:write',
    'research:run',
    'users:manage',
    'settings:write',
  ],
  driver: ['delivery:write'],
};
export function can(user: AppUser | null, permission: Permission) {
  return (
    !!user && !user.guest && user.status === 'active' && permissions[user.role].includes(permission)
  );
}
export function homeFor(user: AppUser) {
  return user.role === 'driver' ? '/surucu' : '/';
}
export function safeReturnTo(value: string | null, fallback = '/') {
  if (!value || !value.startsWith('/') || value.startsWith('//') || /[\\\u0000-\u001f]/.test(value))
    return fallback;
  return value;
}
export function canVisit(user: AppUser | null, path: string) {
  if (!user || user.status !== 'active') return false;
  if (['/profil', '/yetkisiz'].includes(path)) return true;
  if (user.guest && path === '/kullanicilar') return false;
  if (user.role === 'admin')
    return [
      '/',
      '/siparisler',
      '/filo',
      '/rotalar',
      '/yeniden-planlama',
      '/isler',
      '/deneyler',
      '/surucu',
      '/ayarlar',
      '/kullanicilar',
    ].includes(path);
  return user.role === 'driver' && path === '/surucu';
}
export function validateUserChange(
  input: unknown,
  users: AppUser[],
  actor: AppUser,
  vehicleIds: string[],
) {
  if (!can(actor, 'users:manage')) throw new Error('Kullanıcı yönetimi için yetkiniz yok.');
  const result = userSchema.safeParse(input);
  if (!result.success) throw new Error('Ad, e-posta, rol ve durum alanlarını kontrol edin.');
  const user = result.data;
  if (user.orgId !== actor.orgId) throw new Error('Başka işletmenin kullanıcısı düzenlenemez.');
  if (
    users.some(
      (u) =>
        u.id !== user.id &&
        u.orgId === user.orgId &&
        u.email.toLowerCase() === user.email.toLowerCase(),
    )
  )
    throw new Error('Bu e-posta adresi zaten kayıtlı.');
  if (user.role === 'driver' && (!user.vehicleId || !vehicleIds.includes(user.vehicleId)))
    throw new Error('Sürücü için geçerli bir araç seçin.');
  if (
    user.role === 'driver' &&
    users.some(
      (u) =>
        u.id !== user.id &&
        u.orgId === user.orgId &&
        u.role === 'driver' &&
        u.status === 'active' &&
        user.status === 'active' &&
        u.vehicleId === user.vehicleId,
    )
  )
    throw new Error('Bu araç başka bir aktif sürücüye atanmış.');
  const previous = users.find((u) => u.id === user.id);
  if (
    previous?.role === 'admin' &&
    previous.status === 'active' &&
    (user.role !== 'admin' || user.status !== 'active') &&
    !users.some(
      (u) =>
        u.id !== user.id && u.orgId === user.orgId && u.role === 'admin' && u.status === 'active',
    )
  )
    throw new Error('Son aktif işletme yöneticisi kapatılamaz veya rolü değiştirilemez.');
  if (user.role !== 'driver') user.vehicleId = undefined;
  return user;
}
/** Presentation scope only. Resource authorization is also enforced by the backend. */
export function scopeState(state: AppState, user: AppUser): AppState {
  if (user.role === 'driver') {
    const routes = state.plan.routes.filter((r) => r.vehicleId === user.vehicleId),
      ids = new Set(routes.flatMap((r) => r.stops.map((s) => s.orderId)));
    return {
      ...state,
      orders: state.orders.filter((o) => ids.has(o.id)),
      vehicles: state.vehicles
        .filter((v) => v.id === user.vehicleId)
        .map((v) => ({ ...v, driver: user.name })),
      plan: { ...state.plan, routes },
      draft: null,
      runs: [],
      activity: state.activity.filter((a) => a.vehicleId === user.vehicleId),
    };
  }
  return state;
}
