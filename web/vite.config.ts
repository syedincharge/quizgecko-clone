import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// The API is not served from this origin in development, and it sends no CORS
// headers. Proxying /api keeps the browser on one origin, so the backend needs
// no change at all: the same fetch("/api/...") works when the built files are
// served next to the API in production.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: process.env.VITE_API_TARGET ?? "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
