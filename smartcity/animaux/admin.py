from django.contrib import admin
from .models import CommentaireAnimal, EngagementVolontaire, HistoriqueStatutAnimal, NotePartenaire, Observation, Partenaire, PredictionIA, SuiviAnimal


class SuiviInline(admin.TabularInline):
    model = SuiviAnimal
    extra = 0


class HistoriqueInline(admin.TabularInline):
    model = HistoriqueStatutAnimal
    extra = 0
    readonly_fields = ("ancien_statut", "nouveau_statut", "auteur", "date")


@admin.register(Observation)
class ObservationAdmin(admin.ModelAdmin):
    list_display = ("titre", "cas", "animal", "statut", "priorite", "partenaire", "user", "created_at")
    list_filter = ("cas", "animal", "statut", "priorite")
    inlines = [SuiviInline, HistoriqueInline]


@admin.register(Partenaire)
class PartenaireAdmin(admin.ModelAdmin):
    list_display = ("nom", "responsable", "telephone")


@admin.register(HistoriqueStatutAnimal)
class HistoriqueStatutAnimalAdmin(admin.ModelAdmin):
    list_display = ("signalement", "ancien_statut", "nouveau_statut", "auteur", "date")
    list_filter = ("nouveau_statut",)


@admin.register(EngagementVolontaire)
class EngagementVolontaireAdmin(admin.ModelAdmin):
    list_display = ("signalement", "citoyen", "statut", "date_engagement", "date_fin")
    list_filter = ("statut",)


@admin.register(CommentaireAnimal)
class CommentaireAnimalAdmin(admin.ModelAdmin):
    list_display = ("signalement", "auteur", "date_creation", "supprime")
    list_filter = ("supprime",)


@admin.register(NotePartenaire)
class NotePartenaireAdmin(admin.ModelAdmin):
    list_display = ("partenaire", "signalement", "citoyen", "note", "date_modification")
    list_filter = ("note", "partenaire")


@admin.register(PredictionIA)
class PredictionIAAdmin(admin.ModelAdmin):
    list_display = ("signalement", "espece_predite", "confiance_espece", "espece_finale", "urgence_ia", "prise_en_charge_ia", "regle_securite", "date_creation")
    list_filter = ("urgence_ia", "prise_en_charge_ia", "regle_securite", "espece_predite")
    readonly_fields = ("date_creation",)
