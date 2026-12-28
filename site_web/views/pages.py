"""Accueil, présentation du groupe, pages légales et dons."""
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.generic import TemplateView

from articles.models import Article, Guelekan
from events.models import Event
from users.models import CustomUser, Partenaire

from .publications import PUBLICATION_ORDER


LEGAL_TEMPLATES = {'notice': 'legal_notice', 'privacy': 'privacy', 'cookies': 'cookies'}


def legal_page(request, page):
    """Pages légales. Leur texte, long et juridique, existe en un gabarit par langue (legal/en/… pour l'anglais)
    plutôt qu'en centaines de phrases à traduire une à une ; la version française fait foi."""
    name = LEGAL_TEMPLATES[page]
    language = request.LANGUAGE_CODE
    templates = [f'site_web/legal/{language}/{name}.html', f'site_web/legal/{name}.html']
    return render(request, templates, {'legal_page': page})


def donate(request):
    """Page de don : pas encore de paiement en ligne, on indique les numéros gérés dans le backoffice."""
    from ..models import DonationNumber
    numbers = DonationNumber.objects.filter(is_active=True)
    return render(request, 'site_web/public_donate.html', {'donation_numbers': numbers})


def about_view(request):
    # Tous les membres affichés, dans un ordre aléatoire : le backoffice ne fixe aucun ordre d'affichage
    team_members = CustomUser.shown_on_site().order_by('?')
    partenaires = Partenaire.objects.filter(is_active=True).order_by('order')
    context = {
        'team_members': team_members,
        'partenaires': partenaires,
    }
    return render(request, 'site_web/public_about.html', context)


class HomeView(TemplateView):
    template_name = 'site_web/index.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        published_articles = Article.objects.filter(status='published')
        # Dernières publications : par date de publication (création à défaut)
        context['latest_articles'] = published_articles.order_by(*PUBLICATION_ORDER)[:4]

        # Événements à venir
        now = timezone.now()
        upcoming = Event.objects.filter(status='published', date__gte=now).order_by('date')
        # Les séminaires Gɛlɛkan ont leur propre section, distincte des événements
        context['upcoming_events'] = upcoming.exclude(event_type='seminaire')[:3]
        context['gelekan_next'] = upcoming.filter(event_type='seminaire').first()
        context['latest_guelekans'] = Guelekan.objects.filter(status='published').prefetch_related(
            'intervenants').order_by(*PUBLICATION_ORDER)[:3]

        # Membres affichés : aperçu de l'équipe et compteur
        members = CustomUser.shown_on_site()
        # Tous les membres, dans un ordre aléatoire : le backoffice ne fixe aucun ordre d'affichage
        context['team_members'] = members.order_by('?')

        # Chiffres clés (seules les valeurs non nulles sont affichées)
        context['stats'] = [stat for stat in (
            (_('Publications'), published_articles.count(), 'fa-file-lines'),
            (_('Membres'), members.count(), 'fa-users'),
            (_('Séminaires Gɛlɛkan'), Guelekan.objects.filter(status='published').count(), 'fa-microphone-lines'),
            (_('Événements'), Event.objects.filter(status='published').count(), 'fa-calendar-days'),
        ) if stat[1]]

        context['partenaires'] = Partenaire.objects.filter(is_active=True).order_by('order')
        return context
