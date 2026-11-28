'use client';
import { useEffect, useRef, useState } from 'react';
import type { Map as MapLibreMap, Marker } from 'maplibre-gl';
import { Layers2, LocateFixed, MapPin, Minus, Plus } from 'lucide-react';
import type { Order, Plan, Settings, Vehicle } from '@/lib/types';
import { IconButton } from './ui';

type Props = {
  orders: Order[];
  vehicles: Vehicle[];
  plan: Plan;
  settings: Settings;
  selectedVehicle?: string;
  onOrder?: (id: string) => void;
  large?: boolean;
};
const bounds = { minLng: 29.006, maxLng: 29.135, minLat: 40.946, maxLat: 41.061 };
function project(lng: number, lat: number): [number, number] {
  return [
    85 + ((lng - bounds.minLng) / (bounds.maxLng - bounds.minLng)) * 820,
    590 - ((lat - bounds.minLat) / (bounds.maxLat - bounds.minLat)) * 530,
  ];
}
function Schematic({
  orders,
  vehicles,
  plan,
  settings,
  selectedVehicle,
  onOrder,
}: {
  orders: Order[];
  vehicles: Vehicle[];
  plan: Plan;
  settings: Settings;
  selectedVehicle?: string;
  onOrder?: (id: string) => void;
}) {
  const depot = project(settings.depotLng, settings.depotLat);
  return (
    <svg
      className="schematic-map"
      viewBox="0 0 1000 650"
      role="img"
      aria-label="İstanbul teslimat noktalarının şeması. Çizgiler yol rotası değildir."
    >
      <defs>
        <pattern
          id="city-blocks"
          width="66"
          height="49"
          patternUnits="userSpaceOnUse"
          patternTransform="rotate(-21)"
        >
          <rect width="66" height="49" fill="#f3f3ed" />
          <rect
            x="4"
            y="4"
            width="58"
            height="41"
            rx="4"
            fill="#e9ebe3"
            stroke="#e1e5da"
            strokeWidth=".7"
          />
        </pattern>
        <filter id="map-shadow">
          <feDropShadow dx="0" dy="2" stdDeviation="3" floodOpacity=".12" />
        </filter>
      </defs>
      <rect width="1000" height="650" fill="url(#city-blocks)" />
      <path
        d="M0 0H220L233 60 206 110 245 164 219 218 185 250 192 296 158 334 171 370 126 404 193 454 231 475 209 502 270 542 300 564 314 650H0Z"
        fill="#dcecf0"
        stroke="#cbdee4"
        strokeWidth="2"
      />
      <path d="M0 495Q180 450 280 555T1000 650H0Z" fill="#dcecf0" />
      {Array.from({ length: 12 }, (_, i) => (
        <path
          key={i}
          d={`M${235 + i * 68} -30 Q${185 + i * 60} 230 ${275 + i * 55} 660`}
          stroke={i % 3 === 0 ? '#fff' : '#fafbf8'}
          strokeWidth={i % 3 === 0 ? 9 : 5}
          fill="none"
        />
      ))}
      {Array.from({ length: 11 }, (_, i) => (
        <path
          key={i}
          d={`M${180 - i * 4} ${20 + i * 53} Q600 ${i * 53 + 120} 1050 ${i * 53 - 20}`}
          stroke="#fff"
          strokeWidth={i % 3 === 0 ? 8 : 4}
          fill="none"
        />
      ))}
      <path d="M200 120Q480 90 680 250T1040 300" stroke="#e9d5a6" strokeWidth="14" fill="none" />
      <path d="M200 120Q480 90 680 250T1040 300" stroke="#fbf4dc" strokeWidth="10" fill="none" />
      <path d="M260 444Q590 385 1050 490" stroke="#e8dab4" strokeWidth="13" fill="none" />
      <path d="M260 444Q590 385 1050 490" stroke="#fcf7e8" strokeWidth="9" fill="none" />
      <path
        d="M351 405l63-15 29 38-37 31-65-19zM542 493l58-19 26 26-22 39-68-8zM748 117l50-10 20 39-38 19z"
        fill="#d3e4c7"
      />
      <text x="76" y="334" transform="rotate(-54 76 334)" className="water-label">
        İSTANBUL BOĞAZI
      </text>
      <text x="470" y="610" className="water-label">
        MARMARA DENİZİ
      </text>
      {[
        ['ÜSKÜDAR', 41.026, 29.025],
        ['KADIKÖY', 40.989, 29.032],
        ['ATAŞEHİR', 40.998, 29.103],
        ['GÖZTEPE', 40.979, 29.066],
        ['BOSTANCI', 40.954, 29.103],
        ['ALTUNİZADE', 41.019, 29.05],
      ].map(([label, lat, lng]) => {
        const [x, y] = project(lng as number, lat as number);
        return (
          <text className="district-label" key={label} x={x} y={y - 26} textAnchor="middle">
            {label}
          </text>
        );
      })}
      {plan.routes
        .filter((r) => !selectedVehicle || r.vehicleId === selectedVehicle)
        .map((r) => {
          const v = vehicles.find((v) => v.id === r.vehicleId);
          const points = [
            depot,
            ...r.stops.flatMap((s) => {
              const o = orders.find((o) => o.id === s.orderId);
              return o ? [project(o.lng, o.lat)] : [];
            }),
            depot,
          ];
          return (
            <g key={r.vehicleId}>
              <polyline
                points={points.map((p) => p.join(',')).join(' ')}
                fill="none"
                stroke="white"
                strokeWidth="6.5"
                strokeLinejoin="round"
              />
              <polyline
                points={points.map((p) => p.join(',')).join(' ')}
                fill="none"
                stroke={v?.color ?? '#168b70'}
                strokeWidth="3"
                strokeLinejoin="round"
                strokeLinecap="round"
              />
              {r.stops.map((s, i) => {
                const o = orders.find((o) => o.id === s.orderId);
                if (!o) return null;
                const [x, y] = project(o.lng, o.lat);
                return (
                  <g
                    className="svg-pin"
                    key={o.id}
                    transform={`translate(${x} ${y})`}
                    onClick={() => onOrder?.(o.id)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        onOrder?.(o.id);
                      }
                    }}
                    aria-label={`${v?.plate}, ${i + 1}. durak, ${o.customer}`}
                  >
                    <circle
                      r="13"
                      fill={o.status === 'delivered' ? '#fff' : (v?.color ?? '#168b70')}
                      stroke="white"
                      strokeWidth="2.5"
                      filter="url(#map-shadow)"
                    />
                    <text
                      textAnchor="middle"
                      dy="4"
                      fill={o.status === 'delivered' ? v?.color : 'white'}
                      fontSize="10"
                      fontWeight="700"
                    >
                      {o.status === 'delivered' ? '✓' : i + 1}
                    </text>
                  </g>
                );
              })}
            </g>
          );
        })}
      {orders
        .filter((o) => o.status === 'pending')
        .map((o) => {
          const [x, y] = project(o.lng, o.lat);
          return (
            <circle
              key={o.id}
              cx={x}
              cy={y}
              r="6"
              fill="#fff"
              stroke="#83918a"
              strokeWidth="2"
              strokeDasharray="3 2"
            />
          );
        })}
      <g transform={`translate(${depot[0]} ${depot[1]})`} filter="url(#map-shadow)">
        <rect
          x="-17"
          y="-17"
          width="34"
          height="34"
          rx="9"
          fill="#153e34"
          stroke="#fff"
          strokeWidth="3"
        />
        <path d="M-7 4V-4L0-9 7-4V4M-4 7V0H4V7" stroke="white" strokeWidth="1.8" fill="none" />
        <rect x="23" y="-13" width="92" height="26" rx="5" fill="white" />
        <text x="32" y="4" fontSize="10" fill="#263d32" fontWeight="600">
          Dağıtım merkezi
        </text>
      </g>
    </svg>
  );
}
export function DeliveryMap(props: Props) {
  const { orders, vehicles, plan, settings, selectedVehicle, onOrder, large } = props;
  const container = useRef<HTMLDivElement>(null),
    map = useRef<MapLibreMap | null>(null),
    markers = useRef<Marker[]>([]);
  const onOrderRef = useRef(onOrder);
  const [mode, setMode] = useState<'map' | 'schema'>('schema'),
    [failed, setFailed] = useState(false),
    [loaded, setLoaded] = useState(false);
  useEffect(() => {
    onOrderRef.current = onOrder;
  }, [onOrder]);
  useEffect(() => {
    if (mode !== 'map' || !container.current) return;
    let disposed = false;
    let instance: MapLibreMap | undefined;
    void import('maplibre-gl').then((lib) => {
      if (disposed || !container.current) return;
      try {
        instance = new lib.Map({
          container: container.current,
          style: {
            version: 8,
            sources: {
              basemap: {
                type: 'raster',
                tiles: ['https://basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png'],
                tileSize: 256,
                attribution: '© OpenStreetMap contributors © CARTO',
              },
            },
            layers: [{ id: 'basemap', type: 'raster', source: 'basemap' }],
          },
          center: [29.059, 40.999],
          zoom: 11.4,
          attributionControl: { compact: true },
          cooperativeGestures: true,
        });
        map.current = instance;
        instance.on('load', () => {
          if (!disposed) setLoaded(true);
        });
        instance.on('error', () => {
          if (!disposed) setFailed(true);
        });
      } catch {
        setFailed(true);
        setMode('schema');
      }
    });
    return () => {
      disposed = true;
      markers.current.forEach((m) => m.remove());
      markers.current = [];
      instance?.remove();
      map.current = null;
      setLoaded(false);
    };
  }, [mode]);
  useEffect(() => {
    if (!loaded || !map.current) return;
    const instance = map.current;
    let disposed = false;
    void import('maplibre-gl').then((lib) => {
      if (disposed) return;
      markers.current.forEach((m) => m.remove());
      markers.current = [];
      const features = plan.routes
        .filter((r) => !selectedVehicle || r.vehicleId === selectedVehicle)
        .map((r) => ({
          type: 'Feature' as const,
          properties: { color: vehicles.find((v) => v.id === r.vehicleId)?.color ?? '#168b70' },
          geometry: {
            type: 'LineString' as const,
            coordinates: r.geometry ?? [
              [settings.depotLng, settings.depotLat],
              ...r.stops.flatMap((s) => {
                const o = orders.find((o) => o.id === s.orderId);
                return o ? [[o.lng, o.lat]] : [];
              }),
              [settings.depotLng, settings.depotLat],
            ],
          },
        }));
      const data = { type: 'FeatureCollection' as const, features };
      if (instance.getSource('routes'))
        (instance.getSource('routes') as import('maplibre-gl').GeoJSONSource).setData(data);
      else {
        instance.addSource('routes', { type: 'geojson', data });
        instance.addLayer({
          id: 'routes-casing',
          type: 'line',
          source: 'routes',
          layout: { 'line-join': 'round', 'line-cap': 'round' },
          paint: { 'line-color': '#fff', 'line-width': 6, 'line-opacity': 0.9 },
        });
        instance.addLayer({
          id: 'routes-lines',
          type: 'line',
          source: 'routes',
          layout: { 'line-join': 'round', 'line-cap': 'round' },
          paint: {
            'line-color': ['get', 'color'],
            'line-width': 3,
            'line-opacity': 0.9,
            'line-dasharray': [3, 1],
          },
        });
      }
      for (const r of plan.routes.filter(
        (r) => !selectedVehicle || r.vehicleId === selectedVehicle,
      )) {
        const v = vehicles.find((v) => v.id === r.vehicleId);
        r.stops.forEach((s, i) => {
          const o = orders.find((o) => o.id === s.orderId);
          if (!o) return;
          const el = document.createElement('button');
          el.className = 'map-marker';
          el.style.background = o.status === 'delivered' ? 'white' : (v?.color ?? '#168b70');
          el.style.color = o.status === 'delivered' ? (v?.color ?? '#168b70') : 'white';
          el.textContent = o.status === 'delivered' ? '✓' : String(i + 1);
          el.setAttribute('aria-label', `${v?.plate}, ${i + 1}. durak, ${o.customer}`);
          el.onclick = () => onOrderRef.current?.(o.id);
          markers.current.push(
            new lib.Marker({ element: el }).setLngLat([o.lng, o.lat]).addTo(instance),
          );
        });
      }
      const el = document.createElement('div');
      el.className = 'map-depot';
      el.textContent = '⌂';
      el.setAttribute('aria-label', settings.depotName);
      markers.current.push(
        new lib.Marker({ element: el })
          .setLngLat([settings.depotLng, settings.depotLat])
          .addTo(instance),
      );
      if (features.length) {
        const b = new lib.LngLatBounds();
        features.forEach((f) =>
          f.geometry.coordinates.forEach((p) => b.extend(p as [number, number])),
        );
        instance.fitBounds(b, { padding: large ? 70 : 45, maxZoom: 13, duration: 300 });
      }
    });
    return () => {
      disposed = true;
    };
  }, [loaded, orders, plan, settings, vehicles, selectedVehicle, large]);
  const filtered = plan.routes.filter((r) => !selectedVehicle || r.vehicleId === selectedVehicle);
  return (
    <div className={`map-frame ${large ? 'map-large' : ''}`}>
      <div className="map-surface">
        {mode === 'map' ? <div className="map-canvas" ref={container} /> : <Schematic {...props} />}
      </div>
      <div className="map-top-left">
        <span className="map-location">
          <MapPin size={13} /> İstanbul, Anadolu Yakası
        </span>
      </div>
      <div className="map-top-right">
        <button
          className="map-layer-button"
          onClick={() => {
            setFailed(false);
            setMode((m) => (m === 'map' ? 'schema' : 'map'));
          }}
        >
          <Layers2 size={14} />
          {mode === 'map' ? 'Harita' : 'Şema'}
          <span>{mode === 'map' ? '↔' : '↔'}</span>
        </button>
      </div>
      {mode === 'map' && failed && (
        <div className="map-fallback-note">
          Harita katmanı yüklenemiyor. <button onClick={() => setMode('schema')}>Şemaya geç</button>
        </div>
      )}
      <div className="map-bottom-left">
        <div className="map-legend">
          {vehicles
            .filter((v) => filtered.some((r) => r.vehicleId === v.id))
            .map((v) => (
              <span key={v.id}>
                <i style={{ background: v.color }} />
                {v.plate}
              </span>
            ))}
          <span>
            <i className="pending-legend" />
            Plan bekliyor
          </span>
        </div>
      </div>
      <div className="map-controls">
        {mode === 'map' ? (
          <>
            <IconButton
              icon={Plus}
              label="Haritayı yakınlaştır"
              onClick={() => map.current?.zoomIn()}
            />
            <IconButton
              icon={Minus}
              label="Haritayı uzaklaştır"
              onClick={() => map.current?.zoomOut()}
            />
            <IconButton
              icon={LocateFixed}
              label="Depoyu haritada göster"
              onClick={() =>
                map.current?.flyTo({ center: [settings.depotLng, settings.depotLat], zoom: 13 })
              }
            />
          </>
        ) : (
          <span className="map-compass">
            N<span>↑</span>
          </span>
        )}
      </div>
      <div className="map-disclaimer">
        {mode === 'schema'
          ? 'Şematik önizleme · Yol geometrisi değildir'
          : '© OSM · CARTO | Örnek bağlantılar, yol rotası değildir'}
      </div>
    </div>
  );
}
