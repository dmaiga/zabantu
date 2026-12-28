"""Formulaire de contact."""
from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _

from .. import antispam
from ..forms import ContactForm


def contact(request):
    
    if request.method == 'POST':
        form = ContactForm(request.POST)
        if form.is_valid():
            form.instance.language = request.LANGUAGE_CODE  # la réponse sera mise en page dans cette langue
            form.save()  # Enregistre dans la BD
            messages.success(request, _("Merci ! Votre message a été enregistré ✅"))
            return redirect('contact')  # recharge la page
        elif antispam.is_bot_rejection(form):
            antispam.show_antispam_errors(request, form)
        else:
            messages.error(request, _("Veuillez corriger les erreurs dans le formulaire."))
    else:
        # ?sujet=don : lien « Confirmer mon don » de la page de don
        initial = {'subject': 'Confirmation de don'} if request.GET.get('sujet') == 'don' else {}
        form = ContactForm(initial=initial)
    
      # Coordonnées pour la carte
    map_embed_url = "https://www.google.com/maps/embed?pb=!1m18!1m12!1m3!1d3859.227623693815!2d-7.987846684716715!3d12.672381921394377!2m3!1f0!2f0!3f0!3m2!1i1024!2i768!4f13.1!3m3!1m2!1s0x0%3A0x0!2zMTLCsDQwJzIwLjYiTiA3wrA1OScxNS4xIlc!5e1!3m2!1sfr!2sfr!4v1620000000000!5m2!1sfr!2sfr"

    context = {
        'form': form,  # ton formulaire
        'map_embed_url': map_embed_url,
        'map_link_url': "https://www.google.com/maps/search/?api=1&query=FSEG+Badalabougou+Bamako",
        'page_title': _("Contact - Zabantu"),
        'social_links': {
            'linkedin': "https://www.linkedin.com/company/zabantu-ecs/about/",
            'facebook': "https://www.facebook.com/zabantu.ecs",
            'twitter': "#",
            'researchgate': "#"
        }
    }
    return render(request, 'site_web/public_contact.html', context)
