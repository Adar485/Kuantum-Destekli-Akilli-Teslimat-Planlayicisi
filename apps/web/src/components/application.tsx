'use client';
import dynamic from 'next/dynamic';
import type { ReactNode } from 'react';
// This workspace restores browser-local demo data. Render it after the client
// boundary rather than racing localStorage hydration against streamed pages.
const Workspace = dynamic(() => import('./workspace'), {
  ssr: false,
  loading: () => <div className="boot-screen">Çalışma alanı hazırlanıyor…</div>,
});
export function Application({ children }: { children: ReactNode }) {
  return <Workspace>{children}</Workspace>;
}
