import { useState } from "react";
import { Head, Link, usePage } from "@inertiajs/react";
import { ScanFace } from "lucide-react";
import DjangoForm from "../../components/DjangoForm";
import FaceIdModal from "../../components/FaceIdModal";
import AuthLayout, { AuthTitle } from "../../layouts/AuthLayout";
import { Btn } from "../../lib/ui";

export default function Login({ form }) {
  const { urls } = usePage().props;
  const [faceOpen, setFaceOpen] = useState(false);

  return (
    <AuthLayout visual="bench">
      <Head title="Connexion" />
      <AuthTitle eyebrow="Heureux de vous revoir" title="Me connecter" text="Retrouvez vos services, réservations et contributions." />
      <DjangoForm
        form={form}
        submitLabel="Se connecter"
        footer={
          <Link href={urls.password_reset} className="mr-auto text-sm font-medium text-green underline-offset-4 hover:underline">
            Mot de passe oublié ?
          </Link>
        }
      />

      <div className="my-6 flex items-center gap-3 text-xs font-medium text-muted uppercase">
        <span className="h-px flex-1 bg-line" />
        <span>ou</span>
        <span className="h-px flex-1 bg-line" />
      </div>

      <Btn variant="ghost" size="lg" icon={ScanFace} className="w-full" onClick={() => setFaceOpen(true)}>
        Se connecter avec Face ID
      </Btn>

      <p className="mt-8 text-center text-sm text-muted">
        Pas encore de compte ?{" "}
        <Link href={urls.signup} className="font-semibold text-green underline-offset-4 hover:underline">
          Créer mon compte
        </Link>
      </p>

      <FaceIdModal open={faceOpen} mode="login" onClose={() => setFaceOpen(false)} />
    </AuthLayout>
  );
}
