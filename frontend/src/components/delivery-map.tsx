'use client';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { Map as StreetMap, Marker, GeoJSONSource, LngLatBoundsLike } from 'maplibre-gl';
import { LocateFixed, MapPin, Minus, Plus } from 'lucide-react';
import type { Order, Plan, Route, Settings, Vehicle } from '@/lib/types';
import { streetMapStyle, mapRequest } from '@/lib/map-style';
import { IconButton } from './ui';
import { apiRequest } from '@/lib/api';
import {
  resolvedOrderColors,
  roadFeaturesForMap,
  vehicleRouteColor,
  vehicleRouteColorIndices,
  ROAD_LINE_PAINT,
  RETURN_COLOR,
} from '@/lib/order-route-colors';
import type { LineString, MultiLineString } from 'geojson';

type RoadFeature = {
  route_id: string;
  vehicle_id: string;
  wave_no: number;
  geometry: LineString | MultiLineString | null;
  provider: string | null;
  error: string | null;
  legs?: {
    from_sequence: number;
    to_sequence: number;
    order_id: string | null;
    color_index?: number | null;
    stop_type: string;
    geometry: LineString | MultiLineString;
  }[];
};
const EMPTY_ROADS: RoadFeature[] = [];
const UNASSIGNED_COLOR = '#4f46e5';
type RoadReply = { plan_version: number; matrix_provider: string; routes: RoadFeature[] };

