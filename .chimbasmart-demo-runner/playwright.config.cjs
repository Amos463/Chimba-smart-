const { defineConfig } = require('@playwright/test');
const path = require('path');
module.exports = defineConfig({
  testDir: '/workspaces/Chimba-smart-/ChimbaSmart_v0.5.0-rc3/frontend' + '/e2e',
  testMatch: 'engine-ui.spec.cjs',
  timeout: 900000,
  workers: 1,
  reporter: [['list']],
  outputDir: '/workspaces/Chimba-smart-/artifacts/demo' + '/playwright-results',
  use: {
    baseURL: 'http://127.0.0.1:8000',
    browserName: 'chromium',
    headless: true,
    video: 'on',
    screenshot: 'on',
    trace: 'retain-on-failure'
  }
});
