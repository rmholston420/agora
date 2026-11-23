import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// Loopback-only dev server (SEC-1): 8401 so the API keeps 8400 (spec §2.5).
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 8401,
    proxy: {
      "/api": { target: "http://127.0.0.1:8400", changeOrigin: false },
      "/health": { target: "http://127.0.0.1:8400", changeOrigin: false },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,tsx}"],
      exclude: ["src/**/*.test.*", "src/vite-env.d.ts"],
      reporter: ["text", "json", "json-summary"],
      reportsDirectory: "coverage",
    },
  },
});
