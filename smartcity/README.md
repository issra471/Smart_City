# Smart City (Django)

```bash
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt
npm install
npm run build
python manage.py makemigrations accounts mobilite infrastructures evenements animaux marketplace
python manage.py migrate
python manage.py createsuperuser
python manage.py entrainer_segmentation    # profils de citoyens (K-Means)
python manage.py entrainer_departs          # clients qui risquent de partir (réseau de neurones)
python manage.py seed_departs               # 24 clients fictifs pour le tester (--clear pour les retirer)
python manage.py evaluer_knn                # mesure des citoyens similaires (KNN)
python manage.py seed_kmeans                # citoyens fictifs pour tester K-Means (--clear pour les retirer)
python manage.py entrainer_faux_comptes    # faux comptes à l'inscription (Random Forest)
python manage.py runserver
```
Placez une photo dans `static/img/hero.jpg` pour l'image de la page d'accueil.
