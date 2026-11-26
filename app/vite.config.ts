import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In sviluppo le chiamate /api e /ws vanno al Core su :8700.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://localhost:8700",
      "/ws": { target: "ws://localhost:8700", ws: true },
    },
  },
});
