import type { AppUser } from '../../src/lib/access';
export const TEST_USERS: AppUser[] = [
  {
    id: 'user-admin',
    name: 'Selin Arı',
    email: 'yonetici@quantum.test',
    role: 'admin',
    status: 'active',
    orgId: 'org-demo',
    orgName: 'Anadolu Lojistik',
  },
  {
    id: 'user-driver',
    name: 'Emre Yılmaz',
    email: 'surucu@quantum.test',
    role: 'driver',
    status: 'active',
    orgId: 'org-demo',
    orgName: 'Anadolu Lojistik',
    vehicleId: 'v1',
  },
];
