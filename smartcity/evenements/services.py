"""Services métier du module Événements : liste d'attente, calendrier .ics, certificat PDF (Pillow), concours photo."""
from datetime import timezone as dt_timezone
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.db.models import Count
from django.urls import reverse
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

from .emails import notifier_place_liberee_attente
from .models import Evenement, ListeAttenteEvenement, PhotoEvenement


def promouvoir_liste_attente(evenement, request=None):
    """Promeut le premier citoyen de la liste d'attente s'il reste une place disponible.

    Doit être appelé à l'intérieur d'un bloc `transaction.atomic()` avec verrouillage.
    """
    locked_event = Evenement.objects.select_for_update().get(pk=evenement.pk)
    if locked_event.capacite is not None and locked_event.participants.count() >= locked_event.capacite:
        return None

    premier = (
        ListeAttenteEvenement.objects.select_for_update()
        .filter(evenement=locked_event)
        .select_related("user")
        .order_by("created_at")
        .first()
    )
    if not premier:
        return None

    user = premier.user
    locked_event.participants.add(user)
    premier.delete()
    notifier_place_liberee_attente(locked_event, user, request=request)
    return user


def _ics_escape(text):
    return (
        str(text or "")
        .replace("\\", "\\\\")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def _ics_utc(dt):
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def generer_ics(evenement, request):
    """Génère un fichier .ics compatible Google Calendar et Outlook."""
    debut = evenement.date_effective
    fin = evenement.date_fin_effective
    now = timezone.now()
    url = request.build_absolute_uri(reverse("evenements:detail", args=[evenement.pk]))
    lieu = f"{evenement.lieu}, {evenement.adresse}" if evenement.adresse else evenement.lieu
    desc = evenement.description
    if evenement.est_reporte and evenement.date_repli:
        desc = f"[Reporté pour cause de météo] {desc}"

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Smart City//Evenements//FR",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:smartcity-event-{evenement.pk}@smartcity.local",
        f"DTSTAMP:{_ics_utc(now)}",
        f"DTSTART:{_ics_utc(debut)}",
        f"DTEND:{_ics_utc(fin)}",
        f"SUMMARY:{_ics_escape(evenement.titre)}",
        f"DESCRIPTION:{_ics_escape(desc)}",
        f"LOCATION:{_ics_escape(lieu)}",
        f"URL:{_ics_escape(url)}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(lines) + "\r\n"


def _load_font(size, bold=False):
    candidates = [
        "C:/Windows/Fonts/georgiab.ttf" if bold else "C:/Windows/Fonts/georgia.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def generer_certificat_pdf(evenement, user):
    """Génère un certificat de participation PDF personnalisé avec Pillow."""
    W, H = 1754, 1240  # A4 paysage à 150 DPI
    img = Image.new("RGB", (W, H), "#fffefa")
    draw = ImageDraw.Draw(img)

    # Bordures Smart City
    draw.rectangle([36, 36, W - 36, H - 36], outline="#087a5b", width=8)
    draw.rectangle([54, 54, W - 54, H - 54], outline="#c8f169", width=3)

    # Bandeau supérieur sombre
    draw.rectangle([54, 54, W - 54, 230], fill="#0b2a23")

    # Logo Smart City (fichier ou emblème dessiné)
    logo_path = Path(settings.BASE_DIR) / "static" / "images" / "logo.png"
    if logo_path.exists():
        try:
            logo = Image.open(logo_path).convert("RGBA").resize((110, 110))
            img.paste(logo, (100, 88), logo)
        except OSError:
            draw.ellipse([100, 92, 200, 192], fill="#c8f169")
    else:
        draw.ellipse([100, 92, 200, 192], fill="#c8f169")
        draw.text((130, 122), "SC", fill="#0b2a23", font=_load_font(38, bold=True))

    font_eyebrow = _load_font(24, bold=True)
    font_title = _load_font(56, bold=True)
    font_name = _load_font(62, bold=True)
    font_h2 = _load_font(36, bold=True)
    font_body = _load_font(28, bold=False)
    font_small = _load_font(22, bold=False)

    draw.text((240, 105), "SMART CITY · MY CITY", fill="#c8f169", font=font_eyebrow)
    draw.text((240, 145), "CERTIFICAT DE PARTICIPATION", fill="#fffefa", font=font_title)

    # Corps du certificat
    cx = W // 2
    draw.text((cx, 305), "Décerné avec gratitude à", fill="#697772", font=font_body, anchor="mm")

    full_name = user.get_full_name() or user.get_username()
    draw.text((cx, 385), full_name, fill="#0b2a23", font=font_name, anchor="mm")
    draw.line([(cx - 320, 435), (cx + 320, 435)], fill="#087a5b", width=3)

    draw.text((cx, 490), "Pour sa participation active à l'événement citoyen :", fill="#173b33", font=font_body, anchor="mm")
    draw.text((cx, 555), evenement.titre, fill="#087a5b", font=font_h2, anchor="mm")

    dt = evenement.date_effective
    if timezone.is_aware(dt):
        dt = timezone.localtime(dt)
    draw.text(
        (cx, 615),
        f"Organisé le {dt:%d/%m/%Y} à {evenement.lieu}",
        fill="#697772",
        font=font_body,
        anchor="mm",
    )

    # Encadré Impact
    draw.rounded_rectangle([180, 690, W - 180, 910], radius=24, fill="#eff5f0", outline="#d8ded7", width=2)
    draw.text((cx, 735), "IMPACT COLLECTIF DE L'ÉVÉNEMENT", fill="#087a5b", font=font_eyebrow, anchor="mm")
    impact_line = (
        f"Déchets collectés : {evenement.dechets_kg} kg   ·   "
        f"Arbres plantés : {evenement.arbres_plantes}   ·   "
        f"Personnes sensibilisées : {evenement.personnes_sensibilisees}"
    )
    draw.text((cx, 795), impact_line, fill="#173b33", font=font_body, anchor="mm")
    if evenement.impact_description:
        desc_short = evenement.impact_description.strip().replace("\n", " ")[:110]
        draw.text((cx, 855), desc_short, fill="#697772", font=font_small, anchor="mm")

    # Remerciement
    draw.text(
        (cx, 995),
        "Merci pour votre engagement en faveur d'une ville plus durable, solidaire et verte !",
        fill="#173b33",
        font=font_body,
        anchor="mm",
    )
    draw.text((cx, 1110), "L'équipe Smart City", fill="#087a5b", font=font_eyebrow, anchor="mm")

    buf = BytesIO()
    img.save(buf, format="PDF", resolution=150.0)
    buf.seek(0)
    return buf.getvalue()


def photo_gagnante_concours(evenement):
    """Retourne la photo du concours ayant reçu le plus de votes (si > 0)."""
    return (
        PhotoEvenement.objects.filter(evenement=evenement, est_concours=True, masquee=False)
        .annotate(nb_votes=Count("votes"))
        .filter(nb_votes__gt=0)
        .order_by("-nb_votes", "created_at")
        .first()
    )