type Props = {
  orders: Order[];
  vehicles: Vehicle[];
  plan: Plan;
  routes?: Route[];
  settings: Settings;
  selectedVehicle?: string;
  onOrder?: (id: string) => void;
  large?: boolean;
};
export function DeliveryMap({
  orders,
  vehicles,
  plan,
  routes = plan.routes,
  settings,
  selectedVehicle,
  onOrder,
  large,
}: Props) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<StreetMap | null>(null);
  const markers = useRef<Marker[]>([]);
  const callback = useRef(onOrder);
  const boundsKey = useRef('');
  const fitTarget = useRef<{ bounds: LngLatBoundsLike; padding: number } | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [roadData, setRoadData] = useState<{
    key: string;
    routes: RoadFeature[];
    state: 'loading' | 'ready' | 'partial' | 'error';
    approximate: boolean;
  } | null>(null);
  const [roadRetry, setRoadRetry] = useState(0);
  const fullOrderIds = useMemo(
    () => plan.routes.flatMap((route) => route.stops.map((stop) => stop.orderId)),
    [plan.routes],
  );
  const vehicleIndices = useMemo(() => vehicleRouteColorIndices(plan.routes), [plan.routes]);
  const visibleRoutes = useMemo(
    () => routes.filter((route) => !selectedVehicle || route.vehicleId === selectedVehicle),
    [routes, selectedVehicle],
  );
  const highlightOrder = useCallback((identity: string | null) => {
    const instance = map.current;
    if (instance?.getLayer('delivery-selected-line'))
      instance.setFilter('delivery-selected-line', ['==', ['get', 'order_id'], identity]);
  }, []);
  const routeVehicles = [...new Set(visibleRoutes.map((r) => r.vehicleId))].sort().join(',');
  const stopSignature = visibleRoutes.map((r) => r.stops.map((s) => s.orderId).join(',')).join(';');
  const roadKey =
    plan.source === 'api' && plan.version > 0 && routeVehicles
      ? `${plan.version}:${routeVehicles}:${stopSignature}`
      : '';
  const roadPaths = roadData?.key === roadKey ? roadData.routes : EMPTY_ROADS;
  const orderColors = useMemo(
    () => resolvedOrderColors(fullOrderIds, roadPaths),
    [fullOrderIds, roadPaths],
  );
  const features = useMemo(
    () => roadFeaturesForMap(roadPaths, fullOrderIds, vehicleIndices),
    [roadPaths, fullOrderIds, vehicleIndices],
  );
  const roadState = roadKey ? (roadData?.key === roadKey ? roadData.state : 'loading') : 'none';
  useEffect(() => {
    if (!roadKey) return;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 45000);
    let mounted = true;
    // Bound client concurrency; each vehicle may contain several depot-loading waves.
    const ids = routeVehicles.split(',');
    const results: RoadReply[] = [];
    let next = 0;
    let failedRequests = false;
    const loading = setTimeout(() => {
      if (mounted) setRoadData({ key: roadKey, routes: [], state: 'loading', approximate: false });
    }, 0);
    async function consume() {
      while (next < ids.length && !controller.signal.aborted) {
        const vehicle = ids[next++];
        try {
          const result = await apiRequest<RoadReply>(
            `/plan-versions/${plan.version}/road-geometry?vehicle_id=${encodeURIComponent(vehicle)}`,
            { signal: controller.signal },
          );
          if (result.plan_version !== plan.version) {
            failedRequests = true;
            continue;
          }
          results.push(result);
        } catch {
          failedRequests = true;
        }
      }
    }
    void Promise.all([consume(), consume()]).then(() => {
      if (!mounted) return;
      clearTimeout(timer);
      clearTimeout(loading);
      const routes = results.flatMap((r) => r.routes);
      const success = routes.some((r) => r.geometry);
      const failures = failedRequests || routes.some((r) => !r.geometry || r.error);
      setRoadData({
        key: roadKey,
        routes,
        state: success ? (failures ? 'partial' : 'ready') : 'error',
        approximate: results.some((r) => r.matrix_provider.startsWith('FALLBACK')),
      });
    });
    return () => {
      mounted = false;
      clearTimeout(timer);
      clearTimeout(loading);
      controller.abort();
    };
  }, [roadKey, routeVehicles, plan.version, roadRetry]);
  const [failed, setFailed] = useState(false);
  const initial = useRef({ orders, settings });
  useEffect(() => {
    callback.current = onOrder;
  }, [onOrder]);
  useEffect(() => {
    let disposed = false;
    let instance: StreetMap | undefined;
    let resizeObserver: ResizeObserver | undefined;
    void import('maplibre-gl')
      .then((lib) => {
        if (disposed || !container.current) return;
        const { settings: depot, orders: points } = initial.current;
        const first = points.find((o) => o.locationVerified && o.status !== 'cancelled');
        const center: [number, number] = depot.depotName
          ? [depot.depotLng, depot.depotLat]
          : first
            ? [first.lng, first.lat]
            : [35.2, 39.0];
        try {
          instance = new lib.Map({
            container: container.current,
            style: streetMapStyle(),
            transformRequest: mapRequest,
            center,
            zoom: depot.depotName || first ? 12 : 5,
            maxZoom: 19,
            attributionControl: { compact: false },
            cooperativeGestures: true,
          });
          map.current = instance;
          instance.on('resize', () => {
            if (!disposed && fitTarget.current)
              instance?.fitBounds(fitTarget.current.bounds, {
                padding: fitTarget.current.padding,
                maxZoom: 15,
                duration: 0,
              });
          });
          resizeObserver = new ResizeObserver(() => instance?.resize());
          resizeObserver.observe(container.current);
          instance.on('style.load', () => {
            if (!disposed) setLoaded(true);
          });
          instance.on('sourcedata', (event) => {
            if (!disposed && event.sourceId === 'streets' && event.tile?.state === 'loaded')
              setFailed(false);
          });
          instance.on('error', () => {
            if (!disposed) setFailed(true);
          });
        } catch {
          if (!disposed) setFailed(true);
        }
      })
      .catch(() => {
        if (!disposed) setFailed(true);
      });
    return () => {
      disposed = true;
      markers.current.forEach((pin) => pin.remove());
      resizeObserver?.disconnect();
      instance?.remove();
      map.current = null;
    };
  }, []);
  useEffect(() => {
    if (!loaded || !map.current) return;
    const instance = map.current;
    let disposed = false;
    void import('maplibre-gl').then((lib) => {
      if (disposed) return;
      markers.current.forEach((pin) => pin.remove());
      markers.current = [];
      const selectedIds = new Set(visibleRoutes.flatMap((r) => r.stops.map((s) => s.orderId)));
      const points = orders.filter(
        (o) =>
          o.locationVerified &&
          o.status !== 'cancelled' &&
          (!selectedVehicle || selectedIds.has(o.id)),
      );
      const geojson = { type: 'FeatureCollection' as const, features };
      const source = instance.getSource('delivery-routes') as GeoJSONSource | undefined;
      if (source) {
        source.setData(geojson);
        highlightOrder(null);
      } else {
        instance.addSource('delivery-routes', { type: 'geojson', data: geojson });
        instance.addLayer({
          id: 'delivery-lines',
          type: 'line',
          source: 'delivery-routes',
          filter: ['==', ['get', 'vehicle_return'], false],
          paint: ROAD_LINE_PAINT,
        });
        instance.addLayer({
          id: 'delivery-return-lines',
          type: 'line',
          source: 'delivery-routes',
          filter: ['==', ['get', 'vehicle_return'], true],
          paint: { ...ROAD_LINE_PAINT, 'line-dasharray': [2, 2] },
        });
        instance.addLayer({
          id: 'delivery-selected-line',
          type: 'line',
          source: 'delivery-routes',
          filter: ['==', ['get', 'order_id'], null],
          paint: { ...ROAD_LINE_PAINT, 'line-width': 8, 'line-opacity': 1 },
        });
      }
      const extent = new lib.LngLatBounds();
      for (const feature of features) {
        const lines =
          feature.geometry.type === 'LineString'
            ? [feature.geometry.coordinates]
            : feature.geometry.coordinates;
        for (const line of lines)
          for (const point of line) extent.extend(point as [number, number]);
      }
      for (const order of points) {
        const route = visibleRoutes.find((r) => r.stops.some((s) => s.orderId === order.id));
        const vehicle = vehicles.find((v) => v.id === route?.vehicleId);
        const number = route ? route.stops.findIndex((s) => s.orderId === order.id) + 1 : null;
        const routeColor = route
          ? (vehicleRouteColor(vehicleIndices, route.vehicleId) ?? orderColors.get(order.id))
          : undefined;
        const element = document.createElement('button');
        element.type = 'button';
        element.className = 'map-marker';
        element.style.background = routeColor ?? UNASSIGNED_COLOR;
        element.style.color = '#fff';
        element.dataset.orderId = order.id;
        element.dataset.routeColor = routeColor ?? UNASSIGNED_COLOR;
        if (route) element.dataset.vehicleId = route.vehicleId;
        element.onmouseenter = () => highlightOrder(order.id);
        element.onmouseleave = () => highlightOrder(null);
        element.onfocus = () => highlightOrder(order.id);
        element.onblur = () => highlightOrder(null);
        element.textContent = order.status === 'delivered' ? '✓' : number ? String(number) : '•';
        element.setAttribute(
          'aria-label',
          `${order.externalId} ${order.customer}${vehicle ? ' · ' + vehicle.plate : ' · Henüz atanmadı'}`,
        );
        element.title = `${order.customer} · ${order.address}`;
        element.onclick = () => callback.current?.(order.id);
        markers.current.push(
          new lib.Marker({ element }).setLngLat([order.lng, order.lat]).addTo(instance),
        );
        extent.extend([order.lng, order.lat]);
      }
      if (settings.depotName) {
        const element = document.createElement('div');
        element.className = 'map-depot';
        element.textContent = '⌂';
        element.setAttribute('aria-label', settings.depotName);
        element.title = settings.depotName;
        markers.current.push(
          new lib.Marker({ element })
            .setLngLat([settings.depotLng, settings.depotLat])
            .addTo(instance),
        );
        extent.extend([settings.depotLng, settings.depotLat]);
      }
      const key = JSON.stringify([
        selectedVehicle,
        settings.depotName,
        settings.depotLat,
        settings.depotLng,
        points.map((o) => [o.id, o.lat, o.lng]),
        extent.isEmpty() ? null : extent.toArray(),
      ]);
      if (!extent.isEmpty())
        fitTarget.current = { bounds: extent.toArray(), padding: large ? 75 : 65 };
      if (!extent.isEmpty() && key !== boundsKey.current) {
        instance.fitBounds(extent, { padding: large ? 75 : 65, maxZoom: 15, duration: 0 });
        boundsKey.current = key;
      }
    });
    return () => {
      disposed = true;
    };
  }, [
    loaded,
    orders,
    vehicles,
    visibleRoutes,
    settings,
    selectedVehicle,
    large,
    features,
    orderColors,
    vehicleIndices,
    highlightOrder,
  ]);
  const visibleOrders = orders.filter((o) => o.status !== 'cancelled' && o.locationVerified);
  const vehicleMode = vehicleIndices.size > 0;
  const legendVehicleIds = vehicleMode
    ? [...new Set(visibleRoutes.map((route) => route.vehicleId))]
    : [];
  const legendOrderIds = vehicleMode
    ? []
    : [...new Set(visibleRoutes.flatMap((route) => route.stops.map((stop) => stop.orderId)))];
  const legacyRoad =
    !vehicleMode && roadPaths.some((route) => route.geometry && !route.legs?.length);
  return (
    <div className={`map-frame ${large ? 'map-large' : ''}`}>
      <div className="map-surface">
        <div
          className="map-canvas"
          ref={container}
          role="region"
          aria-label="Depo ve teslimat noktaları haritası"
        />
      </div>
      <div className="map-top-left">
        <span className="map-location">
          <MapPin size={13} />
          {settings.depotName || 'Teslimat noktaları'}
        </span>
      </div>
      {failed && (
        <div className="map-fallback-note">
          Harita yüklenemedi. Backend bağlantısını ve Geoapify kotasını kontrol edin.
        </div>
      )}
      {!visibleOrders.length && !settings.depotName && (
        <div className="map-empty-note">
          Depo veya sipariş konumu eklediğinizde burada görünecek.
        </div>
      )}
      <div className="map-controls">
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
          disabled={!settings.depotName}
          onClick={() =>
            map.current?.flyTo({ center: [settings.depotLng, settings.depotLat], zoom: 14 })
          }
        />
      </div>
      <div className="map-bottom-left">
        <details className="map-order-colors">
          <summary
            style={{
              background: 'var(--surface-glass)',
              border: '1px solid #e3e8d9',
              borderRadius: 5,
              padding: '7px 10px',
              fontSize: 10,
              width: 'fit-content',
              cursor: 'pointer',
            }}
          >
            {legendVehicleIds.length
              ? `Araç renkleri (${legendVehicleIds.length})`
              : legendOrderIds.length
                ? `Sipariş renkleri (${legendOrderIds.length})`
                : 'Harita açıklaması'}
          </summary>
          <div className="map-legend" style={{ maxHeight: 100, overflowY: 'auto', marginTop: 5 }}>
            {legendVehicleIds.map((id) => {
              const vehicle = vehicles.find((v) => v.id === id);
              const color = vehicleRouteColor(vehicleIndices, id);
              return (
                <span
                  key={id}
                  className="vehicle-road-legend"
                  data-vehicle-id={id}
                  data-route-color={color}
                >
                  <i style={{ background: color, width: 9, height: 9 }} />
                  {vehicle?.plate ?? id}
                </span>
              );
            })}
            {legendOrderIds.map((id) => {
              const order = orders.find((o) => o.id === id);
              return (
                <button
                  key={id}
                  type="button"
                  data-order-id={id}
                  data-route-color={orderColors.get(id)}
                  className="order-road-legend"
                  title={order?.customer}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 4,
                    border: 0,
                    background: 'transparent',
                    fontSize: 9,
                    color: 'inherit',
                    cursor: 'pointer',
                  }}
                  onMouseEnter={() => highlightOrder(id)}
                  onMouseLeave={() => highlightOrder(null)}
                  onFocus={() => highlightOrder(id)}
                  onBlur={() => highlightOrder(null)}
                  onClick={() => callback.current?.(id)}
                >
                  <i style={{ background: orderColors.get(id), width: 9, height: 9 }} />
                  {order?.externalId ?? id}
                </button>
              );
            })}
            <span>
              {vehicleMode ? (
                <i
                  style={{
                    borderTop: '2px dashed currentColor',
                    borderRadius: 0,
                    width: 14,
                    height: 0,
                  }}
                />
              ) : (
                <i style={{ background: RETURN_COLOR }} />
              )}
              Depoya dönüş
            </span>
            <span>
              <i style={{ background: UNASSIGNED_COLOR }} />
              Plansız sipariş
            </span>
            <span>⌂ Depo</span>
            <span>✓ Teslim edildi</span>
          </div>
        </details>
      </div>
      <div className="map-disclaimer" aria-live="polite">
        {roadState === 'loading' ? (
          'Yol rotası yükleniyor…'
        ) : roadState === 'error' || roadState === 'partial' ? (
          <>
            Yol rotası {roadState === 'partial' ? 'bazı araçlar için ' : ''}alınamadı.{' '}
            <button type="button" onClick={() => setRoadRetry((n) => n + 1)}>
              Yeniden dene
            </button>
          </>
        ) : roadState === 'ready' ? (
          'Yolları izleyen rota · Planın durak sırası korundu'
        ) : (
          'Depo ve sipariş konumları'
        )}
        {legacyRoad && (
          <span className="road-leg-note">
            {' '}
            Sipariş yol renkleri alınamadı; mevcut yol gri gösteriliyor.
          </span>
        )}
        {roadData?.key === roadKey && roadData.approximate && (
          <span className="road-matrix-note">
            {' '}
            Planın mesafe/süre hesabı yaklaşık verilere dayanıyor.
          </span>
        )}
      </div>
    </div>
  );
}
