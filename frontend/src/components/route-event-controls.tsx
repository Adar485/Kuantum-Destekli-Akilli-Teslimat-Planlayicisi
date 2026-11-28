'use client';
import { useState, type FormEvent } from 'react';
import { Clock3, Navigation, Check } from 'lucide-react';
import { useApp } from './provider';
import { useAuth } from './auth-provider';
import { can } from '@/lib/access';
import { Button, Modal, Field, ErrorNote, Tag } from './ui';
export function RouteEventControls({
  vehicleId,
  driverMode = false,
}: {
  vehicleId: string;
  driverMode?: boolean;
}) {
  const { data, routeEvent, toast } = useApp(),
    { user } = useAuth();
  const [delay, setDelay] = useState(false),
    [error, setError] = useState(''),
    [busy, setBusy] = useState(false);
  const departed = data.activity.some(
    (a) =>
      a.vehicleId === vehicleId &&
      a.planVersion === data.plan.version &&
      a.eventType === 'VEHICLE_DEPARTED',
  );
  const mayDepart = driverMode && can(user, 'delivery:write'),
    mayDelay = can(user, 'delivery:write') || can(user, 'plans:run');
  async function report(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      await routeEvent(
        vehicleId,
        'VEHICLE_DELAYED',
        Number(new FormData(e.currentTarget).get('minutes')),
      );
      setDelay(false);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className="route-event-actions">
        {mayDepart &&
          (departed ? (
            <Tag tone="green">
              <Check size={13} />
              Yola çıkış bildirildi
            </Tag>
          ) : (
            <Button
              icon={Navigation}
              variant="secondary"
              onClick={async () => {
                try {
                  await routeEvent(vehicleId, 'VEHICLE_DEPARTED');
                } catch (e) {
                  toast((e as Error).message, 'error');
                }
              }}
            >
              Yola çıktım
            </Button>
          ))}
        {mayDelay && (
          <Button icon={Clock3} variant="secondary" onClick={() => setDelay(true)}>
            Gecikme bildir
          </Button>
        )}
      </div>
      {delay && (
        <Modal
          title="Gecikme bildir"
          description="Bildiriminiz güncel planın yeniden değerlendirilmesini sağlar; teslimat pencereleri otomatik olarak değiştirilmez."
          onClose={() => setDelay(false)}
        >
          <form onSubmit={report}>
            <div className="modal-body">
              {error && <ErrorNote>{error}</ErrorNote>}
              <Field label="Tahmini gecikme (dakika)">
                <input name="minutes" type="number" required min={1} max={240} defaultValue={15} />
              </Field>
            </div>
            <div className="modal-footer">
              <Button type="button" variant="secondary" onClick={() => setDelay(false)}>
                Vazgeç
              </Button>
              <Button type="submit" icon={Check} loading={busy}>
                Bildirimi kaydet
              </Button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
