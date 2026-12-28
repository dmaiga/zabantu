"""Messages de contact, réponses et expéditeurs bloqués."""
from django.conf import settings
from django.db import models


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
