'use client';
import { useEffect, useState, type FormEvent } from 'react';
import { useRouter } from 'next/navigation';
import { Atom, ChevronDown, Cpu, FlaskConical, Play, ShieldCheck } from 'lucide-react';
import type { RunConfig, SolverMode } from '@/lib/types';
import { MODE_LABELS } from '@/lib/types';
import { apiRequest } from '@/lib/api';
import { useApp } from './provider';
import { Button, ErrorNote, Field, Modal, Tag } from './ui';

type PlanChoice = {
  id: string;
  title: string;
  detail: string;
  required: boolean;
  disabled?: boolean;
};

function PlanChoices({
  title,
  items,
  picked,
  onPick,
  empty,
}: {
  title: string;
  items: PlanChoice[];
  picked: string[];
  onPick: (ids: string[]) => void;
  empty: string;
}) {
  const optional = items.filter((item) => !item.required && !item.disabled);
  const all = optional.length > 0 && optional.every((item) => picked.includes(item.id));
  return (
    <fieldset className="plan-choices">
      <legend>{title}</legend>
      {items.length > 0 ? (
        <>
          <div className="plan-choice-toolbar">
            <span>
              {
                items.filter(
                  (item) => item.required || (!item.disabled && picked.includes(item.id)),
                ).length
              }{' '}
              seçili
            </span>
            {optional.length > 0 && (
              <button
                type="button"
                onClick={() => onPick(all ? [] : optional.map((item) => item.id))}
              >
                {all ? 'Seçimi temizle' : 'Tümünü seç'}
              </button>
            )}
          </div>
          <div className="plan-choice-list">
            {items.map((item) => (
              <label key={item.id} className="plan-choice">
                <input
                  type="checkbox"
                  checked={item.required || (!item.disabled && picked.includes(item.id))}
                  disabled={item.required || item.disabled}
                  onChange={(e) =>
                    onPick(
                      e.target.checked
                        ? [...picked, item.id]
                        : picked.filter((id) => id !== item.id),
                    )
                  }
                />
                <span>
                  <strong>{item.title}</strong>
                  <small>
                    {item.detail}
                    {item.required ? ' · Sahadaki veya kilitli teslimat için gerekli' : ''}
                  </small>
                </span>
              </label>
            ))}
          </div>
        </>
      ) : (
        <p>{empty}</p>
      )}
    </fieldset>
  );
}
export function PlanningForm({
  onStarted,
  compact = false,
  purpose = 'planning',
}: {
  onStarted?: (id: string) => void;
  compact?: boolean;
  purpose?: 'planning' | 'experiment';
}) {
  const { data, date, startRun } = useApp();
  const router = useRouter();
  const [capabilities, setCapabilities] = useState<{
    simulator_available: boolean;
    qpu_configured: boolean;
    qpu_message: string;
  } | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    apiRequest<{ simulator_available: boolean; qpu_configured: boolean; qpu_message: string }>(
      '/quantum/capabilities',
      { signal: controller.signal },
    )
      .then(setCapabilities)
      .catch(() => {});
    return () => controller.abort();
  }, []);
  const initialPlan = purpose === 'planning' && data.plan.version === 0;
  const [pickedVehicles, setPickedVehicles] = useState<string[]>([]);
  const [pickedOrders, setPickedOrders] = useState<string[]>([]);
  const baseVehicles = new Set<string>();
  const baseOrders = new Set<string>();
  for (const route of data.plan.routes) {
    const lastLocked = route.stops.findLastIndex((stop) => stop.locked);
    for (const stop of route.stops.slice(0, lastLocked + 1)) baseOrders.add(stop.orderId);
    if (lastLocked >= 0 || route.stops.some((stop) => data.orders.some((o) => o.id === stop.orderId && ['loaded', 'delivered'].includes(o.status)))) {
      baseVehicles.add(route.vehicleId);
    }
  }
  if (data.plan.version > 0) {
    for (const order of data.orders) {
      if (order.date !== date || !['loaded', 'delivered'].includes(order.status)) continue;
      baseOrders.add(order.id);
      if (order.packageLocation !== 'depot') baseVehicles.add(order.packageLocation);
    }
  }
  const vehicleChoices = data.vehicles
    .filter((v) => v.available && !v.deleted)
    .map((v) => ({
      id: v.id,
      title: v.plate,
      detail: `${v.name} · ${v.driver}`,
      required: baseVehicles.has(v.id),
    }));
  const orderChoices = data.orders
    .filter(
      (o) => o.date === date && ['pending', 'planned', 'loaded'].includes(o.status),
    )
    .map((o) => ({
      id: o.id,
      title: o.customer,
      detail: `${o.externalId} · ${o.district}${o.locationVerified ? '' : ' · Konum doğrulanmalı'}`,
      required: baseOrders.has(o.id),
      disabled: !o.locationVerified,
    }));
  const vehicleIds = vehicleChoices
    .filter((v) => v.required || pickedVehicles.includes(v.id))
    .map((v) => v.id);
  const orderIds = orderChoices
    .filter((o) => o.required || (!o.disabled && pickedOrders.includes(o.id)))
    .map((o) => o.id);
  const needsChoice =
    purpose === 'planning' && (!vehicleIds.length || (!orderIds.length && !baseOrders.size));
  const [mode, setMode] = useState<SolverMode>(data.settings.defaultMode),
    [budget, setBudget] = useState(data.settings.defaultBudget),
    [advanced, setAdvanced] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState('');
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError('');
    const f = new FormData(e.currentTarget);
    const config: RunConfig = {
      purpose,
      ...(purpose === 'planning' ? { vehicleIds, orderIds } : {}),
      datasetId: purpose === 'experiment' ? String(f.get('datasetId') ?? '').trim() : undefined,
      mode,
      changeBudget: budget,
      seconds: 0,
      qubits: Number(f.get('qubits') ?? 16),
      shots: Number(f.get('shots') ?? 45056),
      p: Number(f.get('p') ?? 2),
      warmStart: f.get('warmStart') === 'on',
      date,
      ...(purpose === 'planning'
        ? { distributionStartTime: String(f.get('distributionStartTime') ?? '') }
        : {}),
    };
    try {
      const id = await startRun(config);
      if (onStarted) onStarted(id);
      else router.push('/isler?run=' + id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit} className={`planning-form ${compact ? 'planning-form-compact' : ''}`}>
      {error && <ErrorNote>{error}</ErrorNote>}
      {purpose === 'planning' && (
        <Field
          label="Dağıtım başlangıç saati"
          hint="Araçlar depodan bu saatte çıkar; planı yaptığınız saat başlangıç sayılmaz."
        >
          <input name="distributionStartTime" type="time" required />
        </Field>
      )}
      {purpose === 'planning' && (
        <div className="plan-scope">
          <PlanChoices
            title="Araç seçimi"
            items={vehicleChoices}
            picked={pickedVehicles}
            onPick={setPickedVehicles}
            empty="Bu plan için kullanılabilir araç bulunmuyor."
          />
          <PlanChoices
            title="Sipariş seçimi"
            items={orderChoices}
            picked={pickedOrders}
            onPick={setPickedOrders}
            empty="Bu tarih için seçilebilecek sipariş bulunmuyor."
          />
        </div>
      )}
      {purpose === 'experiment' && (
        <Field
          label="Veri kümesi kimliği"
          hint="Erişim izniniz olan anonim veri kümesini belirtin."
        >
          <input name="datasetId" required maxLength={100} />
        </Field>
      )}
      <div className="form-label-row">
        <h3>Planlama yöntemi</h3>
        <Tag tone="neutral">Sunucu bağlantısı</Tag>
      </div>
      <div className="solver-options">
        {(['classical', 'qaoa_statevector', 'qaoa_noisy_simulator', 'qpu'] as const).map((m) => (
          <label key={m} className={`solver-option ${mode === m ? 'selected' : ''}`}>
            <input
              type="radio"
              name="solver"
              value={m}
              checked={mode === m}
              disabled={
                (m === 'qpu' && capabilities?.qpu_configured === false) ||
                ((m === 'qaoa_statevector' || m === 'qaoa_noisy_simulator') &&
                  capabilities?.simulator_available === false)
              }
              onChange={() => setMode(m)}
            />
            <span className="solver-icon">
              {m === 'classical' ? (
                <Cpu size={20} />
              ) : m === 'qpu' ? (
                <Atom size={21} />
              ) : (
                <FlaskConical size={20} />
              )}
            </span>
            <span>
              <strong>{MODE_LABELS[m]}</strong>
              <small>
                {m === 'classical'
                  ? 'Klasik planlama ve temel karşılaştırma'
                  : m === 'qaoa_statevector'
                    ? 'Gürültüsüz simülatör akışı'
                    : m === 'qaoa_noisy_simulator'
                      ? 'Gürültü modeliyle simülasyon akışı'
                      : (capabilities?.qpu_message ?? 'Sağlayıcı ve backend bağlantısı gerekli')}
              </small>
            </span>
            <span className="radio-indicator">{mode === m && <span />}</span>
          </label>
        ))}
      </div>
      {initialPlan && mode !== 'classical' && (
        <p className="constraint-note">
          İlk plan QAOA ile hesaplanır; klasik başlangıç planı gerekmez. Büyük girdiler kübit
          sınırına uygun parçalarda hesaplanır; gerekirse depoda yeniden yükleme turları
          oluşturulur. Toplam süre ve atış bütçesi korunur; kapasite ve zaman koşullarına uymayan
          sonuçlar kullanılmaz.
        </p>
      )}
      {!initialPlan && (
        <div className="budget-control">
          <div>
            <h3>Plan değişikliği bütçesi</h3>
            <span className="budget-value">
              {budget}
              <small> müşteri</small>
            </span>
          </div>
          <p>En fazla kaç eski müşterinin araç ataması değişebilir?</p>
          <input
            aria-label="Plan değişikliği bütçesi"
            type="range"
            min={0}
            max={Math.max(10, data.orders.filter((o) => o.status === 'planned').length)}
            value={budget}
            onChange={(e) => setBudget(Number(e.target.value))}
          />
          <div className="range-labels">
            <span>0 · Atamalar korunsun</span>
            <span>
              {Math.max(10, data.orders.filter((o) => o.status === 'planned').length)} müşteri
            </span>
          </div>
        </div>
      )}
      <div className="constraint-note">
        <ShieldCheck size={18} />
        <span>
          Teslim edilmiş ve kilitli duraklar korunur. Ağırlık, hacim ve zaman pencereleri kontrol
          edilir.
        </span>
      </div>
      <button
        type="button"
        className="advanced-toggle"
        aria-expanded={advanced}
        onClick={() => setAdvanced((a) => !a)}
      >
        <span>Hesaplama ayarları</span>
        <ChevronDown size={16} className={advanced ? 'rotate' : ''} />
      </button>
      <div className={`advanced-fields ${advanced ? 'open' : ''}`}>
        <p className="constraint-note">Hesaplama süresi sınırsızdır. İş takibi ekranından iptal edebilirsiniz.</p>
        <Field label="Mantıksal kübit tavanı">
          <input name="qubits" type="number" min={4} max={16} defaultValue={16} required />
        </Field>
        <Field label="Toplam atış tavanı">
          <input
            name="shots"
            type="number"
            min={1024}
            max={1000000}
            step={1}
            defaultValue={45056}
            required
          />
        </Field>
        <label className="checkbox-label">
          <input name="warmStart" type="checkbox" disabled={mode === 'classical'} />
          <span>Warm-start QAOA kullan</span>
        </label>
        <Field label="QAOA katman sayısı p">
          <select name="p" defaultValue="2">
            <option value="1">1 katman</option>
            <option value="2">2 katman</option>
            <option value="3">3 katman</option>
          </select>
        </Field>
      </div>
      <Button
        type="submit"
        icon={Play}
        loading={busy}
        disabled={needsChoice}
        className="full-width"
      >
        {purpose === 'experiment' ? 'Deneyi başlat' : 'Planlamayı başlat'}
      </Button>
    </form>
  );
}
export function PlanningModal({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  return (
    <Modal
      title="Yeni plan oluştur"
      description="Siparişleri, filo sınırlarını ve değişiklik bütçesini birlikte değerlendirin."
      onClose={onClose}
    >
      <div className="modal-body">
        <PlanningForm
          compact
          onStarted={(id) => {
            onClose();
            router.push('/isler?run=' + id);
          }}
        />
      </div>
    </Modal>
  );
}
