"""Le CSS vit dans des fichiers et les couleurs dans site_web/css/couleurs.css (voir CONVENTIONS.md)."""
import re
import subprocess
from pathlib import Path

from django.contrib.staticfiles import finders
from django.test import SimpleTestCase

BASE = Path(__file__).resolve().parent.parent
# Page d'erreur autonome : elle doit s'afficher même quand les fichiers statiques manquent
SELF_CONTAINED = {'site_web/templates/error_standalone.html'}


def tracked(pattern):
    names = subprocess.run(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard', pattern], cwd=BASE,
                           capture_output=True, text=True, check=True).stdout.split('\0')
    return [name for name in names if name and (BASE / name).is_file()]


def css(name):
    return Path(finders.find(name)).read_text(encoding='utf-8')


class StylesheetTests(SimpleTestCase):
    def test_no_style_block_in_templates(self):
        # Les e-mails gardent leurs styles : les messageries ignorent les feuilles de style
        found = [name for name in tracked('*.html') if '/emails/' not in name and 'email' not in Path(name).name
                 and name not in SELF_CONTAINED and '<style' in (BASE / name).read_text(encoding='utf-8')]
        self.assertEqual(found, [], 'Mettre ce CSS dans <app>/static/<app>/css/')

    def test_every_linked_stylesheet_exists(self):
        for name in tracked('*.html'):
            for sheet in re.findall(r"{% static '([^']+\.css)' %}", (BASE / name).read_text(encoding='utf-8')):
                self.assertIsNotNone(finders.find(sheet), f'{name} : {sheet}')

    def test_common_colors_are_used_through_their_variable(self):
        common = dict(re.findall(r'(--zabantu-[\w-]+): ([^;]+);', css('site_web/css/couleurs.css')))
        self.assertGreater(len(common), 20)
        for name in tracked('*.css'):
            if name.endswith('/couleurs.css'):
                continue
            text = (BASE / name).read_text(encoding='utf-8')
            text = re.sub(r"url\('data:.*?'\)", '', text)
            hard = {c.lower() for c in re.findall(r'#[0-9a-fA-F]{3,6}\b', text)} & set(common.values())
            self.assertEqual(hard, set(), f'{name} : utiliser les variables de couleurs.css')
            used, local = set(re.findall(r'var\((--zabantu-[\w-]+)\)', text)), set(re.findall(r'(--zabantu-[\w-]+)\s*:', text))
            self.assertEqual(used - set(common) - local, set(), f'{name} : variable inconnue')
