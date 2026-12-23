import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sans O/0 ni I/1 : lisible si on le tape à la main


def nouveau_code():
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))


class Station(models.Model):
    """Un lieu de la ville (La Marsa, Gammarth...) qui contient des transports. Créée par un administrateur."""

    nom = models.CharField("Nom de la station", max_length=120)
    adresse = models.CharField("Adresse ou repère", max_length=200, blank=True)
    latitude = models.FloatField()
    longitude = models.FloatField()

    class Meta:
        ordering = ["nom"]

    def __str__(self):
        return self.nom

    SEUIL_BAS = 3  # « bientôt vide » à partir de ce nombre d'unités disponibles ou moins

    def reservations_a_venir(self):
        """Réservations confirmées à venir et trajets en cours qui passent par cette station."""
        actives = Q(statut="confirmee", date_depart__gte=timezone.now()) | Q(statut="en_cours")
        return Reservation.objects.filter(Q(depart=self) | Q(arrivee=self)).filter(actives)


class Transport(models.Model):
    """Des transports d'un même type dans une station. Proposés par un citoyen, approuvés par un administrateur."""

    TYPES = [("velo", "Vélo"), ("trottinette", "Trottinette"), ("scooter", "Scooter électrique"), ("bus", "Bus électrique")]
    TYPES_ADMIN = {"bus"}  # types que seul un administrateur peut ajouter
    STATUTS = [("en_attente", "En attente"), ("approuve", "Approuvé"), ("refuse", "Refusé"), ("retire", "Retiré")]

    station = models.ForeignKey(Station, on_delete=models.CASCADE, related_name="transports")
    type = models.CharField("Type de transport", max_length=20, choices=TYPES)
    unites_disponibles = models.PositiveIntegerField("Nombre d'unités", default=1)
    en_maintenance = models.PositiveIntegerField("En maintenance", default=0)  # unités en panne, non réservables
    motif_refus = models.TextField("Motif du refus", blank=True)
    propose_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="transports_proposes")
    statut = models.CharField(max_length=20, choices=STATUTS, default="en_attente")
    # Approuvé alors que la station avait déjà ce type : ses unités ont été ajoutées au stock existant.
    fusionne = models.BooleanField(default=False)
    # Proposition d'un citoyen : photo des véhicules et ce que l'IA y a vu (type, nombre, état) pour aider le tri.
    photo = models.ImageField("Photo des véhicules", upload_to="propositions/%Y/%m/", blank=True)
    analyse_ia = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @classmethod
    def stock(cls):
        """Transports réservables (une seule ligne par station et par type)."""
        return cls.objects.filter(statut="approuve", fusionne=False)

    def approuver(self):
        """Approuve ; si la station a déjà ce type, ajoute les unités au stock existant."""
        existant = Transport.stock().filter(station=self.station_id, type=self.type).exclude(pk=self.pk).first()
        if existant:
            Transport.objects.filter(pk=existant.pk).update(unites_disponibles=models.F("unites_disponibles") + self.unites_disponibles)
            self.fusionne = True
        self.statut = "approuve"
        self.save()

    def __str__(self):
        return f"{self.get_type_display()} · {self.station}"


class Reservation(models.Model):
    """Une balade : d'une station de départ vers une autre station, avec un transport de la station de départ."""

    STATUTS = [("confirmee", "Confirmée"), ("en_cours", "En cours"), ("terminee", "Terminée"), ("annulee", "Annulée")]
    # Créneau pendant lequel le QR du citoyen déverrouille le véhicule à la borne de départ.
    AVANCE = timedelta(minutes=30)
    RETARD = timedelta(minutes=30)

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reservations")
    depart = models.ForeignKey(Station, on_delete=models.CASCADE, related_name="departs")
    arrivee = models.ForeignKey(Station, on_delete=models.CASCADE, related_name="arrivees")
    transport = models.ForeignKey(Transport, on_delete=models.CASCADE, related_name="reservations")
    date_depart = models.DateTimeField()
    nombre = models.PositiveIntegerField(default=1)
    statut = models.CharField(max_length=20, choices=STATUTS, default="confirmee")
    motif_annulation = models.TextField("Motif de l'annulation", blank=True)  # renseigné quand l'administration annule
    code = models.CharField(max_length=8, unique=True, default=nouveau_code, editable=False)  # contenu du QR du citoyen
    debut = models.DateTimeField("Début du trajet", null=True, blank=True)  # QR scanné par la borne de départ
    fin = models.DateTimeField("Fin du trajet", null=True, blank=True)  # « Terminer mon trajet » dans l'app
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date_depart"]

    def ouverture(self):
        return self.date_depart - self.AVANCE

    def fermeture(self):
        return self.date_depart + self.RETARD

    def demarrer(self):
        self.statut, self.debut = "en_cours", timezone.now()
        self.save()

    def terminer(self, en_panne=0):
        """Clôt le trajet et range les véhicules à la station d'arrivée ; ceux en panne y passent en maintenance.
        À appeler dans une transaction."""
        self.statut, self.fin = "terminee", timezone.now()
        self.save()
        type_ = self.transport.type
        dispo = self.nombre - en_panne
        stock = Transport.stock().select_for_update().filter(station=self.arrivee_id, type=type_).first()
        if stock:
            Transport.objects.filter(pk=stock.pk).update(unites_disponibles=models.F("unites_disponibles") + dispo, en_maintenance=models.F("en_maintenance") + en_panne)
        else:
            Transport.objects.create(station=self.arrivee, type=type_, unites_disponibles=dispo, en_maintenance=en_panne, statut="approuve")

    def duree_minutes(self):
        if self.debut and self.fin:
            return max(1, round((self.fin - self.debut).total_seconds() / 60))
        return None

    def stock_actuel(self):
        """Ligne de stock actuelle de ce type dans la station (l'originale a pu être fusionnée ou retirée)."""
        t = self.transport
        if t.statut == "approuve" and not t.fusionne:
            return t
        return Transport.stock().filter(station=t.station_id, type=t.type).first()

    def annuler(self, motif=""):
        """Annule et remet les unités dans le stock de la station de départ. À appeler dans une transaction."""
        if self.statut != "confirmee":
            return False
        self.statut = "annulee"
        self.motif_annulation = motif
        self.save()
        stock = self.stock_actuel()
        if stock:
            Transport.objects.filter(pk=stock.pk).update(unites_disponibles=models.F("unites_disponibles") + self.nombre)
        return True

    def __str__(self):
        return f"{self.user} : {self.depart} → {self.arrivee} ({self.date_depart:%d/%m/%Y %H:%M})"


