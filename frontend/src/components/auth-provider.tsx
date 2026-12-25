'use client';
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { z } from 'zod';
import { useRouter } from 'next/navigation';
import { apiRequest, authRequest, setCsrfToken } from '@/lib/api';
import {
  can,
  sessionSchema,
  userSchema,
  validateUserChange,
  type AppUser,
  type Permission,
} from '@/lib/access';
type Status = 'loading' | 'authenticated' | 'guest';
type AuthContext = {
  user: AppUser | null;
  users: AppUser[];
  status: Status;
  error: string | null;
  expiresAt: string | null;
  login: (email: string, password: string) => Promise<AppUser>;
  guestLogin: () => Promise<AppUser>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
  renewSession: () => Promise<void>;
  saveUser: (input: AppUser, vehicleIds: string[]) => Promise<void>;
  loadUsers: () => Promise<void>;
  requirePermission: (permission: Permission) => void;
  updateProfile: (name: string) => Promise<void>;
};
const Context = createContext<AuthContext | null>(null);
export function AuthProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<AppUser | null>(null),
    [users, setUsers] = useState<AppUser[]>([]),
    [status, setStatus] = useState<Status>('loading'),
    [error, setError] = useState<string | null>(null),
    [expiresAt, setExpiresAt] = useState<string | null>(null);
  const userRef = useRef(user),
    usersRef = useRef(users),
    expiryRef = useRef(expiresAt);
  const accept = useCallback((next: AppUser | null, expiry: string | null) => {
    userRef.current = next;
    expiryRef.current = expiry;
    setUser(next);
    setExpiresAt(expiry);
    setStatus(next ? 'authenticated' : 'guest');
    if (!next) {
      usersRef.current = [];
      setUsers([]);
      setCsrfToken(null);
    }
  }, []);
  const acceptSession = useCallback(
    (input: unknown) => {
      const session = sessionSchema.parse(input);
      if (session.user.status !== 'active' || (session.expiresAt !== null && Date.parse(session.expiresAt) <= Date.now()))
        throw new Error('Hesabınız etkin değil veya oturumunuz sona erdi.');
      setCsrfToken(session.csrfToken);
      accept(session.user, session.expiresAt);
      setError(null);
      return session.user;
    },
    [accept],
  );
  const refresh = useCallback(async () => {
    try {
      acceptSession(await apiRequest('/auth/session'));
    } catch {
      accept(null, null);
    }
  }, [accept, acceptSession]);
  useEffect(() => {
    // Retire the old browser-only workspace; these records never authenticate a user.
    try {
      localStorage.removeItem('quantum-delivery.demo.v1');
      localStorage.removeItem('quantum-delivery.users.v1');
      sessionStorage.removeItem('quantum-delivery.session.v1');
      sessionStorage.removeItem('quantum-delivery.demo.v1.date');
    } catch {}
    const timer = setTimeout(() => void refresh(), 0);
    return () => clearTimeout(timer);
  }, [refresh]);
  useEffect(() => {
    if (!user || !expiresAt) return;
    const expire = () => {
      if (expiryRef.current && Date.parse(expiryRef.current) <= Date.now()) {
        setError('Oturumunuzun süresi doldu. Yeniden giriş yapın.');
        accept(null, null);
        router.replace('/giris?reason=expired');
      }
    };
    const timer = setTimeout(expire, Math.max(0, Date.parse(expiresAt) - Date.now()));
    window.addEventListener('focus', expire);
    return () => {
      clearTimeout(timer);
      window.removeEventListener('focus', expire);
    };
  }, [user, expiresAt, accept, router]);
  useEffect(() => {
    const expired = () => {
      setError('Oturumunuzun süresi doldu. Yeniden giriş yapın.');
      accept(null, null);
    };
    window.addEventListener('auth:expired', expired);
    return () => window.removeEventListener('auth:expired', expired);
  }, [accept]);
  async function login(email: string, password: string) {
    const result = await authRequest('/auth/login', {
      email: email.trim().toLowerCase(),
      password,
    });
    return acceptSession(result);
  }
  async function guestLogin() {
    return acceptSession(await authRequest('/auth/guest', {}));
  }
  async function logout() {
    await apiRequest('/auth/logout', { method: 'POST', body: '{}' });
    accept(null, null);
    setError(null);
  }
  async function renewSession() {
    if (!userRef.current || (expiryRef.current !== null && Date.parse(expiryRef.current) <= Date.now()))
      throw new Error('Oturumunuz sona erdi. Yeniden giriş yapın.');
    await apiRequest('/auth/refresh', { method: 'POST', body: '{}' });
    acceptSession(await apiRequest('/auth/session'));
  }
  const requirePermission = useCallback((permission: Permission) => {
    if (!userRef.current || (expiryRef.current !== null && Date.parse(expiryRef.current) <= Date.now()))
      throw new Error('Oturumunuz sona erdi. Yeniden giriş yapın.');
    if (!can(userRef.current, permission)) throw new Error('Bu işlem için yetkiniz yok.');
  }, []);
  const loadUsers = useCallback(async () => {
    requirePermission('users:manage');
    const raw: Record<string, unknown>[] = [];
    for (let page = 1; ; page++) {
      const response = await apiRequest<unknown>('/users?page=' + page + '&page_size=200');
      if (Array.isArray(response)) {
        raw.push(...response);
        break;
      }
      const result = response as { items: Record<string, unknown>[]; total: number };
      raw.push(...result.items);
      if (!result.items.length || raw.length >= result.total) break;
    }
    const directory = z.array(userSchema).parse(
      raw.map((entry: Record<string, unknown>) =>
        'full_name' in entry
          ? {
              id: entry.id,
              name: entry.full_name,
              email: entry.email ?? '',
              role: String(entry.role).toLowerCase(),
              status: entry.status,
              orgId: entry.org_id,
              orgName: entry.org_name,
              vehicleId: entry.vehicle_id ?? undefined,
            }
          : entry,
      ),
    );
    usersRef.current = directory;
    setUsers(directory);
  }, [requirePermission]);
  async function saveUser(input: AppUser, vehicleIds: string[]) {
    requirePermission('users:manage');
    const next = validateUserChange(input, usersRef.current, userRef.current!, vehicleIds);
    const exists = usersRef.current.some((u) => u.id === next.id);
    await apiRequest(exists ? '/users/' + encodeURIComponent(next.id) : '/users/invitations', {
      method: exists ? 'PATCH' : 'POST',
      body: JSON.stringify(next),
    });
    await loadUsers();
    await refresh();
  }
  async function updateProfile(name: string) {
    const value = z.string().trim().min(2).max(100).parse(name);
    if (!userRef.current) throw new Error('Giriş yapmanız gerekiyor.');
    await apiRequest('/auth/profile', { method: 'PATCH', body: JSON.stringify({ name: value }) });
    acceptSession(await apiRequest('/auth/session'));
  }
  return (
    <Context.Provider
      value={{
        user,
        users,
        status,
        error,
        expiresAt,
        login,
        guestLogin,
        logout,
        refresh,
        renewSession,
        saveUser,
        loadUsers,
        requirePermission,
        updateProfile,
      }}
    >
      {children}
    </Context.Provider>
  );
}
export function useAuth() {
  const value = useContext(Context);
  if (!value) throw new Error('AuthProvider gerekli.');
  return value;
}
