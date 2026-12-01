#!/usr/bin/env bash
# Mise à jour de la production : sauvegardes, code de GitHub, dépendances, migrations, statiques, miniatures, contrôles.
# Détail et vérifications : docs/DEPLOIEMENT_PROD.md
#
# Usage sur le serveur (virtualenv cPanel) :
#   ./deploy.sh [username ...]
#   (les usernames reçoivent l'accès au backoffice)
# Réglages optionnels :
#   PYTHON=...       interpréteur à utiliser (défaut : virtualenv cPanel détecté automatiquement
#                    sous ~/virtualenv/repositories/<dossier_du_script>/*/bin/python, sinon "python")
#   BRANCH=main      branche à déployer
#   SKIP_BACKUP=1    ne pas sauvegarder avant (déconseillé)
#   SKIP_DEPS=1      ne pas réinstaller les dépendances (si requirements.txt n'a pas changé)
#   PYTHON_MIN_MINOR=10   version minimale de Python 3 exigée (défaut : 10)
#
# ATTENTION : le code est aligné sur GitHub par une avance rapide (fast-forward only). Le serveur ne doit jamais être
# modifié à la main : si des fichiers suivis par git y ont été changés, l'avance rapide échoue et le script s'arrête
# plutôt que d'écraser quoi que ce soit. Le .env, media/ et les logs ne sont pas touchés.
set -euo pipefail

# Tout le script est lu avant d'être exécuté : le fast-forward peut remplacer deploy.sh sans perturber l'exécution en cours.
main() {
  cd "$(dirname "$0")"
  BRANCH="${BRANCH:-main}"
  PYTHON_MIN_MINOR="${PYTHON_MIN_MINOR:-10}"

  if [ -z "${PYTHON:-}" ]; then
    local app_dir detected
    app_dir="$(basename "$PWD")"
    detected=$(ls "$HOME/virtualenv/repositories/$app_dir"/*/bin/python 2>/dev/null | sort -V | tail -1 || true)
    if [ -n "$detected" ]; then
      PYTHON="$detected"
      echo "==> virtualenv détecté automatiquement : $PYTHON"
    else
      PYTHON="python"
      echo "==> ATTENTION : aucun virtualenv détecté sous ~/virtualenv/repositories/$app_dir/*/bin/python, repli sur \"python\" (PATH)."
    fi
  fi

  local pyver pymajor pyminor
  pyver=$("$PYTHON" -c 'import sys; print("%d.%d" % sys.version_info[:2])')
  pymajor=${pyver%%.*}
  pyminor=${pyver##*.}
  if [ "$pymajor" -lt 3 ] || { [ "$pymajor" -eq 3 ] && [ "$pyminor" -lt "$PYTHON_MIN_MINOR" ]; }; then
    echo "ERREUR : $PYTHON est en version $pyver, mais Python >= 3.$PYTHON_MIN_MINOR est requis (voir requirements.txt)." >&2
    echo "Indiquez le bon interpréteur : PYTHON=/chemin/vers/virtualenv/bin/python ./deploy.sh" >&2
    exit 1
  fi
  echo "==> interpréteur utilisé : $PYTHON ($pyver)"

  if [ -z "${SKIP_BACKUP:-}" ]; then
    echo "==> sauvegarde de la base et des médias"
    bash scripts/backup_db.sh
    bash scripts/backup_media.sh
  fi

  echo "==> code : git fetch origin $BRANCH, puis avance rapide (fast-forward only)"
  local modified
  modified=$(git status --porcelain --untracked-files=no)
  if [ -n "$modified" ]; then
    echo "ERREUR : fichiers suivis par git modifiés sur le serveur, arrêt (ne jamais modifier le code directement sur le serveur) :" >&2
    echo "$modified" >&2
    exit 1
  fi
  git fetch origin "$BRANCH"
  git merge --ff-only "origin/$BRANCH"
  echo "Version déployée : $(git log --oneline -1)"

  if [ -z "${SKIP_DEPS:-}" ]; then
    echo "==> dépendances"
    $PYTHON -m pip install -r requirements.txt
  else
    echo "==> dépendances : ignoré (SKIP_DEPS=1)"
  fi

  echo "==> migrations (plan, puis application)"
  $PYTHON manage.py migrate --plan
  $PYTHON manage.py migrate

  echo "==> collectstatic"
  $PYTHON manage.py collectstatic --noinput

  echo "==> generate_thumbnails"
  $PYTHON manage.py generate_thumbnails

  echo "==> cache des pages : invalidation (les gabarits ont pu changer)"
  $PYTHON manage.py shell -c "from site_web.content_cache import bump; bump()"

  echo "==> check --deploy"
  $PYTHON manage.py check --deploy

  if [ "$#" -gt 0 ]; then
    echo "==> grant_backoffice_access $*"
    $PYTHON manage.py grant_backoffice_access "$@"
  fi

  echo "Terminé. Redémarrez l'application (cPanel > Setup Python App > Restart), puis suivez les vérifications de docs/DEPLOIEMENT_PROD.md (section 5)."
}

main "$@"
exit
