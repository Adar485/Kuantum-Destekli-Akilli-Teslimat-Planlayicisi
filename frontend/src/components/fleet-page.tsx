'use client';
import { useState, type FormEvent } from 'react';
import { useSearchParams } from 'next/navigation';
import Link from 'next/link';
import {
  ArrowRight,
  Check,
  Clock3,
  Pencil,
  Plus,
  Search,
  Truck,
  UserRound,
  Weight,
  Trash2,
} from 'lucide-react';
import type { Vehicle } from '@/lib/types';
import { useApp } from './provider';
import { useAuth } from './auth-provider';
import { can } from '@/lib/access';
import { Button, Empty, ErrorNote, Field, Modal, PageHeading, Progress, Tag } from './ui';
import { number, km, initials } from '@/lib/format';
import { vehicleLoad } from '@/lib/domain';
function VehicleForm({ vehicle, onClose }: { vehicle?: Vehicle; onClose: () => void }) {
  const { saveVehicle } = useApp();
  const [error, setError] = useState(''),
    [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError('');
    try {
      await saveVehicle(
        {
          plate: f.get('plate'),
          name: f.get('name'),
          driver: f.get('driver'),
          capacityKg: Number(f.get('capacityKg')),
          capacityM3: Number(f.get('capacityM3')),
          shiftStart: f.get('shiftStart'),
          shiftEnd: f.get('shiftEnd'),
          available: f.get('available') === 'on',
        },
        vehicle?.id,
      );
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title={vehicle ? 'Araç bilgilerini düzenle' : 'Filoya araç ekle'}
      description="Kapasiteler ve vardiya saatleri planlama sınırlarını belirler."
      onClose={onClose}
    >
      <form onSubmit={submit}>
        <div className="modal-body form-grid">
          {error && (
            <div className="span-2">
              <ErrorNote>{error}</ErrorNote>
            </div>
          )}
          <Field label="Plaka">
            <input
              name="plate"
              required
              minLength={5}
              maxLength={20}
              defaultValue={vehicle?.plate}
              placeholder="34 QD 105"
            />
          </Field>
          <Field label="Araç modeli">
            <input
              name="name"
              required
              minLength={2}
              defaultValue={vehicle?.name}
              placeholder="Ford Transit"
            />
          </Field>
          <div className="span-2">
            <Field label="Sürücü adı">
              <input
                name="driver"
                required
                minLength={2}
                defaultValue={vehicle?.driver}
                placeholder="Ad Soyad"
              />
            </Field>
          </div>
          <Field label="Ağırlık kapasitesi (kg)">
            <input
              name="capacityKg"
              type="number"
              required
              min="1"
              max="100000"
              step="1"
              defaultValue={vehicle?.capacityKg ?? 750}
            />
          </Field>
          <Field label="Hacim kapasitesi (m³)">
            <input
              name="capacityM3"
              type="number"
              required
              min="0.1"
              max="1000"
              step="0.1"
              defaultValue={vehicle?.capacityM3 ?? 5}
            />
          </Field>
          <Field label="Vardiya başlangıcı">
            <input
              name="shiftStart"
              type="time"
              required
              defaultValue={vehicle?.shiftStart ?? '08:00'}
            />
          </Field>
          <Field label="Vardiya bitişi">
            <input
              name="shiftEnd"
              type="time"
              required
              defaultValue={vehicle?.shiftEnd ?? '18:00'}
            />
          </Field>
          <label className="checkbox-label span-2">
            <input name="available" type="checkbox" defaultChecked={vehicle?.available ?? true} />
            <span>
              Bu araç planlama için kullanılabilir.
              <small>Aktif rotası olan araç önce yeniden planlanmalıdır.</small>
            </span>
          </label>
        </div>
        <div className="modal-footer">
          <Button variant="secondary" type="button" onClick={onClose}>
            Vazgeç
          </Button>
          <Button icon={Check} loading={busy} type="submit">
            {vehicle ? 'Değişiklikleri kaydet' : 'Aracı ekle'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
export function FleetPage() {
  const { user } = useAuth();
  const mayEdit = can(user, 'fleet:write');
  const { data, deleteVehicle } = useApp();
  const [deleting, setDeleting] = useState<Vehicle | null>(null);
  const [deleteError, setDeleteError] = useState('');
  const [deleteBusy, setDeleteBusy] = useState(false);
  const params = useSearchParams();
  const [query, setQuery] = useState(params.get('q') ?? ''),
    [form, setForm] = useState<Vehicle | 'new' | null>(null);
  const vehicles = data.vehicles.filter(
    (v) =>
      !v.deleted &&
      `${v.plate} ${v.name} ${v.driver}`
        .toLocaleLowerCase('tr-TR')
        .includes(query.toLocaleLowerCase('tr-TR')),
  );
  return (
    <div className="page-enter">
      <PageHeading
        title="Araç filosu"
        description="Doğru araç, doğru kapasite. Filonuzu ve sürücülerinizi yönetin."
      >
        {mayEdit && (
          <Button icon={Plus} onClick={() => setForm('new')}>
            Araç ekle
          </Button>
        )}
      </PageHeading>
      <div className="fleet-summary-grid">
        <div className="card fleet-summary">
          <span className="subtle-icon">
            <Truck size={20} />
          </span>
          <div>
            <small>Toplam araç</small>
            <strong>{data.vehicles.filter((v) => !v.deleted).length}</strong>
          </div>
          <Tag tone="green">{data.vehicles.filter((v) => v.available).length} kullanılabilir</Tag>
        </div>
        <div className="card fleet-summary">
          <span className="subtle-icon">
            <Weight size={20} />
          </span>
          <div>
            <small>Toplam taşıma kapasitesi</small>
            <strong>
              {number(
                data.vehicles.filter((v) => v.available).reduce((s, v) => s + v.capacityKg, 0),
              )}{' '}
              <small>kg</small>
            </strong>
          </div>
        </div>
        <div className="card fleet-summary">
          <span className="subtle-icon">
            <UserRound size={20} />
          </span>
          <div>
            <small>Atanmış sürücü</small>
            <strong>
              {
                new Set(
                  data.vehicles
                    .filter((v) => !v.deleted && v.driver && v.driver !== 'Atanmamış')
                    .map((v) => v.driver),
                ).size
              }
            </strong>
          </div>
        </div>
      </div>
      <div className="section-toolbar">
        <div>
          <h2>Filonuz</h2>
          <p>{vehicles.length} araç gösteriliyor</p>
        </div>
        <div className="search-input">
          <Search size={16} />
          <input
            aria-label="Filoda ara"
            placeholder="Plaka, sürücü veya model ara..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      </div>
      <div className="vehicle-grid">
        {vehicles.map((v) => {
          const load = vehicleLoad(v, data),
            r = data.plan.routes.find((r) => r.vehicleId === v.id);
          return (
            <section className="card vehicle-card" key={v.id}>
              <div className="vehicle-card-top">
                <span
                  className="vehicle-card-icon"
                  style={{ color: v.color, background: v.color + '12' }}
                >
                  <Truck size={28} strokeWidth={1.5} />
                </span>
                <Tag tone={!v.available ? 'neutral' : r ? 'green' : 'blue'} dot>
                  {!v.available ? 'Kullanıma kapalı' : r ? 'Rotaya atandı' : 'Planlamaya hazır'}
                </Tag>
              </div>
              <div className="vehicle-title">
                <div>
                  <h2>{v.plate}</h2>
                  <p>{v.name}</p>
                </div>
                <button
                  hidden={!mayEdit}
                  className="icon-button"
                  aria-label={`${v.plate} araç bilgilerini düzenle`}
                  onClick={() => setForm(v)}
                >
                  <Pencil size={16} />
                </button>
              </div>
              <div className="driver-line">
                <span
                  className="driver-avatar"
                  style={{ color: v.color, background: v.color + '12' }}
                >
                  {initials(v.driver)}
                </span>
                <div>
                  <strong>{v.driver}</strong>
                  <small>Atanmış sürücü</small>
                </div>
                <span className="shift-label">
                  <Clock3 size={13} />
                  {v.shiftStart}–{v.shiftEnd}
                </span>
              </div>
              <div className="vehicle-capacity">
                <div>
                  <span>Ağırlık</span>
                  <strong>
                    {number(load.kg)} <small>/ {number(v.capacityKg)} kg</small>
                  </strong>
                </div>
                <Progress value={(load.kg / v.capacityKg) * 100} color={v.color} />
                <div>
                  <span>Hacim</span>
                  <strong>
                    {number(load.m3, 2)} <small>/ {number(v.capacityM3, 1)} m³</small>
                  </strong>
                </div>
                <Progress value={(load.m3 / v.capacityM3) * 100} color={v.color} />
              </div>
              {mayEdit && (
                <Button
                  variant="ghost"
                  icon={Trash2}
                  onClick={() => {
                    setDeleting(v);
                    setDeleteError('');
                  }}
                >
                  Aracı sil
                </Button>
              )}
              <div className="vehicle-card-bottom">
                <span>
                  {r ? `${r.stops.length} durak · ${km(r.distanceKm)}` : 'Henüz rota atanmadı'}
                </span>
                <Link href={`/rotalar?vehicle=${v.id}`}>
                  Rotayı gör <ArrowRight size={14} />
                </Link>
              </div>
            </section>
          );
        })}
        <button hidden={!mayEdit} className="add-vehicle-card" onClick={() => setForm('new')}>
          <span>
            <Plus size={25} />
          </span>
          <strong>Filonuzu büyütün</strong>
          <p>Yeni araç ve sürücü ekleyin</p>
        </button>
      </div>
      {!vehicles.length && query && (
        <Empty title="Araç bulunamadı" description="Arama kelimesini değiştirin." />
      )}
      {form && (
        <VehicleForm vehicle={form === 'new' ? undefined : form} onClose={() => setForm(null)} />
      )}
      {deleting && (
        <Modal
          title="Araç silinsin mi?"
          description={deleting.plate}
          onClose={() => setDeleting(null)}
        >
          <div className="modal-body">
            <p>
              Bu araç filo listesinden kaldırılacak. Aracı içeren yayımlanmamış taslaklar iptal
              edilecek.
            </p>
            {deleteError && <ErrorNote>{deleteError}</ErrorNote>}
          </div>
          <div className="modal-footer">
            <Button variant="secondary" onClick={() => setDeleting(null)}>
              Vazgeç
            </Button>
            <Button
              variant="danger"
              loading={deleteBusy}
              onClick={async () => {
                setDeleteBusy(true);
                try {
                  await deleteVehicle(deleting.id);
                  setDeleting(null);
                } catch (error) {
                  setDeleteError((error as Error).message);
                } finally {
                  setDeleteBusy(false);
                }
              }}
            >
              Aracı sil
            </Button>
          </div>
        </Modal>
      )}
    </div>
  );
}
