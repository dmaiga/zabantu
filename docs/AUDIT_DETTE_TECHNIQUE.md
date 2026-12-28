# Dette technique : ce qui reste à traiter

Date : 27 décembre 2026 (points revérifiés dans le code)

Seuls les points encore ouverts figurent ici. Django est en 5.2 (LTS).

**Priorité** : P1 = d'abord, P2 = à planifier, P3 = confort.
**Effort** : S = moins d'une demi-journée, M = 1 à 3 jours, L = plus de 3 jours. La **durée estimée** est un ordre de grandeur pour une personne, tests compris.

## À planifier

| # | Problème | Action | Priorité | Effort | Durée estimée |
|---|----------|--------|----------|--------|---------------|
| V1 | La production tourne sur PostgreSQL 13, sans correctifs de sécurité et sous le minimum de Django 5.2 (contourné par `DB_AUTORISER_POSTGRES_13`) | Changer d'hébergeur ou obtenir PostgreSQL 14 ou plus, puis retirer la variable (voir [DEPLOIEMENT_PROD.md](DEPLOIEMENT_PROD.md), section 2 quater) | P2 | M | selon l'hébergeur |

## Confort

| # | Problème | Action | Priorité | Effort | Durée estimée |
|---|----------|--------|----------|--------|---------------|
| C1 | Fichiers trop gros : `site_web/views.py` (656 lignes), `site_web/models.py` (522), `courses/views.py` (426), `courses/admin_views.py` (404), plusieurs gabarits de 350 à 613 lignes | Découper progressivement | P3 | L | plus de 5 jours, par étapes |
| C2 | CSS : le style est sorti des gabarits (44 fichiers) et les 30 couleurs communes sont dans `couleurs.css`. Restent 130 couleurs isolées, souvent très proches, et des cartes, boutons et champs redéfinis page par page | Regrouper ces variantes, avec le design system (l'apparence changera légèrement) | P3 | M | 2 à 3 jours, par étapes |

## Fermés depuis le dernier audit

- **S7 (envoi d'images sans connexion)** : l'adresse d'envoi d'images de Summernote acceptait n'importe quel visiteur. Elle est réservée aux comptes qui ont accès au backoffice.
- **A3 (éditeurs)** : Summernote est le seul éditeur, dans le backoffice comme dans `/admin/`. TinyMCE et CKEditor sont retirés ; les champs restent les mêmes en base, aucun contenu n'a changé.
- **T2 (tests de `gallery` et `intervenants`)** : droits, listes, formulaires, envoi et remplacement de photos. Ces tests ont fait corriger quatre défauts de la galerie du backoffice : pages visibles sans connexion, modérateurs bloqués sur les photos des autres, image de remplacement et titre ignorés, adresse vide pour un titre sans lettre latine.
- **C3 (journaux)** : erreurs écrites dans `var/log/` et alerte par e-mail, sans donnée saisie (voir [DEPLOIEMENT_PROD.md](DEPLOIEMENT_PROD.md), section 3.3). `contact_reply.html` est rangé avec les autres e-mails.
- **S6 (paquets vulnérables)** : Pillow 13, bleach 6.4 et les autres paquets signalés sont à jour ; seuls les formats JPG, PNG, WebP et GIF sont décodés. Rendu comparé avant et après sur 94 textes et 228 photos : aucun écart. Une alerte Pillow reste sans correctif (ImageMath sur un TIFF piégé) et ne concerne pas le site. À revérifier avec `scripts/ci_locale.py --paquets`.
- **T1 (contrôle automatique)** : `scripts/ci_locale.py` (secrets, `ruff`, configuration, migrations, tests) et crochets Git dans `.githooks/`, faute de CI hébergée. Voir le README.
- **A2 (imports)** : imports en double et code mort supprimés dans tout le projet, contrôlés par `ruff`. Ce nettoyage a révélé que la ville et le pays n'étaient plus vérifiés dans le formulaire d'adhésion : corrigé.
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
