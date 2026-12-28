"""Info-lettre : abonnés, campagnes et annonces de publications."""
import uuid

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils.translation import gettext_lazy as _


class NewsletterSubscriber(models.Model):
    email = models.EmailField(_('email'), unique=True)
    subscribed_at = models.DateTimeField(_('date d\'inscription'), auto_now_add=True)
    is_active = models.BooleanField(_('actif'), default=True)
    token = models.UUIDField(_('token de désinscription'), default=uuid.uuid4, editable=False, unique=True)
    # Langue de la page d'inscription : les annonces sont envoyées dans cette langue
    language = models.CharField('langue', max_length=5, choices=settings.LANGUAGES, default='fr')

    def __str__(self):
        return self.email

    class Meta:
        verbose_name = _("abonné à l'info-lettre")
        verbose_name_plural = _("abonnés à l'info-lettre")


class NewsletterCampaign(models.Model):
    STATUS_CHOICES = (
        ('draft', 'Brouillon'),
        ('sending', 'En cours d\'envoi'),
        ('sent', 'Envoyé'),
        ('partial', 'Partiellement envoyé'),
        ('failed', 'Échec d\'envoi'),       
        ('cancelled', 'Annulé'),
    )
    
    title = models.CharField(_('titre'), max_length=200)
    subject = models.CharField(_('sujet'), max_length=200)
    content = models.TextField(_('contenu'))
    status = models.CharField(_('statut'), max_length=20, choices=STATUS_CHOICES, default='draft')
    sent_at = models.DateTimeField(_('envoyé le'), null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name=_('créé par'))
    created_at = models.DateTimeField(_('créé le'), auto_now_add=True)
    updated_at = models.DateTimeField(_('mis à jour le'), auto_now=True)
    
    # Pour lier à un contenu spécifique (article, événement, etc.)
    content_type = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True)
    object_id = models.PositiveIntegerField(null=True, blank=True)
    content_object = GenericForeignKey('content_type', 'object_id')
    
    class Meta:
        verbose_name = _("campagne d'info-lettre")
        verbose_name_plural = _("campagnes d'info-lettre")
        ordering = ['-created_at']
    
    def __str__(self):
        return self.title
    
    def get_recipients_count(self):
        return self.recipients.count()
    
    def send(self):
        """Envoie la campagne aux destinataires encore abonnés ; renvoie (envoyés, échecs)."""
        from ..mailing import send_campaign
        return send_campaign(self)


class NewsletterLog(models.Model):
    campaign = models.ForeignKey(NewsletterCampaign, on_delete=models.CASCADE, verbose_name=_('campagne'))
    subscriber = models.ForeignKey(NewsletterSubscriber, on_delete=models.CASCADE, verbose_name=_('abonné'))
    sent_at = models.DateTimeField(_('envoyé le'), auto_now_add=True)
    opened_at = models.DateTimeField(_('ouvert le'), null=True, blank=True)
    is_opened = models.BooleanField(_('ouvert'), default=False)
    token = models.UUIDField(_('token de suivi'), default=uuid.uuid4, editable=False, unique=True)
    
    class Meta:
        verbose_name = _("journal d'info-lettre")
        verbose_name_plural = _("journaux d'info-lettre")
        unique_together = ('campaign', 'subscriber')


class NewsletterRecipient(models.Model):
    campaign = models.ForeignKey(NewsletterCampaign, on_delete=models.CASCADE, related_name='recipients')
    subscriber = models.ForeignKey('site_web.NewsletterSubscriber', on_delete=models.CASCADE)
    sent_at = models.DateTimeField(_('envoyé le'), null=True, blank=True)
    opened_at = models.DateTimeField(_('ouvert le'), null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(_('tentatives'), default=0)
    last_error = models.CharField(_('dernière erreur'), max_length=255, blank=True)

    class Meta:
        verbose_name = _("destinataire d'info-lettre")
        verbose_name_plural = _("destinataires d'info-lettre")
        unique_together = ['campaign', 'subscriber']


class PublicationNotice(models.Model):
    """Trace l'annonce d'un contenu aux abonnés : un contenu n'est annoncé qu'une fois."""
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey('content_type', 'object_id')
    sent_count = models.PositiveIntegerField(_('envoyés'), default=0)
    created_at = models.DateTimeField(_('annoncé le'), auto_now_add=True)

    class Meta:
        verbose_name = _('annonce de publication')
        verbose_name_plural = _('annonces de publication')
        unique_together = ('content_type', 'object_id')


class PublicationDelivery(models.Model):
    """Un envoi d'annonce à un abonné : créé à la publication, envoyé ensuite par lots (commande send_pending_emails)."""
    notice = models.ForeignKey(PublicationNotice, on_delete=models.CASCADE, related_name='deliveries')
    subscriber = models.ForeignKey(NewsletterSubscriber, on_delete=models.CASCADE, related_name='deliveries')
    sent_at = models.DateTimeField(_('envoyé le'), null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(_('tentatives'), default=0)
    last_error = models.CharField(_('dernière erreur'), max_length=255, blank=True)

    class Meta:
        verbose_name = _("envoi d'annonce")
        verbose_name_plural = _("envois d'annonces")
        unique_together = ('notice', 'subscriber')
        indexes = [  # envois en attente, lus par le cron toutes les 5 minutes ; les envois faits ne sont pas indexés
            models.Index(fields=['attempts'], condition=models.Q(sent_at__isnull=True), name='delivery_pending_idx'),
        ]
