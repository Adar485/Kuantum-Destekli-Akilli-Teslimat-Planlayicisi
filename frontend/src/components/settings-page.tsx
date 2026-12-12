'use client';
import { useState, type FormEvent } from 'react';
import { z } from 'zod';
import { Check, Download } from 'lucide-react';
import { useApp } from './provider';
import { LocationField, type SelectedLocation } from './location-picker';
import { Button, CardHeading, ErrorNote, Field, PageHeading } from './ui';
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
  const { data, saveSettings, toast } = useApp();
  const [error, setError] = useState(''),
    [busy, setBusy] = useState(false);
  const [depotAddress, setDepotAddress] = useState(data.settings.depotAddress);
  const [depotLocation, setDepotLocation] = useState<SelectedLocation | null>(
    data.settings.depotName && data.settings.depotAddress
      ? { lat: data.settings.depotLat, lng: data.settings.depotLng }
      : null,
  );
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError('');
    try {
      if (!depotLocation) throw new Error('Depo noktasını haritadan seçip onaylayın.');
      const parsed = schema.safeParse({
        organization: f.get('organization'),
        depotName: f.get('depotName'),
        depotAddress: f.get('depotAddress'),
        depotLat: depotLocation.lat,
        depotLng: depotLocation.lng,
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
                    value={depotAddress}
                    onChange={(e) => {
                      setDepotAddress(e.target.value);
                      setDepotLocation(null);
                    }}
                    rows={2}
                  />
                </Field>
              </div>
              <LocationField
                title="Depoyu haritadan seç"
                address={depotAddress}
                value={depotLocation}
                center={
                  data.settings.depotName
                    ? { lat: data.settings.depotLat, lng: data.settings.depotLng }
                    : undefined
                }
                onChange={setDepotLocation}
              />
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
          <section className="card data-tools">
            <h2>Çalışma alanı verileri</h2>
            <p>Erişim yetkiniz olan çalışma alanı verilerini dosya olarak indirin.</p>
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
          </section>
        </div>
      </div>
    </div>
  );
}
