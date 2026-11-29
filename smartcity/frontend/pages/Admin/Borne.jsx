// Borne d'une station : la webcam lit le QR de réservation du citoyen et déverrouille le véhicule.
import { useEffect, useRef, useState } from "react";
import { Head, Link, usePage } from "@inertiajs/react";
import { AnimatePresence, motion } from "motion/react";
import jsQR from "jsqr";
import QRCode from "qrcode";
import { ArrowLeft, CameraOff, Check, Keyboard, LockOpen, ScanLine, Smartphone, X } from "lucide-react";
import { adminLayout } from "../../layouts/AppShell";
import { Btn, Card, cn, fmtTime } from "../../lib/ui";

const PAUSE_MS = 4000; // durée d'affichage d'un résultat avant le scan suivant

function beep(ok) {
  try {
    const ctx = new AudioContext();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.frequency.value = ok ? 880 : 220;
    gain.gain.setValueAtTime(0.15, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + (ok ? 0.25 : 0.4));
    osc.connect(gain).connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.4);
  } catch {
    /* son facultatif */
  }
}

function Viewfinder() {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 grid place-items-center">
      <div className="relative aspect-square w-[55%] max-w-72">
        {["top-0 left-0 border-t-4 border-l-4 rounded-tl-3xl", "top-0 right-0 border-t-4 border-r-4 rounded-tr-3xl", "bottom-0 left-0 border-b-4 border-l-4 rounded-bl-3xl", "bottom-0 right-0 border-b-4 border-r-4 rounded-br-3xl"].map((c) => (
          <span key={c} className={cn("absolute size-12 border-lime", c)} />
        ))}
        <motion.span
          className="absolute inset-x-4 h-0.5 rounded-full bg-lime shadow-[0_0_18px_4px_#c8f16999]"
          animate={{ top: ["8%", "92%", "8%"] }}
          transition={{ duration: 2.6, repeat: Infinity, ease: "easeInOut" }}
        />
      </div>
    </div>
  );
}

