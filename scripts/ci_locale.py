#!/usr/bin/env python
"""Contrôle local, à la place d'une CI hébergée : tout doit être vert avant une fusion dans main ou un push.

    .venv/bin/python scripts/ci_locale.py            contrôle complet
    .venv/bin/python scripts/ci_locale.py --rapide   sans les tests (crochet pre-commit)
    .venv/bin/python scripts/ci_locale.py --paquets  en plus, cherche les failles connues des paquets (réseau)

Toutes les étapes tournent, même après un échec ; le code de sortie est non nul au moindre échec.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
APPS = ['users', 'articles', 'site_web', 'events', 'gallery', 'intervenants', 'courses', 'zabantu']
APPS_AVEC_MODELES = [app for app in APPS if app != 'zabantu']

FICHIERS_INTERDITS = re.compile(r'(^|/)\.env$|\.(sqlite3|db|dump|pem|key|p12)$|(^|/)id_(rsa|ed25519)$')
MOTIFS_SECRETS = re.compile(
    r'-----BEGIN [A-Z ]*PRIVATE KEY-----|\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{36}\b|\bxox[baprs]-[A-Za-z0-9-]{10,}')
# Alertes examinées et sans effet ici, à retirer dès qu'un correctif existe.
FAILLES_ACCEPTEES = {
    'CVE-2026-137940': 'Pillow : ImageMath sur un TIFF piégé ; ImageMath est inutilisé et les TIFF sont refusés',
}


def lancer(*commande, **env):
    """(réussite, sortie) d'une commande lancée à la racine du projet."""
    resultat = subprocess.run(commande, cwd=RACINE, env={**os.environ, **env}, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return resultat.returncode == 0, resultat.stdout


def manage(*arguments, **env):
    return lancer(sys.executable, 'manage.py', *arguments, **env)


def secrets():
    ok, sortie = lancer('git', 'ls-files', '-z')
    if not ok:
        return False, sortie
    problemes = []
    for nom in filter(None, sortie.split('\0')):
        if FICHIERS_INTERDITS.search(nom):
            problemes.append(f'{nom} : ce fichier ne doit pas être suivi par Git')
            continue
        chemin = RACINE / nom
        if chemin.is_file() and MOTIFS_SECRETS.search(chemin.read_bytes().decode('utf-8', 'ignore')):
            problemes.append(f'{nom} : contient un motif de clé ou de jeton')
    return not problemes, '\n'.join(problemes)


def lint():
    return lancer(sys.executable, '-m', 'ruff', 'check', '.')


def configuration():
    return manage('check', DJANGO_SETTINGS_MODULE='zabantu.settings_test')


def migrations():
    # Nos apps seulement : django_summernote réclame sinon une migration qui ne nous appartient pas
    return manage('makemigrations', '--check', '--dry-run', *APPS_AVEC_MODELES,
                  DJANGO_SETTINGS_MODULE='zabantu.settings_test')


def tests():
    """Une app par processus : chaque processus a sa base en mémoire et ses dossiers de fichiers."""
    with tempfile.TemporaryDirectory() as dossier:
        def une_app(app):
            media, prive = Path(dossier, app, 'media'), Path(dossier, app, 'prive')
            media.mkdir(parents=True)
            prive.mkdir()
            return manage('test', app, MEDIA_ROOT=str(media), PRIVATE_MEDIA_ROOT=str(prive),
                          DJANGO_SETTINGS_MODULE='zabantu.settings_test')

        with ThreadPoolExecutor(max_workers=max(2, min(len(APPS), (os.cpu_count() or 4) - 1))) as groupe:
            resultats = dict(zip(APPS, groupe.map(une_app, APPS)))
    total = sum(int(n) for _, sortie in resultats.values() for n in re.findall(r'^Ran (\d+) tests? in', sortie, re.M))
    echecs = [f'--- {app}\n{sortie}' for app, (ok, sortie) in resultats.items() if not ok]
    if not total:
        return False, "Aucun test n'a tourné.\n" + '\n'.join(echecs)
    return not echecs, '\n'.join(echecs) or f'{total} tests'


def paquets():
    """Failles connues des versions installées en production (requirements.txt)."""
    lignes = (RACINE / 'requirements.txt').read_text()
    lignes = re.sub(r'^Django[<>].*$', f"Django=={version('Django')}", lignes, flags=re.M)   # pip-audit veut des versions exactes
    ignorees = [morceau for faille in FAILLES_ACCEPTEES for morceau in ('--ignore-vuln', faille)]
    with tempfile.NamedTemporaryFile('w', suffix='.txt') as fichier:
        fichier.write(lignes)
        fichier.flush()
        return lancer(sys.executable, '-m', 'pip_audit', '-r', fichier.name, '--no-deps', '--disable-pip', *ignorees)


def main():
    options = argparse.ArgumentParser(description='Contrôle local du projet.')
    options.add_argument('--rapide', action='store_true', help='sans les tests')
    options.add_argument('--paquets', action='store_true', help='cherche aussi les failles connues des paquets (réseau)')
    choix = options.parse_args()

    etapes = [('Secrets', secrets), ('Lint (ruff)', lint), ('Configuration Django', configuration),
              ('Migrations à jour', migrations)]
    if not choix.rapide:
        etapes.append(('Tests', tests))
    if choix.paquets:
        etapes.append(('Failles des paquets', paquets))

    bilan = []
    for nom, etape in etapes:
        debut = time.monotonic()
        ok, sortie = etape()
        bilan.append((nom, ok, time.monotonic() - debut, sortie if ok and nom == 'Tests' else ''))
        if not ok:
            print(f'\n===== {nom} : ÉCHEC =====\n{sortie.strip()}\n')

    print('\nBilan')
    for nom, ok, duree, detail in bilan:
        print(f"  {'OK   ' if ok else 'ÉCHEC'}  {nom} ({duree:.1f} s){' : ' + detail if detail else ''}")
    if choix.rapide:
        print('  (tests non lancés : --rapide)')
    _, crochets = lancer('git', 'config', 'core.hooksPath')
    if crochets.strip() != '.githooks':
        print('  ATTENTION : crochets Git inactifs sur ce poste. Lancer : git config core.hooksPath .githooks')
    echecs = [nom for nom, ok, *_ in bilan if not ok]
    print('Tout est vert.' if not echecs else 'À corriger : ' + ', '.join(echecs))
    return 1 if echecs else 0


if __name__ == '__main__':
    sys.exit(main())
