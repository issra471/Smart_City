import { useState } from "react";
import { Head, Link, usePage } from "@inertiajs/react";
import { CheckCircle2, ScanFace, X } from "lucide-react";
import DjangoForm from "../../components/DjangoForm";
import FaceIdModal from "../../components/FaceIdModal";
import AuthLayout, { AuthTitle } from "../../layouts/AuthLayout";
import { Badge, Btn } from "../../lib/ui";

export default function Signup({ form }) {
  const { urls } = usePage().props;
  const [faceOpen, setFaceOpen] = useState(false);
  const [faceDescriptor, setFaceDescriptor] = useState(null);

  return (
    <AuthLayout wide visual="park" quote="Votre ville, à portée de main." caption="Réservez, signalez, participez : tout commence par un compte.">
      <Head title="Inscription" />
      <AuthTitle eyebrow="Bienvenue" title="Créer mon compte" text="Quelques informations pour commencer, tout simplement." />

      <div className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-paper p-4">
        <div className="flex items-center gap-3">
          <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-deep text-lime">
            <ScanFace className="size-5" />
          </span>
          <div>
            <div className="flex items-center gap-2">
              <p className="text-sm font-semibold">Face ID</p>
              {faceDescriptor && (
                <Badge tone="green" dot>
                  <CheckCircle2 className="size-3" /> Configuré
                </Badge>
              )}
            </div>
            <p className="text-xs text-muted">Facultatif — connectez-vous ensuite sans mot de passe.</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Btn variant="soft" size="sm" icon={ScanFace} onClick={() => setFaceOpen(true)}>
            {faceDescriptor ? "Refaire" : "Configurer"}
          </Btn>
          {faceDescriptor && (
            <button type="button" aria-label="Retirer Face ID" onClick={() => setFaceDescriptor(null)} className="grid size-8 cursor-pointer place-items-center rounded-full bg-ink/5 text-muted hover:bg-ink/10 hover:text-ink">
              <X className="size-4" />
            </button>
          )}
        </div>
      </div>

      <DjangoForm
        form={form}
        columns={2}
        wide={["email", "address"]}
        hideRequired
        extraData={faceDescriptor ? { face_descriptor: JSON.stringify(faceDescriptor) } : {}}
        submitLabel="Créer mon compte"
        labels={{ password1: "Mot de passe", password2: "Confirmer le mot de passe" }}
      />
      <p className="mt-8 text-center text-sm text-muted">
        Déjà inscrit ?{" "}
        <Link href={urls.login} className="font-semibold text-green underline-offset-4 hover:underline">
          Se connecter
        </Link>
      </p>

      <FaceIdModal open={faceOpen} mode="capture" onClose={() => setFaceOpen(false)} onCapture={(vec) => setFaceDescriptor(vec)} />
    </AuthLayout>
  );
}
