import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  // Relative asset URLs, so the built bundle works at "/", "/marta/", or
  // anywhere else without being rebuilt.  The backend decides where it is
  // mounted at runtime via BASE_PATH; nothing here needs to know.
  base: "./",
  plugins: [react()],
  server: {
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
