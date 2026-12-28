"""Demandes d'adhésion et historique des décisions."""
import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.db import models
from django.utils import timezone
from django.utils.html import escape, linebreaks
from django.utils.translation import gettext_lazy as _

from zabantu.validators import validate_image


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

    @property
    def initials(self):
        """Affichées à la place d'une photo absente, comme pour un membre (includes/avatar.html)."""
        return ''.join(part[:1] for part in self.full_name.split()[:2]).upper() or '?'

    @property
    def residence(self):
        """Ville et pays ; `city_country` est vide sur les demandes reçues pendant que le formulaire ne le remplissait pas."""
        return self.city_country or ', '.join(filter(None, (self.city, self.country)))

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

    def copy_photo_to(self, member):
        """Copie la photo de la demande sur le membre (à enregistrer ensuite) ; la demande garde la sienne."""
        if not self.profile_picture:
            return False
        self.profile_picture.open('rb')
        try:
            member.profile_picture.save(
                os.path.basename(self.profile_picture.name), ContentFile(self.profile_picture.read()), save=False)
        finally:
            self.profile_picture.close()
        return True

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
        if not member.profile_picture:
            self.copy_photo_to(member)

        was_active_member = member.pk and member.is_active and member.role != 'participant'
        member.is_public = public or bool(was_active_member and member.is_public)
        if member.role == 'participant':   # participant des formations : devient membre et garde son espace
            member.role = 'membre'
        member.is_active = True
        member.save()
        self.member = member

    def _deactivate_member(self):
        if self.member:
            self.member.leave_group()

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
