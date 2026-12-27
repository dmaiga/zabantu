# Dette technique : ce qui reste à traiter

Date : 27 décembre 2026 (points revérifiés dans le code)

Seuls les points encore ouverts figurent ici. Django est en 5.2 (LTS).

**Priorité** : P1 = d'abord, P2 = à planifier, P3 = confort.
**Effort** : S = moins d'une demi-journée, M = 1 à 3 jours, L = plus de 3 jours. La **durée estimée** est un ordre de grandeur pour une personne, tests compris.

## D'abord

| # | Problème | Action | Priorité | Effort | Durée estimée |
|---|----------|--------|----------|--------|---------------|
| S6 | Paquets avec des failles connues (`pip-audit`, 27 décembre 2026) : **Pillow 11.3.0** surtout, qui ouvre les photos envoyées par les visiteurs (formulaire d'adhésion public), **bleach 6.2.0**, qui nettoie le HTML affiché, et `sqlparse`, `python-dotenv`, `setuptools`, `wheel` | Passer à Pillow 13, bleach 6.4 et aux versions corrigées des autres, puis relancer les tests, les miniatures et un envoi de photo | P1 | S | une demi-journée |

## À planifier

| # | Problème | Action | Priorité | Effort | Durée estimée |
|---|----------|--------|----------|--------|---------------|
| T1 | Pas d'intégration continue ni de linter | Ajouter une CI qui lance les tests sur SQLite et sur PostgreSQL, et un linter (`ruff` : 118 remarques, surtout des imports inutiles ou en double). Prévoir le test des migrations en attente, qui échoue sur une installation neuve (`django_summernote`) | P2 | M | 1 jour |
| T2 | L'app `intervenants` n'a aucun test ; `gallery` n'en a que 3 | Tester leurs listes, formulaires et droits d'accès | P2 | S | une demi-journée |
| V1 | La production tourne sur PostgreSQL 13, sans correctifs de sécurité et sous le minimum de Django 5.2 (contourné par `DB_AUTORISER_POSTGRES_13`) | Changer d'hébergeur ou obtenir PostgreSQL 14 ou plus, puis retirer la variable (voir [DEPLOIEMENT_PROD.md](DEPLOIEMENT_PROD.md), section 2 quater) | P2 | M | selon l'hébergeur |

## Confort

| # | Problème | Action | Priorité | Effort | Durée estimée |
|---|----------|--------|----------|--------|---------------|
| A2 | `site_web/models.py` importe le module de réglages du projet au lieu de `django.conf.settings`, avec des imports en double | Corriger les imports | P3 | S | 1 h |
| C3 | Aucune journalisation (`LOGGING`). Le gabarit `contact_reply.html` n'est pas dans le dossier des autres e-mails | Configurer les journaux, déplacer le gabarit | P3 | S | 2 à 3 h |
| A3 | Deux éditeurs de texte riche (Summernote dans les formulaires, TinyMCE pour quatre champs d'`articles`) ; CKEditor n'est plus qu'un import inutilisé | Supprimer CKEditor tout de suite, puis n'en garder qu'un (demande une migration des champs) | P3 | M | 2 à 3 jours |
| C1 | Fichiers trop gros : `site_web/views.py` (656 lignes), `site_web/models.py` (522), `courses/views.py` (426), `courses/admin_views.py` (404), plusieurs gabarits de 350 à 613 lignes | Découper progressivement | P3 | L | plus de 5 jours, par étapes |
| C2 | CSS copié dans les gabarits : 47 fichiers avec un bloc `<style>` et environ 580 couleurs écrites en dur | Créer une feuille de style commune quand le design system sera appliqué | P3 | L | plus de 5 jours, par étapes |

## Fermés depuis le dernier audit

- **S5 (SRI)** : chaque feuille de style ou script externe (Bootstrap, Font Awesome, PhotoSwipe CSS, jQuery) porte une empreinte `integrity` : le navigateur refuse un fichier modifié. Un test vérifie qu'aucune balise n'en manque. Hors périmètre : la feuille de polices Google Fonts (contenu variable) et les modules JavaScript de PhotoSwipe (importés par `import`, sans empreinte possible). L'en-tête CSP n'est pas retenu. `python manage.py check --deploy` est lancé par `deploy.sh` à chaque mise à jour.
- **A1 (middleware d'auto-publication)** : supprimé. Les contenus programmés sont publiés uniquement par la commande `publish_scheduled` (cron obligatoire, voir [DEPLOIEMENT_PROD.md](DEPLOIEMENT_PROD.md), section 3.1).
- **S2 (HTML non nettoyé)** : les gabarits n'utilisent plus `|safe` pour le contenu saisi ; le filtre `clean_html` (liste blanche de balises et de styles, via `bleach`) nettoie à l'affichage, sans modifier les contenus enregistrés. Les titres et extraits passent par `plain_text`.
- **S3 (fichiers téléversés)** : les images (JPG, PNG, WebP, GIF, 10 Mo au plus, lisibles par Pillow) et les PDF (25 Mo au plus, en-tête PDF vérifié) sont contrôlés, y compris dans l'envoi multiple de photos. Seuls les nouveaux fichiers sont vérifiés.
- **S1 (secrets)** : le `.env` de production est différent de celui qui a circulé.
- **A4 (ancienne base locale)** : `db_v3.sqlite3` n'existe plus.
- **O1 (sauvegardes)** : les scripts `scripts/backup_db.sh` et `scripts/backup_media.sh` existent (voir [DEPLOIEMENT_PROD.md](DEPLOIEMENT_PROD.md), section 3.2). Reste à activer le cron sur le serveur (3.2) et à copier les sauvegardes hors du serveur.
- **Versions figées** : Django est passé de 4.2 (sans correctifs) à 5.2 LTS ; 507 tests passent, sur SQLite et sur PostgreSQL 13.23.

## Choix assumés (pas de la dette)

Décidés avec le client :
- E-mails envoyés pendant la requête, publications programmées par une commande cron (l'hébergement n'accepte pas Celery).
- Pas de captcha : champ piège et délai minimal sur les formulaires, blocage de la connexion après 5 échecs, pas de limite par adresse IP, pas de double confirmation à l'info-lettre.
- Les membres n'ont pas accès au backoffice par défaut (case « accès au backoffice »).

## Limites de l'audit

Basé sur la lecture du code et l'exécution locale, sans accès au serveur de production. Le cron `publish_scheduled` et les sauvegardes planifiées ne peuvent pas être vérifiés d'ici. `pip-audit` a été lancé (voir S6). `bandit` ne signale, aux niveaux moyen et élevé, que deux usages sans risque : `mark_safe` après nettoyage du HTML et SHA-1 pour nommer des clés de cache.
