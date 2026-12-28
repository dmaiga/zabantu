"""Inscription à l'info-lettre et désabonnement."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from .. import antispam
from ..forms import NewsletterSubscribeForm
from ..models import NewsletterSubscriber


def newsletter_unsubscribe(request, token):
    """Désabonnement de l'info-lettre, via le jeton propre à chaque abonné"""
    subscriber = get_object_or_404(NewsletterSubscriber, token=token)
    
    if request.method == 'POST':
        # Désabonnement confirmé
        subscriber.is_active = False
        subscriber.save()
        return render(request, 'site_web/newsletter_unsubscribe_success.html')
    
    # Afficher la page de confirmation de désabonnement
    return render(request, 'site_web/newsletter_unsubscribe_confirm.html', {
        'subscriber': subscriber
    })


def newsletter_subscribe(request):
    """Vue pour s'abonner à la newsletter"""
    if request.method == 'POST':
        form = NewsletterSubscribeForm(request.POST)
        if form.is_valid():
            subscriber, created = NewsletterSubscriber.objects.get_or_create(
                email=form.cleaned_data['email'],
                defaults={'is_active': True, 'language': request.LANGUAGE_CODE}
            )
            if not created and (not subscriber.is_active or subscriber.language != request.LANGUAGE_CODE):
                # Réactiver l'abonné s'il existait déjà ; les annonces suivent la langue de sa dernière inscription
                subscriber.is_active = True
                subscriber.language = request.LANGUAGE_CODE
                subscriber.save()
            messages.success(request, _('Vous êtes maintenant abonné à notre info-lettre !'))
        elif antispam.is_bot_rejection(form):
            antispam.show_antispam_errors(request, form)
        else:
            messages.error(request, _("Adresse e-mail invalide. Vérifiez-la, puis réessayez."))

    return redirect('home')