class Alerte(models.Model):
    """Problème de circulation temporaire (bouchon, accident…) signalé par un citoyen ou la ville : à éviter maintenant.

    Différent d'un Signalement d'infrastructure, qui est un problème durable à réparer par une équipe.
    """

    TYPES = [("bouchon", "Embouteillage"), ("accident", "Accident"), ("travaux", "Route fermée / travaux"), ("piste", "Piste cyclable bloquée")]
    NIVEAUX = [("ralenti", "Ralenti"), ("bloque", "Bloqué")]  # utilisé pour l'embouteillage
    # Véhicules gênés : un bouchon bloque le bus mais pas le vélo, une piste bloquée gêne le vélo mais pas le bus.
    GENE = {"bouchon": ["bus", "scooter"], "accident": ["velo", "trottinette", "scooter", "bus"], "travaux": ["bus", "scooter"], "piste": ["velo", "trottinette"]}
    RETARD = {"bouchon": {"ralenti": 5, "bloque": 15}, "accident": 10, "travaux": 10, "piste": 5}  # minutes en plus
    RAYON = {"bouchon": 300, "accident": 200, "travaux": 250, "piste": 150}  # mètres
    DUREE = {"bouchon": 45, "accident": 60, "travaux": 360, "piste": 60}  # minutes avant disparition sans confirmation
    PROLONGATION = timedelta(minutes=30)  # chaque « toujours là »
    VOTES_FIN = 2  # « c'est fini » nécessaires pour la retirer

    type = models.CharField(max_length=12, choices=TYPES)
    niveau = models.CharField(max_length=10, choices=NIVEAUX, default="bloque")
    latitude = models.FloatField()
    longitude = models.FloatField()
    rayon = models.PositiveIntegerField("Rayon (m)")
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="alertes")
    par_admin = models.BooleanField(default=False)
    active = models.BooleanField(default=True)
    expire_le = models.DateTimeField()
    confirmee_par = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="alertes_confirmees")
    finie_par = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="alertes_finies")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @classmethod
    def actives(cls):
        return cls.objects.filter(active=True, expire_le__gt=timezone.now())

    def retard(self, mode):
        if mode not in self.GENE[self.type]:
            return 0
        r = self.RETARD[self.type]
        return r[self.niveau] if isinstance(r, dict) else r

    def confirmer(self, user):
        self.finie_par.remove(user)
        self.confirmee_par.add(user)
        self.expire_le = max(self.expire_le, timezone.now() + self.PROLONGATION)
        self.save(update_fields=["expire_le"])

    def voter_fin(self, user):
        """« C'est fini » : l'auteur ou deux citoyens suffisent à retirer l'alerte."""
        self.confirmee_par.remove(user)
        self.finie_par.add(user)
        if user == self.auteur or self.finie_par.count() >= self.VOTES_FIN:
            self.active = False
            self.save(update_fields=["active"])

    def __str__(self):
        return f"{self.get_type_display()} ({self.latitude:.4f}, {self.longitude:.4f})"


