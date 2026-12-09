import { Head, usePage } from "@inertiajs/react";
import { AnimatePresence } from "motion/react";
import { Heart, ShoppingBasket } from "lucide-react";
import { appLayout } from "../../layouts/AppShell";
import { Btn, EmptyState, PageHeader } from "../../lib/ui";
import { ProductCard } from "./List";

export default function Favoris({ items }) {
  const { urls } = usePage().props;

  return (
    <>
      <Head title="Mes favoris" />
      <PageHeader
        eyebrow="Mon compte"
        title="Mes favoris"
        subtitle="Retrouvez vos produits locaux enregistrés."
        icon={Heart}
      />

      {items.length === 0 ? (
        <EmptyState
          icon={Heart}
          title="Aucun favori pour le moment"
          text="Cliquez sur le cœur d'un produit du marché local pour l'enregistrer ici."
        >
          <Btn href={urls.marketplace} icon={ShoppingBasket}>Explorer le marché</Btn>
        </EmptyState>
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
          <AnimatePresence mode="popLayout">
            {items.map((p, i) => <ProductCard key={p.id} p={p} index={i} />)}
          </AnimatePresence>
        </div>
      )}
    </>
  );
}

Favoris.layout = appLayout;
