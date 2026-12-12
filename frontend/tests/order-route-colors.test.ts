import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  orderRouteColors,
  resolvedOrderColors,
  roadFeaturesForMap,
  ROAD_LINE_PAINT,
  colorAt,
  RETURN_COLOR,
  vehicleRouteColor,
  vehicleRouteColorIndices,
} from '../src/lib/order-route-colors';
test('every full-plan order gets a unique deterministic color independent of iteration/filter order', () => {
  const ids = Array.from({ length: 1000 }, (_, i) => `order-${i}`);
  const colors = orderRouteColors(ids);
  assert.equal(new Set(colors.values()).size, ids.length);
  assert.deepEqual(orderRouteColors([...ids].reverse()), colors);
  const filtered = ids.filter((_, i) => i % 2 === 0).map((id) => colors.get(id));
  assert.equal(new Set(filtered).size, filtered.length);
});

test('vehicle colors are stable across route order and scoped API responses', () => {
  const routes = [{ vehicleId: 'van-b' }, { vehicleId: 'van-a' }, { vehicleId: 'van-b' }];
  const indices = vehicleRouteColorIndices(routes);
  assert.deepEqual(vehicleRouteColorIndices([...routes].reverse()), indices);
  assert.notEqual(vehicleRouteColor(indices, 'van-a'), vehicleRouteColor(indices, 'van-b'));
  const scoped = vehicleRouteColorIndices([{ vehicleId: 'van-b', vehicleColorIndex: 1 }]);
  assert.equal(vehicleRouteColor(scoped, 'van-b'), vehicleRouteColor(indices, 'van-b'));
  assert.equal(vehicleRouteColorIndices([{ vehicleId: 'van-b' }]).size, 0);
});

test('vehicle mode colors deliveries, returns and legacy geometry by vehicle', () => {
  const geometry = {
    type: 'LineString' as const,
    coordinates: [
      [29, 41],
      [29.001, 41.001],
    ],
  };
  const indices = vehicleRouteColorIndices([{ vehicleId: 'van-a' }, { vehicleId: 'van-b' }]);
  const [delivery, secondDelivery, depotReturn, legacy] = roadFeaturesForMap(
    [
      {
        vehicle_id: 'van-a',
        geometry,
        legs: [
          { order_id: 'order-a', color_index: 7, geometry },
          { order_id: 'order-b', color_index: 9, geometry },
          { order_id: null, geometry },
        ],
      },
      { vehicle_id: 'van-b', geometry },
    ],
    ['order-a', 'order-b'],
    indices,
  );
  assert.equal(delivery.properties.color, vehicleRouteColor(indices, 'van-a'));
  assert.equal(secondDelivery.properties.color, delivery.properties.color);
  assert.equal(depotReturn.properties.color, delivery.properties.color);
  assert.equal(delivery.properties.vehicle_return, false);
  assert.equal(depotReturn.properties.vehicle_return, true);
  assert.equal(legacy.properties.color, vehicleRouteColor(indices, 'van-b'));
  assert.notEqual(legacy.properties.color, delivery.properties.color);
  assert.equal(legacy.properties.vehicle_return, false);
});

test('actual map source uses destination colors and real geometry with a data-driven paint expression', () => {
  const first = {
    type: 'LineString' as const,
    coordinates: [
      [29, 41],
      [29.001, 41],
      [29.001, 41.001],
    ],
  };
  const second = {
    type: 'LineString' as const,
    coordinates: [
      [29.001, 41.001],
      [29.002, 41.001],
      [29.002, 41.002],
    ],
  };
  const roads = [
    {
      geometry: first,
      legs: [
        { order_id: 'b', color_index: 7, geometry: first },
        { order_id: 'a', color_index: 15, geometry: second },
        { order_id: null, geometry: first },
      ],
    },
  ];
  const features = roadFeaturesForMap(roads, ['a', 'b']);
  assert.equal(features.length, 3);
  assert.equal(features[0].geometry, first);
  assert.equal(features[1].geometry, second);
  assert.equal(features[0].properties.order_id, 'b');
  assert.equal(features[0].properties.color, colorAt(7));
  assert.equal(features[1].properties.color, colorAt(15));
  assert.notEqual(features[0].properties.color, features[1].properties.color);
  assert.equal(features[2].properties.color, RETURN_COLOR);
  assert.deepEqual(ROAD_LINE_PAINT['line-color'], ['get', 'color']);
  assert.equal(resolvedOrderColors(['b'], roads).get('b'), features[0].properties.color);
  const legacy = roadFeaturesForMap([{ geometry: second }], ['a']);
  assert.equal(legacy[0].properties.color, RETURN_COLOR);
  assert.equal(legacy[0].properties.order_id, '');
});
