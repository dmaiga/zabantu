import re
# gallery/models.py
from django.db import models
from zabantu.validators import validate_image
from django.contrib.auth import get_user_model
from django.utils.text import slugify
import uuid
from zabantu.i18n import TranslatableMixin

User = get_user_model()

class Gallery(TranslatableMixin, models.Model):
    TRANSLATED_FIELDS = ('title', 'description')
    MAIN_FIELDS = ('title',)
    title = models.CharField(max_length=200, verbose_name="Titre")
    slug = models.SlugField(max_length=200, unique=True, blank=True)
    description = models.TextField(blank=True, verbose_name="Description")
    # Version anglaise, facultative : vide, la page anglaise affiche le français (zabantu/i18n.py)
    title_en = models.CharField(max_length=200, blank=True, verbose_name="Titre (anglais)")
    description_en = models.TextField(blank=True, verbose_name="Description (anglais)")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_featured = models.BooleanField(
        default=False, 
        verbose_name="À la une",
        help_text="Mettre en avant cette galerie sur la page d'accueil"
    )
    cover_image = models.ImageField(
        upload_to='galleries/covers/', 
        blank=True, 
        null=True,
        verbose_name="Image de couverture",
        help_text="Image représentative de la galerie",
        validators=[validate_image],
    )
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Créé par",
        related_name='created_galleries'
    )

    class Meta:
        verbose_name = "Galerie"
        verbose_name_plural = "Galeries"
        ordering = ['-created_at']
        permissions = [
            ("can_manage_all_galleries", "Peut gérer toutes les galeries"),
        ]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        # Génération automatique du slug si vide
        if not self.slug:
            base_slug = slugify(self.title) or 'galerie'   # titre sans lettre latine
            unique_slug = base_slug
            num = 1
            while Gallery.objects.filter(slug=unique_slug).exists():
                unique_slug = f"{base_slug}-{uuid.uuid4().hex[:4]}"
                num += 1
            self.slug = unique_slug
        
        # Si nouvelle galerie et created_by non défini
        if not self.pk and not self.created_by and hasattr(self, 'request_user'):
            self.created_by = self.request_user
        
        super().save(*args, **kwargs)

    @property
    def photo_count(self):
        """Retourne le nombre de photos dans la galerie"""
        return self.photos.count()

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse('gallery_detail', kwargs={'slug': self.slug})

# Noms de fichiers bruts (appareil photo, WhatsApp, capture d'écran…) enregistrés tels quels comme titre
_RAW_NAME = re.compile(
    r'^(?:'
    r'(?:IMG|DSC|DSCN|DSCF|PXL|VID|MVIMG|PHOTO|IMAGE|P|SAM|CIMG|WP)[-_ ]?\d[\w\-. ]*'        # IMG-20240803-WA0047, DSC01234
    r'|WhatsApp (?:Image|Video)[\w\-. ()]*'                                               # WhatsApp Image 2024-08-03 at 10.12.33
    r'|Screenshot[\w\-. ()]*|Capture d.écran[\w\-. ()]*'
    r'|\d[\d_\-. ()]*'                                                                    # 20240803_121212, 1234567
    r'|[0-9a-fA-F\-]{16,}'                                                                 # identifiant hexadécimal / UUID
    r')(?:\.(?:jpe?g|png|webp|heic|gif))?$',
    re.IGNORECASE,
)


def is_raw_filename(title):
    return bool(_RAW_NAME.match((title or '').strip()))


class Photo(models.Model):
    gallery = models.ForeignKey(
        Gallery, 
        on_delete=models.CASCADE, 
        related_name='photos',
        blank=True,
        null=True,
        verbose_name="Galerie associée"
    )
    title = models.CharField(
        max_length=200, 
        verbose_name="Titre",
        help_text="Titre descriptif de la photo"
    )
    image = models.ImageField(
        upload_to='galleries/photos/%Y/%m/%d/',
        verbose_name="Fichier image",
        validators=[validate_image],
    )
    uploaded_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Uploadé par",
        related_name='uploaded_photos'
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)
    is_standalone = models.BooleanField(
        default=False,
        verbose_name="Photo indépendante",
        help_text="Cocher si cette photo n'appartient à aucune galerie"
    )
    tags = models.ManyToManyField(
        'PhotoTag',
        blank=True,
        verbose_name="Mots-clés"
    )

    class Meta:
        verbose_name = "Photo"
        verbose_name_plural = "Photos"
        ordering = ['-uploaded_at']
        permissions = [
            ("can_manage_all_photos", "Peut gérer toutes les photos"),
        ]

    def __str__(self):
        return self.title or f"Photo #{self.id}"

    def save(self, *args, **kwargs):
        # Si nouvelle photo et uploaded_by non défini
        if not self.pk and not self.uploaded_by and hasattr(self, 'request_user'):
            self.uploaded_by = self.request_user
        
        # Vérification cohérence galerie/standalone
        if not self.gallery and not self.is_standalone:
            self.is_standalone = True
            
        super().save(*args, **kwargs)

    @property
    def display_title(self):
        """Titre à montrer au public : vide quand c'est un nom de fichier brut (IMG-2024…-WA0047)."""
        return '' if is_raw_filename(self.title) else self.title

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse('photo_detail', kwargs={'pk': self.pk})


class PhotoTag(models.Model):
    """Modèle pour les tags/catégories de photos"""
    name = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(max_length=50, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Tag photo"
        verbose_name_plural = "Tags photos"
        ordering = ['name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)