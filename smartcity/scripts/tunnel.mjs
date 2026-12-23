// npm run demo : ouvre un lien https public vers le site (tunnel Cloudflare gratuit, sans compte).
// Le lien n'est affiché qu'une fois réellement actif sur Internet : ouvert trop tôt, le téléphone
// reçoit « site introuvable » et le garde en mémoire plusieurs minutes. Cloudflare met de quelques
// secondes à quelques minutes à activer un lien : on attend le même lien (en redemander un autre
// remettrait l'attente à zéro). Le lien est aussi affiché en QR code, à scanner avec le téléphone.
import { spawn, spawnSync } from "node:child_process";
import dnsSysteme, { Resolver } from "node:dns/promises";
import QRCode from "qrcode";

const ESSAIS = 2; // un second lien seulement si le premier n'est jamais activé
const ATTENTE_MAX = 6 * 60_000; // ms
const pause = (ms) => new Promise((ok) => setTimeout(ok, ms));

// On interroge directement les serveurs de noms de Cloudflare, pas un DNS public : un DNS public
// interrogé trop tôt garderait en mémoire « ce nom n'existe pas » et le donnerait au téléphone.
async function serveursCloudflare() {
  try {
    const noms = await dnsSysteme.resolveNs("trycloudflare.com");
    const ips = (await Promise.all(noms.map((n) => dnsSysteme.resolve4(n).catch(() => [])))).flat();
    if (ips.length) return ips;
  } catch {
    /* repli ci-dessous */
  }
  return ["1.1.1.1", "8.8.8.8"];
}
const dns = new Resolver({ timeout: 3000, tries: 1 });
let tunnel = null;

function arreter() {
  if (tunnel && tunnel.exitCode === null) {
    // Sous Windows, tuer le cmd ne suffit pas : on arrête aussi cloudflared, son processus enfant.
    spawnSync("taskkill", ["/pid", String(tunnel.pid), "/T", "/F"], { stdio: "ignore" });
  }
  tunnel = null;
}

function ouvrir() {
  return new Promise((ok) => {
    tunnel = spawn("cmd.exe", ["/d", "/c", "scripts\\cloudflared.cmd", "tunnel", "--no-autoupdate", "--url", "http://localhost:8000"]);
    let lien = null;
    const lire = (morceau) => {
      const texte = String(morceau);
      const m = texte.match(/https:\/\/[a-z0-9-]+\.trycloudflare\.com/);
      if (m && !lien) ok((lien = m[0]));
      // On cache le journal de cloudflared (très bavard), sauf ses erreurs.
      for (const ligne of texte.split("\n")) if (/ ERR /.test(ligne)) console.error(ligne.trim());
    };
    tunnel.stdout.on("data", lire);
    tunnel.stderr.on("data", lire);
    tunnel.on("exit", () => {
      if (!lien) ok(null);
      else if (actif) {
        console.log("\nLe tunnel s'est fermé : relancez npm run demo pour obtenir un nouveau lien.");
        process.exit(1);
      }
    });
  });
}

async function joignable(lien) {
  const nom = new URL(lien).hostname;
  const debut = Date.now();
  let dernierMessage = debut;
  while (Date.now() - debut < ATTENTE_MAX) {
    if (tunnel === null || tunnel.exitCode !== null) return false;
    try {
      await dns.resolve4(nom);
      await pause(3000); // le temps que la connexion du tunnel soit prête derrière le nom
      return true;
    } catch {
      if (Date.now() - dernierMessage >= 20_000) {
        dernierMessage = Date.now();
        console.log(`  … Cloudflare active le lien (${Math.round((Date.now() - debut) / 1000)} s). N'ouvrez rien pour l'instant.`);
      }
      await pause(3000);
    }
  }
  return false;
}

async function afficher(lien) {
  const qr = await QRCode.toString(lien, { type: "terminal", small: true });
  const ligne = "=".repeat(lien.length + 8);
  console.log(`\n${ligne}\n  LIEN DU SITE (téléphone, iPhone, PC) : scannez le QR code ou tapez\n\n    ${lien}\n${ligne}\n${qr}`);
  console.log("  Le lien change à chaque lancement. Arrêter : Ctrl + C\n");
}

let actif = false;
process.on("SIGINT", () => (arreter(), process.exit(0)));
process.on("exit", arreter);

dns.setServers(await serveursCloudflare());
for (let essai = 1; essai <= ESSAIS; essai++) {
  console.log(essai === 1 ? "Ouverture du lien public…" : `Cloudflare n'a pas activé ce lien : nouvel essai (${essai}/${ESSAIS})…`);
  const lien = await ouvrir();
  if (lien) console.log(`Lien créé, en attente de son activation par Cloudflare (de quelques secondes à quelques minutes)…`);
  if (lien && (await joignable(lien))) {
    actif = true;
    await afficher(lien);
    break;
  }
  arreter();
}
if (!actif) {
  console.log("\nAucun lien public n'a pu être activé. Vérifiez la connexion Internet, puis relancez npm run demo.");
  process.exit(1);
}
