from django import forms
from django.utils import timezone

from core.validators import validate_image_upload
from .models import Evenement, PhotoEvenement

MAX_PHOTO = 8 * 1024 * 1024


class EvenementForm(forms.ModelForm):
    latitude = forms.FloatField(min_value=-90, max_value=90, required=False)
    longitude = forms.FloatField(min_value=-180, max_value=180, required=False)

    class Meta:
        model = Evenement
        fields = [
            "categorie",
            "titre",
            "description",
            "lieu",
            "adresse",
            "latitude",
            "longitude",
            "date",
            "date_fin",
            "date_repli",
            "capacite",
            "materiel_fourni",
            "materiel_a_apporter",
            "famille_enfants_bienvenus",
            "accessible_pmr",
            "image",
        ]
        error_messages = {"categorie": {"required": "Choisissez une catégorie."}}

    def clean_capacite(self):
        cap = self.cleaned_data.get("capacite")
        if cap is not None:
            if cap < 1:
                raise forms.ValidationError("La capacité doit être d'au moins 1 participant.")
            if self.instance.pk and cap < self.instance.participants.count():
                raise forms.ValidationError(
                    f"La capacité ne peut pas être inférieure au nombre actuel d'inscrits ({self.instance.participants.count()})."
                )
        return cap

    def clean_date_repli(self):
        repli = self.cleaned_data.get("date_repli")
        debut = self.cleaned_data.get("date")
        if repli and debut and repli <= debut:
            raise forms.ValidationError("La date de repli doit être postérieure à la date initiale.")
        return repli

    def clean_titre(self):
        t = self.cleaned_data["titre"].strip()
        if len(t) < 4:
            raise forms.ValidationError("Le titre doit faire au moins 4 caractères.")
        return t

    def clean_description(self):
        d = self.cleaned_data["description"].strip()
        if len(d) < 10:
            raise forms.ValidationError("Décrivez l'événement en quelques mots (10 caractères minimum).")
        return d

    def clean_date(self):
        d = self.cleaned_data["date"]
        if not self.instance.pk and d and d < timezone.now():
            raise forms.ValidationError("La date doit être dans le futur.")
        return d

    def clean_date_fin(self):
        fin = self.cleaned_data.get("date_fin")
        debut = self.cleaned_data.get("date")
        if fin and debut and fin <= debut:
            raise forms.ValidationError("La date de fin doit être après le début.")
        return fin

    def clean_image(self):
        img = self.cleaned_data.get("image")
        if img:
            validate_image_upload(img)
        return img

    def clean(self):
        cleaned = super().clean()
        lat = cleaned.get("latitude")
        lng = cleaned.get("longitude")
        if (lat is None) != (lng is None):
            if lat is None:
                self.add_error("latitude", "Indiquez aussi la latitude.")
            else:
                self.add_error("longitude", "Indiquez aussi la longitude.")
        return cleaned


class ImpactEvenementForm(forms.ModelForm):
    class Meta:
        model = Evenement
        fields = ["dechets_kg", "arbres_plantes", "personnes_sensibilisees", "impact_description"]


class PhotoEvenementForm(forms.ModelForm):
    class Meta:
        model = PhotoEvenement
        fields = ["image", "type_photo", "est_concours"]

    def clean_image(self):
        img = self.cleaned_data.get("image")
        if not img:
            raise forms.ValidationError("Veuillez sélectionner une image.")
        return validate_image_upload(img)
