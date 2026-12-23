import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { resolve } from "node:path";
import { createSocket } from "node:dgram";

// IP du PC sur le Wi-Fi (aucun paquet envoyé : connect() en UDP choisit juste l'interface).
// Le téléphone qui scanne un QR charge React par cette adresse ; « localhost » désignerait le téléphone.
// Même calcul que _ip_wifi() dans config/settings.py.
function ipWifi() {
  return new Promise((ok) => {
    const s = createSocket("udp4");
    s.on("error", () => (s.close(), ok("localhost")));
    s.connect(1, "10.255.255.255", () => {
      const ip = s.address().address;
      s.close();
      ok(ip);
    });
  });
}

// Le code React vit dans frontend/. Django le charge via django-vite :
//  - en dev  : http://<IP Wi-Fi>:5173/static/dist/main.jsx (servi par Vite, joignable par le PC et le téléphone)
//  - en prod : /static/dist/... (fichiers compilés dans frontend_dist/)
export default defineConfig(async () => {
  const ip = await ipWifi();
  return {
    root: resolve(import.meta.dirname, "frontend"),
    base: "/static/dist/",
    plugins: [react(), tailwindcss()],
    server: {
      host: true, // écoute sur toutes les interfaces : PC (localhost) et téléphone (Wi-Fi)
      port: 5173,
      strictPort: true,
      origin: `http://${ip}:5173`,
      cors: true, // la page vient de Django (:8000), les modules de Vite (:5173)
    },
    build: {
      outDir: resolve(import.meta.dirname, "frontend_dist"),
      emptyOutDir: true,
      manifest: "manifest.json",
      rollupOptions: { input: resolve(import.meta.dirname, "frontend/main.jsx") },
    },
  };
});
