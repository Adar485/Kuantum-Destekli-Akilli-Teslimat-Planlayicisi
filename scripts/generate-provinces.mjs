// Source: turkey-neighbourhoods 4.0.3 (MIT). Bundle only provinces/districts, not neighbourhoods.
import { getCities, getDistrictsByCityCode } from 'turkey-neighbourhoods';
import { mkdirSync, writeFileSync } from 'node:fs';
const data = getCities()
  .map(({ code, name }) => ({ name, districts: getDistrictsByCityCode(code) }))
  .sort((a, b) => a.name.localeCompare(b.name, 'tr'));
for (const directory of ['frontend/src/data', 'backend/app/data']) {
  mkdirSync(directory, { recursive: true });
  writeFileSync(directory + '/turkey-districts.json', JSON.stringify(data, null, 2) + '\n');
}
console.log(data.length + ' provinces generated.');
