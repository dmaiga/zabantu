import logging
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

from django.core import mail
from django.core.cache import caches
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, override_settings

from zabantu.logs import AlertHandler, Formatter, WeeklyFileHandler

BASE = Path(__file__).resolve().parent.parent


def record(message='Échec', exc=None, **extra):
    info = None
    if exc:
        try:
            raise exc
        except type(exc) as caught:
            info = (type(caught), caught, caught.__traceback__)
    made = logging.LogRecord('site', logging.ERROR, __file__, 1, message, (), info)
    made.__dict__.update(extra)
    return made


class WeeklyFileTests(SimpleTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name, 'log')

    def handler(self, **options):
        handler = WeeklyFileHandler(self.directory, **options)
        handler.setFormatter(Formatter())
        return handler

    def test_lines_are_appended_by_several_handlers_in_a_private_file(self):
        first, second = self.handler(), self.handler()
        for handler, text in ((first, 'un'), (second, 'deux'), (first, 'trois')):
            handler.handle(record(text))
        content = first.path().read_text()
        self.assertTrue(content.index('un') < content.index('deux') < content.index('trois'))
        self.assertEqual(first.path().stat().st_mode & 0o777, 0o600)

    def test_size_is_capped(self):
        handler = self.handler(max_mb=0.001)
        for _ in range(100):
            handler.handle(record('x' * 100))
        self.assertLess(handler.path().stat().st_size, 1500)

    def test_old_files_are_deleted_and_others_kept(self):
        self.directory.mkdir()
        old, other = self.directory / 'zabantu-2020-S01.log', self.directory / 'notes.txt'
        for path in (old, other):
            path.write_text('x')
            os.utime(path, (time.time() - 200 * 86400,) * 2)
        self.handler().handle(record())
        self.assertFalse(old.exists())
        self.assertTrue(other.exists())

    def test_unwritable_folder_does_not_raise(self):
        with mock.patch.object(logging, 'raiseExceptions', False):
            WeeklyFileHandler('/dev/null/impossible').handle(record())


@override_settings(ALERT_EMAILS=['alerte@example.org'])
class AlertTests(SimpleTestCase):
    def setUp(self):
        caches['antispam'].clear()
        self.addCleanup(caches['antispam'].clear)

    def handler(self, **options):
        handler = AlertHandler(**options)
        handler.setFormatter(Formatter())
        return handler

    def test_same_error_is_sent_once_whatever_the_page_and_the_process(self):
        for path in ('/a', '/b'):
            self.handler().handle(record('Internal Server Error', ValueError(path)))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['alerte@example.org'])
        self.assertIn('ValueError', mail.outbox[0].subject)

    def test_hourly_limit(self):
        handler = self.handler(per_hour=3)
        for i in range(10):
            handler.handle(record(f'Erreur {i}'))
        self.assertEqual(len(mail.outbox), 3)

    def test_still_limited_without_cache(self):
        handler = self.handler(per_hour=2)
        with mock.patch('django.core.cache.caches') as broken:
            broken.__getitem__.side_effect = OSError('disque plein')
            for i in range(5):
                handler.handle(record(f'Erreur {i % 3}'))
        self.assertEqual(len(mail.outbox), 2)

    def test_subject_cannot_inject_headers_and_failure_never_raises(self):
        self.handler().handle(record('ligne\nBcc: x@example.org'))
        self.assertNotIn('\n', mail.outbox[0].subject)
        with mock.patch.object(logging, 'raiseExceptions', False), \
                mock.patch('django.core.mail.EmailMessage.send', side_effect=OSError('SMTP muet')):
            self.handler().handle(record('autre'))

    def test_no_address_no_mail(self):
        with override_settings(ALERT_EMAILS=[]):
            self.handler().handle(record())
        self.assertEqual(mail.outbox, [])


class CommandTests(SimpleTestCase):
    def test_reports_success_and_missing_address(self):
        with tempfile.TemporaryDirectory() as folder, open(os.devnull, 'w') as out, override_settings(LOG_DIR=folder):
            with self.assertRaisesMessage(CommandError, 'ALERT_EMAILS'):
                call_command('tester_alerte', stdout=out)
            with override_settings(ALERT_EMAILS=['alerte@example.org']):
                call_command('tester_alerte', stdout=out)
            self.assertEqual(len(mail.outbox), 1)
            self.assertIn('TEST', next(Path(folder).glob('*.log')).read_text())


class ProductionErrorPageTests(SimpleTestCase):
    """Avec les vrais réglages de production : une page qui plante laisse une trace et une alerte, sans donnée saisie."""

    CODE = '''
import sys, types
import django; django.setup()
from django.core import mail
from django.test import Client
from django.test.utils import override_settings
from django.urls import path
from django.http import Http404
def crash(request): raise ValueError("panne simulee")
def missing(request): raise Http404
sys.modules["urls_essai"] = types.SimpleNamespace(urlpatterns=[path("crash/", crash), path("absent/", missing)])
mail.outbox = []
with override_settings(ROOT_URLCONF="urls_essai", MIDDLEWARE=[], TEMPLATES=[]):
    client = Client(raise_request_exception=False)
    for _ in range(3):
        client.post("/crash/?jeton=PARAMETRE-SECRET", {"password": "MOTDEPASSE-SECRET", "message": "TEXTE-SAISI"},
                    HTTP_HOST="exemple.org", headers={"cookie": "sessionid=COOKIE-SECRET"})
    client.get("/absent/", HTTP_HOST="exemple.org")
print(len(mail.outbox)); print(mail.outbox[0].to); print(mail.outbox[0].subject); print(mail.outbox[0].body)
'''

    def test_crash_is_logged_and_alerted_without_submitted_data(self):
        with tempfile.TemporaryDirectory() as folder:
            environ = {**os.environ, 'DJANGO_SETTINGS_MODULE': 'zabantu.settings', 'DEBUG': 'False',
                       'SECRET_KEY': 'cle-de-test', 'ALLOWED_HOSTS': 'exemple.org', 'SITE_URL': 'https://exemple.org',
                       'EMAIL_BACKEND': 'django.core.mail.backends.locmem.EmailBackend',
                       'STATIC_ROOT': folder, 'MEDIA_ROOT': folder, 'CACHE_DIR': f'{folder}/cache',
                       'LOG_DIR': f'{folder}/log', 'ALERT_EMAILS': 'alerte@example.org',
                       'DB_NAME': 'x', 'DB_USER': 'x', 'DB_PASSWORD': 'x'}
            result = subprocess.run([sys.executable, '-c', self.CODE], capture_output=True, text=True, cwd=BASE,
                                    env=environ, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr[-800:])
            journal = next(Path(folder, 'log').glob('*.log')).read_text()
        self.assertTrue(result.stdout.startswith("1\n['alerte@example.org']\n"), result.stdout[:200])
        self.assertEqual(journal.count('ValueError: panne simulee'), 3)      # toutes les occurrences au journal
        self.assertNotIn('/absent/', journal)
        for text in (result.stdout, journal):
            self.assertIn('[POST /crash/]', text)
            self.assertNotIn('SECRET', text)
            self.assertNotIn('TEXTE-SAISI', text)
