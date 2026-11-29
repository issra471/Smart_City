// Bouton admin : clôture un trajet que le citoyen a oublié de terminer dans l'app.
import { useState } from "react";
import { router, usePage } from "@inertiajs/react";
import { Flag, LoaderCircle } from "lucide-react";
import { Btn } from "../lib/ui";

export default function FinishTrip({ r }) {
  const { url } = usePage();
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const finish = () => router.post(r.finish_url, { next: url }, { forceFormData: true, preserveScroll: true, onStart: () => setBusy(true), onFinish: () => (setBusy(false), setConfirm(false)) });

  return confirm ? (
    <span className="flex items-center gap-1.5">
      <Btn size="sm" variant="ghost" onClick={() => setConfirm(false)} disabled={busy}>
        Non
      </Btn>
      <Btn size="sm" onClick={finish} disabled={busy}>
        {busy && <LoaderCircle className="size-3.5 animate-spin" />} Clôturer à {r.to}
      </Btn>
    </span>
  ) : (
    <Btn size="sm" variant="ghost" icon={Flag} onClick={() => setConfirm(true)} title="Le citoyen a oublié de terminer son trajet">
      Clôturer
    </Btn>
  );
}
