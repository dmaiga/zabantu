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


def palette():
    return dict(re.findall(r'--zabantu-([\w-]+): ([^;]+);', css('site_web/css/couleurs.css')))


def contrast(first, second):
    """Rapport de contraste WCAG entre deux couleurs hexadécimales."""
    def luminance(color):
        color = color.lstrip('#')
        color = ''.join(c * 2 for c in color) if len(color) == 3 else color
        parts = [int(color[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        parts = [v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4 for v in parts]
        return .2126 * parts[0] + .7152 * parts[1] + .0722 * parts[2]
    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + .05) / (dark + .05)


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

    def test_colors_are_only_written_in_the_palette(self):
        common = palette()
        for name in tracked('*.css'):
            if name.endswith('/couleurs.css'):
                continue
            text = re.sub(r"url\('data:.*?'\)", '', (BASE / name).read_text(encoding='utf-8'))
            self.assertEqual(re.findall(r'#[0-9a-fA-F]{3,8}\b(?=[^{}]*\})', text), [], f'{name} : utiliser couleurs.css')
            used, local = set(re.findall(r'var\(--zabantu-([\w-]+)\)', text)), set(re.findall(r'--zabantu-([\w-]+)\s*:', text))
            self.assertEqual(used - set(common) - local, set(), f'{name} : variable inconnue')

    def test_the_three_layouts_share_the_theme(self):
        for name in ('site_web/templates/base_public.html', 'users/templates/base.html',
                     'courses/templates/courses/space/base.html'):
            html = (BASE / name).read_text(encoding='utf-8')
            order = [html.index(sheet) for sheet in ('bootstrap.min.css', 'css/couleurs.css', 'css/theme.css')]
            self.assertEqual(order, sorted(order), name)

    def test_text_is_readable(self):
        colors = palette()
        pairs = [('blanc', 'action'), ('blanc', 'action-survol'), ('blanc', 'dark'), ('blanc', 'erreur'), ('blanc', 'erreur-survol'),
                 ('succes', 'succes-fond'), ('attention', 'attention-fond'), ('erreur', 'erreur-fond'),
                 ('texte-sur-sombre', 'dark'), ('texte-sur-secondary', 'secondary'), ('texte', 'fond-doux')]
        pairs += [(text, ground) for text in ('dark', 'texte', 'texte-secondaire', 'action', 'secondary-fonce')
                  for ground in ('blanc', 'fond-page', 'fond-bloc')]
        for text, ground in pairs:
            self.assertGreaterEqual(contrast(colors[text], colors[ground]), 4.5, f'{text} sur {ground}')
