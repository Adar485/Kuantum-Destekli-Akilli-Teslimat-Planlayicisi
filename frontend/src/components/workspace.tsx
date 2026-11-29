'use client';
import { Suspense, useEffect, type ReactNode } from 'react';
import { usePathname, useSearchParams, useRouter } from 'next/navigation';
import { AppProvider } from './provider';
import { Shell } from './shell';
import { AuthProvider, useAuth } from './auth-provider';
import { canVisit, homeFor, safeReturnTo } from '@/lib/access';
import { ForbiddenPage } from './access-pages';
function RouteBoundary({ children }: { children: ReactNode }) {
  const path = usePathname(),
    params = useSearchParams();
  return <div key={path + '?' + params.toString()}>{children}</div>;
}
function AccessGate({ children }: { children: ReactNode }) {
  const { user, status } = useAuth();
  const path = usePathname(),
    params = useSearchParams(),
    router = useRouter();
  const isPublic = [
    '/giris',
    '/kaydol',
    '/sifremi-unuttum',
    '/sifre-sifirla',
    '/eposta-dogrula',
    '/hesap-destegi',
  ].includes(path);
  useEffect(() => {
    if (status === 'loading') return;
    if (!user && !isPublic) {
      router.replace(
        '/giris?next=' + encodeURIComponent(path + (params.size ? '?' + params.toString() : '')),
      );
      return;
    }
    if (user && (path === '/giris' || (path === '/' && homeFor(user) !== '/'))) {
      const next = safeReturnTo(params.get('next'), homeFor(user));
      router.replace(canVisit(user, next) ? next : homeFor(user));
    }
  }, [user, status, isPublic, path, params, router]);
  if (status === 'loading') return <div className="boot-screen">Oturumunuz kontrol ediliyor…</div>;
  if (isPublic) return children;
  if (!user) return <div className="boot-screen">Giriş ekranına yönlendiriliyorsunuz…</div>;
  return (
    <AppProvider key={user.id + ':' + user.orgId}>
      <Shell>
        <RouteBoundary>{canVisit(user, path) ? children : <ForbiddenPage />}</RouteBoundary>
      </Shell>
    </AppProvider>
  );
}
export default function Workspace({ children }: { children: ReactNode }) {
  return (
    <AuthProvider>
      <Suspense fallback={<div className="boot-screen">Ekran hazırlanıyor…</div>}>
        <AccessGate>{children}</AccessGate>
      </Suspense>
    </AuthProvider>
  );
}
