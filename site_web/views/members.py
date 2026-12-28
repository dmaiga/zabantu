"""Membres affichés sur le site et demande d'adhésion."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from articles.models import Article
from users.models import CustomUser
from zabantu.i18n import page_translation_context

from .. import antispam, mailing, seo
from ..forms import MembershipApplicationForm
from .publications import PUBLICATION_ORDER


def public_member_detail(request, pk):
    """Détail d'un membre"""
    member = get_object_or_404(
        CustomUser.shown_on_site(),
        pk=pk,
    )
    
    # Récupérer les articles publiés dont le membre est auteur
    articles = Article.objects.filter(
        authors=member,
        status='published'
    ).order_by(*PUBLICATION_ORDER)
    
    return render(request, 'site_web/public_member_detail.html', {
        'member': member,
        'articles': articles,
        'seo': seo.member_seo(request, member),
        **page_translation_context(member),
    })


def membership_apply(request):
    """Formulaire public de demande d'adhésion (assistant en plusieurs étapes)"""
    if request.method == 'POST':
        form = MembershipApplicationForm(request.POST, request.FILES)
        if form.is_valid():
            form.instance.language = request.LANGUAGE_CODE  # e-mails au candidat dans la langue du formulaire
            application = form.save()
            mailing.send_application_received(application)
            request.session['membership_thanks'] = application.full_name
            return redirect('membership_thanks')
        elif antispam.is_bot_rejection(form):
            antispam.show_antispam_errors(request, form)
            start_step = form.first_error_step()
        else:
            messages.error(request, _("Veuillez corriger les erreurs signalées."))
            start_step = form.first_error_step()
    else:
        form = MembershipApplicationForm()
        start_step = 0
    return render(request, 'site_web/public_membership_form.html', {
        'form': form,
        'start_step': start_step,
        'page_title': _("Adhésion - Zabantu"),
    })


def membership_thanks(request):
    """Page de remerciement après l'envoi d'une demande d'adhésion"""
    name = request.session.pop('membership_thanks', '')
    return render(request, 'site_web/public_membership_thanks.html', {
        'name': name,
        'page_title': _("Merci - Zabantu"),
    })


def public_member_list(request):
    """Liste des membres publics"""
    # Ordre aléatoire à chaque visite : le backoffice ne fixe aucun ordre d'affichage
    members = CustomUser.shown_on_site().order_by('?')
    
    return render(request, 'site_web/public_member_list.html', {
        'members': members
    })