export default function Borne({ station, scan_url, back_url, phone_url, port }) {
  const { csrf_token } = usePage().props;
  const videoRef = useRef(null);
  const busy = useRef(false);
  const last = useRef({ code: "", t: 0 });
  const submitRef = useRef(null);
  const [camera, setCamera] = useState("starting");
  const [result, setResult] = useState(null);
  const [log, setLog] = useState([]);
  const [manual, setManual] = useState("");
  const [phoneQr, setPhoneQr] = useState(null);

  submitRef.current = (code, force = false) => {
    const now = Date.now();
    if (busy.current) return;
    if (!force && code === last.current.code && now - last.current.t < PAUSE_MS + 2000) return;
    last.current = { code, t: now };
    busy.current = true;
    const body = new FormData();
    body.append("code", code);
    fetch(scan_url, { method: "POST", body, headers: { "X-CSRFToken": csrf_token }, credentials: "same-origin" })
      .then((r) => r.json())
      .catch(() => ({ ok: false, title: "Erreur réseau", text: "La borne n'a pas pu joindre le serveur. Réessayez." }))
      .then((res) => {
        beep(res.ok);
        setResult(res);
        setLog((l) => [{ ...res, at: new Date().toISOString(), id: now }, ...l].slice(0, 6));
        setTimeout(() => {
          setResult(null);
          busy.current = false;
        }, PAUSE_MS);
      });
  };

  useEffect(() => {
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      setCamera("insecure");
      return;
    }
    let stream;
    let raf;
    let stopped = false;
    let lastScan = 0;
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d", { willReadFrequently: true });

    const tick = (t) => {
      raf = requestAnimationFrame(tick);
      const v = videoRef.current;
      if (!v || v.readyState < 2 || busy.current || t - lastScan < 150) return;
      lastScan = t;
      const w = 480;
      const h = Math.round((v.videoHeight / v.videoWidth) * w) || 360;
      canvas.width = w;
      canvas.height = h;
      ctx.drawImage(v, 0, 0, w, h);
      const found = jsQR(ctx.getImageData(0, 0, w, h).data, w, h, { inversionAttempts: "dontInvert" });
      if (found?.data) submitRef.current(found.data);
    };

    navigator.mediaDevices
      .getUserMedia({ video: { facingMode: "environment", width: { ideal: 1280 } }, audio: false })
      .then((s) => {
        if (stopped) return s.getTracks().forEach((tr) => tr.stop());
        stream = s;
        videoRef.current.srcObject = s;
        videoRef.current.play();
        setCamera("on");
        raf = requestAnimationFrame(tick);
      })
      .catch(() => setCamera("error"));

    return () => {
      stopped = true;
      cancelAnimationFrame(raf);
      stream?.getTracks().forEach((tr) => tr.stop());
    };
  }, []);

  useEffect(() => {
    if (phone_url) QRCode.toDataURL(phone_url, { width: 320, margin: 1, color: { dark: "#0f2a23", light: "#ffffff" } }).then(setPhoneQr);
  }, [phone_url]);

  const submitManual = (e) => {
    e.preventDefault();
    const code = manual.replace(/[^a-z0-9]/gi, "").toUpperCase();
    if (code.length < 8) return;
    submitRef.current(code, true);
    setManual("");
  };

  return (
    <>
      <Head title={`Borne · ${station.name}`} />
      <Link href={back_url} className="mb-5 inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-muted hover:bg-mint hover:text-ink">
        <ArrowLeft className="size-4" /> {station.name}
      </Link>

      <div className="grid items-start gap-6 xl:grid-cols-[1.4fr_1fr]">
        {/* Écran de la borne */}
        <section className="grain relative overflow-hidden rounded-[2rem] bg-deep p-5 text-paper sm:p-7">
          <div className="relative mb-5 flex flex-wrap items-end justify-between gap-3">
            <div>
              <p className="text-xs font-semibold tracking-[0.16em] text-lime uppercase">Borne</p>
              <h1 className="font-serif text-4xl leading-tight">{station.name}</h1>
            </div>
            <p className="flex items-center gap-2 text-sm text-paper/70">
              <ScanLine className="size-4 text-lime" /> Présentez le QR de votre réservation
            </p>
          </div>

          <div className="relative aspect-[4/3] overflow-hidden rounded-[1.5rem] bg-black">
            <video ref={videoRef} muted playsInline className={cn("size-full object-cover", camera !== "on" && "hidden")} />
            {camera === "on" && !result && <Viewfinder />}
            {camera !== "on" && (
              <div className="absolute inset-0 grid place-items-center p-8 text-center">
                <div>
                  {camera === "starting" ? (
                    <p className="text-paper/60">Allumage de la caméra…</p>
                  ) : (
                    <>
                      <CameraOff className="mx-auto size-10 text-paper/40" />
                      <p className="mt-3 font-semibold">{camera === "insecure" ? "Caméra bloquée sur cette adresse" : "Caméra indisponible"}</p>
                      <p className="mt-1 text-sm text-paper/60">
                        {camera === "insecure" ? `Le navigateur n'autorise la caméra qu'en local : ouvrez la borne sur http://127.0.0.1:${port}.` : "Autorisez la caméra dans le navigateur, ou saisissez le code à la main."}
                      </p>
                    </>
                  )}
                </div>
              </div>
            )}

            <AnimatePresence>
              {result && (
                <motion.div
                  key={result.title + result.text}
                  initial={{ opacity: 0, scale: 1.04 }}
                  animate={{ opacity: 1, scale: 1 }}
                  exit={{ opacity: 0 }}
                  className={cn("absolute inset-0 grid place-items-center p-8 text-center", result.ok ? "bg-green/95" : "bg-[#b4532f]/95")}
                >
                  <div>
                    <motion.span
                      initial={{ scale: 0.4, rotate: -20 }}
                      animate={{ scale: 1, rotate: 0 }}
                      transition={{ type: "spring", stiffness: 300, damping: 15 }}
                      className={cn("mx-auto grid size-24 place-items-center rounded-full", result.ok ? "bg-lime text-deep" : "bg-paper text-[#b4532f]")}
                    >
                      {result.ok ? <LockOpen className="size-11" /> : <X className="size-12" />}
                    </motion.span>
                    <p className="mt-6 font-serif text-4xl">{result.title}</p>
                    <p className="mx-auto mt-2 max-w-sm text-lg text-paper/85">{result.text}</p>
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </section>

        <div className="flex flex-col gap-5">
          <Card className="p-6">
            <h2 className="flex items-center gap-2 font-serif text-2xl">
              <Keyboard className="size-5 text-green" /> Saisir le code
            </h2>
            <p className="mt-1 text-sm text-muted">Le code est écrit sous le QR, dans « Mes réservations ».</p>
            <form onSubmit={submitManual} className="mt-4 flex gap-2">
              <input
                id="code-manuel"
                value={manual}
                onChange={(e) => setManual(e.target.value.toUpperCase())}
                placeholder="ABCD-2345"
                maxLength={9}
                autoComplete="off"
                className="w-full min-w-0 rounded-2xl border border-line bg-paper px-4 py-3 font-mono text-lg tracking-[0.2em] uppercase outline-none focus:border-green focus:ring-4 focus:ring-green/10"
              />
              <Btn type="submit" disabled={manual.replace(/[^a-z0-9]/gi, "").length < 8}>
                Valider
              </Btn>
            </form>
          </Card>

          <Card className="p-6">
            <h2 className="font-serif text-2xl">Derniers passages</h2>
            {log.length === 0 ? (
              <p className="mt-2 text-sm text-muted">Aucun scan pour l'instant.</p>
            ) : (
              <ul className="mt-3 flex flex-col gap-2">
                {log.map((l) => (
                  <li key={l.id} className="flex items-center gap-3 rounded-2xl bg-pale px-3 py-2.5">
                    <span className={cn("grid size-8 shrink-0 place-items-center rounded-full", l.ok ? "bg-mint text-green" : "bg-coral/15 text-[#b4532f]")}>
                      {l.ok ? <Check className="size-4" /> : <X className="size-4" />}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold">{l.title}</p>
                      <p className="truncate text-xs text-muted">{l.text}</p>
                    </div>
                    <span className="text-xs text-muted tabular-nums">{fmtTime(l.at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          {phone_url && (
            <Card className="flex items-center gap-5 p-6">
              {phoneQr && <img src={phoneQr} alt="QR pour ouvrir l'app sur le téléphone" className="size-28 shrink-0 rounded-xl border border-line" />}
              <div className="min-w-0">
                <h2 className="flex items-center gap-2 font-semibold">
                  <Smartphone className="size-4 text-green" /> Ouvrir l'app sur le téléphone
                </h2>
                <p className="mt-1 text-xs text-muted">
                  Même Wi-Fi que ce PC, serveur lancé avec <code className="rounded bg-pale px-1">runserver 0.0.0.0:{port}</code>. Scannez ce code avec l'appareil photo, connectez-vous en citoyen.
                </p>
                <p className="mt-2 font-mono text-[11px] break-all text-green">{phone_url}</p>
              </div>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}

Borne.layout = adminLayout;
