import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

// During development the web app runs on port 5173 and sends /api to the backend.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, "..", "VITE_");
  return {
    envDir: "..",
    plugins: [react()],
    server: { port: 5173, proxy: { "/api": env.VITE_API_TARGET || "http://127.0.0.1:8000" } },
  };
});
