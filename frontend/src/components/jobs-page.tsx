'use client';
import { useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import {
  ArrowRight,
  Check,
  CircleCheck,
  Download,
  FileClock,
  FileText,
  LoaderCircle,
  Play,
  Square,
  X,
  Trash2,
} from 'lucide-react';
import { useApp } from './provider';
import { Button, Empty, ErrorNote, Field, Modal, PageHeading, Tag } from './ui';
import { PlanningModal } from './planning-form';
import { MODE_LABELS, STATUS_LABELS, TERMINAL } from '@/lib/types';
import type { PlanningRun } from '@/lib/types';
import { fetchRouteReportPdf } from '@/lib/api';
import { downloadFile, timeLabel } from '@/lib/format';

function RouteReportModal({ runs, onClose }: { runs: PlanningRun[]; onClose: () => void }) {
  const { toast } = useApp();
  const finished = runs.filter((r) => r.status === 'COMPLETED' && r.result);
  const classicalRuns = finished.filter((r) => r.mode === 'classical');
  const quantumRuns = finished.filter((r) => r.mode !== 'classical');
  const [classicalId, setClassicalId] = useState(classicalRuns[0]?.id ?? ''),
    [quantumId, setQuantumId] = useState(quantumRuns[0]?.id ?? ''),
    [busy, setBusy] = useState(false),
    [error, setError] = useState('');
  const label = (r: PlanningRun) =>
    `${MODE_LABELS[r.mode]} · ${r.config.date} · ${timeLabel(r.createdAt)}`;
  const dateOf = (id: string) => runs.find((r) => r.id === id)?.config.date;
  const mismatch = classicalId && quantumId && dateOf(classicalId) !== dateOf(quantumId);
  async function download() {
    setBusy(true);
    setError('');
    try {
      const pdf = await fetchRouteReportPdf(classicalId, quantumId);
      downloadFile(`rota-raporu-${dateOf(classicalId) ?? ''}.pdf`, pdf, 'application/pdf');
      toast('Rota raporu indirildi.');
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title="Rota raporu (PDF)"
      description="Her rota bir graf olarak çizilir: duraklar düğüm, yollar çizgi, çizgi üzerinde yol uzunluğu."
      onClose={onClose}
    >
      <div className="modal-body">
        <Field label="Klasik algoritma çalıştırması">
          <select value={classicalId} onChange={(e) => setClassicalId(e.target.value)}>
            {!classicalRuns.length && <option value="">Tamamlanmış klasik çalıştırma yok</option>}
            {classicalRuns.map((r) => (
              <option key={r.id} value={r.id}>
                {label(r)}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Kuantum algoritma çalıştırması">
          <select value={quantumId} onChange={(e) => setQuantumId(e.target.value)}>
            {!quantumRuns.length && <option value="">Tamamlanmış kuantum çalıştırma yok</option>}
            {quantumRuns.map((r) => (
              <option key={r.id} value={r.id}>
                {label(r)}
              </option>
            ))}
          </select>
        </Field>
        {mismatch && (
          <ErrorNote>
            Seçilen çalıştırmalar farklı tarihlere ait; karşılaştırma anlamlı olmayabilir.
          </ErrorNote>
        )}
        {error && <ErrorNote>{error}</ErrorNote>}
      </div>
      <div className="modal-footer">
        <Button variant="secondary" onClick={onClose}>
          Vazgeç
        </Button>
        <Button
          icon={FileText}
          loading={busy}
          disabled={!classicalId || !quantumId}
          onClick={download}
        >
          PDF indir
        </Button>
      </div>
    </Modal>
  );
}
export function JobsPage() {
  const { data, cancelRun, deleteRun, toast } = useApp();
  const params = useSearchParams();
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState('');
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [selected, setSelected] = useState(params.get('run') ?? ''),
    [report, setReport] = useState(false),
    [planning, setPlanning] = useState(false),
    [cancel, setCancel] = useState(false);
  const run = data.runs.find((r) => r.id === selected) ?? data.runs[0];
  const active = run && !TERMINAL.has(run.status);
  const diagnostics = run?.diagnostics.filter((d) => d !== 'IMPROVED') ?? [];
  const diagnosticLabels: Record<string, string> = {
    NO_FEASIBLE_SELECTION:
      'Mevcut koşullar ve hesaplama bütçesiyle geçerli bir teslimat planı bulunamadı.',
    NO_IMPROVEMENT: 'Mevcut plandan daha iyi bir sonuç bulunamadı; yayımlanmış planınız korunuyor.',
  };
  const tone =
    run?.status === 'COMPLETED'
      ? 'green'
      : run?.status === 'FAILED'
        ? 'red'
        : run?.status === 'STALE'
          ? 'amber'
          : 'neutral';
  return (
    <div className="page-enter">
      <PageHeading
        title="İş takibi"
        description="Planlama işlerinin her aşamasını ve sonuçlarını takip edin."
      >
        <Button variant="secondary" icon={FileText} onClick={() => setReport(true)}>
          Rota raporu (PDF)
        </Button>
        <Button icon={Play} onClick={() => setPlanning(true)}>
          Yeni planlama
        </Button>
      </PageHeading>
      {data.runs.length ? (
        <div className="jobs-layout">
          <section className="card jobs-list">
            <div className="card-heading">
              <h2>Planlama geçmişi</h2>
              <Tag>{data.runs.length}</Tag>
            </div>
            {data.runs.map((r) => (
              <button
                key={r.id}
                className={`job-list-item ${run?.id === r.id ? 'selected' : ''}`}
                onClick={() => setSelected(r.id)}
              >
                <span className={`job-list-icon ${TERMINAL.has(r.status) ? '' : 'running'}`}>
                  {r.status === 'COMPLETED' ? (
                    <Check size={18} />
                  ) : TERMINAL.has(r.status) ? (
                    <FileClock size={18} />
                  ) : (
                    <LoaderCircle size={18} className="spin" />
                  )}
                </span>
                <span>
                  <strong>{MODE_LABELS[r.mode]}</strong>
                  <small>
                    {timeLabel(r.createdAt)} · {r.config.date}
                  </small>
                  <Tag
                    tone={
                      r.status === 'COMPLETED' ? 'green' : r.status === 'FAILED' ? 'red' : 'neutral'
                    }
                  >
                    {STATUS_LABELS[r.status]}
                  </Tag>
                </span>
              </button>
            ))}
          </section>
          {run && (
            <section className="card job-detail">
              <div className="card-heading">
                <div>
                  <div className="eyebrow">PLANLAMA İŞİ</div>
                  <h2>{MODE_LABELS[run.mode]}</h2>
                  <p className="job-id">{run.id}</p>
                </div>
                <Tag tone={tone} dot>
                  {STATUS_LABELS[run.status]}
                </Tag>
              </div>
              <div className="job-metadata">
                <div>
                  <span>Değişiklik bütçesi</span>
                  <strong>{run.config.changeBudget} müşteri</strong>
                </div>
                <div>
                  <span>Hesaplama süresi tavanı</span>
                  <strong>{run.config.seconds === 0 ? 'Sınırsız' : `${run.config.seconds} sn`}</strong>
                </div>
              </div>
              {run.mode !== 'classical' && run.metrics && (
                <div className="job-metadata" aria-label="Kuantum hesaplama özeti">
                  <div>
                    <span>Kuantum denemesi</span>
                    <strong>{Number(run.metrics.partition_count ?? 1)}</strong>
                  </div>
                  <div>
                    <span>En fazla mantıksal kübit</span>
                    <strong>
                      {Number(run.metrics.max_logical_qubits ?? run.metrics.logical_qubits ?? 0)}
                    </strong>
                  </div>
                  <div>
                    <span>
                      {run.metrics.shot_accounting_complete === false
                        ? 'Doğrulanmış atış (kayıt eksik)'
                        : 'Toplam atış'}
                    </span>
                    <strong>{Number(run.metrics.total_shots ?? 0).toLocaleString('tr-TR')}</strong>
                  </div>
                  {String(run.metrics.formulation ?? '').startsWith('DECOMPOSED_') && (
                    <div>
                      <span>Hesaplama kapsamı</span>
                      <strong>Parçalı çözüm · küresel optimum garantisi yok</strong>
                    </div>
                  )}
                </div>
              )}
              <div className="job-timeline">
                {run.events.map((event, i) => (
                  <div
                    key={`${event.status}-${i}`}
                    className={`job-event ${i === run.events.length - 1 && active ? 'current' : ''}`}
                  >
                    <span>
                      {i === run.events.length - 1 && active ? (
                        <LoaderCircle size={15} className="spin" />
                      ) : event.status === 'FAILED' ? (
                        <X size={15} />
                      ) : (
                        <Check size={15} />
                      )}
                    </span>
                    <div>
                      <strong>{STATUS_LABELS[event.status]}</strong>
                      <p>{event.message}</p>
                    </div>
                    <time>{timeLabel(event.at)}</time>
                  </div>
                ))}
              </div>
              {diagnostics.length > 0 && (
                <div className="job-diagnostics">
                  {diagnostics.map((d, i) => (
                    <ErrorNote key={i}>{diagnosticLabels[d] ?? d}</ErrorNote>
                  ))}
                </div>
              )}
              {run.status === 'COMPLETED' && run.result && (
                <div className="job-success">
                  <CircleCheck size={22} />
                  <div>
                    <strong>Plan önizlemesi incelemeye hazır</strong>
                    <p>Sonuç otomatik yayımlanmadı. Rota ekranından kontrol edebilirsiniz.</p>
                  </div>
                </div>
              )}
              {run.status === 'COMPLETED' && !run.result && (
                <p className="constraint-note">
                  Çalıştırma tamamlandı; yeni bir plan taslağı oluşturulmadı.
                </p>
              )}
              <div className="job-actions">
                {active ? (
                  <Button variant="secondary" icon={Square} onClick={() => setCancel(true)}>
                    İşi iptal et
                  </Button>
                ) : (
                  <Button
                    variant="secondary"
                    icon={Download}
                    onClick={() => downloadFile(`${run.id}.json`, JSON.stringify(run, null, 2))}
                  >
                    İş kaydını indir
                  </Button>
                )}
                {!active && (
                  <Button
                    variant="danger"
                    icon={Trash2}
                    onClick={() => {
                      setDeleteError('');
                      setDeleting(true);
                    }}
                  >
                    İşi sil
                  </Button>
                )}
                {run.status === 'COMPLETED' && run.result && (
                  <Link href="/rotalar" className="button button-primary">
                    Planı incele <ArrowRight size={16} />
                  </Link>
                )}
                {['FAILED', 'STALE', 'CANCELLED'].includes(run.status) && (
                  <Button icon={Play} onClick={() => setPlanning(true)}>
                    Yeni iş başlat
                  </Button>
                )}
              </div>
            </section>
          )}
        </div>
      ) : (
        <section className="card">
          <Empty
            icon={FileClock}
            title="Henüz bir planlama işi yok"
            description="Bir planlama başlatın. Kuyruk, hesaplama ve kontrol aşamalarını burada takip edin."
          >
            <Button icon={Play} onClick={() => setPlanning(true)}>
              İlk planlamayı başlat
            </Button>
          </Empty>
        </section>
      )}
      {planning && <PlanningModal onClose={() => setPlanning(false)} />}{' '}
      {report && <RouteReportModal runs={data.runs} onClose={() => setReport(false)} />}
      {cancel && run && (
        <Modal
          title="Planlama işi iptal edilsin mi"
          description="Aktif yayımlanmış planınız kullanılmaya devam eder."
          onClose={() => setCancel(false)}
        >
          <div className="modal-body">
            <p>
              Bu iş için iptal isteği gönderilecek. Gerçek cihaz işlerinde sağlayıcıdan ayrıca iptal
              yanıtı beklenebilir.
            </p>
          </div>
          <div className="modal-footer">
            <Button variant="secondary" onClick={() => setCancel(false)}>
              Devam etsin
            </Button>
            <Button
              variant="danger"
              onClick={async () => {
                try {
                  await cancelRun(run.id);
                  setCancel(false);
                } catch (e) {
                  toast((e as Error).message, 'error');
                }
              }}
            >
              İptal isteği gönder
            </Button>
          </div>
        </Modal>
      )}
      {deleting && run && (
        <Modal
          title="İş kaydı silinsin mi?"
          description="Bu iş planlama geçmişinden kaldırılacak."
          onClose={() => setDeleting(false)}
        >
          <div className="modal-body">
            <p>Yayımlanmış teslimat planınız bu işlemden etkilenmez.</p>
            {deleteError && <ErrorNote>{deleteError}</ErrorNote>}
          </div>
          <div className="modal-footer">
            <Button variant="secondary" onClick={() => setDeleting(false)}>
              Vazgeç
            </Button>
            <Button
              variant="danger"
              loading={deleteBusy}
              onClick={async () => {
                setDeleteBusy(true);
                try {
                  await deleteRun(run.id);
                  setDeleting(false);
                  setSelected('');
                } catch (error) {
                  setDeleteError((error as Error).message);
                } finally {
                  setDeleteBusy(false);
                }
              }}
            >
              İşi sil
            </Button>
          </div>
        </Modal>
      )}
    </div>
  );
}
