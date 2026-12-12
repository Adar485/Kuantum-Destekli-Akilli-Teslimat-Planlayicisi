import type { StyleSpecification, RequestParameters } from 'maplibre-gl';
import { API_BASE } from './api';

export function mapRequest(url: string): RequestParameters {
  return {
    url,
    ...(url.startsWith(API_BASE + '/locations/tiles/') ? { credentials: 'include' as const } : {}),
  };
}

export function streetMapStyle(): StyleSpecification {
  return {
    version: 8,
    sources: {
      streets: {
        type: 'raster',
        tiles: [API_BASE + '/locations/tiles/{z}/{x}/{y}.png'],
        tileSize: 256,
        maxzoom: 19,
        attribution:
          'Powered by <a href="https://www.geoapify.com/" target="_blank" rel="noopener noreferrer">Geoapify</a> | © <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap contributors</a>',
      },
    },
    layers: [{ id: 'streets', type: 'raster', source: 'streets' }],
  };
}
