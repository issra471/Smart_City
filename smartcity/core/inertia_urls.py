"""Les liens du menu restent valables sur toutes les pages.

Le middleware partage avec chaque page un dictionnaire `urls` (liens du menu, de l'en-tête, du pied de page).
Beaucoup de pages renvoient aussi leur propre `urls` (« retour », « exporter »…). Inertia fusionne les deux
niveau par niveau seulement : le `urls` de la page remplaçait alors celui du menu, et tous les liens du menu
pointaient vers la page en cours (le menu ne menait plus nulle part).

Ici, le `urls` de la page est complété par celui du menu ; en cas de nom identique, celui de la page l'emporte.
"""

from inertia.http import BaseInertiaResponseMixin

_resolve_props = BaseInertiaResponseMixin.resolve_props


def _resolve_props_avec_menu(self):
    page = self.props.get("urls") if isinstance(self.props, dict) else None
    commun = self.request.inertia.get("urls")
    if isinstance(page, dict) and commun is not None:
        commun = commun() if callable(commun) else commun
        self.props = {**self.props, "urls": {**commun, **page}}
    return _resolve_props(self)


def installer():
    if BaseInertiaResponseMixin.resolve_props is not _resolve_props_avec_menu:
        BaseInertiaResponseMixin.resolve_props = _resolve_props_avec_menu
