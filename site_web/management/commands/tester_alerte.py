from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from zabantu.logs import WeeklyFileHandler, send_alert


class Command(BaseCommand):
    help = "Écrit une ligne dans le journal et envoie une alerte de test (après un déploiement, ou si aucune alerte n'arrive)."

    def handle(self, *args, **options):
        import logging
        handler = WeeklyFileHandler(settings.LOG_DIR)
        handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s', '%d/%m/%Y %H:%M:%S'))
        handler.handle(logging.makeLogRecord({'levelname': 'TEST', 'msg': 'Journal de test (tester_alerte)'}))
        if not handler.path().exists():
            raise CommandError(f'Journal impossible à écrire dans {settings.LOG_DIR}')
        self.stdout.write(f'Journal écrit : {handler.path()}')
        if not settings.ALERT_EMAILS:
            raise CommandError("Aucune adresse d'alerte : renseigner ALERT_EMAILS dans le .env")
        try:
            sent = send_alert('Alerte de test', "Les alertes d'erreur du site fonctionnent. Aucune action n'est nécessaire.")
        except Exception as exc:
            raise CommandError(f"L'e-mail d'alerte n'est pas parti : {exc}") from exc
        if not sent:
            raise CommandError("Le serveur d'e-mail n'a pas accepté l'alerte")
        self.stdout.write(self.style.SUCCESS(f"Alerte envoyée à {', '.join(settings.ALERT_EMAILS)}"))
