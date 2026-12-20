import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  build: { chunkSizeWarningLimit: 1200 }, // the 3D chunk is lazy-loaded on the workspace only
  plugins: [react(), tailwindcss()],
  server: {
    proxy: { "/api": { target: process.env.STOREY_API ?? "http://localhost:8000", changeOrigin: true } },
  },
});
