'use client';
import { useEffect, useState, type FormEvent } from 'react';
import { Check, Pencil, Plus, Search, ShieldCheck, Users } from 'lucide-react';
import { useAuth } from './auth-provider';
import { useApp } from './provider';
import { ROLE_LABELS, ROLE_DESCRIPTIONS, roles, type AppUser, type Role } from '@/lib/access';
import { initials, uid } from '@/lib/format';
import { Button, Empty, ErrorNote, Field, IconButton, Modal, PageHeading, Tag } from './ui';
function UserForm({ user, onClose }: { user?: AppUser; onClose: () => void }) {
  const auth = useAuth(),
    { data, toast } = useApp();
  const [role, setRole] = useState<Role>(user?.role ?? 'planner'),
    [error, setError] = useState(''),
    [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError('');
    try {
      await auth.saveUser(
        {
          id: user?.id ?? uid('user'),
          name: String(f.get('name')).trim(),
          email: String(f.get('email')).trim().toLowerCase(),
          role,
          status: f.get('status') as AppUser['status'],
          orgId: auth.user!.orgId,
          orgName: auth.user!.orgName,
          vehicleId: role === 'driver' ? String(f.get('vehicleId') ?? '') : undefined,
          publishPermission:
            role === 'admin' ||
            role === 'planner' ||
            (role === 'researcher' && f.get('publishPermission') === 'on'),
        },
        data.vehicles.map((v) => v.id),
      );
      toast(user ? 'Kullanıcı bilgileri güncellendi.' : 'Kullanıcı kaydı oluşturuldu.');
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title={user ? 'Kullanıcıyı düzenle' : 'Kullanıcı ekle'}
      description="Rol ve kaynak erişimi işletme kapsamında atanır."
      onClose={onClose}
    >
      <form onSubmit={submit}>
        <div className="modal-body form-grid">
          {error && (
            <div className="span-2">
              <ErrorNote>{error}</ErrorNote>
            </div>
          )}
          <div className="span-2">
            <Field label="Ad soyad">
              <input name="name" required minLength={2} maxLength={100} defaultValue={user?.name} />
            </Field>
          </div>
          <div className="span-2">
            <Field label="E-posta adresi">
              <input name="email" type="email" required defaultValue={user?.email} />
            </Field>
          </div>
          <Field label="Kullanıcı rolü">
            <select value={role} onChange={(e) => setRole(e.target.value as Role)}>
              {roles.map((r) => (
                <option key={r} value={r}>
                  {ROLE_LABELS[r]}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Hesap durumu">
            <select name="status" defaultValue={user?.status ?? 'invited'}>
              <option value="invited">Davet bekliyor</option>
              <option value="active">Etkin</option>
              <option value="disabled">Devre dışı</option>
            </select>
          </Field>
          <p className="user-role-explainer span-2">
            <ShieldCheck size={17} />
            {ROLE_DESCRIPTIONS[role]}
          </p>
          {role === 'driver' && (
            <div className="span-2">
              <Field label="Atanmış araç">
                <select name="vehicleId" required defaultValue={user?.vehicleId ?? ''}>
                  <option value="" disabled>
                    Araç seçin
                  </option>
                  {data.vehicles.map((v) => (
                    <option value={v.id} key={v.id}>
                      {v.plate} · {v.driver}
                    </option>
                  ))}
                </select>
              </Field>
            </div>
          )}
          {role === 'researcher' && (
            <label className="checkbox-label span-2">
              <input
                type="checkbox"
                name="publishPermission"
                defaultChecked={user?.publishPermission ?? false}
              />
              <span>
                Canlı planları inceleme ve yayımlama ek yetkisini ver
                <small>Bu izin operasyon verisine erişimi de açar.</small>
              </span>
            </label>
          )}
          <p className="form-hint span-2">
            Hesap daveti, işletme üyeliği ve erişim yetkileri sunucuda doğrulanır.
          </p>
        </div>
        <div className="modal-footer">
          <Button type="button" variant="secondary" onClick={onClose}>
            Vazgeç
          </Button>
          <Button type="submit" loading={busy} icon={Check}>
            Kullanıcıyı kaydet
          </Button>
        </div>
      </form>
    </Modal>
  );
}
export function UsersPage() {
  const { users, user, loadUsers } = useAuth();
  const [query, setQuery] = useState(''),
    [role, setRole] = useState('all'),
    [form, setForm] = useState<AppUser | 'new' | null>(null),
    [error, setError] = useState('');
  useEffect(() => {
    void loadUsers().catch((e) => setError((e as Error).message));
  }, [loadUsers]);
  const visible = users.filter(
    (u) =>
      u.orgId === user?.orgId &&
      (role === 'all' || u.role === role) &&
      (u.name + ' ' + u.email)
        .toLocaleLowerCase('tr-TR')
        .includes(query.toLocaleLowerCase('tr-TR')),
  );
  return (
    <div className="page-enter">
      <PageHeading
        title="Kullanıcılar ve roller"
        description="İşletmenizin kullanıcılarını, hesap durumlarını ve görev kapsamlarını yönetin."
      >
        <Button icon={Plus} onClick={() => setForm('new')}>
          Kullanıcı ekle
        </Button>
      </PageHeading>
      <div className="mini-summary">
        <span>
          <Users size={17} />
          <strong>{users.filter((u) => u.orgId === user?.orgId).length}</strong> kullanıcı
        </span>
        <span>
          <i className="legend-dot green" />
          {users.filter((u) => u.orgId === user?.orgId && u.status === 'active').length} etkin hesap
        </span>
        <span>
          <ShieldCheck size={16} />
          {user?.orgName}
        </span>
      </div>
      {error && <ErrorNote>{error}</ErrorNote>}
      <section className="card">
        <div className="table-toolbar">
          <div className="search-input">
            <Search size={17} />
            <input
              aria-label="Kullanıcılarda ara"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ad veya e-posta ara..."
            />
          </div>
          <label className="user-role-filter">
            Rol{' '}
            <select
              aria-label="Rol filtresi"
              value={role}
              onChange={(e) => setRole(e.target.value)}
            >
              <option value="all">Tüm roller</option>
              {roles.map((r) => (
                <option key={r} value={r}>
                  {ROLE_LABELS[r]}
                </option>
              ))}
            </select>
          </label>
        </div>
        {visible.length ? (
          <div className="table-scroll">
            <table className="users-table">
              <thead>
                <tr>
                  <th>Kullanıcı</th>
                  <th>Rol</th>
                  <th>Durum</th>
                  <th>Ek erişim</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {visible.map((u) => (
                  <tr key={u.id}>
                    <td>
                      <div className="user-table-person">
                        <span>{initials(u.name)}</span>
                        <div>
                          <strong>
                            {u.name}
                            {u.id === user?.id && <Tag>Siz</Tag>}
                          </strong>
                          <small>{u.email}</small>
                        </div>
                      </div>
                    </td>
                    <td>{ROLE_LABELS[u.role]}</td>
                    <td>
                      <Tag
                        tone={
                          u.status === 'active'
                            ? 'green'
                            : u.status === 'invited'
                              ? 'amber'
                              : 'neutral'
                        }
                        dot
                      >
                        {u.status === 'active'
                          ? 'Etkin'
                          : u.status === 'invited'
                            ? 'Davet bekliyor'
                            : 'Devre dışı'}
                      </Tag>
                    </td>
                    <td>
                      {u.role === 'driver'
                        ? 'Atanmış araç: ' + u.vehicleId
                        : u.role === 'researcher'
                          ? u.publishPermission
                            ? 'Canlı plan yayımlama'
                            : 'Yalnız anonim deneyler'
                          : 'Rolün standart yetkileri'}
                    </td>
                    <td>
                      <IconButton
                        icon={Pencil}
                        label={u.name + ' kullanıcısını düzenle'}
                        onClick={() => setForm(u)}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="Kullanıcı bulunamadı" description="Arama veya rol filtresini değiştirin." />
        )}
      </section>
      <section className="role-explanation-grid">
        {roles.map((r) => (
          <div className="card" key={r}>
            <ShieldCheck size={20} />
            <h3>{ROLE_LABELS[r]}</h3>
            <p>{ROLE_DESCRIPTIONS[r]}</p>
          </div>
        ))}
      </section>
      {form && <UserForm user={form === 'new' ? undefined : form} onClose={() => setForm(null)} />}
    </div>
  );
}
