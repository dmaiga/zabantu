# Zabantu

Site du groupe de recherche Zabantu (Économie, Conflit, État) : site public (publications, séminaires Gɛlɛkan, événements,
galeries, équipe, adhésion, contact, info-lettre) et espace de gestion (backoffice) pour l'équipe.

Django 5.2 (LTS) · PostgreSQL 14 ou plus (13 toléré provisoirement, voir `DB_AUTORISER_POSTGRES_13`) · Python 3.10 ou plus · Bootstrap (CDN). Les versions sont celles de `requirements.txt`.

## Installer en local

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # puis renseigner au minimum DB_NAME, DB_USER, DB_PASSWORD
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

- Le site public est sous `/zabantu/` (français) et `/en/zabantu/` (anglais), le backoffice sous `/users/` (toujours en français).
- Formations : page `/zabantu/formations/`, compte participant sous `/zabantu/compte/`, backoffice sous `/courses/`.
  Les fichiers des cours vont dans `private_media/` (ou `PRIVATE_MEDIA_ROOT`), jamais dans `media/`.
- PostgreSQL est obligatoire (pas de SQLite). Toute la configuration est dans le `.env` (modèle commenté : `.env.example`).
- Avec `DEBUG=True`, les e-mails s'affichent dans la console.
- Accès au backoffice : administrateurs et modérateurs. Un membre doit avoir la case « accès au backoffice » cochée.

## Tester

```bash
python manage.py test
```

Les tests utilisent une base SQLite en mémoire (réglages dans `zabantu/settings_test.py`) et ne touchent pas aux données.

## Trouver ce qui ralentit une page

Avec `DEBUG=True` et `pip install -r requirements-dev.txt`, la barre de debug s'affiche à droite de chaque page : requêtes SQL (et leurs doublons), temps, cache, gabarits. `DEBUG_TOOLBAR=False` dans le `.env` la masque. Elle n'existe pas en production.

- Une liste charge ses objets liés avec `select_related` ou `prefetch_related`, et laisse les textes longs avec `defer`.
- Plusieurs compteurs sur une page : `users.counters.count_all`, une seule requête.
- `users/tests_performance.py` fixe le nombre de requêtes de chaque liste du backoffice ; toute nouvelle liste s'y ajoute.

## Contrôle local (à la place d'une CI)

Aucune CI hébergée : le contrôle tourne sur le poste. Quand le lancer, et ce qui est bloquant : [CONVENTIONS.md](CONVENTIONS.md).

```bash
pip install -r requirements-dev.txt          # une fois : ruff et pip-audit
git config core.hooksPath .githooks          # une fois : active les crochets Git

python scripts/ci_locale.py                  # secrets, lint, configuration, migrations, tests (une dizaine de secondes)
python scripts/ci_locale.py --rapide         # sans les tests : lancé seul avant chaque commit
python scripts/ci_locale.py --paquets        # en plus, failles connues des paquets (réseau)
```

## Organisation

| Dossier | Rôle |
|---------|------|
| `site_web/` | site public, e-mails (`mailing.py`), protection des formulaires (`antispam.py`) |
| `users/` | comptes, backoffice, tableau de bord, communication (messages, info-lettre, adhésions) |
| `articles/` | publications et séminaires Gɛlɛkan |
| `events/`, `gallery/`, `intervenants/` | événements, galeries photos, intervenants |
| `courses/` | formations : comptes participants (étudiants, chercheurs, professionnels…), cours et fichiers privés, cohortes, inscriptions, annonces |
| `zabantu/` | réglages du projet, bilingue (`i18n.py` : langue selon l'adresse, champs `_en` avec repli sur le français) |
| `locale/en/` | traductions anglaises des textes fixes (`.po` à éditer, `.mo` compilé et versionné) |
| `docs/` | guide de déploiement, audit de dette technique |

## Commandes utiles

```bash
python manage.py publish_scheduled     # publie les contenus programmés (à lancer toutes les 5 min par cron en production)
python manage.py generate_thumbnails   # crée les miniatures des photos
python manage.py collectstatic         # fichiers statiques (à chaque déploiement)
```

## Site bilingue (français / anglais)

- Le français est la langue source : dans les gabarits publics, tout texte fixe passe par `{% translate %}` ou
  `{% blocktranslate %}` (`{% load i18n %}`), en Python par `gettext` / `gettext_lazy`.
- Contenus : `{{ objet.t.champ }}` affiche le champ anglais (`champ_en`) sur les pages anglaises s'il est rempli, le
  français sinon ; `{{ objet.t.lang_champ }}` donne la langue affichée (attribut `lang`). Les champs `_en` apparaissent
  dans l'étape « Version anglaise (facultatif) » des formulaires du backoffice.
- Pages légales : un gabarit par langue (`site_web/templates/site_web/legal/en/`) ; la version française fait foi.
- Après avoir ajouté ou modifié un texte :
  ```bash
  python manage.py makemessages -l en --ignore=.venv --ignore=staticfiles --ignore=media --ignore=data --ignore=var --ignore=private_media --add-location=file --no-obsolete
  # traduire les nouvelles entrées de locale/en/LC_MESSAGES/django.po (msgstr), puis :
  python manage.py compilemessages -l en --ignore=.venv
  ```
  Versionner le `.po` **et** le `.mo` : `msgfmt` n'est pas installé sur le serveur. Un test échoue si le `.mo` est en retard.

## Mise en production

Voir [docs/DEPLOIEMENT_PROD.md](docs/DEPLOIEMENT_PROD.md) : variables du `.env` du serveur, sauvegardes, migrations, tâche cron.
État de la dette technique : [docs/AUDIT_DETTE_TECHNIQUE.md](docs/AUDIT_DETTE_TECHNIQUE.md).
