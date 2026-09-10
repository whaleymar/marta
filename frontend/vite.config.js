import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  // Relative asset URLs, so the built bundle works at "/", "/marta/", or
  // anywhere else without being rebuilt.  The backend decides where it is
  // mounted at runtime via BASE_PATH; nothing here needs to know.
  base: "./",
  plugins: [react()],
  server: {
    // Where the dev server forwards /api.  Overridable so the frontend can be
    // pointed at a backend on another port without a second config file
    proxy: { "/api": process.env.MARTA_API_ORIGIN ?? "http://127.0.0.1:8000" },
  },
});
