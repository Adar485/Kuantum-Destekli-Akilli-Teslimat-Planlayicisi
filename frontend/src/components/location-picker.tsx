'use client';
import { useEffect, useRef, useState } from 'react';
import type { Map as StreetMap, Marker } from 'maplibre-gl';
import { Check, LocateFixed, MapPin, Search } from 'lucide-react';
import { apiRequest } from '@/lib/api';
import { streetMapStyle, mapRequest } from '@/lib/map-style';
import { Button, ErrorNote, Modal } from './ui';

export type SelectedLocation = { lat: number; lng: number; label?: string };
type SearchResult = SelectedLocation & { label: string; district: string };

export function LocationField({
  title,
  address,
  value,
  center,
  onChange,
}: {
  title: string;
  address: string;
  value: SelectedLocation | null;
  center?: SelectedLocation;
  onChange: (point: SelectedLocation) => void;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div className="location-field span-2">
      <div className="location-field-status">
        <MapPin size={19} />
        <div>
          <strong>{value ? 'Harita konumu seçildi' : 'Haritadan bir konum seçin'}</strong>
          <small>
            {value?.label ||
              (value
                ? 'Seçilen nokta rota hesabında kullanılacak.'
                : 'Bina girişini işaretleyerek teslimat noktasını belirleyin.')}
          </small>
        </div>
      </div>
      <Button type="button" variant="secondary" icon={MapPin} onClick={() => setOpen(true)}>
        {title}
      </Button>
      {open && (
        <LocationPicker
          address={address}
          value={value}
          center={center}
          onClose={() => setOpen(false)}
          onConfirm={(point) => {
            onChange(point);
            setOpen(false);
          }}
        />
      )}
    </div>
  );
}

