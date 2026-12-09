from django.contrib import admin
from .models import (
    Evenement,
    FavoriEvenement,
    ListeAttenteEvenement,
    MessageRemerciement,
    PhotoEvenement,
    VotePhotoEvenement,
)

admin.site.register(Evenement)
admin.site.register(ListeAttenteEvenement)
admin.site.register(FavoriEvenement)
admin.site.register(PhotoEvenement)
admin.site.register(VotePhotoEvenement)
admin.site.register(MessageRemerciement)
