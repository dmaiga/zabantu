"""Pièces communes aux écrans du backoffice des formations."""
from django.shortcuts import render
from django.urls import reverse


def _back(request, default):
    """Retour à la page d'origine (filtres conservés), uniquement s'il s'agit d'une adresse de ce site."""
    from django.utils.http import url_has_allowed_host_and_scheme
    target = request.POST.get('next')
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()},
                                                  require_https=request.is_secure()):
        return target
    return default


def _form_page(request, form, title, back_url, intro=''):
    return render(request, 'courses/admin/form.html', {
        'form': form, 'title': title, 'intro': intro, 'back_url': back_url, 'back_label': 'Retour'})


def _back_get(request):
    """Page d'origine (liste des participants ou cohorte), passée en ?retour=, si elle appartient au site."""
    from django.utils.http import url_has_allowed_host_and_scheme
    target = request.GET.get('retour', '')
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return target
    return reverse('participant_admin_list')
