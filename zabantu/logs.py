"""Journaux d'erreurs : un fichier par semaine sur le serveur et une alerte par e-mail (voir LOGGING dans settings.py).

Ni le fichier ni l'alerte ne reprennent le contenu des formulaires, les cookies, les en-têtes ou les réglages : seulement
la date, l'adresse de la page, le message et la trace. Une adresse e-mail peut y figurer quand l'erreur porte sur elle.
"""
import hashlib
import logging
import os
import time
from datetime import datetime
from pathlib import Path

DAY = 86400


class WeeklyFileHandler(logging.Handler):
    """Écrit dans `zabantu-2026-S52.log`, rouvert à chaque ligne.

    L'hébergeur fait tourner plusieurs processus (site et cron) : la rotation classique de Python renomme le fichier sous
    les pieds des autres. Ici chacun ajoute à la fin du fichier de la semaine. Le poids est plafonné et les anciens
    fichiers supprimés : une erreur en boucle ne peut pas remplir le disque."""

    def __init__(self, directory, max_mb=5, keep_days=90):
        super().__init__()
        self.directory = Path(directory)
        self.max_bytes = max_mb * 1024 * 1024
        self.keep_days = keep_days

    def path(self):
        return self.directory / f'zabantu-{datetime.now():%G-S%V}.log'

    def emit(self, record):
        try:
            path = self.path()
            if not path.exists():
                self.directory.mkdir(parents=True, exist_ok=True)
                self._delete_old()
            elif path.stat().st_size >= self.max_bytes:
                return
            descriptor = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            with os.fdopen(descriptor, 'a', encoding='utf-8') as handle:
                handle.write(self.format(record) + '\n')
        except Exception:
            self.handleError(record)   # un journal inaccessible ne doit jamais casser une page

    def _delete_old(self):
        limit = time.time() - self.keep_days * DAY
        for old in self.directory.glob('zabantu-*-S*.log'):
            if old.stat().st_mtime < limit:
                old.unlink(missing_ok=True)


def send_alert(subject, body):
    """Envoie une alerte à settings.ALERT_EMAILS ; renvoie False si aucune adresse n'est réglée."""
    from django.conf import settings
    from django.core.mail import EmailMessage, get_connection
    if not settings.ALERT_EMAILS:
        return False
    subject = ' '.join(f'[Zabantu] {subject}'.split())[:150]
    connection = get_connection(timeout=10)   # une page en erreur n'attend pas un serveur d'e-mail muet
    return bool(EmailMessage(subject, body, settings.DEFAULT_FROM_EMAIL, settings.ALERT_EMAILS, connection=connection).send())


class AlertHandler(logging.Handler):
    """Alerte par e-mail, limitée : la même erreur une fois par heure, et `per_hour` alertes en tout par heure."""

    def __init__(self, per_hour=10):
        super().__init__(level=logging.ERROR)
        self.per_hour = per_hour
        self.seen = {}   # repli si le cache partagé est indisponible

    def emit(self, record):
        try:
            if self.allowed(record):
                send_alert(self.subject(record), self.format(record) + "\n\nLa même erreur n'est signalée qu'une fois par "
                           "heure. Le détail de chaque occurrence est dans le journal du serveur (var/log).")
        except Exception:
            self.handleError(record)

    @staticmethod
    def subject(record):
        cause = record.exc_info[0].__name__ if record.exc_info and record.exc_info[0] else 'Erreur'
        return f'{cause} : {record.getMessage()}'

    @staticmethod
    def signature(record):
        """Même erreur = même exception au même endroit du code, quelle que soit la page ou le destinataire."""
        parts = [record.name, str(record.msg)]
        if record.exc_info and record.exc_info[0]:
            trace = record.exc_info[2]
            while trace and trace.tb_next:
                trace = trace.tb_next
            parts += [record.exc_info[0].__name__]
            if trace:
                parts += [trace.tb_frame.f_code.co_filename, str(trace.tb_lineno)]
        return hashlib.sha256('|'.join(parts).encode()).hexdigest()

    def allowed(self, record):
        signature, hour = self.signature(record), int(time.time() // 3600)
        try:
            from django.core.cache import caches
            cache = caches['antispam']   # partagé entre les processus
            if not cache.add(f'alerte-{signature}', 1, 3600):
                return False
            total = f'alertes-{hour}'
            cache.add(total, 0, 3600)
            return cache.incr(total) <= self.per_hour
        except Exception:
            if self.seen.get(signature) == hour or sum(h == hour for h in self.seen.values()) >= self.per_hour:
                return False
            self.seen[signature] = hour
            return True


class Formatter(logging.Formatter):
    """Date, niveau, origine, message, puis la page demandée (sans ses paramètres) et la trace."""

    def __init__(self):
        super().__init__('%(asctime)s %(levelname)s %(name)s : %(message)s%(page)s', '%d/%m/%Y %H:%M:%S')

    def format(self, record):
        request = getattr(record, 'request', None)
        method, path = getattr(request, 'method', None), getattr(request, 'path', None)
        record.page = f' [{method} {path}]' if method and path else ''
        return super().format(record)