function LocationPicker({
  address,
  value,
  center,
  onClose,
  onConfirm,
}: {
  address: string;
  value: SelectedLocation | null;
  center?: SelectedLocation;
  onClose: () => void;
  onConfirm: (point: SelectedLocation) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<StreetMap | null>(null);
  const marker = useRef<Marker | null>(null);
  const [point, setPoint] = useState<SelectedLocation | null>(value);
  const [query, setQuery] = useState(address.slice(0, 250));
  const [results, setResults] = useState<SearchResult[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [mapError, setMapError] = useState('');
  const [ready, setReady] = useState(false);
  const selectRef = useRef<(point: SelectedLocation) => void>(() => {});
  const initial = useRef({ value, center });
  const searchAbort = useRef<AbortController | null>(null);
  const sequence = useRef(0);

  useEffect(() => {
    let disposed = false;
    let instance: StreetMap | null = null;
    let pin: Marker | null = null;
    void import('maplibre-gl')
      .then((lib) => {
        if (disposed || !container.current) return;
        const start = initial.current.value ?? initial.current.center;
        try {
          instance = new lib.Map({
            container: container.current,
            style: streetMapStyle(),
            transformRequest: mapRequest,
            center: start ? [start.lng, start.lat] : [35.2, 39.0],
            zoom: start ? 15 : 5.5,
            maxZoom: 19,
            attributionControl: { compact: false },
          });
          map.current = instance;
          instance.addControl(new lib.NavigationControl({ showCompass: false }), 'top-right');
          pin = new lib.Marker({ color: '#4f46e5', draggable: true });
          marker.current = pin;
          if (initial.current.value)
            pin.setLngLat([initial.current.value.lng, initial.current.value.lat]).addTo(instance);
          pin.on('dragend', () => {
            const position = pin!.getLngLat();
            selectRef.current({ lat: position.lat, lng: position.lng });
          });
          instance.on('click', (event) =>
            selectRef.current({ lat: event.lngLat.lat, lng: event.lngLat.wrap().lng }),
          );
          instance.on('load', () => {
            if (!disposed) {
              instance?.resize();
            }
          });
          // Do not wait for every remote tile: a slow edge tile must not lock a visible map.
          instance.on('sourcedata', (event) => {
            if (!disposed && event.sourceId === 'streets' && event.tile?.state === 'loaded') {
              setReady(true);
              setMapError('');
            }
          });
          instance.on('error', () => {
            if (!disposed)
              setMapError(
                'Harita yüklenemedi. İnternet bağlantınızı kontrol edin; pencereyi kapatıp yeniden açabilirsiniz.',
              );
          });
        } catch {
          if (!disposed)
            setMapError(
              'Harita açılamadı. Tarayıcınızın donanım hızlandırmasını ve internet bağlantısını kontrol edin.',
            );
        }
      })
      .catch(() => {
        if (!disposed) setMapError('Harita bileşeni yüklenemedi. Pencereyi yeniden açın.');
      });
    return () => {
      disposed = true;
      pin?.remove();
      instance?.remove();
      map.current = null;
      marker.current = null;
      searchAbort.current?.abort();
    };
  }, []);

  useEffect(() => {
    selectRef.current = (next) => {
      sequence.current++;
      searchAbort.current?.abort();
      setBusy(false);
      setResults([]);
      setError('');
      setPoint(next);
      if (map.current && marker.current)
        marker.current.setLngLat([next.lng, next.lat]).addTo(map.current);
    };
  });

  async function search() {
    const text = query.trim();
    if (text.length < 3) {
      setError('Aramak için en az 3 karakterlik adres yazın.');
      return;
    }
    searchAbort.current?.abort();
    const controller = new AbortController();
    searchAbort.current = controller;
    const ticket = ++sequence.current;
    setBusy(true);
    setError('');
    setResults([]);
    try {
      const found = await apiRequest<SearchResult[]>(
        '/locations/search?q=' + encodeURIComponent(text),
        { signal: controller.signal },
      );
      if (ticket !== sequence.current) return;
      setResults(found);
      if (!found.length)
        setError('Adres bulunamadı. İl ve ilçe ekleyerek arayın veya haritadan nokta seçin.');
    } catch (err) {
      if (ticket === sequence.current && !controller.signal.aborted)
        setError((err as Error).message);
    } finally {
      if (ticket === sequence.current) setBusy(false);
    }
  }

  // Reverse lookup is optional: network failure must not erase a valid, user-selected point.
  useEffect(() => {
    if (!point || point.label) return;
    const controller = new AbortController();
    const next = point;
    const ticket = sequence.current;
    const timer = setTimeout(() => {
      void apiRequest<SearchResult[]>(`/locations/reverse?lat=${next.lat}&lng=${next.lng}`, {
        signal: controller.signal,
      })
        .then((found) => {
          if (!controller.signal.aborted && ticket === sequence.current && found[0])
            setPoint({ ...next, label: found[0].label });
        })
        .catch(() => {});
    }, 650);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [point]);

  return (
    <Modal
      title="Haritadan konum seç"
      description="Adresi arayın; haritaya tıklayarak veya işareti sürükleyerek bina girişini belirleyin."
      onClose={onClose}
      wide
    >
      <div className="modal-body location-picker-body">
        <div className="location-search">
          <label className="field">
            <span>Haritada adres ara</span>
            <input
              value={query}
              maxLength={250}
              onChange={(e) => {
                setQuery(e.target.value);
                sequence.current++;
                searchAbort.current?.abort();
                setBusy(false);
                setResults([]);
                setError('');
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  void search();
                }
              }}
              placeholder="Mahalle, cadde, ilçe ve il"
            />
          </label>
          <Button type="button" icon={Search} loading={busy} onClick={() => void search()}>
            Adresi ara
          </Button>
        </div>
        {error && <ErrorNote>{error}</ErrorNote>}
        {!!results.length && (
          <ul className="location-results" aria-label="Adres arama sonuçları">
            {results.map((result, i) => (
              <li key={i}>
                <button
                  type="button"
                  onClick={() => {
                    selectRef.current(result);
                    map.current?.flyTo({
                      center: [result.lng, result.lat],
                      zoom: 17,
                      duration: 600,
                    });
                  }}
                >
                  <MapPin size={17} />
                  <span>{result.label}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {mapError && <ErrorNote>{mapError}</ErrorNote>}
        {!ready && !mapError && <p role="status">Sokak haritası yükleniyor…</p>}
        <div
          ref={container}
          className="location-map"
          role="region"
          aria-label="Konum seçim haritası"
        />
        <div className="location-picker-summary" aria-live="polite">
          <MapPin size={20} />
          <div>
            <strong>{point ? 'Nokta seçildi' : 'Henüz nokta seçilmedi'}</strong>
            <p>
              {point?.label ||
                (point
                  ? 'Açık adresiniz korunur. İşaretin doğru bina girişinde olduğunu kontrol edin.'
                  : 'Haritada teslimat noktasını işaretleyin.')}
            </p>
          </div>
        </div>
        <Button
          type="button"
          variant="ghost"
          icon={LocateFixed}
          disabled={!ready}
          onClick={() => {
            const p = map.current?.getCenter();
            if (p) selectRef.current({ lat: p.lat, lng: p.wrap().lng });
          }}
        >
          Haritanın merkezini seç
        </Button>
        <small className="muted">
          Adres arama:{' '}
          <a href="https://www.geoapify.com/" target="_blank" rel="noopener noreferrer">
            Geoapify
          </a>
          . Harita üzerindeki işaret, açık adresin tamlığını otomatik olarak doğrulamaz.
        </small>
      </div>
      <div className="modal-footer">
        <Button type="button" variant="secondary" onClick={onClose}>
          Vazgeç
        </Button>
        <Button
          type="button"
          icon={Check}
          disabled={!point || !ready}
          onClick={() => {
            if (point) onConfirm(point);
          }}
        >
          Bu konumu kullan
        </Button>
      </div>
    </Modal>
  );
}
