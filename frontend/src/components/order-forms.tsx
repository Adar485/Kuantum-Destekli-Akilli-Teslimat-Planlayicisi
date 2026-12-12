'use client';
import { useState, type FormEvent } from 'react';
import { Check, Download, FileSpreadsheet, Package, Upload } from 'lucide-react';
import type { Order } from '@/lib/types';
import { useApp } from './provider';
import provinces from '@/data/turkey-districts.json';
import { LocationField, type SelectedLocation } from './location-picker';
import { Modal, Field, Button, Tag, ErrorNote } from './ui';
import { number, downloadFile, dateLabel } from '@/lib/format';
import { orderCsvTemplate, parseOrderCsv } from '@/lib/csv';
export const orderLabels = {
  pending: 'Plan bekliyor',
  planned: 'Planlandı',
  loaded: 'Araca yüklendi',
  deferred: 'Ertelendi',
  unserviceable: 'Teslimata uygun değil',
  delivered: 'Teslim edildi',
  cancelled: 'İptal edildi',
};
export const orderTones = {
  pending: 'amber',
  planned: 'blue',
  loaded: 'purple',
  deferred: 'amber',
  unserviceable: 'red',
  delivered: 'green',
  cancelled: 'neutral',
} as const;
export function OrderDetails({
  order,
  onClose,
  onEdit,
}: {
  order: Order;
  onClose: () => void;
  onEdit?: () => void;
}) {
  const { data } = useApp();
  const route = data.plan.routes.find((r) => r.stops.some((s) => s.orderId === order.id));
  const vehicle = data.vehicles.find((v) => v.id === route?.vehicleId);
  return (
    <Modal
      title={order.customer}
      description={`${order.externalId} · ${dateLabel(order.date)}`}
      onClose={onClose}
    >
      <div className="modal-body">
        <div className="detail-top">
          <span className="detail-icon">
            <Package size={27} />
          </span>
          <Tag tone={orderTones[order.status]} dot>
            {orderLabels[order.status]}
          </Tag>
        </div>
        <dl className="detail-list">
          <div>
            <dt>Teslimat adresi</dt>
            <dd>
              {order.address}
              <small>{[order.district, order.city].filter(Boolean).join(', ')}</small>
            </dd>
          </div>
          <div>
            <dt>Zaman penceresi</dt>
            <dd>
              {order.windowStart} – {order.windowEnd}
            </dd>
          </div>
          <div>
            <dt>Paket bilgisi</dt>
            <dd>
              {number(order.weightKg, 2)} kg · {number(order.volumeM3, 2)} m³
            </dd>
          </div>
          <div>
            <dt>Hizmet süresi</dt>
            <dd>{order.serviceMinutes} dakika</dd>
          </div>
          <div>
            <dt>Konum</dt>
            <dd>
              {order.lat.toFixed(5)}, {order.lng.toFixed(5)}
              <small>
                {order.locationVerified
                  ? 'Koordinatlar doğrulandı'
                  : 'Koordinat doğrulaması bekliyor'}
              </small>
            </dd>
          </div>
          <div>
            <dt>Atanan araç</dt>
            <dd>{vehicle ? `${vehicle.plate} · ${vehicle.driver}` : 'Henüz atanmadı'}</dd>
          </div>
          <div>
            <dt>Paketin konumu</dt>
            <dd>
              {order.status === 'delivered'
                ? 'Teslim edildi'
                : order.packageLocation === 'depot'
                  ? 'Dağıtım merkezi'
                  : (data.vehicles.find((v) => v.id === order.packageLocation)?.plate ??
                    order.packageLocation)}
            </dd>
          </div>
        </dl>
      </div>
      <div className="modal-footer">
        <Button variant="secondary" onClick={onClose}>
          Kapat
        </Button>
        {onEdit && order.status === 'pending' && <Button onClick={onEdit}>Siparişi düzenle</Button>}
      </div>
    </Modal>
  );
}
export function OrderForm({ order, onClose }: { order?: Order; onClose: () => void }) {
  const { date, saveOrder, data } = useApp();
  const [error, setError] = useState(''),
    [busy, setBusy] = useState(false);
  const [externalId, setExternalId] = useState(order?.externalId ?? '');
  const [address, setAddress] = useState(order?.address ?? '');
  const [city, setCity] = useState(order?.city ?? '');
  const [district, setDistrict] = useState(order?.district ?? '');
  const [location, setLocation] = useState<SelectedLocation | null>(
    order?.locationVerified ? { lat: order.lat, lng: order.lng } : null,
  );
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');
    const f = new FormData(e.currentTarget);
    setBusy(true);
    try {
      if (!location) throw new Error('Teslimat noktasını haritadan seçip onaylayın.');
      await saveOrder(
        {
          externalId: f.get('externalId'),
          customer: f.get('customer'),
          address: f.get('address'),
          district,
          city,
          lat: location.lat,
          lng: location.lng,
          weightKg: Number(f.get('weightKg')),
          volumeM3: Number(f.get('volumeM3')),
          serviceMinutes: Number(f.get('serviceMinutes')),
          windowStart: f.get('windowStart'),
          windowEnd: f.get('windowEnd'),
          date: f.get('date'),
          priority: f.get('priority'),
          locationVerified: true,
        },
        order?.id,
      );
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Sipariş kaydedilemedi.');
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title={order ? 'Siparişi düzenle' : 'Yeni sipariş'}
      description="Paket ve teslimat bilgilerini ekleyin. Planlama bu sınırları kullanır."
      onClose={onClose}
    >
      <form onSubmit={submit}>
        <div className="modal-body form-grid">
          {error && (
            <div className="span-2">
              <ErrorNote>{error}</ErrorNote>
            </div>
          )}
          <Field label="Sipariş numarası">
            <input
              name="externalId"
              required
              minLength={12}
              maxLength={12}
              inputMode="numeric"
              pattern="[0-9]{12}"
              title="Sipariş numarası tam 12 rakamdan oluşmalı."
              value={externalId}
              onPaste={(event) => {
                event.preventDefault();
                const digits = event.clipboardData.getData('text').replace(/[^0-9]/g, '');
                const input = event.currentTarget;
                const start = input.selectionStart ?? externalId.length;
                const end = input.selectionEnd ?? start;
                setExternalId(
                  (externalId.slice(0, start) + digits + externalId.slice(end)).slice(0, 12),
                );
              }}
              onChange={(event) => {
                const digits = event.currentTarget.value.replace(/[^0-9]/g, '').slice(0, 12);
                event.currentTarget.value = digits;
                setExternalId(digits);
              }}
              placeholder="12 rakamlı sipariş numarası"
            />
          </Field>
          <Field label="Müşteri veya işletme">
            <input
              name="customer"
              required
              minLength={2}
              maxLength={100}
              defaultValue={order?.customer}
              placeholder="Müşteri adı"
            />
          </Field>
          <div className="span-2">
            <Field label="Teslimat adresi">
              <textarea
                name="address"
                required
                minLength={5}
                maxLength={250}
                rows={2}
                value={address}
                onChange={(e) => {
                  setAddress(e.target.value);
                  setLocation(null);
                }}
                placeholder="Mahalle, cadde, bina numarası"
              />
            </Field>
          </div>
          <Field label="İl">
            <select
              name="city"
              required
              value={city}
              onChange={(e) => {
                setCity(e.target.value);
                setDistrict('');
                setLocation(null);
              }}
            >
              <option value="">İl seçin</option>
              {provinces.map((province) => (
                <option key={province.name} value={province.name}>
                  {province.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="İlçe">
            <select
              name="district"
              required
              value={district}
              disabled={!city}
              onChange={(e) => {
                setDistrict(e.target.value);
                setLocation(null);
              }}
            >
              <option value="">İlçe seçin</option>
              {(provinces.find((province) => province.name === city)?.districts ?? []).map(
                (name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ),
              )}
            </select>
          </Field>
          <Field label="Teslimat tarihi">
            <input name="date" type="date" required defaultValue={order?.date ?? date} />
          </Field>
          <Field label="Ağırlık (kg)">
            <input
              name="weightKg"
              type="number"
              required
              min="0.01"
              max="100000"
              step="0.01"
              defaultValue={order?.weightKg}
              placeholder="12"
            />
          </Field>
          <Field label="Hacim (m³)">
            <input
              name="volumeM3"
              type="number"
              required
              min="0.001"
              max="10000"
              step="0.001"
              defaultValue={order?.volumeM3}
              placeholder="0,12"
            />
          </Field>
          <Field label="En erken teslimat">
            <input
              name="windowStart"
              type="time"
              required
              defaultValue={order?.windowStart ?? '09:00'}
            />
          </Field>
          <Field label="En geç teslimat">
            <input
              name="windowEnd"
              type="time"
              required
              defaultValue={order?.windowEnd ?? '17:00'}
            />
          </Field>
          <Field label="Hizmet süresi (dk)">
            <input
              name="serviceMinutes"
              type="number"
              required
              min={1}
              max={240}
              defaultValue={order?.serviceMinutes ?? 5}
            />
          </Field>
          <Field label="Öncelik">
            <select name="priority" defaultValue={order?.priority ?? 'normal'}>
              <option value="normal">Normal</option>
              <option value="high">Yüksek</option>
            </select>
          </Field>
          <LocationField
            title="Alıcı adresini haritadan seç"
            address={[address, district, city].filter(Boolean).join(', ')}
            value={location}
            center={
              order
                ? { lat: order.lat, lng: order.lng }
                : data.settings.depotName
                  ? { lat: data.settings.depotLat, lng: data.settings.depotLng }
                  : undefined
            }
            onChange={setLocation}
          />
        </div>
        <div className="modal-footer">
          <Button variant="secondary" type="button" onClick={onClose}>
            Vazgeç
          </Button>
          <Button type="submit" icon={Check} loading={busy}>
            {order ? 'Değişiklikleri kaydet' : 'Siparişi ekle'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
export function CsvImport({ onClose }: { onClose: () => void }) {
  const { data, importOrders } = useApp();
  const [parsed, setParsed] = useState<ReturnType<typeof parseOrderCsv> | null>(null),
    [filename, setFilename] = useState(''),
    [error, setError] = useState(''),
    [busy, setBusy] = useState(false);
  async function fileChanged(file?: File) {
    if (!file) return;
    setError('');
    if (file.size > 2 * 1024 * 1024) {
      setError('Dosya en fazla 2 MB olabilir.');
      return;
    }
    setFilename(file.name);
    setParsed(parseOrderCsv(await file.text(), data.orders));
  }
  const valid = parsed?.rows.filter((r) => r.data.success).length ?? 0;
  const hasErrors = !!parsed && (parsed.errors.length > 0 || valid !== parsed.rows.length);
  async function submit() {
    if (!parsed || hasErrors || !valid) return;
    setBusy(true);
    try {
      await importOrders(parsed.rows.flatMap((r) => (r.data.success ? [r.data.data] : [])));
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Aktarım başarısız.');
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title="CSV ile sipariş aktar"
      description="Önce dosyayı kontrol edin, ardından siparişleri birlikte ekleyin."
      onClose={onClose}
      wide
    >
      <div className="modal-body">
        {error && <ErrorNote>{error}</ErrorNote>}
        <div className="import-template">
          <span className="import-icon">
            <FileSpreadsheet size={24} />
          </span>
          <div>
            <strong>Doğru formatla başlayın</strong>
            <p>12 sütunlu boş şablon · UTF-8 · En fazla 500 satır</p>
          </div>
          <Button
            variant="secondary"
            icon={Download}
            onClick={() =>
              downloadFile(
                'siparis-sablonu.csv',
                '\uFEFF' + orderCsvTemplate(),
                'text/csv;charset=utf-8',
              )
            }
          >
            Şablonu indir
          </Button>
        </div>
        <label className="file-drop">
          <Upload size={28} />
          <strong>{filename || 'CSV dosyanızı seçin'}</strong>
          <span>Virgül veya noktalı virgül ayracı · En fazla 2 MB</span>
          <input
            type="file"
            accept=".csv,text/csv"
            aria-label="CSV dosyası seç"
            onChange={(e) => void fileChanged(e.target.files?.[0])}
          />
        </label>
        {parsed && (
          <>
            <div className="import-summary">
              <Tag tone={hasErrors ? 'amber' : 'green'}>{valid} geçerli satır</Tag>
              <span>{parsed.rows.length - valid} hatalı satır</span>
            </div>
            {parsed.errors.map((e, i) => (
              <ErrorNote key={i}>{e}</ErrorNote>
            ))}
            <div className="import-preview table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Satır</th>
                    <th>Sipariş</th>
                    <th>Müşteri</th>
                    <th>Kontrol</th>
                  </tr>
                </thead>
                <tbody>
                  {parsed.rows.map((r) => (
                    <tr key={r.line}>
                      <td>{r.line}</td>
                      <td>{r.raw.externalId}</td>
                      <td>{r.raw.customer}</td>
                      <td>
                        {r.data.success ? (
                          <span className="valid-text">
                            <Check size={14} /> Hazır
                          </span>
                        ) : (
                          <span className="invalid-text">{r.data.errors.join(' ')}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="form-hint">
              Hatalı satır varsa hiçbir sipariş eklenmez. İçe aktarılan koordinatlar ayrıca
              doğrulanmalıdır.
            </p>
          </>
        )}
      </div>
      <div className="modal-footer">
        <Button variant="secondary" onClick={onClose}>
          Vazgeç
        </Button>
        <Button
          icon={Upload}
          disabled={!valid || hasErrors}
          loading={busy}
          onClick={() => void submit()}
        >
          {valid ? `${valid} siparişi aktar` : 'Siparişleri aktar'}
        </Button>
      </div>
    </Modal>
  );
}
