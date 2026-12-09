"""Signaux Django du module Animaux : traçabilité automatique des changements de statut."""
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from .models import HistoriqueStatutAnimal, Observation


@receiver(pre_save, sender=Observation)
def _capturer_ancien_statut(sender, instance, **kwargs):
    """Mémorise le statut en base avant sauvegarde afin de détecter toute transition."""
    if instance.pk:
        instance._ancien_statut_cache = (
            Observation.objects.filter(pk=instance.pk).values_list("statut", flat=True).first()
        )
    else:
        instance._ancien_statut_cache = None


@receiver(post_save, sender=Observation)
def _journaliser_changement_statut(sender, instance, created, **kwargs):
    """Crée une ligne HistoriqueStatutAnimal à la création ou à chaque changement de statut."""
    auteur = getattr(instance, "_statut_auteur", None)
    ancien = getattr(instance, "_ancien_statut_cache", None)

    if created:
        HistoriqueStatutAnimal.objects.create(
            signalement=instance,
            ancien_statut="",
            nouveau_statut=instance.statut,
            auteur=auteur or instance.user,
            date=instance.created_at or timezone.now(),
        )
    elif ancien is not None and ancien != instance.statut:
        HistoriqueStatutAnimal.objects.create(
            signalement=instance,
            ancien_statut=ancien,
            nouveau_statut=instance.statut,
            auteur=auteur,
            date=timezone.now(),
        )

    instance._statut_auteur = None
    instance._ancien_statut_cache = None

    if instance.statut in ("resolu", "rejete"):
        from .services import cloturer_engagements_actifs

        cloturer_engagements_actifs(instance)
