"""Règles d'accès et cadre commun des pages de l'espace participant."""
from functools import wraps
from urllib.parse import urlencode

from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from ..backends import has_space
from ..models import Enrollment


def home_for(user):
    """Où envoyer un compte après la connexion."""
    if user.can_access_backoffice:
        return reverse('dashboard')
    return reverse('participant_space')


def _safe_next(request, default):
    target = request.POST.get('next') or request.GET.get('next')
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()},
                                                  require_https=request.is_secure()):
        return target
    return default


def _safe_target(request, target):
    """Conserve uniquement une destination locale entre la création et la confirmation du compte."""
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()},
                                                  require_https=request.is_secure()):
        return target
    return ''


def _login_url(request):
    return f"{reverse('login')}?{urlencode({'next': request.get_full_path()})}"


def space_required(view):
    """Page de l'espace participant : connexion demandée ; un compte de l'équipe sans espace va au backoffice."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(_login_url(request))
        if not has_space(request.user):
            return redirect('dashboard' if request.user.can_access_backoffice else 'home')
        return view(request, *args, **kwargs)
    return wrapper


def course_access_required(view):
    """Cours et fichiers : participants (accès vérifié par la vue) et modérateurs (aperçu)."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(_login_url(request))
        if not has_space(request.user) and not request.user.can_moderate:
            return redirect('dashboard' if request.user.can_access_backoffice else 'home')
        return view(request, *args, **kwargs)
    return wrapper


def _space(request, template, context=None, active=''):
    """Rendu d'une page de l'espace participant (gabarit à barre latérale)."""
    context = context or {}
    context.setdefault('active', active)
    context['pending_count'] = Enrollment.objects.filter(user=request.user, status=Enrollment.Status.PENDING).count()
    return render(request, template, context)
