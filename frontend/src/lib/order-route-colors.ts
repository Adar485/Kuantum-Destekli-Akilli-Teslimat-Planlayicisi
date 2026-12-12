import type { LineString, MultiLineString } from 'geojson';
import type { Route } from './types';
// One consistent assignment for the full plan, independent of vehicle filters.
const PALETTE = [
  '#147d64',
  '#b4482c',
  '#6554c0',
  '#1565a6',
  '#a33275',
  '#8b650d',
  '#007c91',
  '#ad3d43',
  '#536a21',
  '#764b9b',
  '#596579',
  '#b05b1c',
];
export const RETURN_COLOR = '#64748b';
export function colorAt(index: number): string {
  return (
    PALETTE[index] ??
    `hsl(${(((index - PALETTE.length) * 137.50776405003785) % 360).toFixed(6)}, 67%, 36%)`
  );
}
export function orderRouteColors(ids: Iterable<string>): Map<string, string> {
  return new Map([...new Set(ids)].sort().map((id, index) => [id, colorAt(index)]));
}

export function vehicleRouteColorIndices(
  routes: ReadonlyArray<Pick<Route, 'vehicleId' | 'vehicleColorIndex'>>,
): Map<string, number> {
  const ids = [...new Set(routes.map((route) => route.vehicleId))].sort();
  const indices = new Map<string, number>();
  for (const { vehicleId, vehicleColorIndex } of routes) {
    if (
      typeof vehicleColorIndex === 'number' &&
      Number.isInteger(vehicleColorIndex) &&
      vehicleColorIndex >= 0
    )
      indices.set(vehicleId, vehicleColorIndex);
  }
  if (ids.length < 2) return indices;
  const used = new Set(indices.values());
  let next = 0;
  for (const id of ids) {
    if (indices.has(id)) continue;
    while (used.has(next)) next++;
    indices.set(id, next++);
  }
  return indices;
}

export function vehicleRouteColor(indices: ReadonlyMap<string, number>, id: string) {
  const index = indices.get(id);
  return index === undefined ? undefined : colorAt(index);
}

type RoadInput = {
  vehicle_id?: string;
  geometry: LineString | MultiLineString | null;
  legs?: {
    order_id: string | null;
    color_index?: number | null;
    geometry: LineString | MultiLineString;
  }[];
};
export const ROAD_LINE_PAINT = {
  'line-color': ['get', 'color'] as ['get', string],
  'line-width': 5,
  'line-opacity': 0.85,
  'line-offset': ['get', 'offset'] as ['get', string],
};
export function resolvedOrderColors(
  ids: Iterable<string>,
  roads: RoadInput[],
): Map<string, string> {
  const colors = orderRouteColors(ids);
  for (const road of roads)
    for (const leg of road.legs ?? []) {
      if (leg.order_id && Number.isInteger(leg.color_index) && leg.color_index! >= 0)
        colors.set(leg.order_id, colorAt(leg.color_index!));
    }
  return colors;
}
export function roadFeaturesForMap(
  roads: RoadInput[],
  ids: Iterable<string>,
  vehicleIndices: ReadonlyMap<string, number> = new Map(),
) {
  const colors = resolvedOrderColors(ids, roads);
  const indices = new Map([...colors.keys()].map((id, index) => [id, index]));
  for (const road of roads)
    for (const leg of road.legs ?? []) {
      if (leg.order_id && Number.isInteger(leg.color_index) && leg.color_index! >= 0)
        indices.set(leg.order_id, leg.color_index!);
    }
  return roads.flatMap((road) => {
    const vehicleId = road.vehicle_id ?? '';
    const vehicleIndex = vehicleIndices.get(vehicleId);
    const vehicleColor = vehicleRouteColor(vehicleIndices, vehicleId);
    // Offset routes sharing the same street so the first few vehicles remain visible.
    const vehicleOffset = vehicleIndex === undefined ? 0 : ((vehicleIndex % 5) - 2) * 3;
    if (road.legs?.length)
      return road.legs.map((leg) => ({
        type: 'Feature' as const,
        properties: {
          order_id: leg.order_id ?? '',
          vehicle_id: vehicleId,
          vehicle_return: !!vehicleColor && !leg.order_id,
          color:
            vehicleColor ??
            (leg.order_id ? (colors.get(leg.order_id) ?? RETURN_COLOR) : RETURN_COLOR),
          offset: vehicleColor
            ? vehicleOffset
            : leg.order_id
              ? (((indices.get(leg.order_id) ?? 0) % 5) - 2) * 1.5
              : 0,
        },
        geometry: leg.geometry,
      }));
    return road.geometry
      ? [
          {
            type: 'Feature' as const,
            properties: {
              order_id: '',
              vehicle_id: vehicleId,
              vehicle_return: false,
              color: vehicleColor ?? RETURN_COLOR,
              offset: vehicleOffset,
            },
            geometry: road.geometry,
          },
        ]
      : [];
  });
}
