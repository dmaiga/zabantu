import os
from django.core.files.base import ContentFile
from zabantu.validators import validate_image, validate_pdf
from django.utils.html import escape
from django.utils.html import linebreaks
from django.db import models
from django.utils.translation import gettext_lazy as _
from ckeditor.fields import RichTextField
import uuid
from django.utils import timezone
from django.db import models
from django.utils import timezone
from django.conf import settings
from django.utils.translation import gettext_lazy as _
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth import get_user_model
User = get_user_model()
from zabantu import settings
from django.core.validators import RegexValidator
from django.utils.translation import gettext_lazy as _
from django.template.loader import render_to_string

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
        from .mailing import send_campaign
        return send_campaign(self)

    class Meta:
        verbose_name = _("campagne d'info-lettre")
        verbose_name_plural = _("campagnes d'info-lettre")
        ordering = ['-created_at']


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
                             

class ContactMessage(models.Model):
    class Status(models.TextChoices):
        NEW = 'new', 'Nouveau'
        READ = 'read', 'Lu'
        REPLIED = 'replied', 'Répondu'
        ARCHIVED = 'archived', 'Archivé'

    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.NEW
    )
    name = models.CharField("Nom", max_length=255)
    last_name = models.CharField("Prénom", max_length=255)
    phone = models.CharField(
        "Téléphone",
        max_length=20,
        blank=True,
        help_text="Format : +223 XX XXX XXX ou 00223XXXXXXXX"
    )
    email = models.EmailField("Email")
    subject = models.CharField("Sujet", max_length=255)
    message = models.TextField("Message")
    created_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField("Lu", default=False)
    replied = models.BooleanField("Répondu", default=False)
    replied_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Répondu par",
        related_name="replied_messages"
    )
    replied_at = models.DateTimeField("Date de réponse", null=True, blank=True)
    # Ajoutez ces champs si vous voulez suivre l'IP et le user agent
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    # Langue du site au moment de l'envoi : la réponse par e-mail est mise en page dans cette langue
    language = models.CharField("Langue", max_length=5, choices=settings.LANGUAGES, default='fr', editable=False)
    
    class Meta:
        ordering = ['-created_at']
        verbose_name = "Message de contact"
        verbose_name_plural = "Messages de contact"
        indexes = [  # compteur des non lus, affiché sur chaque page du backoffice
            models.Index(fields=['-created_at'], condition=models.Q(is_read=False), name='contact_unread_idx'),
        ]
    
    def __str__(self):
        return f"{self.name} - {self.subject}"
    # models.py
    def add_response(self, user, response_content):
        response = MessageResponse.objects.create(
            contact_message=self,
            responded_by=user,
            response_content=response_content
        )
        self.status = self.Status.REPLIED
        self.replied = True
        self.save()
        return response
    
    @property
    def full_name(self):
        return f"{self.name} {self.last_name}"
    

