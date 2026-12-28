# Production : mise à jour et exploitation

Date : 1er novembre 2026

Le site est **en production** (hébergement cPanel LWS, code tiré depuis GitHub dans `/home/cp2594820p30/repositories/zabantu`). Ce guide décrit la mise à jour de routine, l'état de la dernière mise à jour et les tâches planifiées.

Principe : **rien ne doit modifier ou supprimer de données existantes**. Toute opération sur la base est précédée d'une sauvegarde.

---

## 1. Mise à jour de routine

**À vérifier avant chaque déploiement :**
- [ ] Sur le poste : `python scripts/ci_locale.py --paquets` est entièrement vert (voir [CONVENTIONS.md](../CONVENTIONS.md)).
- [ ] Sur le serveur : le `.env` contient `DB_AUTORISER_POSTGRES_13=True` tant que la base est en PostgreSQL 13 (section 2 quater).
- [ ] Sur le serveur : `ldd --version | head -1` affiche 2.27 ou plus, si `requirements.txt` a changé (Pillow 13 ne fournit pas de paquet prêt à installer en dessous).
- [ ] Sur le serveur : le `.env` contient `ALERT_EMAILS=` suivi de l'adresse à prévenir en cas d'erreur (section 3.3).
- [ ] Les nouveautés à connaître sont lues dans les sections 2 et suivantes.

