import { defineConfig } from '@playwright/test';
import path from 'node:path';
import fs from 'node:fs';
// Keep browser temporary files inside this workspace on restricted Windows hosts.
process.env.TEMP = path.resolve('work/browser-temp');
process.env.TMP = process.env.TEMP;
fs.mkdirSync(process.env.TEMP, { recursive: true });
export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: false,
  workers: 1,
  timeout: 45000,
  retries: 0,
  reporter: [
    ['list'],
    ['html', { open: 'never', outputFolder: 'work/frontend-qa/playwright-report' }],
  ],
  outputDir: 'work/frontend-qa/test-results',
  use: {
    baseURL: 'http://127.0.0.1:3000',
    channel: 'msedge',
    headless: true,
    viewport: { width: 1440, height: 1000 },
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  webServer: {
    command: 'npm run dev',
    url: 'http://127.0.0.1:3000',
    reuseExistingServer: true,
    timeout: 60000,
  },
});