class Panne(models.Model):
    """Problème signalé par le citoyen en terminant son trajet : le véhicule reste en maintenance jusqu'à réparation."""

    PROBLEMES = [("frein", "Frein"), ("pneu", "Pneu"), ("chaine", "Chaîne"), ("batterie", "Batterie"), ("eclairage", "Éclairage"), ("autre", "Autre")]
    # Le bus est conduit par la ville : le citoyen ne signale que les véhicules qu'il conduit lui-même.
    PAR_TYPE = {
        "velo": ["frein", "pneu", "chaine", "eclairage", "autre"],
        "trottinette": ["frein", "pneu", "batterie", "eclairage", "autre"],
        "scooter": ["frein", "pneu", "batterie", "eclairage", "autre"],
    }
    STATUTS = [("a_reparer", "À réparer"), ("reparee", "Réparée")]
    # Gravité estimée par l'IA à partir de la photo : l'administration répare d'abord les véhicules dangereux.
    GRAVITES = [("grave", "Grave"), ("moyenne", "Moyenne"), ("legere", "Légère")]
    ORDRE_GRAVITE = {"grave": 0, "moyenne": 1, "legere": 2, "": 3}

    reservation = models.OneToOneField(Reservation, on_delete=models.CASCADE, related_name="panne")
    station = models.ForeignKey(Station, on_delete=models.CASCADE, related_name="pannes")  # où le véhicule a été garé
    type = models.CharField(max_length=20, choices=Transport.TYPES)
    problemes = models.JSONField(default=list)
    commentaire = models.CharField(max_length=300, blank=True)
    photo = models.ImageField(upload_to="pannes/%Y/%m/", blank=True)
    gravite = models.CharField(max_length=10, choices=GRAVITES, blank=True)  # vide : signalée sans photo
    analyse_ia = models.JSONField(default=dict, blank=True)  # ce que l'IA a vu (problèmes, description, confiance)
    statut = models.CharField(max_length=12, choices=STATUTS, default="a_reparer")
    created_at = models.DateTimeField(auto_now_add=True)
    reparee_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @classmethod
    def options(cls, type_):
        labels = dict(cls.PROBLEMES)
        return [{"value": p, "label": labels[p]} for p in cls.PAR_TYPE.get(type_, [])]

    def libelles(self):
        labels = dict(self.PROBLEMES)
        return [labels.get(p, p) for p in self.problemes]

    def reparer(self):
        """Le véhicule réparé redevient réservable. À appeler dans une transaction."""
        stock = Transport.stock().select_for_update().filter(station=self.station_id, type=self.type).first()
        # L'admin a pu remettre l'unité en stock à la main entre-temps : on ne descend pas sous zéro.
        if stock and stock.en_maintenance > 0:
            stock.en_maintenance -= 1
            stock.unites_disponibles += 1
            stock.save()
        self.statut, self.reparee_le = "reparee", timezone.now()
        self.save()

    def __str__(self):
        return f"{self.get_type_display()} · {self.station} : {', '.join(self.libelles())}"


class Deplacement(models.Model):
    """Véhicules déplacés d'une station à une autre par l'équipe de la ville (rééquilibrage, sprint 3)."""

    depart = models.ForeignKey(Station, on_delete=models.CASCADE, related_name="deplacements_sortants")
    arrivee = models.ForeignKey(Station, on_delete=models.CASCADE, related_name="deplacements_entrants")
    type = models.CharField(max_length=20, choices=Transport.TYPES)
    nombre = models.PositiveIntegerField()
    par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="deplacements")
    propose_par_ia = models.BooleanField(default=True)  # suivi d'une proposition du rééquilibrage
    raison = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.nombre} {self.get_type_display()} : {self.depart} → {self.arrivee}"


class Connaissance(models.Model):
    """Un passage des documents de référence du transport (mobilite/ia/connaissances/*.md), avec son vecteur.

    Base du RAG : avant de répondre, l'IA reçoit les passages les plus proches de la question,
    pour suivre les règles de la ville au lieu d'inventer. Remplie par « manage.py indexer_connaissances ».
    """

    source = models.CharField(max_length=80)  # nom du fichier, ex. « reglement »
    titre = models.CharField(max_length=200)  # titre de la section
    texte = models.TextField()
    empreinte = models.CharField(max_length=40)  # sha1 du texte : on ne recalcule pas le vecteur s'il n'a pas changé
    vecteur = models.JSONField()
    maj = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["source", "id"]
        verbose_name = "connaissance (RAG)"

    def __str__(self):
        return f"{self.source} · {self.titre}"


class Revision(models.Model):
    """Révision préventive des véhicules d'un type dans une station (maintenance prédictive, sprint 3).

    Ceux trouvés en mauvais état passent en maintenance : autant de pannes évitées pendant les trajets des citoyens.
    """

    station = models.ForeignKey(Station, on_delete=models.CASCADE, related_name="revisions")
    type = models.CharField(max_length=20, choices=Transport.TYPES)
    vehicules = models.PositiveIntegerField("Véhicules contrôlés")
    en_reparation = models.PositiveIntegerField("Trouvés en mauvais état", default=0)
    risque = models.FloatField(null=True, blank=True)  # risque de panne prévu au moment de la révision
    par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="revisions")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Révision {self.get_type_display()} · {self.station} ({self.vehicules} contrôlés, {self.en_reparation} en réparation)"
