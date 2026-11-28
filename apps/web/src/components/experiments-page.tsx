'use client';
import { useState } from 'react';
import { Atom, Check, Cpu, Download, FlaskConical, Play } from 'lucide-react';
import { useApp } from './provider';
import { Button, CardHeading, Empty, Modal, PageHeading, Tag } from './ui';
import { PlanningForm } from './planning-form';
import { MODE_LABELS } from '@/lib/types';
import { downloadFile, number } from '@/lib/format';
export function ExperimentsPage() {
  const { data } = useApp();
  const [tab, setTab] = useState<'all' | 'classical' | 'quantum'>('all'),
    [newExperiment, setNewExperiment] = useState(false),
    [selected, setSelected] = useState<string[]>([]);
  const runs = data.runs.filter(
    (r) => tab === 'all' || (tab === 'classical' ? r.mode === 'classical' : r.mode !== 'classical'),
  );
  const compared = runs.filter((r) => selected.includes(r.id));
  function exportExperiments() {
    const records = (selected.length ? compared : runs).map((r) => ({
      id: r.id,
      mode: r.mode,
      status: r.status,
      config: r.config,
      source: r.demo ? 'frontend_preview' : 'api',
      timing_seconds: r.elapsedSeconds,
      raw_feasible_rate: null,
      total_shots: null,
      logical_qubits: null,
      objective_value: null,
      diagnostics: r.diagnostics,
    }));
    downloadFile(
      'deney-kayitlari.json',
      JSON.stringify(
        {
          schema_version: 1,
          note: 'Demo kayıtları algoritma performansı değildir. Gerçekte ölçülmeyen alanlar null bırakılır.',
          records,
        },
        null,
        2,
      ),
    );
  }
  return (
    <div className="page-enter">
      <PageHeading
        eyebrow="ARAŞTIRMA ALANI"
        title="Deney laboratuvarı"
        description="Yöntemleri aynı koşullarda karşılaştırın. Kuantum katkısını ayrı değerlendirin."
      >
        <Button
          variant="secondary"
          icon={Download}
          disabled={!runs.length}
          onClick={exportExperiments}
        >
          Kayıtları dışa aktar
        </Button>
        <Button icon={Play} onClick={() => setNewExperiment(true)}>
          Deney akışı başlat
        </Button>
      </PageHeading>
      <div className="lab-intro">
        <span>
          <Atom size={27} />
        </span>
        <div>
          <strong>Ölçülen sonuçlar, izlenebilir deneyler</strong>
          <p>
            İdeal simülasyon, gürültülü simülasyon ve gerçek cihaz ayrı kiplerdir. Önizleme
            kayıtları bilimsel sonuç olarak kullanılmaz.
          </p>
        </div>
        <Tag tone="purple">Araştırma önizlemesi</Tag>
      </div>
      <div className="experiment-metrics">
        <section className="card">
          <Cpu size={20} />
          <small>Klasik kayıtlar</small>
          <strong>{data.runs.filter((r) => r.mode === 'classical').length}</strong>
          <p>Karşılaştırma için temel akış</p>
        </section>
        <section className="card">
          <FlaskConical size={20} />
          <small>Simülasyon akışı kayıtları</small>
          <strong>{data.runs.filter((r) => r.mode.startsWith('qaoa')).length}</strong>
          <p>Demo arayüz akışları</p>
        </section>
        <section className="card">
          <Atom size={20} />
          <small>Gerçek QPU çalıştırması</small>
          <strong>0</strong>
          <p>Sağlayıcı entegrasyonu bekleniyor</p>
        </section>
      </div>
      <section className="card">
        <div className="tabs-row">
          <button className={`tab ${tab === 'all' ? 'active' : ''}`} onClick={() => setTab('all')}>
            Tüm kayıtlar
          </button>
          <button
            className={`tab ${tab === 'classical' ? 'active' : ''}`}
            onClick={() => setTab('classical')}
          >
            Klasik
          </button>
          <button
            className={`tab ${tab === 'quantum' ? 'active' : ''}`}
            onClick={() => setTab('quantum')}
          >
            Kuantum akışı
          </button>
        </div>
        {runs.length ? (
          <>
            <div className="table-toolbar">
              <span className="muted">Karşılaştırmak istediğiniz kayıtları seçin.</span>
              <Tag>{selected.length} kayıt seçili</Tag>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Seç</th>
                    <th>Yöntem</th>
                    <th>Kaynak</th>
                    <th>Durum</th>
                    <th>Ham geçerlilik</th>
                    <th>Atış</th>
                    <th>Akış süresi</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((r) => (
                    <tr key={r.id}>
                      <td>
                        <input
                          type="checkbox"
                          aria-label={`${r.id} deneyini karşılaştır`}
                          checked={selected.includes(r.id)}
                          onChange={() =>
                            setSelected((s) =>
                              s.includes(r.id) ? s.filter((i) => i !== r.id) : [...s, r.id],
                            )
                          }
                        />
                      </td>
                      <td>
                        <strong>{MODE_LABELS[r.mode]}</strong>
                        <small className="block muted">
                          p={r.config.p} · B={r.config.changeBudget}
                        </small>
                      </td>
                      <td>
                        <Tag tone="amber">{r.demo ? 'Arayüz önizlemesi' : 'API'}</Tag>
                      </td>
                      <td>{r.status === 'COMPLETED' ? 'Tamamlandı' : r.status}</td>
                      <td>Ölçülmedi</td>
                      <td>Çalıştırılmadı</td>
                      <td>{number(r.elapsedSeconds, 1)} sn</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <Empty
            icon={FlaskConical}
            title="Deney kayıtlarınız burada birikecek"
            description="Bir yöntem seçerek ilk deney akışını başlatın. Gerçek performans ölçümü, backend ve kuantum modülü bağlandıktan sonra yapılır."
          />
        )}
      </section>
      {compared.length > 0 && (
        <section className="card experiment-comparison">
          <CardHeading
            title="Seçili kayıtların koşulları"
            subtitle="Aynı aday havuzu, bütçe ve girdi olmadan yöntemler arasında başarı kıyası yapılamaz."
          />
          <div className="comparison-run-grid">
            {compared.map((r) => (
              <div key={r.id}>
                <h3>{MODE_LABELS[r.mode]}</h3>
                <dl>
                  <div>
                    <dt>Değişiklik bütçesi</dt>
                    <dd>{r.config.changeBudget}</dd>
                  </div>
                  <div>
                    <dt>Süre tavanı</dt>
                    <dd>{r.config.seconds} sn</dd>
                  </div>
                  <div>
                    <dt>Kübit tavanı</dt>
                    <dd>{r.config.qubits}</dd>
                  </div>
                  <div>
                    <dt>Atış tavanı</dt>
                    <dd>{number(r.config.shots)}</dd>
                  </div>
                  <div>
                    <dt>QAOA katmanı</dt>
                    <dd>{r.config.p}</dd>
                  </div>
                  <div>
                    <dt>Gerçek enerji ölçümü</dt>
                    <dd>Yok</dd>
                  </div>
                </dl>
              </div>
            ))}
          </div>
        </section>
      )}
      <div className="research-rules">
        <h3>Güvenilir karşılaştırmanın temelleri</h3>
        <div>
          <span>
            <Check size={16} />
            Aynı girdi ve aday havuzu
          </span>
          <span>
            <Check size={16} />
            Eşit süre ve kaynak bütçesi
          </span>
          <span>
            <Check size={16} />
            Ham ve onarılmış sonuçlar ayrı
          </span>
          <span>
            <Check size={16} />
            Kuyruk dahil uçtan uca süre
          </span>
        </div>
      </div>
      {newExperiment && (
        <Modal
          title="Yeni deney akışı"
          description="Önce yöntemi ve deney bütçesini seçin."
          onClose={() => setNewExperiment(false)}
        >
          <div className="modal-body">
            <PlanningForm onStarted={() => setNewExperiment(false)} />
          </div>
        </Modal>
      )}
    </div>
  );
}