class MessageResponse(models.Model):
    contact_message = models.ForeignKey(
        ContactMessage, 
        on_delete=models.CASCADE, 
        related_name="responses"
    )
    responded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        verbose_name="Répondu par"
    )
    response_content = models.TextField("Contenu de la réponse")
    email_sent = models.BooleanField("Email envoyé", default=False)
    sent_at = models.DateTimeField("Envoyé le", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
        verbose_name = "Réponse"
        verbose_name_plural = "Réponses"

    def __str__(self):
        return f"Réponse à {self.contact_message} par {self.responded_by}"

class MembershipApplication(models.Model):
    """Demande d'adhésion en ligne au groupe de recherche Zabantu."""

    class Status(models.TextChoices):
        PENDING = 'pending', 'En attente'
        APPROVED = 'approved', 'Validée'
        REJECTED = 'rejected', 'Refusée'
        REVOKED = 'revoked', 'Révoquée'

    class AcademicStatus(models.TextChoices):
        BACHELOR = 'licence', _('Étudiant(e) en licence')
        MASTER = 'master', _('Étudiant(e) en master')
        PHD = 'doctorant', _('Doctorant(e)')
        TEACHER_RESEARCHER = 'enseignant_chercheur', _('Enseignant(e)-chercheur(e)')
        RESEARCHER = 'chercheur', _('Chercheur(e)')
        PROFESSIONAL = 'professionnel', _('Professionnel(le)')
        OTHER = 'autre', _('Autre')

    class HowHeard(models.TextChoices):
        COLLEAGUE = 'collegue', _('Un(e) collègue ou un(e) ami(e)')
        SOCIAL = 'reseaux_sociaux', _('Les réseaux sociaux')
        WEBSITE = 'site_web', _('Le site web de Zabantu')
        EVENT = 'evenement', _('Un événement ou un séminaire (Gɛlɛkan)')
        PUBLICATION = 'publication', _('Une publication de Zabantu')
        NEWSLETTER = 'newsletter', _('La newsletter')
        OTHER = 'autre', _('Autre')

    # 1. Informations personnelles
    full_name = models.CharField(_("Nom et prénom(s)"), max_length=255)
    email = models.EmailField(_("Adresse e-mail"))
    phone = models.CharField(_("Téléphone (WhatsApp, si disponible)"), max_length=30, blank=True)
    city_country = models.CharField(_("Ville et pays de résidence"), max_length=255)
    city = models.CharField(_("Ville de résidence"), max_length=120, blank=True)
    country = models.CharField(_("Pays de résidence"), max_length=120, blank=True)

    # 2. Profil académique ou professionnel
    academic_status = models.CharField(_("Statut"), max_length=30, choices=AcademicStatus.choices)
    institution = models.CharField(_("Institution d'affiliation"), max_length=255)

    # 3. Centres d'intérêt scientifiques
    research_interests = models.TextField(_("Principaux centres de recherche"))

    # 4. Adhésion au groupe
    how_heard_choices = models.JSONField(_("Comment avez-vous entendu parler de Zabantu ?"), default=list)
    how_heard = models.TextField(_("Autre (précisez)"), blank=True)
    contribution = models.TextField(_("Contribution aux activités de Zabantu"))
    career_benefit = models.TextField(_("Apport de l'adhésion pour votre carrière"))

    # Profil public (facultatif) : recopié sur le compte membre à la validation
    profile_picture = models.ImageField(_("Photo de profil"), upload_to='membership/photos/', blank=True, validators=[validate_image])
    bio = models.TextField(_("Courte biographie"), blank=True)
    social_linkedin = models.URLField(_("LinkedIn"), blank=True)
    social_facebook = models.URLField(_("Facebook"), blank=True)
    social_twitter = models.URLField(_("Twitter / X"), blank=True)
    social_instagram = models.URLField(_("Instagram"), blank=True)
    scholar_link = models.URLField(_("Google Scholar"), blank=True)
    personal_website = models.URLField(_("Site web personnel"), blank=True)

    # 5. Consentement
    consent = models.BooleanField(_("Consentement au traitement de la demande"), default=False)
    # Langue du formulaire rempli : les e-mails envoyés au candidat sont dans cette langue
    language = models.CharField(_("Langue"), max_length=5, choices=settings.LANGUAGES, default='fr', editable=False)

    # Suivi back-office
    status = models.CharField("Statut de la demande", max_length=10, choices=Status.choices,
                              default=Status.PENDING, db_index=True)
    created_at = models.DateTimeField("Reçue le", auto_now_add=True)
    reviewed_at = models.DateTimeField("Traitée le", null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='reviewed_applications', verbose_name="Traitée par",
    )
    revoked_at = models.DateTimeField("Révoquée le", null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='revoked_applications', verbose_name="Révoquée par",
    )
    revocation_reason = models.TextField("Motif de révocation", blank=True)
    internal_notes = models.TextField("Notes internes", blank=True)
    # Compte membre créé (ou retrouvé) à la validation
    member = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='membership_application', verbose_name="Compte membre",
    )

    class Meta:
        ordering = ['-created_at']
        verbose_name = "Demande d'adhésion"
        verbose_name_plural = "Demandes d'adhésion"

    def __str__(self):
        return f"{self.full_name} ({self.get_status_display()})"

    def _split_name(self):
        """« Nom et prénom(s) » : premier mot = nom, le reste = prénom(s)."""
        parts = self.full_name.split()
        return (parts[0], ' '.join(parts[1:])) if parts else ('', '')

    def how_heard_display(self):
        labels = dict(self.HowHeard.choices)
        items = [labels.get(c, c) for c in (self.how_heard_choices or [])]
        if self.how_heard:
            items.append(f"Précision : {self.how_heard}")
        return items

    def _activate_member(self, public):
        """Crée le compte membre (rôle « membre », sans mot de passe) ou réactive l'existant,
        et reporte le profil public renseigné dans la demande (sans écraser l'existant).

        `public` : afficher le membre sur le site. Un membre déjà actif et affiché le reste."""
        UserModel = get_user_model()
        email = self.email.lower().strip()
        member = self.member or UserModel.objects.filter(email__iexact=email).first()
        if member is None:
            nom, prenom = self._split_name()
            member = UserModel(username=email, email=email, nom=nom, prenom=prenom, role='membre')
            member.set_unusable_password()

        def fill(field, value):
            if value and not getattr(member, field):
                setattr(member, field, value)

        fill('department', self.institution)
        fill('job_title', self.get_academic_status_display())
        fill('phone_number', self.phone)
        # La biographie est affichée avec |safe sur le site public : on échappe le texte saisi.
        fill('bio', linebreaks(escape(self.bio)) if self.bio else '')
        for field in ('social_linkedin', 'social_facebook', 'social_twitter', 'social_instagram',
                      'scholar_link', 'personal_website'):
            fill(field, getattr(self, field))
        if self.profile_picture and not member.profile_picture:
            self.profile_picture.open('rb')
            try:
                member.profile_picture.save(
                    os.path.basename(self.profile_picture.name), ContentFile(self.profile_picture.read()),
                    save=False)
            finally:
                self.profile_picture.close()

        was_active_member = member.pk and member.is_active and member.role != 'participant'
        member.is_public = public or bool(was_active_member and member.is_public)
        if member.role == 'participant':   # participant des formations : devient membre et garde son espace
            member.role = 'membre'
        member.is_active = True
        member.save()
        self.member = member

    def _deactivate_member(self):
        """Retire le membre de la liste publique ; un admin/modérateur n'est jamais désactivé.
        Un membre venu des formations redevient participant : il garde son compte, son espace et ses cours."""
        if self.member and self.member.role == 'membre':
            if hasattr(self.member, 'participant_profile'):
                self.member.role = 'participant'
            else:
                self.member.is_active = False
            self.member.is_public = False   # une nouvelle validation redemande la décision d'affichage
            self.member.save()

    def _record_decision(self, previous_status, user, comment=''):
        MembershipDecision.objects.create(
            application=self,
            previous_status=previous_status,
            new_status=self.status,
            decided_by=user,
            comment=(comment or '').strip(),
        )

    def approve(self, user, comment='', public=False):
        """Valide l'adhésion ; le membre n'apparaît sur le site que si `public` est demandé."""
        previous_status = self.status
        self.status = self.Status.APPROVED
        self.reviewed_at = timezone.now()
        self.reviewed_by = user
        self.revoked_at = None
        self.revoked_by = None
        self.revocation_reason = ''
        self._activate_member(public)
        self.save()
        self._record_decision(previous_status, user, comment)

    def reject(self, user, comment=''):
        previous_status = self.status
        if previous_status == self.Status.APPROVED:
            self._deactivate_member()
        self.status = self.Status.REJECTED
        self.reviewed_at = timezone.now()
        self.reviewed_by = user
        self.revoked_at = None
        self.revoked_by = None
        self.revocation_reason = ''
        self.save()
        self._record_decision(previous_status, user, comment)

    def revoke(self, user, reason=''):
        """Seule une adhésion validée peut être révoquée."""
        if self.status != self.Status.APPROVED:
            raise ValueError("Seule une adhésion validée peut être révoquée.")
        previous_status = self.status
        self.status = self.Status.REVOKED
        self.revoked_at = timezone.now()
        self.revoked_by = user
        self.revocation_reason = reason
        self._deactivate_member()
        self.save()
        self._record_decision(previous_status, user, reason)

    def reset_to_pending(self, user=None, comment=''):
        previous_status = self.status
        self.status = self.Status.PENDING
        self.reviewed_at = self.reviewed_by = None
        self.revoked_at = self.revoked_by = None
        self.revocation_reason = ''
        self._deactivate_member()
        self.save()
        self._record_decision(previous_status, user, comment)


