# Conventions du projet

Propriétaire : le responsable du dépôt. Régime : vivant (mis à jour dans le même commit que ce qu'il décrit).

## Contrôles obligatoires

Il n'y a pas de CI hébergée : ces contrôles sont la seule barrière avant la production.

| Moment | À faire | Bloquant |
|--------|---------|----------|
| Nouveau poste ou nouveau clone | `pip install -r requirements-dev.txt`, puis `git config core.hooksPath .githooks` | Oui : sans cela, aucun contrôle ne se lance seul |
| Avant chaque commit | `python scripts/ci_locale.py --rapide` (lancé par le crochet `pre-commit`) | Oui |
| Avant une fusion dans `main` | `python scripts/ci_locale.py` sur la branche, puis de nouveau sur `main` | Oui |
| Avant chaque push | `python scripts/ci_locale.py` (lancé par le crochet `pre-push`) | Oui |
| Avant un déploiement, et une fois par mois | `python scripts/ci_locale.py --paquets` | Oui avant un déploiement |
| Sur le serveur, avant `./deploy.sh` | Liste de la section 1 de [docs/DEPLOIEMENT_PROD.md](docs/DEPLOIEMENT_PROD.md) | Oui |

- Un contrôle qui échoue se corrige à la cause. Jamais `git commit --no-verify` ni `git push --no-verify`.
- Une alerte de paquet sans correctif s'ajoute à `FAILLES_ACCEPTEES` dans `scripts/ci_locale.py`, avec sa raison, après avoir vérifié qu'elle ne touche pas le site.
- Un changement de code ajoute ou adapte ses tests. Un test qui gêne ne se supprime pas.

## CSS

- Toutes les couleurs sont définies dans `site_web/static/site_web/css/couleurs.css` ; ailleurs, on écrit `var(--zabantu-…)`. Laquelle choisir : [INTERFACE.md](INTERFACE.md).
- Pas de `<style>` dans un gabarit : le CSS d'une page va dans `<app>/static/<app>/css/`, sous le même nom que le gabarit. Exceptions : les e-mails et `error_standalone.html`.
- Styles communs : `site_web/css/public.css` (site public), `users/css/backoffice.css` (backoffice), `courses/css/espace.css` (espace participant).
- `zabantu/tests_css.py` vérifie ces règles.

## Git

- Une branche courte par sujet, fusionnée dans `main` en avance rapide (`git merge --ff-only`) une fois tout vert.
- Commits : `type(portée): résumé en français`.
- Un push se fait seulement sur accord explicite du responsable, donné pour ce push.
