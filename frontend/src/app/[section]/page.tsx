import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { OrdersPage } from '@/components/orders-page';
import { FleetPage } from '@/components/fleet-page';
import { RoutesPage } from '@/components/routes-page';
import { ReplanningPage } from '@/components/replanning-page';
import { JobsPage } from '@/components/jobs-page';
import { ExperimentsPage } from '@/components/experiments-page';
import { DriverPage } from '@/components/driver-page';
import { SettingsPage } from '@/components/settings-page';
import {
  LoginPage,
  RegisterPage,
  ForgotPasswordPage,
  ResetPasswordPage,
  VerifyEmailPage,
  AccountHelpPage,
  ForbiddenPage,
  ProfilePage,
} from '@/components/access-pages';
import { UsersPage } from '@/components/users-page';
const pages = {
  giris: { title: 'Giriş', component: LoginPage },
  kaydol: { title: 'Kaydol', component: RegisterPage },
  'eposta-dogrula': { title: 'E-posta doğrulama', component: VerifyEmailPage },
  'sifremi-unuttum': { title: 'Şifremi unuttum', component: ForgotPasswordPage },
  'sifre-sifirla': { title: 'Şifre yenileme', component: ResetPasswordPage },
  'hesap-destegi': { title: 'Hesap desteği', component: AccountHelpPage },
  yetkisiz: { title: 'Yetkisiz erişim', component: ForbiddenPage },
  profil: { title: 'Profilim', component: ProfilePage },
  kullanicilar: { title: 'Kullanıcılar ve roller', component: UsersPage },
  siparisler: { title: 'Siparişler', component: OrdersPage },
  filo: { title: 'Araç filosu', component: FleetPage },
  rotalar: { title: 'Rota planlama', component: RoutesPage },
  'yeniden-planlama': { title: 'Yeniden planlama', component: ReplanningPage },
  isler: { title: 'İş takibi', component: JobsPage },
  deneyler: { title: 'Deney laboratuvarı', component: ExperimentsPage },
  surucu: { title: 'Sürücü ekranı', component: DriverPage },
  ayarlar: { title: 'Ayarlar', component: SettingsPage },
};
type PageKey = keyof typeof pages;
export function generateStaticParams() {
  return Object.keys(pages).map((section) => ({ section }));
}
export async function generateMetadata({
  params,
}: {
  params: Promise<{ section: string }>;
}): Promise<Metadata> {
  const { section } = await params;
  return { title: section in pages ? pages[section as PageKey].title : 'Sayfa bulunamadı' };
}
export default async function Page({ params }: { params: Promise<{ section: string }> }) {
  const { section } = await params;
  if (!(section in pages)) notFound();
  const Component = pages[section as PageKey].component;
  return <Component />;
}