class MembershipDecision(models.Model):
    """Journal immuable des changements de statut d'une demande d'adhésion."""

    application = models.ForeignKey(
        MembershipApplication, on_delete=models.CASCADE, related_name='decisions', verbose_name="Demande",
    )
    previous_status = models.CharField(
        "Ancien statut", max_length=10, choices=MembershipApplication.Status.choices,
    )
    new_status = models.CharField(
        "Nouveau statut", max_length=10, choices=MembershipApplication.Status.choices,
    )
    comment = models.TextField("Commentaire", blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='membership_decisions', verbose_name="Décision par",
    )
    created_at = models.DateTimeField("Décision le", auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-pk']
        verbose_name = "décision d'adhésion"
        verbose_name_plural = "décisions d'adhésion"

    def __str__(self):
        return f"{self.application} : {self.get_previous_status_display()} → {self.get_new_status_display()}"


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


class BlockedSender(models.Model):
    """Adresse e-mail à qui l'envoi des formulaires publics (contact, adhésion, info-lettre) est refusé."""
    email = models.EmailField("Adresse e-mail", unique=True)
    blocked_at = models.DateTimeField("Bloquée le", auto_now_add=True)
    blocked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='blocked_senders', verbose_name="Bloquée par")

    class Meta:
        verbose_name = "Expéditeur bloqué"
        verbose_name_plural = "Expéditeurs bloqués"
        ordering = ['-blocked_at']

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.email

    @classmethod
    def is_blocked(cls, email):
        email = (email or '').strip().lower()
        return bool(email) and cls.objects.filter(email=email).exists()


class DonationNumber(models.Model):
    """Numéro affiché sur la page de don (/soutenir/), en attendant un paiement en ligne."""
    number = models.CharField(
        "Numéro", max_length=30,
        validators=[RegexValidator(r'^\+?[\d ]{8,}$', "Chiffres et espaces uniquement, avec l'indicatif (ex. +223 77 94 14 70).")],
        help_text="Avec l'indicatif, tel qu'il doit s'afficher : +223 77 94 14 70")
    operator = models.CharField("Opérateur", max_length=50, default='Orange Money',
                                help_text="Ex. Orange Money, Moov Money")
    is_active = models.BooleanField("Affiché sur le site", default=True)
    order = models.PositiveIntegerField("Ordre d'affichage", default=0)

    class Meta:
        verbose_name = "Numéro de don"
        verbose_name_plural = "Numéros de don"
        ordering = ['order', 'pk']

    def __str__(self):
        return f"{self.number} ({self.operator})"

    @property
    def tel(self):
        """Forme utilisée dans les liens tel: (sans espaces)."""
        return self.number.replace(' ', '')
