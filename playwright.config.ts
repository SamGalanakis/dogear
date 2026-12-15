import { defineConfig } from '@playwright/test'
export default defineConfig({
  testMatch: '**/*.spec.ts',
  workers: 1,
  use: {
    baseURL: process.env.DOGEAR_URL || 'http://127.0.0.1:8080',
    viewport: { width: 1280, height: 800 },
    trace: 'off',
  },
})
