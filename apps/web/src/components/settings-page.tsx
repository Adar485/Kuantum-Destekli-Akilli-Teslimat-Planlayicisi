'use client';
import { useState, type FormEvent } from 'react';
import { z } from 'zod';
import { Check, Database, Download, RotateCcw, ShieldCheck } from 'lucide-react';
import { useApp } from './provider';
import { Button, CardHeading, ErrorNote, Field, Modal, PageHeading, Tag } from './ui';
import { DATA_MODE } from '@/lib/api';
import { downloadFile } from '@/lib/format';
const schema = z.object({
  organization: z.string().trim().min(2).max(100),
  depotName: z.string().trim().min(2).max(100),
  depotAddress: z.string().trim().min(5).max(250),
  depotLat: z.number().min(-90).max(90),
  depotLng: z.number().min(-180).max(180),
  defaultBudget: z.number().int().min(0).max(1000),
  defaultMode: z.enum(['classical', 'qaoa_statevector', 'qaoa_noisy_simulator', 'qpu']),
  notifications: z.boolean(),
});
export function SettingsPage() {
  const { data, saveSettings, reset, toast } = useApp();
  const [error, setError] = useState(''),
    [busy, setBusy] = useState(false),
    [confirm, setConfirm] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError('');
    try {
      const parsed = schema.safeParse({
        organization: f.get('organization'),
        depotName: f.get('depotName'),
        depotAddress: f.get('depotAddress'),
        depotLat: Number(f.get('depotLat')),
        depotLng: Number(f.get('depotLng')),
        defaultBudget: Number(f.get('defaultBudget')),
        defaultMode: f.get('defaultMode'),
        notifications: f.get('notifications') === 'on',
      });
      if (!parsed.success)
        throw new Error('İşletme, depo, koordinat ve bütçe alanlarını kontrol edin.');
      await saveSettings(parsed.data);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="page-enter">
      <PageHeading
        title="Çalışma alanı ayarları"
        description="İşletmenizi, dağıtım merkezinizi ve planlama tercihlerinizi yönetin."
      />
      <div className="settings-layout">
        <form onSubmit={submit}>
          <section className="card settings-card">
            <CardHeading
              title="İşletme ve dağıtım merkezi"
              subtitle="Teslimat operasyonunuzun başlangıç noktası"
            />
            <div className="settings-fields form-grid">
              {error && (
                <div className="span-2">
                  <ErrorNote>{error}</ErrorNote>
                </div>
              )}
              <div className="span-2">
                <Field label="İşletme adı">
                  <input
                    name="organization"
                    required
                    minLength={2}
                    maxLength={100}
                    defaultValue={data.settings.organization}
                  />
                </Field>
              </div>
              <div className="span-2">
                <Field label="Dağıtım merkezi adı">
                  <input
                    name="depotName"
                    required
                    minLength={2}
                    maxLength={100}
                    defaultValue={data.settings.depotName}
                  />
                </Field>
              </div>
              <div className="span-2">
                <Field label="Depo adresi">
                  <textarea
                    name="depotAddress"
                    required
                    minLength={5}
                    maxLength={250}
                    defaultValue={data.settings.depotAddress}
                    rows={2}
                  />
                </Field>
              </div>
              <Field label="Depo enlemi">
                <input
                  name="depotLat"
                  required
                  type="number"
                  step="any"
                  min={-90}
                  max={90}
                  defaultValue={data.settings.depotLat}
                />
              </Field>
              <Field label="Depo boylamı">
                <input
                  name="depotLng"
                  required
                  type="number"
                  step="any"
                  min={-180}
                  max={180}
                  defaultValue={data.settings.depotLng}
                />
              </Field>
            </div>
          </section>
          <section className="card settings-card">
            <CardHeading
              title="Planlama tercihleri"
              subtitle="Yeni işler bu varsayılanlarla başlar"
            />
            <div className="settings-fields form-grid">
              <Field label="Varsayılan yöntem">
                <select name="defaultMode" defaultValue={data.settings.defaultMode}>
                  <option value="classical">Klasik çözüm</option>
                  <option value="qaoa_statevector">İdeal QAOA simülasyonu</option>
                  <option value="qaoa_noisy_simulator">Gürültülü QAOA simülasyonu</option>
                </select>
              </Field>
              <Field label="Varsayılan değişiklik bütçesi">
                <input
                  name="defaultBudget"
                  required
                  type="number"
                  min={0}
                  max={1000}
                  defaultValue={data.settings.defaultBudget}
                />
              </Field>
              <label className="checkbox-label span-2">
                <input
                  name="notifications"
                  type="checkbox"
                  defaultChecked={data.settings.notifications}
                />
                <span>
                  Çalışma alanı bildirimlerini göster
                  <small>İş ve plan güncellemeleri bildirim merkezinde görünür.</small>
                </span>
              </label>
            </div>
          </section>
          <div className="settings-save">
            <span>Değişiklikler yeni planlama işlerine uygulanır.</span>
            <Button type="submit" icon={Check} loading={busy}>
              Ayarları kaydet
            </Button>
          </div>
        </form>
        <div>
          <section className="card connection-card">
            <span className="connection-icon">
              <Database size={25} />
            </span>
            <h2>Veri bağlantısı</h2>
            <Tag tone={DATA_MODE === 'demo' ? 'amber' : 'green'}>
              {DATA_MODE === 'demo' ? 'Yerel demo' : 'API'}
            </Tag>
            <p>
              {DATA_MODE === 'demo'
                ? 'Veriler bu tarayıcıda saklanır. Henüz bir backend, veritabanı veya gerçek kuantum cihazı bağlı değil.'
                : 'Veriler yapılandırılan API üzerinden okunur. Yetkilendirme sunucu oturumuyla uygulanmalıdır.'}
            </p>
            <dl>
              <div>
                <dt>Arayüz</dt>
                <dd>Next.js · TypeScript</dd>
              </div>
              <div>
                <dt>Harita</dt>
                <dd>MapLibre / Şema</dd>
              </div>
              <div>
                <dt>Saat dilimi</dt>
                <dd>Europe/Istanbul</dd>
              </div>
              <div>
                <dt>Birimler</dt>
                <dd>kg · m³ · km</dd>
              </div>
            </dl>
            <div className="connection-note">
              <ShieldCheck size={15} />
              Giriş ve kullanıcı rolleri demo amaçlıdır.
            </div>
          </section>
          <section className="card data-tools">
            <h2>Çalışma alanı verileri</h2>
            <p>Yerel verinizi saklayın veya başlangıç örneklerine dönün.</p>
            <Button
              variant="secondary"
              icon={Download}
              onClick={() => {
                downloadFile('calisma-alani-yedek.json', JSON.stringify(data, null, 2));
                toast('Çalışma alanı dışa aktarıldı.');
              }}
            >
              Verileri dışa aktar
            </Button>
            <Button
              variant="ghost"
              icon={RotateCcw}
              disabled={DATA_MODE !== 'demo'}
              onClick={() => setConfirm(true)}
            >
              Demo verilerini sıfırla
            </Button>
          </section>
        </div>
      </div>
      {confirm && (
        <Modal
          title="Örnek çalışma alanına dön"
          description="Bu tarayıcıda eklediğiniz sipariş, araç, ayar ve plan taslakları başlangıç verisiyle değiştirilecek."
          onClose={() => setConfirm(false)}
        >
          <div className="modal-body">
            <p>Gerekli verileri önce dışa aktarabilirsiniz.</p>
          </div>
          <div className="modal-footer">
            <Button variant="secondary" onClick={() => setConfirm(false)}>
              Vazgeç
            </Button>
            <Button
              variant="danger"
              onClick={() => {
                reset();
                setConfirm(false);
                window.location.reload();
              }}
            >
              Örnek verileri yükle
            </Button>
          </div>
        </Modal>
      )}
    </div>
  );
}
