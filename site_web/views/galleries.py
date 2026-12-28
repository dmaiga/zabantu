"""Galeries et photos."""
from django.core.paginator import Paginator
from django.db.models import Count, OuterRef, Subquery
from django.shortcuts import get_object_or_404, render
from django.utils.translation import gettext as _

from gallery.models import Gallery, Photo, PhotoTag
from zabantu.i18n import page_translation_context

from .. import seo


def liste_galeries(request):
    """Liste des galeries (seules les galeries contenant des photos sont publiées)"""
    first_photo = Photo.objects.filter(gallery=OuterRef('pk')).order_by('-uploaded_at').values('image')[:1]
    galeries_list = (
        Gallery.objects
        .annotate(n_photos=Count('photos'), first_photo=Subquery(first_photo))
        .filter(n_photos__gt=0)
        .order_by('-is_featured', '-created_at')
    )
    galeries = Paginator(galeries_list, 12).get_page(request.GET.get('page'))

    return render(request, 'site_web/public_liste_galeries.html', {
        'galeries': galeries,
        'photos_total': Photo.objects.count(),
        'page_title': _("Galerie photos")
    })


def detail_galerie(request, slug):
    """Affiche une galerie spécifique avec ses photos"""
    galerie = get_object_or_404(Gallery, slug=slug)
    photos = galerie.photos.all().order_by('-uploaded_at')
    photos_page = Paginator(photos, 24).get_page(request.GET.get('page'))

    return render(request, 'site_web/public_detail_galerie.html', {
        'galerie': galerie,
        'seo': seo.gallery_seo(request, galerie),
        'photos': photos_page,
        'photo_total': photos_page.paginator.count,
        'page_title': _("Galerie : %(title)s") % {'title': galerie.t.title},
        **page_translation_context(galerie),
    })


def toutes_photos(request):
    """Toutes les photos du site, filtrables par galerie et par mot-clé"""
    photos_list = Photo.objects.select_related('gallery').order_by('-uploaded_at')

    gallery_slug = request.GET.get('gallery', '')
    tag_slug = request.GET.get('tag', '')
    if gallery_slug:
        photos_list = photos_list.filter(gallery__slug=gallery_slug)
    if tag_slug:
        photos_list = photos_list.filter(tags__slug=tag_slug)

    photos = Paginator(photos_list, 36).get_page(request.GET.get('page'))

    # Plus de barres de filtres sur la page ; ?tag= (mots-clés d'une photo) et ?gallery= restent pris en charge
    selection = []
    if gallery_slug:
        gallery = Gallery.objects.filter(slug=gallery_slug).first()
        selection.append(gallery.t.title if gallery else gallery_slug)
    if tag_slug:
        tag = PhotoTag.objects.filter(slug=tag_slug).first()
        selection.append(f'#{tag.name if tag else tag_slug}')

    return render(request, 'site_web/public_toutes_photos.html', {
        'photos': photos,
        'selection_label': ' · '.join(selection),
        'current_gallery': gallery_slug,
        'current_tag': tag_slug,
        'page_title': _("Toutes les photos")
    })


def detail_photo(request, pk):
    """Détail d'une photo, avec navigation vers la précédente et la suivante"""
    photo = get_object_or_404(Photo.objects.select_related('gallery', 'uploaded_by'), pk=pk)
    siblings = Photo.objects.filter(gallery=photo.gallery) if photo.gallery_id else Photo.objects.all()
    return render(request, 'site_web/public_detail_photo.html', {
        'photo': photo,
        'newer_photo': siblings.filter(uploaded_at__gt=photo.uploaded_at).order_by('uploaded_at').first(),
        'older_photo': siblings.filter(uploaded_at__lt=photo.uploaded_at).order_by('-uploaded_at').first(),
        'page_title': _("Photo : %(title)s") % {'title': photo.title}
    })
