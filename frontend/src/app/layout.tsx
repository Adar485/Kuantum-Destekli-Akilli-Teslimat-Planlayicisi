import type { Metadata, Viewport } from 'next';
import { Application } from '@/components/application';
import localFont from 'next/font/local';
import './globals.css';
import './access.css';
import './theme.css';
import './auth.css';
import 'maplibre-gl/dist/maplibre-gl.css';
const dmSans = localFont({
  src: '../../public/fonts/dm-sans-variable.ttf',
  weight: '400 750',
  display: 'swap',
  variable: '--font-dm-sans',
});
export const metadata: Metadata = {
  title: { default: 'Genel bakış · QUANTUM Delivery', template: '%s · QUANTUM Delivery' },
  description:
    'Kuantum destekli akıllı teslimat planlayıcısı. Sipariş, filo, rota ve yeniden planlama çalışma alanı.',
  applicationName: 'QUANTUM Smart Delivery Planner',
  referrer: 'no-referrer',
  robots: { index: false, follow: false },
};
export const viewport: Viewport = { width: 'device-width', initialScale: 1, themeColor: '#4f46e5' };
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="tr" data-scroll-behavior="smooth">
      <body className={dmSans.className}>
        <Application>{children}</Application>
      </body>
    </html>
  );
}
