'use client';
import { useEffect, useState, type ReactNode } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import {
  Activity,
  ArrowRight,
  Atom,
  Bell,
  BookOpen,
  CalendarDays,
  Check,
  ChevronDown,
  CircleHelp,
  Command,
  FlaskConical,
  LayoutDashboard,
  Menu,
  Package,
  Route,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  Truck,
  UserRound,
  Workflow,
  X,
} from 'lucide-react';
import { useApp } from './provider';
import { IconButton, Modal, Tag, Button } from './ui';
import { dateLabel, timeLabel } from '@/lib/format';
import { useAuth } from './auth-provider';
import { can, canVisit, ROLE_LABELS } from '@/lib/access';
import { initials } from '@/lib/format';
import { LogOut, Users } from 'lucide-react';
export const navigation = [
  { href: '/', label: 'Genel bakış', icon: LayoutDashboard },
  { href: '/siparisler', label: 'Siparişler', icon: Package },
  { href: '/filo', label: 'Araç filosu', icon: Truck },
  { href: '/rotalar', label: 'Rota planlama', icon: Route },
  { href: '/yeniden-planlama', label: 'Yeniden planlama', icon: Workflow },
  { href: '/isler', label: 'İş takibi', icon: Activity },
  { href: '/deneyler', label: 'Deney laboratuvarı', icon: FlaskConical },
  { href: '/surucu', label: 'Sürücü ekranı', icon: UserRound },
  { href: '/kullanicilar', label: 'Kullanıcılar ve roller', icon: Users },
  { href: '/profil', label: 'Profilim', icon: UserRound },
];
export function Shell({ children }: { children: ReactNode }) {
  const { data, date, setDate, ready, loadError, reload, toasts, dismiss, toast } = useApp();
  const { user, logout } = useAuth();
  const currentUser = user!;
  const path = usePathname();
  const router = useRouter();
  const [mobile, setMobile] = useState(false),
    [search, setSearch] = useState(false),
    [query, setQuery] = useState(''),
    [notifications, setNotifications] = useState(false),
    [help, setHelp] = useState(false);
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault();
        setSearch((s) => !s);
      }
      if (e.key === 'Escape') {
        setMobile(false);
        setNotifications(false);
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, []);
  const current = navigation.find((n) => n.href === path)?.label ?? 'Çalışma alanı ayarları';
  const pending = data.orders.filter((o) => o.status === 'pending').length;
  return (
    <>
      <a className="skip-link" href="#main-content">
        İçeriğe geç
      </a>
      <div className="app-shell">
        {mobile && (
          <button
            className="mobile-shade"
            aria-label="Menüyü kapat"
            onClick={() => setMobile(false)}
          />
        )}
        <aside className={`sidebar ${mobile ? 'sidebar-open' : ''}`} aria-label="Ana menü">
          <Link
            href="/"
            className="brand"
            aria-label="QUANTUM Delivery ana sayfa"
            onClick={() => setMobile(false)}
          >
            <span className="brand-mark">
              <Atom size={27} strokeWidth={1.7} />
            </span>
            <span>
              QUANTUM<span className="brand-sub">DELIVERY PLANNER</span>
            </span>
            <span className="brand-dot" />
          </Link>
          <Link
            href={can(currentUser, 'settings:write') ? '/ayarlar' : '/profil'}
            className="workspace"
            onClick={() => setMobile(false)}
          >
            <span className="workspace-avatar">AL</span>
            <span>
              <strong>{data.settings.organization}</strong>
              <small>{ROLE_LABELS[currentUser.role]}</small>
            </span>
            <ChevronDown size={14} />
          </Link>
          <div className="nav-caption">ÇALIŞMA ALANI</div>
          <nav>
            {navigation
              .slice(0, 6)
              .filter((n) => canVisit(currentUser, n.href))
              .map((n) => (
                <Link
                  key={n.href}
                  href={n.href}
                  className={`nav-item ${path === n.href ? 'active' : ''}`}
                  onClick={() => setMobile(false)}
                >
                  <n.icon size={18} />
                  <span>{n.label}</span>
                  {n.href === '/siparisler' && pending > 0 && (
                    <span className="nav-count">{pending}</span>
                  )}
                  {n.href === '/isler' &&
                    data.runs.some(
                      (r) => !['COMPLETED', 'FAILED', 'CANCELLED', 'STALE'].includes(r.status),
                    ) && <span className="live-dot" />}
                </Link>
              ))}
          </nav>
          <div className="nav-caption nav-caption-second">EKİP VE ARAŞTIRMA</div>
          <nav>
            {navigation
              .slice(6)
              .filter((n) => canVisit(currentUser, n.href))
              .map((n) => (
                <Link
                  key={n.href}
                  href={n.href}
                  className={`nav-item ${path === n.href ? 'active' : ''}`}
                  onClick={() => setMobile(false)}
                >
                  <n.icon size={18} />
                  <span>{n.label}</span>
                  {n.href === '/deneyler' && <span className="nav-beta">LAB</span>}
                </Link>
              ))}
          </nav>
          <div className="sidebar-bottom">
            {can(currentUser, 'plans:run') && (
              <div className="sidebar-tip">
                <span className="tip-icon">
                  <Sparkles size={18} />
                </span>
                <strong>Daha az yol. Daha iyi plan.</strong>
                <p>Operasyonu planlayın, alternatifleri karşılaştırın.</p>
                <Link href="/yeniden-planlama">
                  Planlamayı keşfet <ArrowRight size={14} />
                </Link>
              </div>
            )}
            {can(currentUser, 'settings:write') && (
              <Link
                href="/ayarlar"
                className={`nav-item ${path === '/ayarlar' ? 'active' : ''}`}
                onClick={() => setMobile(false)}
              >
                <Settings2 size={18} />
                <span>Ayarlar</span>
              </Link>
            )}
            <button className="nav-item" onClick={() => setHelp(true)}>
              <CircleHelp size={18} />
              <span>Yardım ve kısayollar</span>
              <span className="shortcut">?</span>
            </button>
            <div className="sidebar-user">
              <span className="user-avatar">{initials(currentUser.name)}</span>
              <span>
                <strong>{currentUser.name}</strong>
                <small>
                  {currentUser.guest ? 'Salt okunur misafir' : ROLE_LABELS[currentUser.role]}
                </small>
              </span>
              <Link href="/profil" aria-label="Profilimi aç">
                <Settings2 size={16} />
              </Link>
            </div>
          </div>
        </aside>
        <div className="main-shell">
          <header className="topbar">
            <div className="breadcrumb">
              <IconButton
                icon={Menu}
                label="Gezinme menüsünü aç"
                className="mobile-menu"
                onClick={() => setMobile(true)}
              />
              <span>Çalışma alanı</span>
              <span className="breadcrumb-slash">/</span>
              <strong>{current}</strong>
            </div>
            <div className="topbar-right">
              <button className="global-search" onClick={() => setSearch(true)}>
                <Search size={16} />
                <span>Hızlı ara...</span>
                <kbd>
                  <Command size={10} /> K
                </kbd>
              </button>
              <span className="topbar-divider" />
              <div className="notifications-wrap">
                <IconButton
                  icon={Bell}
                  label="Bildirimleri aç"
                  onClick={() => setNotifications((s) => !s)}
                />
                {data.settings.notifications && <span className="notification-dot" />}
                {notifications && (
                  <div className="notifications-popover">
                    <div className="popover-title">
                      Bildirimler<Tag>{data.activity.length}</Tag>
                    </div>
                    {data.activity.slice(0, 5).map((a) => (
                      <div className="notification-item" key={a.id}>
                        <span className="activity-dot" />
                        <div>
                          <strong>{a.title}</strong>
                          <p>{a.detail}</p>
                          <small>{timeLabel(a.at)}</small>
                        </div>
                      </div>
                    ))}
                    <button className="text-link" onClick={() => setNotifications(false)}>
                      Bildirimleri kapat <Check size={14} />
                    </button>
                  </div>
                )}
              </div>
              <Link href="/profil" className="top-avatar" aria-label="Profil ayarlarını aç">
                {initials(currentUser.name)}
              </Link>
              <IconButton
                icon={LogOut}
                label="Oturumu kapat"
                onClick={async () => {
                  try {
                    await logout();
                    router.replace('/giris');
                  } catch (e) {
                    toast((e as Error).message, 'error');
                  }
                }}
              />
            </div>
          </header>
          <main id="main-content" tabIndex={-1} className="main-content">
            <div className="context-bar">
              <div>
                <span className="live-dot" />
                {user?.orgName}
                <span className="context-dot">·</span>
                <span className="context-location">
                  {data.settings.depotName || 'Dağıtım merkezi tanımlanmadı'}
                </span>
              </div>
              <label className="date-picker">
                <CalendarDays size={15} />
                <span>{dateLabel(date)}</span>
                <ChevronDown size={13} />
                <input
                  aria-label="Operasyon tarihi"
                  type="date"
                  value={date}
                  onChange={(e) => {
                    if (e.target.value) setDate(e.target.value);
                  }}
                />
              </label>
            </div>
            {!ready ? (
              <div className="page-loading">
                <div className="skeleton skeleton-title" />
                <div className="loading-grid">
                  {[1, 2, 3, 4].map((n) => (
                    <div key={n} className="skeleton skeleton-stat" />
                  ))}
                </div>
                <div className="skeleton skeleton-map" />
              </div>
            ) : loadError ? (
              <div className="connection-error">
                <ShieldCheck size={36} />
                <h1>Çalışma alanına bağlanılamadı</h1>
                <p>{loadError}</p>
                <Button onClick={() => void reload()}>Yeniden dene</Button>
              </div>
            ) : (
              children
            )}
            <footer className="page-footer">
              <span>
                <Atom size={13} /> QUANTUM Smart Delivery Planner
              </span>
              <span>
                İşletme çalışma alanı
                <span className="footer-dot">·</span>v0.1
              </span>
            </footer>
          </main>
        </div>
      </div>
      <div className="toast-region" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast toast-${t.type}`}>
            <span>{t.type === 'success' ? <Check size={18} /> : <Bell size={18} />}</span>
            <p>{t.message}</p>
            <IconButton icon={X} label="Bildirimi kapat" onClick={() => dismiss(t.id)} />
          </div>
        ))}
      </div>
      {search && (
        <Modal
          title="Çalışma alanında ara"
          description="Sipariş numarası, müşteri, araç veya ekran adı yazın."
          onClose={() => setSearch(false)}
        >
          <div className="modal-body">
            <div className="search-input search-large">
              <Search size={19} />
              <input
                autoFocus
                aria-label="Genel arama"
                placeholder="Örn. Moda veya 34 QD 101"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
              <kbd>ESC</kbd>
            </div>
            <div className="search-results">
              {navigation
                .filter((n) => canVisit(currentUser, n.href))
                .filter(
                  (n) =>
                    !query ||
                    n.label.toLocaleLowerCase('tr-TR').includes(query.toLocaleLowerCase('tr-TR')),
                )
                .slice(0, query ? 3 : 5)
                .map((n) => (
                  <button
                    key={n.href}
                    onClick={() => {
                      setSearch(false);
                      router.push(n.href);
                    }}
                  >
                    <n.icon size={18} />
                    <span>
                      {n.label}
                      <small>Ekrana git</small>
                    </span>
                    <ArrowRight size={15} />
                  </button>
                ))}
              {query &&
                canVisit(currentUser, '/siparisler') &&
                data.orders
                  .filter((o) =>
                    `${o.externalId} ${o.customer} ${o.district}`
                      .toLocaleLowerCase('tr-TR')
                      .includes(query.toLocaleLowerCase('tr-TR')),
                  )
                  .slice(0, 6)
                  .map((o) => (
                    <button
                      key={o.id}
                      onClick={() => {
                        setSearch(false);
                        router.push('/siparisler?q=' + encodeURIComponent(o.externalId));
                      }}
                    >
                      <Package size={18} />
                      <span>
                        {o.customer}
                        <small>
                          {o.externalId} · {o.district}
                        </small>
                      </span>
                      <ArrowRight size={15} />
                    </button>
                  ))}
              {query &&
                canVisit(currentUser, '/filo') &&
                data.vehicles
                  .filter((v) =>
                    `${v.plate} ${v.driver}`
                      .toLocaleLowerCase('tr-TR')
                      .includes(query.toLocaleLowerCase('tr-TR')),
                  )
                  .map((v) => (
                    <button
                      key={v.id}
                      onClick={() => {
                        setSearch(false);
                        router.push('/filo?q=' + encodeURIComponent(v.plate));
                      }}
                    >
                      <Truck size={18} />
                      <span>
                        {v.plate}
                        <small>{v.driver}</small>
                      </span>
                      <ArrowRight size={15} />
                    </button>
                  ))}
            </div>
          </div>
        </Modal>
      )}
      {help && (
        <Modal
          title="Birlikte daha iyi planlayalım"
          description="Teslimat planlayıcısını kullanmaya başlamak için kısa bir rehber."
          onClose={() => setHelp(false)}
        >
          <div className="modal-body help-content">
            <div>
              <Package />
              <span>
                <strong>1. Siparişlerinizi hazırlayın</strong>
                <p>Formla ekleyin veya CSV aktarın. Adres koordinatlarını kontrol edin.</p>
              </span>
            </div>
            <div>
              <Truck />
              <span>
                <strong>2. Filonuzu tanımlayın</strong>
                <p>Ağırlık ve hacim sınırlarını ayrı girin.</p>
              </span>
            </div>
            <div>
              <Route />
              <span>
                <strong>3. Planı oluşturup inceleyin</strong>
                <p>Rota planlama ekranından işi başlatın. Kontrol edilmiş taslağı yayımlayın.</p>
              </span>
            </div>
            <div>
              <BookOpen />
              <span>
                <strong>Hesap ve erişim</strong>
                <p>
                  Ekran ve işlemler hesabınıza atanmış role göre açılır. Kullanıcı ve araç atamaları
                  için işletme yöneticinize başvurabilirsiniz.
                </p>
              </span>
            </div>
            <div className="keyboard-row">
              <span>Hızlı arama</span>
              <kbd>Ctrl / ⌘ + K</kbd>
            </div>
            <div className="keyboard-row">
              <span>Pencereyi kapat</span>
              <kbd>Esc</kbd>
            </div>
          </div>
        </Modal>
      )}
    </>
  );
}
