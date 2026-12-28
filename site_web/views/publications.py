"""Publications et séminaires Gɛlɛkan."""
from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _, gettext_lazy

from articles.models import Article, Guelekan
from zabantu.i18n import page_translation_context

from .. import seo


# Les contenus publiés se trient par date de publication (la plus récente d'abord), comme la date affichée
PUBLICATION_ORDER = (F('publish_at').desc(nulls_last=True), '-created_at')
PUBLICATION_ORDER_ASC = (F('publish_at').asc(nulls_last=True), 'created_at')
# Catégories de la production : « Zabantu » a été retiré et « académique » s'appelle « Articles »
CATEGORY_LABELS = {
    'analyse': gettext_lazy('Analyses'),
    'academic': gettext_lazy('Articles'),
    'ouvrage': gettext_lazy('Ouvrages'),
    'policy': 'Policy Briefs',
    'rapport': gettext_lazy('Rapports'),
    'working': 'Working Papers',
    'independent': gettext_lazy('Publications indépendantes'),
}


def _search(query, fields):
    """Recherche dans les champs français et anglais : un contenu se trouve dans les deux langues du site."""
    condition = Q()
    for name in fields:
        condition |= Q(**{f'{name}__icontains': query}) | Q(**{f'{name}_en__icontains': query})
    return condition


def _empty_list_help(page_obj, current_filter):
    """Liste vide (filtre ou recherche sans résultat) : publications récentes à proposer à la place.
    Les catégories qui ont des publications sont déjà dans category_data."""
    if page_obj.object_list:
        return {}
    suggestions = Article.objects.filter(status='published', publish_at__lte=timezone.now())
    if current_filter and current_filter != 'guelekan':
        suggestions = suggestions.exclude(article_type=current_filter)
    return {'suggestions': suggestions.order_by(*PUBLICATION_ORDER)[:3]}


def public_article_list(request):
    current_filter = request.GET.get('type')
    search_query = request.GET.get('q')
    sort_option = request.GET.get('sort', 'date_desc')

    guelekan_qs = Guelekan.objects.filter(status='published')
    guelekan_count = guelekan_qs.count()

    # Gɛlɛkan est un filtre de la page Publications : même liste, même carte
    if current_filter == 'guelekan':
        if search_query:
            guelekan_qs = guelekan_qs.filter(_search(search_query, Guelekan.TRANSLATED_FIELDS))
        guelekan_qs = guelekan_qs.order_by(*PUBLICATION_ORDER)
        page_obj = Paginator(guelekan_qs, 12).get_page(request.GET.get('page'))
        total_articles = Article.objects.filter(status='published').count()
        type_counts_qs = Article.objects.filter(status='published').values('article_type').annotate(count=Count('id'))
        type_counts = {item['article_type']: item['count'] for item in type_counts_qs}
        return render(request, 'site_web/public_article_list.html', {
            'articles': [],
            'guelekans': page_obj,
            'page_obj': page_obj,
            'current_filter': current_filter,
            'current_label': _('Séminaires Gɛlɛkan'),
            'search_query': search_query or '',
            'guelekan_count': guelekan_count,
            'category_data': [(k, CATEGORY_LABELS[k], type_counts.get(k, 0)) for k in CATEGORY_LABELS],
            'total_count': total_articles,
            **_empty_list_help(page_obj, current_filter),
        })

    articles = Article.objects.filter(status='published')

    # ✅ FILTRE TYPE (clean)
    if current_filter:
        articles = articles.filter(article_type=current_filter)

    # ✅ SEARCH (corrigé multi-type)
    if search_query:
        articles = articles.filter(_search(search_query, Article.TRANSLATED_FIELDS))

    # ✅ SORT
    if sort_option == 'date_asc':
        articles = articles.order_by(*PUBLICATION_ORDER_ASC)
    elif sort_option == 'title_asc':
        articles = articles.order_by('title')
    elif sort_option == 'title_desc':
        articles = articles.order_by('-title')
    else:
        articles = articles.order_by(*PUBLICATION_ORDER)
    articles = articles.prefetch_related('authors')  # auteurs de chaque carte en une requête

    # ✅ COUNTS PAR TYPE
    type_counts_qs = Article.objects.filter(status='published') \
        .values('article_type') \
        .annotate(count=Count('id'))

    type_counts = {item['article_type']: item['count'] for item in type_counts_qs}

    category_data = [
        (key, CATEGORY_LABELS[key], type_counts.get(key, 0))
        for key in CATEGORY_LABELS
    ]

    paginator = Paginator(articles, 12)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'site_web/public_article_list.html', {
        'articles': page_obj,
        'page_obj': page_obj,
        'guelekan_count': guelekan_count,
        'current_filter': current_filter,
        'current_label': CATEGORY_LABELS.get(current_filter, ''),
        'search_query': search_query or '',
        'category_data': category_data,
        'total_count': sum(type_counts.values()),
        'is_paginated': paginator.num_pages > 1,
        **_empty_list_help(page_obj, current_filter),
    })


def public_article_detail(request, slug):
    article = get_object_or_404(
        Article, 
        slug=slug, 
        status='published'
    )
    
    if article.publish_at and article.publish_at > timezone.now():
        raise Http404("Article pas encore publié")
    
    authors = article.authors.all()
    
    # Préparer les données spécifiques selon le type d'article
    context = {
        'article': article,
        'authors': authors,
        'seo': seo.article_seo(request, article),
        **page_translation_context(article),
    }
    
    return render(request, 'site_web/public_article_detail.html', context)


def public_guelekan_list(request):
    """Gɛlɛkan est désormais un filtre de la page Publications."""
    return redirect(f"{reverse('public_article_list')}?type=guelekan")


def public_guelekan_detail(request, slug):
    guelekan = get_object_or_404(
        Guelekan, 
        slug=slug, 
        status='published',
    )
    
    
    galleries = guelekan.galleries.all().prefetch_related('photos').annotate(
        annotated_photo_count=Count("photos")  
    )
    
    context = {
        'guelekan': guelekan,
        'galleries': galleries,
        'seo': seo.guelekan_seo(request, guelekan),
        **page_translation_context(guelekan),
    }
    
    return render(request, 'site_web/public_guelekan_detail.html', context)
