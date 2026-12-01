import { Head, Link, router, usePage } from "@inertiajs/react";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { useState } from "react";
import DjangoForm from "../../components/DjangoForm";
import AuthLayout, { AuthTitle } from "../../layouts/AuthLayout";
import { Btn } from "../../lib/ui";

export default function PasswordResetVerify({ form, email }) {
  const { urls } = usePage().props;
  const [resending, setResending] = useState(false);

  const resend = () => {
    router.post(
      urls.password_reset_resend,
      {},
      {
        preserveScroll: true,
        onStart: () => setResending(true),
        onFinish: () => setResending(false),
      },
    );
  };

  return (
    <AuthLayout visual="walk" quote="Un accès simple et sécurisé." caption="Nous vous accompagnons pour retrouver votre espace.">
      <Head title="Vérification du code" />
      <AuthTitle
        eyebrow="Vérification par e-mail"
        title="Saisissez votre code"
        text={`Nous avons envoyé un code à 6 chiffres à ${email || "votre adresse e-mail"} (valable 10 minutes).`}
      />
      <DjangoForm
        form={form}
        hideRequired
        submitLabel="Vérifier le code"
        footer={
          <Btn type="button" variant="ghost" size="sm" icon={RefreshCw} disabled={resending} onClick={resend} className="mr-auto">
            Renvoyer le code
          </Btn>
        }
      />
      <Link href={urls.password_reset} className="mt-8 flex items-center justify-center gap-1.5 text-sm font-medium text-green underline-offset-4 hover:underline">
        <ArrowLeft className="size-4" /> Changer d'adresse e-mail
      </Link>
    </AuthLayout>
  );
}
