'use client';
import { Suspense, type ReactNode } from 'react';
import { usePathname, useSearchParams } from 'next/navigation';
import { AppProvider } from './provider';
import { Shell } from './shell';
function RouteBoundary({ children }: { children: ReactNode }) {
  const path = usePathname(),
    params = useSearchParams();
  return <div key={path + '?' + params.toString()}>{children}</div>;
}
export default function Workspace({ children }: { children: ReactNode }) {
  return (
    <AppProvider>
      <Suspense fallback={<div className="boot-screen">Ekran hazırlanıyor…</div>}>
        <Shell>
          <RouteBoundary>{children}</RouteBoundary>
        </Shell>
      </Suspense>
    </AppProvider>
  );
}
