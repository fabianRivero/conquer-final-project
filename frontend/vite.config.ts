import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

/**
 * The Vite build of design 11.
 *
 * **The output lands in `STATIC_ROOT`**, which is where WhiteNoise serves
 * it from - on the SAME ORIGIN as the API (design 18.1, CAC-06). One
 * service, one origin, no second host and no CORS.
 *
 * `STATIC_ROOT` is `REPO_ROOT / "staticfiles"` - the repository root's
 * directory, NOT the backend's - so the path here is `../staticfiles`
 * from `frontend/`. The build command of `render.yaml` runs
 * `npm --prefix frontend run build` from the repository root, and the
 * relative path of the build is resolved from `frontend/`, which is
 * where `vite.config.ts` lives.
 *
 * `base: "/"` makes the bundle's asset URLs ABSOLUTE from the root:
 * `/assets/index-<hash>.js`. The application serves them - see the
 * `assets/<name>` route of `config/urls.py` - because the production
 * static files storage serves strictly from the manifest that
 * `collectstatic` writes, and the bundle is not in it. With a relative
 * base the URLs would depend on the page's route, and the bundle would
 * be asked for in two different ways depending on where the page is.
 */
export default defineConfig({
  plugins: [react()],
  css: {
    preprocessorOptions: {
      /**
       * **The modern API of Sass.**
       *
       * Vite 5 calls the LEGACY API of Sass by default, and that API is
       * deprecated: every build printed a warning that says so. The
       * modern compiler is the same Sass with the same output - the
       * warning is the only difference.
       */
      scss: {
        api: "modern-compiler",
      },
    },
  },
  build: {
    outDir: "../staticfiles",
    emptyOutDir: true,
    // The bundle's URL must answer 200 and not a blank page (landmine 2),
    // so the assets are named with a hash and the manifest is written.
    manifest: true,
    rollupOptions: {
      output: {
        entryFileNames: "assets/[name]-[hash].js",
        chunkFileNames: "assets/[name]-[hash].js",
        assetFileNames: "assets/[name]-[hash][extname]",
      },
    },
  },
  /**
   * **The dev server talks to the API through a proxy.**
   *
   * Every request of the frontend is RELATIVE (`/api/v1/…`, design 11),
   * so the dev server has to answer them itself or the API is never
   * reached. Without this block the dev server served the SPA for
   * `/api/v1/…` and every call of the application failed.
   *
   * **`changeOrigin: false` is the point of it.** Django compares the
   * `Origin` of a mutation with the host of the REQUEST, and the host
   * of the request is the dev server's when the proxy keeps it - so
   * the CSRF check passes without a `CSRF_TRUSTED_ORIGINS` for a second
   * origin, and the application keeps its one-origin promise (CAC-06).
   */
  server: {
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: false,
      },
    },
  },
  base: "/",
});
