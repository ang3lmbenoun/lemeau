import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// The browser talks only to this server. /api/* is forwarded to the Lemeau API, so cookies stay same-origin.
const target = process.env.LEMEAU_API_URL ?? "http://api:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "/api": { target, changeOrigin: true, rewrite: (p) => p.replace(/^\/api/, "") } },
  },
  test: { environment: "jsdom", globals: true },
});
