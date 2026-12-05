import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // In development the backend runs on its own port (backend/README.md).
  server: { proxy: { "/api": "http://localhost:8000" } },
  // Recharts makes the one bundle about 760 kB; accepted for an app served locally (ADR-0013).
  build: { chunkSizeWarningLimit: 800 },
  // css.include: contrast.test.ts reads app.css as text (?raw), which Vitest empties otherwise.
  test: { environment: "jsdom", css: { include: [/app\.css/] } },
});
