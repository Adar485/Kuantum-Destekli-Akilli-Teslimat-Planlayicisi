import type { AppState } from './types';
export const COLORS = ['#168b70', '#c99b45', '#7174ce', '#5189bd'];
export function today() {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Europe/Istanbul',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date());
}
export function createEmptyState(): AppState {
  return {
    schemaVersion: 1,
    revision: 0,
    orders: [],
    vehicles: [],
    plan: {
      version: 0,
      baseVersion: 0,
      createdAt: new Date().toISOString(),
      routes: [],
      validated: false,
      source: 'api',
      changedAssignments: 0,
    },
    draft: null,
    runs: [],
    activity: [],
    settings: {
      organization: '',
      depotName: '',
      depotAddress: '',
      depotLat: 0,
      depotLng: 0,
      defaultBudget: 2,
      defaultMode: 'classical',
      notifications: true,
    },
  };
}
