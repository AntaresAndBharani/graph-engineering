import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";
import { viteSingleFile } from "vite-plugin-singlefile";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

function copyBundleToPythonAssets(): Plugin {
  return {
    name: "copy-bundle-to-python-assets",
    closeBundle() {
      const distHtml = path.resolve(__dirname, "dist", "index.html");
      const targetDir = path.resolve(__dirname, "..", "..", "sdlc_mcp", "assets");
      const targetHtml = path.join(targetDir, "app.html");
      if (!fs.existsSync(distHtml)) {
        return;
      }
      fs.mkdirSync(targetDir, { recursive: true });
      fs.copyFileSync(distHtml, targetHtml);
    },
  };
}

export default defineConfig({
  plugins: [react(), viteSingleFile(), copyBundleToPythonAssets()],
  esbuild: {
    legalComments: "none",
  },
  build: {
    target: "esnext",
    minify: "terser",
    terserOptions: {
      compress: {
        passes: 2,
      },
      format: {
        comments: false,
      },
    },
    outDir: "dist",
    emptyOutDir: true,
    cssCodeSplit: false,
    assetsInlineLimit: 100000000,
    rollupOptions: {
      input: path.resolve(__dirname, "index.html"),
      treeshake: {
        preset: "smallest",
        moduleSideEffects(id) {
          const norm = id.replace(/\\/g, "/");
          if (
            norm.includes("@modelcontextprotocol/client") ||
            norm.includes("@modelcontextprotocol/core") ||
            norm.includes("eventsource") ||
            norm.includes("zod/v4")
          ) {
            return false;
          }
          return true;
        },
      },
    },
  },
});
