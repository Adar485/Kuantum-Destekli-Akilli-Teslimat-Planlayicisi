'use client';
import { useEffect, useId, useState, type FormEvent, type ReactNode } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import {
  ArrowRight,
  ArrowLeft,
  Atom,
  Building2,
  Check,
  Eye,
  EyeOff,
  LogOut,
  Mail,
  ShieldCheck,
  Truck,
  UserRound,
} from 'lucide-react';
import { apiRequest, authRequest } from '@/lib/api';
import {
  ROLE_LABELS,
  ROLE_DESCRIPTIONS,
  roles,
  homeFor,
  safeReturnTo,
  canVisit,
  type Role,
} from '@/lib/access';
import { initials } from '@/lib/format';
import { useAuth } from './auth-provider';
import { Button, ErrorNote, Field, Tag, PageHeading } from './ui';
const icons = { admin: Building2, driver: Truck };
import { LoginShowcase } from './login-showcase';
function AuthLayout({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <div className="auth-page">
      <main className="auth-main">
        <Link href="/giris" className="auth-brand" aria-label="QUANTUM giriş">
          <span className="auth-brand-mark" aria-hidden="true">
            <Atom size={18} />
          </span>
          <span>
            QUANTUM<small>DELIVERY PLANNER</small>
          </span>
        </Link>
        <div className="auth-login">
          <h1>{title}</h1>
          <p>{description}</p>
          {children}
        </div>
        <footer>
          QUANTUM Smart Delivery Planner<span>Akıllı teslimat yönetimi</span>
        </footer>
      </main>
      <LoginShowcase />
    </div>
  );
}
function PasswordField({
  label,
  name,
  autoComplete,
  newPassword = false,
}: {
  label: string;
  name: string;
  autoComplete: string;
  newPassword?: boolean;
}) {
  const id = useId(),
    [visible, setVisible] = useState(false);
  return (
    <div className="field password-field">
      <label htmlFor={id}>{label}</label>
      <div className="password-input">
        <input
          id={id}
          name={name}
          type={visible ? 'text' : 'password'}
          required
          minLength={newPassword ? 12 : 1}
          maxLength={128}
          autoComplete={autoComplete}
          aria-describedby={newPassword ? id + '-hint' : undefined}
        />
        <button
          type="button"
          aria-label={visible ? 'Şifreyi gizle' : 'Şifreyi göster'}
          aria-pressed={visible}
          onClick={() => setVisible(!visible)}
        >
          {visible ? <EyeOff size={18} /> : <Eye size={18} />}
        </button>
      </div>
      {newPassword && <small id={id + '-hint'}>En az 12 karakter kullanın.</small>}
    </div>
  );
}
export function LoginPage() {
  const auth = useAuth(),
    params = useSearchParams(),
    router = useRouter();
  const [error, setError] = useState(''),
    [busy, setBusy] = useState(false),
    [guestBusy, setGuestBusy] = useState(false);
  async function continueAsGuest() {
    setError('');
    setGuestBusy(true);
    try {
      const user = await auth.guestLogin();
      router.replace(homeFor(user));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setGuestBusy(false);
    }
  }
  async function login(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');
    setBusy(true);
    const form = e.currentTarget,
      f = new FormData(form);
    try {
      const user = await auth.login(String(f.get('email')), String(f.get('password')));
      form.reset();
      const next = safeReturnTo(params.get('next'), homeFor(user));
      router.replace(canVisit(user, next) ? next : homeFor(user));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <AuthLayout
      title="Operasyon paneline giriş yapın"
      description="Siparişleri, filoyu ve klasik ile kuantum rota planlamasını tek ekrandan yönetin."
    >
      {auth.error && <ErrorNote>{auth.error}</ErrorNote>}
      {error && <ErrorNote>{error}</ErrorNote>}
      {params.get('reset') === 'success' && (
        <p className="auth-success" role="status">
          <Check size={18} />
          Şifreniz güncellendi. Yeni şifrenizle giriş yapabilirsiniz.
        </p>
      )}
      <form onSubmit={login} className="auth-form">
        <Field label="E-posta adresi">
          <input name="email" type="email" required maxLength={254} autoComplete="username" />
        </Field>
        <PasswordField label="Şifre" name="password" autoComplete="current-password" />
        <div className="auth-form-links">
          <Link href="/sifremi-unuttum">Şifreni mi unuttun?</Link>
        </div>
        <Button type="submit" icon={ArrowRight} className="full-width" loading={busy}>
          Giriş yap
        </Button>
      </form>
      <div className="auth-divider" role="presentation">
        <span>veya</span>
      </div>
      <Button
        variant="secondary"
        icon={UserRound}
        className="full-width auth-guest"
        loading={guestBusy}
        onClick={() => void continueAsGuest()}
      >
        Giriş yapmadan devam edin
      </Button>
      <p className="auth-guest-note">
        Misafir olarak verileri görüntüleyebilirsiniz; değişiklik yapamaz, planlama başlatamazsınız.
      </p>
      <p className="auth-switch">
        Henüz hesabınız yok mu? <Link href="/kaydol">Kaydol</Link>
      </p>
    </AuthLayout>
  );
}
export function RegisterPage() {
  const [role, setRole] = useState<Role | ''>(''),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [sent, setSent] = useState(false);
  const [organizations, setOrganizations] = useState<{ id: string; name: string }[] | null>(null);
  useEffect(() => {
    let active = true;
    void apiRequest<{ id: string; name: string }[]>('/auth/registration-organizations')
      .then((result) => {
        if (active) setOrganizations(result);
      })
      .catch((e) => {
        if (active) {
          setOrganizations([]);
          setError(e.message);
        }
      });
    return () => {
      active = false;
    };
  }, []);
  async function register(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');
    const form = e.currentTarget,
      f = new FormData(form);
    if (f.get('password') !== f.get('confirmPassword')) {
      setError('Şifreler eşleşmiyor.');
      return;
    }
    if (!role) {
      setError('Hesap rolünüzü seçin.');
      return;
    }
    const orgId = organizations?.length === 1 ? organizations[0].id : String(f.get('orgId') ?? '');
    if (!orgId) {
      setError('Başvuracağınız işletmeyi seçin.');
      return;
    }
    setBusy(true);
    try {
      await authRequest('/auth/register', {
        name: String(f.get('name')).trim(),
        email: String(f.get('email')).trim().toLowerCase(),
        password: String(f.get('password')),
        requested_role: role,
        org_id: orgId,
      });
      form.reset();
      setSent(true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <AuthLayout
      title="Hesabınızı oluşturun"
      description="Ekibinize katılın; teslimat operasyonunda üstleneceğiniz rolü seçin."
    >
      {sent ? (
        <div className="auth-result" role="status">
          <Check size={26} />
          <h2>Kayıt talebiniz alındı</h2>
          <p>
            Hesabınız oluşturuldu. Yönetici onayından sonra kayıt şifrenizle giriş yapabilirsiniz.
          </p>
          <Link href="/giris" className="button button-primary">
            Giriş ekranına dön
            <ArrowRight size={16} />
          </Link>
        </div>
      ) : (
        <form className="auth-form" onSubmit={register}>
          {error && <ErrorNote>{error}</ErrorNote>}
          {organizations && organizations.length > 1 && (
            <Field label="Başvurulan işletme">
              <select name="orgId" required defaultValue="">
                <option value="" disabled>
                  İşletme seçin
                </option>
                {organizations.map((org) => (
                  <option key={org.id} value={org.id}>
                    {org.name}
                  </option>
                ))}
              </select>
            </Field>
          )}
          {organizations?.length === 0 && !error && (
            <ErrorNote>
              Kayıt alabilecek bir işletme bulunmuyor. İşletme yöneticinizle görüşün.
            </ErrorNote>
          )}
          <Field label="Ad soyad">
            <input name="name" required minLength={2} maxLength={100} autoComplete="name" />
          </Field>
          <Field label="E-posta adresi">
            <input name="email" required type="email" maxLength={254} autoComplete="email" />
          </Field>
          <Field label="Hesap rolü">
            <select
              name="role"
              required
              value={role}
              onChange={(e) => setRole(e.target.value as Role)}
            >
              <option value="" disabled>
                Rolünüzü seçin
              </option>
              {roles.map((r) => (
                <option key={r} value={r}>
                  {ROLE_LABELS[r]}
                </option>
              ))}
            </select>
          </Field>
          {role && (
            <p className="auth-role-description">
              <ShieldCheck size={16} />
              {ROLE_DESCRIPTIONS[role]}
            </p>
          )}
          <PasswordField label="Şifre" name="password" autoComplete="new-password" newPassword />
          <PasswordField label="Şifre tekrar" name="confirmPassword" autoComplete="new-password" />
          <p className="auth-form-note">
            Rol seçimi bir yetki talebidir. İşletme üyeliğiniz ve erişim yetkileriniz hesap onayı
            sırasında doğrulanır.
          </p>
          <Button type="submit" icon={ArrowRight} className="full-width" loading={busy}>
            Kaydol
          </Button>
        </form>
      )}
      {!sent && (
        <p className="auth-switch">
          Zaten hesabınız var mı? <Link href="/giris">Giriş yap</Link>
        </p>
      )}
    </AuthLayout>
  );
}
export function ForgotPasswordPage() {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [sent, setSent] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      await authRequest('/auth/forgot-password', {
        email: String(new FormData(e.currentTarget).get('email')).trim().toLowerCase(),
      });
      setSent(true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <AuthLayout
      title="Şifreni mi unuttun?"
      description="Hesabınıza bağlı e-posta adresini yazın; şifrenizi yenilemek için ilk adımı atalım."
    >
      {sent ? (
        <div className="auth-result" role="status">
          <Mail size={28} />
          <h2>E-posta adresinizi kontrol edin</h2>
          <p>
            Bu adresle bir hesap bulunuyorsa şifre sıfırlama bağlantısı gönderilecektir. Gelen
            kutunuzu ve spam klasörünü kontrol edebilirsiniz.
          </p>
        </div>
      ) : (
        <form className="auth-form" onSubmit={submit}>
          {error && <ErrorNote>{error}</ErrorNote>}
          <Field label="E-posta adresi">
            <input name="email" type="email" required maxLength={254} autoComplete="email" />
          </Field>
          <Button type="submit" icon={Mail} className="full-width" loading={busy}>
            Sıfırlama bağlantısı gönder
          </Button>
        </form>
      )}
      <Link href="/giris" className="auth-back">
        <ArrowLeft size={15} />
        Giriş ekranına dön
      </Link>
    </AuthLayout>
  );
}
export function ResetPasswordPage() {
  const params = useSearchParams(),
    router = useRouter(),
    token = params.get('token');
  const [busy, setBusy] = useState(false),
    [error, setError] = useState('');
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');
    const form = e.currentTarget,
      f = new FormData(form);
    if (f.get('password') !== f.get('confirmPassword')) {
      setError('Şifreler eşleşmiyor.');
      return;
    }
    setBusy(true);
    try {
      await authRequest('/auth/reset-password', { token, new_password: String(f.get('password')) });
      form.reset();
      router.replace('/giris?reset=success');
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <AuthLayout
      title="Yeni şifre belirleyin"
      description="Hesabınız için güçlü ve yalnız burada kullandığınız bir şifre seçin."
    >
      {!token ? (
        <div className="auth-result">
          <ErrorNote>Sıfırlama bağlantısı eksik. Yeni bir bağlantı isteyin.</ErrorNote>
          <Link href="/sifremi-unuttum" className="button button-primary">
            Yeni bağlantı iste
          </Link>
        </div>
      ) : (
        <form className="auth-form" onSubmit={submit}>
          {error && <ErrorNote>{error}</ErrorNote>}
          <PasswordField
            label="Yeni şifre"
            name="password"
            autoComplete="new-password"
            newPassword
          />
          <PasswordField
            label="Yeni şifre tekrar"
            name="confirmPassword"
            autoComplete="new-password"
          />
          <Button type="submit" icon={Check} className="full-width" loading={busy}>
            Şifremi güncelle
          </Button>
          <Link href="/sifremi-unuttum" className="auth-back">
            Yeni sıfırlama bağlantısı iste
          </Link>
        </form>
      )}
    </AuthLayout>
  );
}
export function AccountHelpPage() {
  return <ForgotPasswordPage />;
}
export function ForbiddenPage() {
  const { user } = useAuth();
  return (
    <div className="card">
      <div className="empty forbidden-page">
        <span className="empty-icon">
          <ShieldCheck size={28} />
        </span>
        <span className="eyebrow">ERİŞİM YETKİSİ GEREKİYOR</span>
        <h1>Bu ekran için yetkiniz yok</h1>
        <p>
          {user
            ? `${ROLE_LABELS[user.role]} hesabınız bu alana erişemiyor. Gerekli görev atamasını işletme yöneticinizden isteyebilirsiniz.`
            : 'Önce giriş yapın.'}
        </p>
        <Link href={user ? homeFor(user) : '/giris'} className="button button-primary">
          Kendi çalışma alanıma dön <ArrowRight size={15} />
        </Link>
      </div>
    </div>
  );
}
export function ProfilePage() {
  const { user, expiresAt, logout, updateProfile, renewSession } = useAuth();
  const router = useRouter();
  const [error, setError] = useState(''),
    [saved, setSaved] = useState(false),
    [renewed, setRenewed] = useState(false),
    [busy, setBusy] = useState(false);
  if (!user) return null;
  const Icon = icons[user.role];
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await updateProfile(String(new FormData(e.currentTarget).get('name')));
      setSaved(true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="page-enter">
      <PageHeading
        title="Profilim ve oturum"
        description="Hesap bilgilerinizi ve size atanmış erişim kapsamını görün."
      />
      <div className="profile-layout">
        <section className="card profile-card">
          <div className="profile-person">
            <span>{initials(user.name)}</span>
            <div>
              <h2>{user.name}</h2>
              <p>{user.email}</p>
              <Tag tone="green">{ROLE_LABELS[user.role]}</Tag>
            </div>
          </div>
          <form onSubmit={save}>
            <Field label="Ad soyad">
              <input
                key={user.id}
                name="name"
                required
                minLength={2}
                maxLength={100}
                defaultValue={user.name}
              />
            </Field>
            {error && <ErrorNote>{error}</ErrorNote>}
            {saved && (
              <p className="profile-saved" role="status">
                <Check size={15} />
                Profil bilgileriniz güncellendi.
              </p>
            )}
            <Button icon={Check} loading={busy} type="submit">
              Bilgilerimi kaydet
            </Button>
          </form>
        </section>
        <ChangePasswordForm />
        <section className="card profile-access">
          <Icon size={25} />
          <h2>{ROLE_LABELS[user.role]}</h2>
          <p>{ROLE_DESCRIPTIONS[user.role]}</p>
          <dl>
            <div>
              <dt>İşletme</dt>
              <dd>{user.orgName}</dd>
            </div>
            <div>
              <dt>E-posta</dt>
              <dd>{user.email}</dd>
            </div>
            <div>
              <dt>Canlı plan yayımlama</dt>
              <dd>{user.role === 'admin' ? 'Yetkili' : 'Yetki verilmedi'}</dd>
            </div>
            {user.vehicleId && (
              <div>
                <dt>Atanmış araç kimliği</dt>
                <dd>{user.vehicleId}</dd>
              </div>
            )}
            <div>
              <dt>Oturum sonu</dt>
              <dd>
                {expiresAt
                  ? new Intl.DateTimeFormat('tr-TR', {
                      hour: '2-digit',
                      minute: '2-digit',
                      timeZone: 'Europe/Istanbul',
                    }).format(new Date(expiresAt))
                  : 'Tarayıcı oturumu boyunca'}
              </dd>
            </div>
          </dl>
          <p className="auth-small-note">
            Rolünüzü bu ekrandan değiştiremezsiniz. Oturum sunucu tarafından doğrulanır.
          </p>
          <Button
            variant="secondary"
            icon={LogOut}
            aria-label="Profil ekranından oturumu kapat"
            onClick={async () => {
              setError('');
              try {
                await logout();
                router.replace('/giris');
              } catch (e) {
                setError((e as Error).message);
              }
            }}
          >
            Oturumu kapat
          </Button>
          <Button
            hidden={!expiresAt}
            variant="ghost"
            onClick={async () => {
              try {
                await renewSession();
                setRenewed(true);
              } catch (e) {
                setError((e as Error).message);
              }
            }}
          >
            Oturumu yenile
          </Button>
          {renewed && (
            <p className="profile-saved" role="status">
              Oturumunuz yenilendi.
            </p>
          )}
        </section>
      </div>
    </div>
  );
}

export function VerifyEmailPage() {
  const params = useSearchParams();
  const token = params.get('token') ?? '';
  const [state, setState] = useState<'ready' | 'loading' | 'done'>('ready');
  const [error, setError] = useState('');
  async function verify() {
    setState('loading');
    setError('');
    try {
      await authRequest('/auth/verify-email', { token });
      setState('done');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'E-posta doğrulanamadı.');
      setState('ready');
    }
  }
  return (
    <AuthLayout title="E-posta doğrulama" description="Hesabınızın e-posta adresini doğrulayın.">
      {state === 'done' ? (
        <p>
          E-posta adresiniz doğrulandı. Başvurunuz yöneticinin onayına sunuldu. Onaylandığında kayıt
          şifrenizle giriş yapabilirsiniz.
        </p>
      ) : (
        <>
          <p>Devam etmek için e-posta adresinizi doğrulayın.</p>
          {error && <ErrorNote>{error}</ErrorNote>}
          <Button loading={state === 'loading'} disabled={!token} onClick={() => void verify()}>
            E-postamı doğrula
          </Button>
          {!token && <p>Doğrulama bağlantısı eksik. E-postanızdaki bağlantıyı açın.</p>}
        </>
      )}
      <Link href="/giris" className="auth-back">
        Giriş ekranına dön
      </Link>
    </AuthLayout>
  );
}

function ChangePasswordForm() {
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setError('');
    setSaved(false);
    if (data.get('new_password') !== data.get('confirm_password')) {
      setError('Yeni şifreler eşleşmiyor.');
      return;
    }
    setBusy(true);
    try {
      await apiRequest('/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({
          current_password: data.get('current_password'),
          new_password: data.get('new_password'),
        }),
      });
      form.reset();
      setSaved(true);
    } catch (error) {
      setError((error as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="card profile-card">
      <h2>Şifremi değiştir</h2>
      <p>Yeni şifreniz en az 12 karakter olmalı.</p>
      <form onSubmit={submit}>
        <PasswordField
          label="Mevcut şifre"
          name="current_password"
          autoComplete="current-password"
        />
        <PasswordField
          label="Yeni şifre"
          name="new_password"
          autoComplete="new-password"
          newPassword
        />
        <PasswordField
          label="Yeni şifre tekrar"
          name="confirm_password"
          autoComplete="new-password"
          newPassword
        />
        {error && <ErrorNote>{error}</ErrorNote>}
        {saved && <p role="status">Şifreniz değiştirildi. Diğer oturumlarınız kapatıldı.</p>}
        <Button type="submit" loading={busy}>
          Şifremi değiştir
        </Button>
      </form>
    </section>
  );
}
