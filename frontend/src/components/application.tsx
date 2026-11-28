'use client';
import dynamic from 'next/dynamic';
import type { ReactNode } from 'react';
// Mount the authenticated workspace after the client
// boundary so session-dependent screens render with a consistent identity.
const Workspace = dynamic(() => import('./workspace'), {
  ssr: false,
  loading: () => <div className="boot-screen">Çalışma alanı hazırlanıyor…</div>,
});
export function Application({ children }: { children: ReactNode }) {
  return <Workspace>{children}</Workspace>;
}
