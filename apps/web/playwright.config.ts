import { defineConfig } from "@playwright/test";

const webPort = process.env.E2E_WEB_PORT ?? "5173";
const baseURL = `http://127.0.0.1:${webPort}`;

export default defineConfig({
  testDir: "./tests",
  use: { baseURL },
  webServer: {
    command: `npm run dev -- --host 127.0.0.1 --port ${webPort}`,
    url: baseURL,
    reuseExistingServer: true,
    env: {
      VITE_API_BASE_URL: process.env.E2E_API_BASE_URL ?? "http://127.0.0.1:8002",
    },
  },
});
