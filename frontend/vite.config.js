import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The dev server runs on http://localhost:5173.
// Every request to /api is sent to the FastAPI backend on port 8000,
// so the frontend and backend look like one site (no CORS problems).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    host: true, // also reachable from your phone on the same Wi-Fi
    proxy: {
      "/api": {
        target: process.env.VITE_API_TARGET || "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
});
