// Attend que le tunnel Cloudflare soit prêt, puis affiche son lien https bien en évidence
// (cloudflared l'écrit au milieu de nombreuses lignes de journal).
const ports = [20241, 20242, 20243, 20244, 20245];
const debut = Date.now();

async function lien() {
  for (const port of ports) {
    try {
      const r = await fetch(`http://127.0.0.1:${port}/quicktunnel`, { signal: AbortSignal.timeout(1500) });
      const { hostname } = await r.json();
      if (hostname) return `https://${hostname}`;
    } catch {
      /* pas encore prêt */
    }
  }
}

while (Date.now() - debut < 90_000) {
  const url = await lien();
  if (url) {
    const ligne = "=".repeat(url.length + 8);
    console.log(`\n${ligne}\n  LIEN DU SITE (téléphone, iPhone, PC) :\n\n    ${url}\n\n  Arrêter : Ctrl + C\n${ligne}\n`);
    process.exit(0);
  }
  await new Promise((ok) => setTimeout(ok, 1500));
}
console.log("Lien introuvable : regardez les lignes [lien] contenant trycloudflare.com");
