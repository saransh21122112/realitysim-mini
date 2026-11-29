import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const backend = { target: "http://127.0.0.1:8000", ws: true }; // keeps the Host header, so origin checks still pass

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": backend, "/ws": backend } },
  build: { chunkSizeWarningLimit: 6000 }, // Three.js and Plotly are large; this is a local app
});
