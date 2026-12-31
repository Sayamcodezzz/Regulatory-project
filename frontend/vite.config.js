import { defineConfig } from "vite";
export default defineConfig({ server: { host: "0.0.0.0", proxy: { "/api": "http://backend:8000", "/health": "http://backend:8000" } } });
