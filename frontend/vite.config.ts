import fs from "node:fs";
import path from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

function readBackendPort(): number {
  const settingsPath = path.resolve(__dirname, "../settings.yaml");
  try {
    const content = fs.readFileSync(settingsPath, "utf-8");
    const match = content.match(/^port:\s*(\d+)/m);
    if (match) {
      return Number(match[1]);
    }
  } catch {
    // Fall back to default port when settings.yaml is absent.
  }
  return 8000;
}

const backendTarget = process.env.VITE_API_URL || `http://127.0.0.1:${readBackendPort()}`;

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/health": backendTarget,
      "/api": backendTarget,
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: "./src/test-setup.ts",
    // Node 25+ has its own localStorage, empty without a file, which hides jsdom's.
    poolOptions: { forks: { execArgv: ["--no-experimental-webstorage"] } },
  },
});
