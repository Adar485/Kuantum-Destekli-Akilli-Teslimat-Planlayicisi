'use client';

import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { z } from 'zod';
import { Check, RefreshCw, X } from 'lucide-react';
import { apiRequest } from '@/lib/api';
import { ROLE_LABELS, roles, type Role } from '@/lib/access';
import { useAuth } from './auth-provider';
import { useApp } from './provider';
import { Button, Empty, ErrorNote, Field, Modal, Tag } from './ui';

const requestSchema = z.object({
  id: z.string(),
  full_name: z.string(),
  email: z.string(),
  requested_role: z.enum(['ADMIN', 'DRIVER']),
  status: z.enum(['pending_email', 'pending', 'approved', 'rejected']),
  resolved_role: z.enum(['ADMIN', 'DRIVER']).nullable(),
  created_at: z.string(),
  reviewed_at: z.string().nullable(),
  rejection_reason: z.string().nullable(),
});
const pageSchema = z.object({
  items: z.array(requestSchema),
  total: z.number().int().nonnegative(),
});
type SignupRequest = z.infer<typeof requestSchema>;
type Decision = { request: SignupRequest; action: 'approve' | 'reject' };
const label = (role: string) => ROLE_LABELS[role.toLowerCase() as Role];

export function RegistrationRequests() {
  const { loadUsers } = useAuth();
  const { data, reload, toast } = useApp();
  const [status, setStatus] = useState<'pending' | 'approved' | 'rejected'>('pending');
  const [items, setItems] = useState<SignupRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [decision, setDecision] = useState<Decision | null>(null);
  const [role, setRole] = useState<Role>('driver');
  const [busy, setBusy] = useState(false);
  const requestController = useRef<AbortController | null>(null);
  const load = useCallback(async () => {
    requestController.current?.abort();
    const controller = new AbortController();
    requestController.current = controller;
    setLoading(true);
    try {
      const result: SignupRequest[] = [];
      for (let page = 1; ; page++) {
        const response = pageSchema.parse(
          await apiRequest(`/registration-requests?status=${status}&page=${page}&page_size=200`, {
            signal: controller.signal,
          }),
        );
        result.push(...response.items);
        if (result.length >= response.total || !response.items.length) break;
      }
      if (!controller.signal.aborted) {
        setItems(result);
        setError('');
      }
    } catch (e) {
      if (!controller.signal.aborted)
        setError(e instanceof Error ? e.message : 'Başvurular alınamadı.');
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [status]);
  useEffect(() => {
    const initial = setTimeout(() => void load(), 0);
    const timer = setInterval(() => {
      if (!document.hidden) void load();
    }, 30000);
    return () => {
      clearTimeout(initial);
      clearInterval(timer);
      requestController.current?.abort();
    };
  }, [load]);
  function open(request: SignupRequest, action: Decision['action']) {
    setRole(request.requested_role.toLowerCase() as Role);
    setDecision({ request, action });
    setError('');
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!decision || busy) return;
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      const vehicle = String(form.get('vehicle') ?? '');
      await apiRequest(`/registration-requests/${decision.request.id}/${decision.action}`, {
        method: 'POST',
        body: JSON.stringify(
          decision.action === 'approve'
            ? {
                role: role.toUpperCase(),
                ...(role === 'driver' && vehicle ? { vehicle_id: vehicle } : {}),
              }
            : { reason: String(form.get('reason') ?? '').trim() || null },
        ),
      });
      toast(
        decision.action === 'approve'
          ? 'Başvuru onaylandı. Kullanıcı kayıt şifresiyle giriş yapabilir.'
          : 'Başvuru reddedildi.',
      );
      setDecision(null);
      const refreshed = await Promise.allSettled([load(), loadUsers(), reload()]);
      if (refreshed.some((result) => result.status === 'rejected'))
        setError('Karar kaydedildi. Güncel liste için Yenile düğmesini kullanın.');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Başvuru kararı kaydedilemedi.');
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <section className="card" aria-label="Kayıt başvuruları" style={{ marginBottom: 22 }}>
        <div className="card-heading">
          <div>
            <h2>
              Kayıt başvuruları <Tag tone="amber">{items.length}</Tag>
            </h2>
            <p>E-postasını doğrulayan kullanıcıları onaylayın veya reddedin.</p>
          </div>
          <Button
            variant="secondary"
            icon={RefreshCw}
            onClick={() => void load()}
            loading={loading}
          >
            Yenile
          </Button>
        </div>
        <div className="table-toolbar">
          <label className="user-role-filter">
            Başvuru durumu{' '}
            <select
              aria-label="Başvuru durumu"
              value={status}
              onChange={(e) => setStatus(e.target.value as typeof status)}
            >
              <option value="pending">Onay bekleyenler</option>
              <option value="approved">Onaylananlar</option>
              <option value="rejected">Reddedilenler</option>
            </select>
          </label>
        </div>
        {error && !decision && <ErrorNote>{error}</ErrorNote>}
        {items.length ? (
          <div className="registration-list">
            {items.map((request) => (
              <article className="registration-card" key={request.id}>
                <div className="registration-card-person">
                  <strong>{request.full_name}</strong>
                  <small>{request.email}</small>
                  {request.rejection_reason && <p>{request.rejection_reason}</p>}
                </div>
                <div className="registration-card-meta">
                  <small>Talep edilen rol</small>
                  {label(request.requested_role)}
                  {request.resolved_role && <p>Verilen rol: {label(request.resolved_role)}</p>}
                </div>
                <div className="registration-card-meta">
                  <small>Başvuru tarihi</small>
                  {new Date(request.created_at).toLocaleString('tr-TR')}
                </div>
                <div className="registration-card-actions">
                  <Tag
                    tone={
                      request.status === 'approved'
                        ? 'green'
                        : request.status === 'rejected'
                          ? 'neutral'
                          : 'amber'
                    }
                  >
                    {request.status === 'approved'
                      ? 'Onaylandı'
                      : request.status === 'rejected'
                        ? 'Reddedildi'
                        : 'Onay bekliyor'}
                  </Tag>
                  {request.status === 'pending' ? (
                    <div className="heading-actions">
                      <Button icon={Check} onClick={() => open(request, 'approve')}>
                        Onayla
                      </Button>
                      <Button variant="secondary" icon={X} onClick={() => open(request, 'reject')}>
                        Reddet
                      </Button>
                    </div>
                  ) : request.reviewed_at ? (
                    <small>{new Date(request.reviewed_at).toLocaleDateString('tr-TR')}</small>
                  ) : null}
                </div>
              </article>
            ))}
          </div>
        ) : (
          <Empty
            title={
              loading
                ? 'Başvurular yükleniyor'
                : status === 'pending'
                  ? 'Onay bekleyen başvuru yok'
                  : 'Bu durumda başvuru yok'
            }
            description="E-postasını doğrulayan kullanıcıların başvuruları burada görünür. Liste otomatik yenilenir."
          />
        )}
      </section>
      {decision && (
        <Modal
          title={
            decision.action === 'approve' ? 'Kayıt başvurusunu onayla' : 'Kayıt başvurusunu reddet'
          }
          description={`${decision.request.full_name} · ${decision.request.email}`}
          onClose={() => {
            if (!busy) setDecision(null);
          }}
        >
          <form onSubmit={submit}>
            <div className="modal-body form-grid">
              {error && (
                <div className="span-2">
                  <ErrorNote>{error}</ErrorNote>
                </div>
              )}
              {decision.action === 'approve' ? (
                <>
                  <div className="span-2">
                    <Field label="Verilecek rol">
                      <select value={role} onChange={(e) => setRole(e.target.value as Role)}>
                        {roles.map((role) => (
                          <option value={role} key={role}>
                            {ROLE_LABELS[role]}
                          </option>
                        ))}
                      </select>
                    </Field>
                  </div>
                  {role === 'driver' && (
                    <div className="span-2">
                      <Field label="Araç ataması (isteğe bağlı)">
                        <select name="vehicle" defaultValue="">
                          <option value="">Şimdi atama yapma</option>
                          {data.vehicles.filter((v) => !v.deleted).map((vehicle) => (
                            <option key={vehicle.id} value={vehicle.id}>
                              {vehicle.plate}
                            </option>
                          ))}
                        </select>
                      </Field>
                    </div>
                  )}
                  <p className="form-hint span-2">
                    Onaydan sonra kullanıcı, kaydolurken belirlediği şifreyle giriş yapabilir. Yeni
                    davet veya şifre belirleme gerekmez.
                  </p>
                </>
              ) : (
                <div className="span-2">
                  <Field label="Ret gerekçesi (isteğe bağlı)">
                    <textarea name="reason" maxLength={500} rows={3} />
                  </Field>
                </div>
              )}
            </div>
            <div className="modal-footer">
              <Button
                type="button"
                variant="secondary"
                onClick={() => setDecision(null)}
                disabled={busy}
              >
                Vazgeç
              </Button>
              <Button
                type="submit"
                variant={decision.action === 'approve' ? 'primary' : 'danger'}
                loading={busy}
                icon={decision.action === 'approve' ? Check : X}
              >
                {decision.action === 'approve' ? 'Başvuruyu onayla' : 'Başvuruyu reddet'}
              </Button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
