import { useEffect, useRef, useState } from "react";
import { router, usePage } from "@inertiajs/react";
import { AnimatePresence, motion } from "motion/react";
import { AlertCircle, CheckCircle2, Loader2, ScanFace, X } from "lucide-react";
import { Btn, ease } from "../lib/ui";

const MODEL_URL = "/static/face-models";
let modelsPromise = null;

async function loadModels() {
  if (!modelsPromise) {
    modelsPromise = (async () => {
      const faceapi = await import("@vladmandic/face-api");
      await Promise.all([
        faceapi.nets.tinyFaceDetector.loadFromUri(MODEL_URL),
        faceapi.nets.faceLandmark68TinyNet.loadFromUri(MODEL_URL),
        faceapi.nets.faceRecognitionNet.loadFromUri(MODEL_URL),
      ]);
      return faceapi;
    })().catch((err) => {
      modelsPromise = null;
      throw err;
    });
  }
  return modelsPromise;
}

export default function FaceIdModal({ open, mode = "login", onClose, onEnrolled, onCapture }) {
  const { csrf_token, urls } = usePage().props;
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [status, setStatus] = useState("loading"); // loading | ready | scanning | done | error
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    setStatus("loading");
    setError("");

    async function init() {
      try {
        if (!navigator.mediaDevices?.getUserMedia) {
          throw new Error("Votre navigateur ne supporte pas l'accès à la caméra.");
        }
        const [_, stream] = await Promise.all([
          loadModels(),
          navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } } }),
        ]);
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
        }
        setStatus("ready");
      } catch (err) {
        if (cancelled) return;
        setStatus("error");
        setError(err?.name === "NotAllowedError" ? "Autorisez l'accès à la caméra pour utiliser Face ID." : err?.message || "Impossible d'initialiser Face ID.");
      }
    }

    init();

    const onKey = (e) => e.key === "Escape" && status !== "scanning" && onClose();
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";

    return () => {
      cancelled = true;
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
      }
    };
  }, [open]);

  async function scan() {
    if (!videoRef.current || status === "scanning" || status === "loading") return;
    setStatus("scanning");
    setError("");

    try {
      const faceapi = await loadModels();
      const detection = await faceapi
        .detectSingleFace(videoRef.current, new faceapi.TinyFaceDetectorOptions({ inputSize: 320, scoreThreshold: 0.5 }))
        .withFaceLandmarks(true)
        .withFaceDescriptor();

      if (!detection) {
        setStatus("ready");
        setError("Aucun visage détecté. Placez-vous bien face à la caméra avec un bon éclairage.");
        return;
      }

      const descriptor = Array.from(detection.descriptor);

      if (mode === "capture") {
        setStatus("done");
        onCapture?.(descriptor);
        setTimeout(() => onClose(), 550);
        return;
      }

      const endpoint = mode === "enroll" ? urls.face_id_enroll : urls.face_id_login;
      const res = await fetch(endpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrf_token,
        },
        body: JSON.stringify({ descriptor }),
      });
      const data = await res.json();

      if (!res.ok || !data.ok) {
        setStatus("ready");
        setError(data.error || "Échec de la vérification faciale.");
        return;
      }

      setStatus("done");
      if (mode === "enroll") {
        onEnrolled?.();
        setTimeout(() => {
          onClose();
          router.reload({ only: ["account"] });
        }, 700);
      } else {
        setTimeout(() => {
          router.visit(data.redirect || urls.dashboard);
        }, 500);
      }
    } catch {
      setStatus("ready");
      setError("Une erreur est survenue pendant l'analyse du visage.");
    }
  }

  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-[95] grid place-items-end sm:place-items-center sm:p-6" role="dialog" aria-modal="true" aria-labelledby="faceid-title">
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => status !== "scanning" && onClose()} className="absolute inset-0 bg-deep/60 backdrop-blur-sm" />
          <motion.div
            initial={{ opacity: 0, y: 40, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 40, scale: 0.97 }}
            transition={{ duration: 0.35, ease }}
            className="relative w-full max-w-md rounded-t-[2rem] bg-cream p-6 shadow-2xl sm:rounded-[2rem] sm:p-8"
          >
            <div className="mb-5 flex items-start justify-between gap-4">
              <div className="flex items-center gap-3.5">
                <span className="grid size-12 shrink-0 place-items-center rounded-2xl bg-deep text-lime">
                  <ScanFace className="size-6" />
                </span>
                <div>
                  <h2 id="faceid-title" className="font-serif text-2xl leading-tight">
                    {mode === "login" ? "Connexion Face ID" : "Configurer Face ID"}
                  </h2>
                  <p className="text-xs text-muted">
                    {mode === "login" ? "Regardez la caméra pour vous authentifier." : "Enregistrez votre visage pour vous connecter rapidement."}
                  </p>
                </div>
              </div>
              <button type="button" aria-label="Fermer la fenêtre" disabled={status === "scanning"} onClick={onClose} className="grid size-10 shrink-0 cursor-pointer place-items-center rounded-full bg-ink/5 hover:bg-ink/10 disabled:opacity-50">
                <X className="size-4" />
              </button>
            </div>

            <div className="relative aspect-[4/3] overflow-hidden rounded-3xl border border-line bg-deep">
              <video ref={videoRef} autoPlay muted playsInline className="h-full w-full -scale-x-100 object-cover" />

              {/* Cadre de guidage */}
              <div className="pointer-events-none absolute inset-0 grid place-items-center">
                <div className={`size-44 rounded-full border-2 transition-colors duration-300 ${status === "done" ? "border-lime shadow-[0_0_0_999px_rgba(11,42,35,0.45)]" : status === "scanning" ? "animate-pulse border-lime shadow-[0_0_0_999px_rgba(11,42,35,0.45)]" : "border-paper/60 shadow-[0_0_0_999px_rgba(11,42,35,0.35)]"}`} />
              </div>

              {status === "loading" && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-deep/80 text-paper">
                  <Loader2 className="size-7 animate-spin text-lime" />
                  <p className="text-xs font-medium text-paper/80">Chargement de la caméra…</p>
                </div>
              )}

              {status === "done" && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-deep/80 text-lime">
                  <CheckCircle2 className="size-10" />
                  <p className="text-sm font-semibold text-paper">{mode === "login" ? "Visage reconnu !" : "Face ID enregistré !"}</p>
                </div>
              )}
            </div>

            {error && (
              <div role="alert" className="mt-4 flex items-start gap-2.5 rounded-2xl border border-coral/40 bg-coral/10 p-3.5 text-xs font-medium text-[#8f3f20]">
                <AlertCircle className="mt-0.5 size-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <div className="mt-5 flex items-center justify-end gap-3">
              <Btn variant="ghost" disabled={status === "scanning"} onClick={onClose}>
                Annuler
              </Btn>
              <Btn
                icon={status === "scanning" ? Loader2 : ScanFace}
                disabled={status !== "ready"}
                onClick={scan}
                className={status === "scanning" ? "[&_svg]:animate-spin" : ""}
              >
                {status === "scanning" ? "Analyse…" : mode === "login" ? "Scanner mon visage" : "Enregistrer mon visage"}
              </Btn>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