Après avoir poussé les commits sur GitHub, sur le serveur :
```bash
cd /home/cp2594820p30/repositories/zabantu
./deploy.sh
```
`deploy.sh` détecte seul le virtualenv cPanel (`~/virtualenv/repositories/zabantu/*/bin/python`) ; inutile de passer `PYTHON=...` sauf cas particulier (plusieurs versions installées, autre serveur). S'il ne le trouve pas, il retombe sur `python` du PATH et le signale — à corriger avant de continuer, sinon les dépendances ne s'installent pas dans le bon environnement. Il enchaîne, en s'arrêtant à la première erreur :
1. **Sauvegardes** de la base et des médias (`SKIP_BACKUP=1` pour les passer, déconseillé).
   Pour déployer uniquement du code sans dépendance ajoutée : `SKIP_DEPS=1 ./deploy.sh` (passe l'étape 3 ci-dessous).
2. **Code** : `git fetch origin main`, puis `git merge --ff-only origin/main` (avance rapide uniquement). Si des fichiers suivis par git ont été modifiés à la main sur le serveur, l'avance rapide échoue et le script s'arrête sans rien écraser (il affiche les fichiers en cause) ; le `.env`, `media/` et `logs/` ne sont pas touchés. Ne jamais modifier le code directement sur le serveur.
3. **Dépendances** : `pip install -r requirements.txt`.
4. **Migrations** : le plan est affiché (`migrate --plan`), puis `migrate`.
5. **Fichiers statiques** : `collectstatic` à **chaque** mise à jour (WhiteNoise sert des noms à empreinte : une page qui référence un fichier absent du manifeste échoue).
6. **Miniatures** : `generate_thumbnails` (photos des galeries, couvertures, affiches, portraits).
7. **Cache des pages** : invalidé, pour que les gabarits modifiés s'affichent tout de suite.
8. **Contrôle** : `check --deploy` (aucun avertissement bloquant).
9. Option : `./deploy.sh <username> …` donne l'accès au backoffice à ces comptes.

Ensuite :
- **Redémarrer l'application** (cPanel > Setup Python App > Restart) : obligatoire pour les nouveaux fichiers Python et bibliothèques de balises.
- **Vérifier** (section 5).

À savoir :
- Lire le plan des migrations affiché : si l'une supprime une colonne ou une table, ou si l'historique ne correspond pas à la base, s'arrêter et analyser (pas de `--fake` sans comprendre). Une sauvegarde de la veille ou de l'instant existe.
- **Ne jamais lancer `makemigrations` en production** (`django_summernote` essaierait d'écrire dans le dossier des paquets installés).
- Retour arrière des miniatures : supprimer `MEDIA_ROOT/cache/thumbs/`.
- `deploy.sh` doit d'abord être sur GitHub : un changement du script ne s'applique qu'au déploiement suivant.

## 2. Dernière mise à jour (1er novembre 2026) : effective

Déployée en production ; les sauvegardes ont été testées à la main avec succès (base : 180 Ko ; médias : 42 Mo) et les trois tâches cron sont en place.

| Changement | État |
|------------|------|
| Six migrations « AlterField » (`articles.0012`, `events.0004`, `gallery.0003`, `intervenants.0003`, `site_web.0011`, `users.0004`) : règles de validation des fichiers, aucune table | Appliquées |
| Contrôle des fichiers téléversés (images JPG, PNG, WebP, GIF, 10 Mo ; PDF, 25 Mo) | En service. Les anciens fichiers ne sont pas revérifiés. |
| HTML des éditeurs nettoyé à l'affichage (`bleach`) | En service. Aucune donnée enregistrée modifiée ; les iframes intégrées ne s'affichent plus. |
| Middleware d'auto-publication supprimé | Le cron `publish_scheduled` (3.1) est **obligatoire** et en place. |
| Pages légales, bandeau de cookies, aperçu des liens partagés (Open Graph), `/sitemap.xml`, `/robots.txt` | En service. À faire : déclarer le site dans Google Search Console (une fois). |
| Empreintes SRI sur Bootstrap, Font Awesome, PhotoSwipe CSS, jQuery | En service. Si la mise en page ou les icônes disparaissent, la console du navigateur indique la balise en cause (« integrity »). |
| Scripts de sauvegarde `scripts/backup_*.sh` et leurs cron | En place et testés (3.2). |

Aucune nouvelle variable obligatoire. `SEO_START_DATE` est facultative (1er janvier 2025 par défaut) : elle conserve le garde-fou historique tout en couvrant les données de production vérifiées.

## 2 bis. Mise à jour suivante : lots 1 à 5 (don, photos, cache, site bilingue, formations)

Rien à faire de plus que la mise à jour de routine (section 1) : aucune variable `.env` obligatoire, aucune commande en plus.
Le cron `publish_scheduled` (3.1) envoie aussi les annonces d'ouverture des formations.

| Changement | À savoir |
|------------|----------|
| Migrations `articles.0014`, `events.0005`, `gallery.0004`, `intervenants.0004`, `users.0005`, `site_web.0015` | Ajout de colonnes seulement (champs anglais facultatifs, langue des abonnés, des demandes d'adhésion et des messages). Aucune donnée modifiée. |
| Site anglais sous `/en/` (`/en/zabantu/…`) | Les adresses françaises ne changent pas. Le backoffice reste en français. |
| Traductions compilées `locale/en/LC_MESSAGES/django.mo` | Versionnées : pas de `compilemessages` sur le serveur (`msgfmt` absent). |
| Contenus existants | Pas de traduction rétroactive : sur les pages anglaises, ils s'affichent en français. |
| Migrations `courses.0001` et `courses.0002` (nouvelle app des formations) et `users.0006` (rôle « participant » ajouté aux choix, aucune colonne) | Nouvelles tables seulement. |
| Fichiers des cours | Rangés hors de `media/`, dans `private_media/` à la racine du dépôt (variable facultative `PRIVATE_MEDIA_ROOT` pour un autre dossier, **hors de public_html**). Jamais servis directement : une vue vérifie l'accès. `scripts/backup_media.sh` les sauvegarde dans une seconde archive (`zabantu_private_media_*.tar.gz`). |
| Comptes participants | Créés sur le site (`/zabantu/compte/inscription/`), confirmés par e-mail. Aucun accès au backoffice (toutes ses adresses les renvoient vers « Mon espace »). |

## 2 ter. Affichage des membres sur le site

Valider une adhésion n'affiche plus la personne sur le site : c'est un second choix du modérateur (« Valider et afficher sur le site », ou plus tard « Afficher sur le site » dans le menu d'actions du membre).

| Changement | À savoir |
|------------|----------|
| Migration `users.0007` | Ajoute la colonne `is_public`. Les membres et modérateurs **actifs** au moment du déploiement restent affichés ; tous les suivants sont masqués par défaut. |
| Après le déploiement | Les modérateurs masquent dans **Membres** les profils qu'ils ne souhaitent pas montrer. |
| Page **Membres** du backoffice | Remplace « Membres » et « Adhésions » : onglets Membres, À examiner, Refusés et désactivés. Le filtre « Origine » distingue les membres ajoutés par l'équipe de ceux arrivés par une demande sur le site. **Désactiver** remplace la suppression : rien n'est effacé, la personne peut être réactivée. Une suppression définitive (demande d'effacement des données) reste possible dans l'administration Django, `/admin/`. Les anciennes adresses fonctionnent toujours. |
| Membre masqué | Absent de l'accueil, de « À propos », de la liste des membres et du sitemap ; sa page répond 404. Son nom reste sur ses publications, sans lien ni photo. Son compte et ses formations ne changent pas. |

Aucune variable `.env` ni commande en plus de la mise à jour de routine (section 1).

## 2 quater. Passage à Django 5.2

Django 5.2 exige normalement PostgreSQL 14 ; LWS fournit PostgreSQL 13. La variable `DB_AUTORISER_POSTGRES_13` abaisse ce minimum à 13. C'est une solution **provisoire**, en attendant un autre hébergeur ou un PostgreSQL plus récent : Django ne teste pas cette combinaison, et PostgreSQL 13 ne reçoit plus de correctifs de sécurité.

**Avant** `./deploy.sh`, sur le serveur :
1. Ajouter dans le `.env` : `DB_AUTORISER_POSTGRES_13=True`. Sans cette ligne, `migrate` s'arrête avec « PostgreSQL 14 or later is required » et le site ne se connecte plus à la base. L'ajouter à l'avance est sans effet sur la version en place.
2. Vérifier que le Python du virtualenv est en 3.10 ou plus (`deploy.sh` le contrôle aussi).

Ne pas utiliser `SKIP_DEPS=1` pour cette mise à jour : les dépendances changent. Redémarrer ensuite l'application (section 1).

**Retirer la variable** dès que la base est en PostgreSQL 14 ou plus.

## 3. Tâches planifiées (cPanel > Tâches Cron)

Les trois tâches sont en place :

| Fréquence | Tâche |
|-----------|-------|
| Toutes les 5 minutes | `publish_scheduled` (3.1) |
| Toutes les 5 minutes | visite de `/health` (3.1 bis), **à ajouter** |
| Tous les jours à 2 h | `backup_db.sh` (3.2) |
| Tous les jours à 2 h 30 | `backup_media.sh` (3.2) |

### 3.1 Publications programmées
Un contenu « Programmé » est publié, puis annoncé aux abonnés, par cette commande. Elle peut être relancée sans risque : un contenu n'est publié et annoncé qu'une fois. Elle appelle aussi `send_pending_emails` (envoi par lots, nouvelles tentatives des échecs). Sans elle, un contenu programmé reste en attente.
```cron
*/5 * * * * cd /home/cp2594820p30/repositories/zabantu && /home/cp2594820p30/virtualenv/repositories/zabantu/3.13/bin/python manage.py publish_scheduled >> /home/cp2594820p30/repositories/zabantu/logs/publish_scheduled.log 2>&1
```

### 3.1 bis Garder l'application éveillée
L'hébergeur arrête l'application quand personne ne la visite ; la visite suivante attend son redémarrage (3 à 7 secondes mesurées). Une visite toutes les 5 minutes l'évite :
```cron
*/5 * * * * curl -fsS -m 30 -o /dev/null https://zabantu.net/health
```
`/health` répond `ok` si l'application et la base fonctionnent (503 sinon), sans donnée et sans cache. Un service comme UptimeRobot peut la visiter à la place du cron : il préviendra aussi quand le site est arrêté.

### 3.2 Sauvegardes
`backup_db.sh` (base PostgreSQL, `pg_dump -Fc`) et `backup_media.sh` (archive de `MEDIA_ROOT`, sans les miniatures). Ils lisent `DB_*` et `MEDIA_ROOT` dans le `.env` sans l'exécuter, écrivent dans `/home/cp2594820p30/backups/zabantu` (hors de `public_html`, lisibles par le seul propriétaire), contrôlent chaque sauvegarde et suppriment celles de plus de 14 jours (`KEEP_DAYS`). `deploy.sh` les lance aussi avant chaque mise à jour.
```cron
0 2 * * *  bash /home/cp2594820p30/repositories/zabantu/scripts/backup_db.sh    >> /home/cp2594820p30/backups/zabantu/backup.log 2>&1
30 2 * * * bash /home/cp2594820p30/repositories/zabantu/scripts/backup_media.sh >> /home/cp2594820p30/backups/zabantu/backup.log 2>&1
```
Copier régulièrement les fichiers **hors du serveur** : une sauvegarde sur le même serveur ne protège pas d'une panne du serveur. Restauration : voir l'en-tête de chaque script.

### 3.3 Journaux d'erreurs et alertes
- **Journal** : `var/log/zabantu-AAAA-Ssemaine.log` dans le dépôt (`LOG_DIR` pour un autre dossier), un fichier par semaine, 5 Mo au plus, effacé après 90 jours. Il contient les pages qui plantent, les e-mails non partis, les miniatures impossibles et les échecs de `publish_scheduled`. Lire les dernières erreurs : `tail -n 80 var/log/$(ls -t var/log | head -1)`.
- **Alerte par e-mail** : chaque erreur est envoyée à `ALERT_EMAILS` (`.env`, plusieurs adresses séparées par des virgules), la même erreur une fois par heure et 10 alertes par heure au plus.
- **Vérifier** après un déploiement : `python manage.py tester_alerte` écrit une ligne et envoie un e-mail de test.
- Ni l'un ni l'autre ne contient les formulaires, les cookies ou les mots de passe. Une adresse e-mail peut y figurer quand un envoi échoue.
- Si le serveur d'e-mail est en panne, l'alerte ne part pas non plus : regarder le journal.

## 4. Fichier `.env` de production (référence)

Sur le serveur uniquement, jamais dans le dépôt (liste complète dans `.env.example`). Variables essentielles avec `DEBUG=False` :

```
DEBUG=False
SECRET_KEY=<clé longue et aléatoire, ≥ 50 caractères>
ALLOWED_HOSTS=zabantu.net,www.zabantu.net
CSRF_TRUSTED_ORIGINS=https://zabantu.net,https://www.zabantu.net
SITE_URL=https://zabantu.net

DB_NAME / DB_USER / DB_PASSWORD / DB_HOST=localhost / DB_PORT=5432

# E-mail : compte principal (réponses, admissions) et compte de l'info-lettre (suffixe _NEWS)
EMAIL_HOST / EMAIL_PORT / EMAIL_USE_TLS / EMAIL_USE_SSL / EMAIL_HOST_USER_MAIN / EMAIL_HOST_PASSWORD_MAIN / DEFAULT_FROM_EMAIL
EMAIL_HOST_NEWS / EMAIL_PORT_NEWS / EMAIL_USE_TLS_NEWS / EMAIL_USE_SSL_NEWS / EMAIL_HOST_USER_NEWS / EMAIL_HOST_PASSWORD_NEWS / DEFAULT_FROM_EMAIL_NEWS

STATIC_ROOT=/home/cp2594820p30/public_html/static
MEDIA_ROOT=/home/cp2594820p30/public_html/media
```

Points d'attention :
- Le site **refuse de démarrer** si une variable obligatoire manque.
- `SITE_URL` sert aux liens des e-mails, aux balises de partage et au sitemap : une valeur fausse donne des liens faux.
- `SECURE_SSL_REDIRECT` est actif par défaut avec `DEBUG=False`. Redirection en boucle : `SECURE_SSL_REDIRECT=False`, redémarrer.
- `CACHE_DIR` (facultatif) : dossier inscriptible pour les compteurs de connexion bloquée. Pour débloquer quelqu'un tout de suite : vider ce dossier.
- Cache des pages publiques (accueil, liste des publications) et des tailles de photos : fichiers dans `var/cache/` du dépôt (`PAGE_CACHE_DIR` pour un autre dossier, inscriptible). Il est invalidé dès qu'un contenu public est créé, modifié ou supprimé (backoffice ou cron `publish_scheduled`), et dure au plus 10 minutes (`PAGE_CACHE_TIMEOUT`, en secondes ; `0` le désactive). Le vider ne perd rien.
- Test d'envoi d'e-mail : `python manage.py shell -c "from django.core.mail import send_mail; send_mail('Test','Bonjour','<expéditeur>',['<destinataire>'])"`.

## 5. Vérifications après une mise à jour

Automatique : `python manage.py check --deploy` (aucun avertissement bloquant).

Sur le site réel :
- [ ] Accueil, Publications, Événements, Galerie, À propos, Membres, Contact : pas d'erreur 500.
- [ ] `python manage.py tester_alerte` : l'e-mail de test arrive.
- [ ] Un contenu programmé : publié à l'heure par le cron, annonce envoyée aux abonnés.
- [ ] Formulaires d'adhésion et de contact : envoi de test, réception côté tableau de bord. **Supprimer ensuite les données de test.**
- [ ] Ajout d'une photo : une image valide passe, un faux fichier (`.png` qui n'en est pas un) est refusé.
- [ ] Pages légales (`/zabantu/mentions-legales/`, `/confidentialite/`, `/cookies/`) et lien « Gérer mes cookies » du pied de page.
- [ ] Site anglais : `https://zabantu.net/en/zabantu/` s'affiche en anglais ; le bouton « EN » / « FR » de l'en-tête mène à la même page dans l'autre langue ; le backoffice reste en français.
- [ ] Formations : créer un compte participant de test (e-mail de confirmation reçu), une cohorte ouverte avec un cours et un PDF ; s'inscrire, accepter dans le backoffice (e-mail reçu), télécharger le PDF depuis « Mon espace ». Avec le compte participant, `https://zabantu.net/users/dashboard/` doit renvoyer vers « Mon espace ». **Supprimer ensuite les données de test.**
- [ ] `https://zabantu.net/robots.txt` et `https://zabantu.net/sitemap.xml` s'affichent. Le sitemap liste les pages publiques principales et les contenus publiés admis par `SEO_START_DATE`.
- [ ] Aperçu d'un lien d'article, d'événement et de Gɛlɛkan sur WhatsApp, Facebook et LinkedIn (un réseau peut garder un ancien aperçu en cache).
- [ ] Google Search Console : site déclaré, sitemap envoyé (une seule fois).
- [ ] Console du navigateur (accueil et tableau de bord) : aucune erreur « integrity » ni ressource bloquée ; mise en page et icônes intactes.
- [ ] Pages d'erreur : `https://zabantu.net/zabantu/page-inexistante/` affiche la page 404 aux couleurs du site. (Les pages 500, 400 et 403 s'affichent seulement avec `DEBUG=False`.)
- [ ] HTTPS sans contenu mixte ; e-mail de test reçu.

## 6. Retour arrière

| Situation | Action |
|-----------|--------|
| Page en erreur après mise à jour | Revenir au commit précédent sur le serveur (`git reset --hard <commit>`, `collectstatic`), redémarrer. Ne pas relancer `deploy.sh` avant d'avoir corrigé GitHub : il réaligne le code sur `origin/main`. Les migrations ajoutées n'empêchent pas l'ancien code de fonctionner. |
| Problème de base de données | Restaurer la sauvegarde : `pg_restore --no-owner -U <utilisateur> -d <base> <fichier>.dump`, sur une base vide, application arrêtée. En dernier recours : cela efface les données saisies depuis la sauvegarde. |
| Miniatures problématiques | Supprimer `MEDIA_ROOT/cache/thumbs/`. |
| Contenu pas à jour sur l'accueil ou la liste des publications | Attendre 10 minutes au plus, ou vider `var/cache/`. Si le problème revient : `PAGE_CACHE_TIMEOUT=0` dans `.env`, redémarrer. |
| Redirection HTTPS en boucle | `SECURE_SSL_REDIRECT=False` dans `.env`, redémarrer. |
| Pages anglaises restées en français (textes fixes) | Le fichier `locale/en/LC_MESSAGES/django.mo` manque ou date : le recompiler en local, le pousser, redéployer, redémarrer. |

## 7. Points à surveiller

- **Spam** : les formulaires publics n'ont pas de captcha (champ piège et délai minimal de 3 s). Surveiller les demandes d'adhésion.
- **Sauvegardes** : vérifier de temps en temps `backup.log` et la présence de fichiers récents, et copier les sauvegardes hors du serveur.
- **Dette technique restante** : voir [AUDIT_DETTE_TECHNIQUE.md](AUDIT_DETTE_TECHNIQUE.md).
