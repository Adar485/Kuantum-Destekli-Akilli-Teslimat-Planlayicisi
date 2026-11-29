'use client';
import { useState, type FormEvent } from 'react';
import { useRouter } from 'next/navigation';
import { Atom, ChevronDown, Cpu, FlaskConical, Play, ShieldCheck } from 'lucide-react';
import type { RunConfig, SolverMode } from '@/lib/types';
import { MODE_LABELS } from '@/lib/types';
import { useApp } from './provider';
import { Button, ErrorNote, Field, Modal, Tag } from './ui';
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
      datasetId: purpose === 'experiment' ? String(f.get('datasetId') ?? '').trim() : undefined,
      mode,
      changeBudget: budget,
      seconds: Number(f.get('seconds') ?? 60),
      qubits: Number(f.get('qubits') ?? 16),
      shots: Number(f.get('shots') ?? 45056),
      p: Number(f.get('p') ?? 2),
      warmStart: f.get('warmStart') === 'on',
      date,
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
                      : 'Sağlayıcı ve backend bağlantısı gerekli'}
              </small>
            </span>
            <span className="radio-indicator">{mode === m && <span />}</span>
          </label>
        ))}
      </div>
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
        <Field label="Süre bütçesi (sn)">
          <input name="seconds" type="number" min={5} max={3600} defaultValue={60} required />
        </Field>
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
      <Button type="submit" icon={Play} loading={busy} className="full-width">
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
