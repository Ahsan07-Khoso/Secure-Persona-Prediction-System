/// <reference types="vitest" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development the Vite server proxies /api to Django, so the browser sees ONE origin.
// This keeps the SameSite=Strict refresh-token cookie working (Decision D8) and mirrors
// production, where Nginx does the same proxying.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // Fail loudly if 5173 is taken, instead of silently moving to 5174/5175 (which breaks the
    // configured FRONTEND_URL, email links and social sign-in redirect URLs).
    strictPort: true,
    proxy: { "/api": { target: "http://127.0.0.1:8000", changeOrigin: false } },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: "./src/setupTests.ts",
  },
});
