import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // In development the backend runs on its own port (backend/README.md).
  server: { proxy: { "/api": "http://localhost:8000" } },
  test: { environment: "jsdom" },
});
