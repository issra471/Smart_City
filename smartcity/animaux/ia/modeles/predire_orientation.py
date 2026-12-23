import json
import os

import joblib
import pandas as pd

DOSSIER = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(DOSSIER, 'config_symptomes.json'), encoding='utf-8') as f:
    CONFIG = json.load(f)

SYMPT = CONFIG['symptomes']
CRITIQUES = set(CONFIG['critiques'])
COLONNES = CONFIG['colonnes']
ESPECES = CONFIG['especes']
AGES = CONFIG['ages']

# Les modèles sont chargés une seule fois, à l'import du module
MODELES = {nom: joblib.load(os.path.join(DOSSIER, 'modele_' + nom + '.joblib'))
           for nom in ('urgence', 'prise_en_charge', 'piste')}


def predire_orientation(symptomes, espece, age, duree_jours):
    # Retourne urgence, prise en charge et pistes probables (aide à la décision)
    symptomes = list(symptomes)
    if not symptomes:
        raise ValueError('Aucun symptôme renseigné')
    inconnus = set(symptomes) - set(SYMPT)
    if inconnus:
        raise ValueError('Symptômes inconnus : ' + ', '.join(sorted(inconnus)))
    if espece not in ESPECES or age not in AGES:
        raise ValueError('Espèce ou âge invalide')
    duree_jours = max(0, min(int(duree_jours), 365))

    ligne = {s: int(s in symptomes) for s in SYMPT}
    ligne.update(espece=espece, age=age, duree_jours=duree_jours)
    x = pd.get_dummies(pd.DataFrame([ligne]), columns=['espece', 'age'])
    x = x.reindex(columns=COLONNES, fill_value=0)

    forcee = bool(CRITIQUES & set(symptomes))          # règle de sécurité
    urgence = 'urgence_immediate' if forcee else str(MODELES['urgence'].predict(x)[0])
    if urgence == 'urgence_immediate':
        prise = 'veterinaire'
    else:
        prise = str(MODELES['prise_en_charge'].predict(x)[0])
    modele_piste = MODELES['piste']
    proba = modele_piste.predict_proba(x)[0]
    pistes = [{'piste': str(c), 'probabilite': round(float(p), 2)}
              for c, p in sorted(zip(modele_piste.classes_, proba), key=lambda t: -t[1])
              if p >= 0.15][:3]
    return {
        'urgence': urgence,
        'regle_securite': forcee,
        'prise_en_charge': prise,
        'pistes': pistes,
        'avertissement': CONFIG['avertissement'],
    }
