"""Connexion commune, inscription et mot de passe."""
from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout, update_session_auth_hash, views as auth_views
from django.contrib.auth.forms import PasswordChangeForm
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from site_web import antispam

from .. import mailing
from ..backends import PARTICIPANT_ROLE
from ..forms import SignupForm, SiteLoginForm
from .access import _safe_next, _safe_target, _space, home_for, space_required

User = get_user_model()


def login_view(request):
    if request.user.is_authenticated:
        return redirect(_safe_next(request, home_for(request.user)))
    form = SiteLoginForm(request, request.POST or None)
    if request.method == 'POST':
        identifier = request.POST.get('identifier', '')
        wait = antispam.login_wait_seconds(identifier)
        if wait:
            messages.error(request, antispam.login_block_message(wait))
        elif form.is_valid():
            antispam.login_succeeded(identifier)
            login(request, form.user)
            return redirect(_safe_next(request, home_for(form.user)))
        else:
            blocked = antispam.login_failed(identifier)
            if blocked:
                messages.error(request, antispam.login_block_message(blocked))
    return render(request, 'courses/public/login.html', {'form': form, 'next': request.GET.get('next', '')})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, _("Vous êtes déconnecté."))
    return redirect('home')


def signup(request):
    if request.user.is_authenticated:
        return redirect(home_for(request.user))
    next_url = _safe_target(request, request.POST.get('next') or request.GET.get('next'))
    form = SignupForm(request.POST or None)
    if request.method == 'POST':
        if form.is_valid():
            user = form.save(language=request.LANGUAGE_CODE)
            mailing.send_confirmation(user)
            request.session['participant_signup_email'] = user.email
            if next_url:
                request.session['participant_signup_next'] = next_url
            else:
                request.session.pop('participant_signup_next', None)
            return redirect('participant_signup_done')
        if antispam.is_bot_rejection(form):
            antispam.show_antispam_errors(request, form)
    return render(request, 'courses/public/signup.html', {'form': form, 'next': next_url})


def signup_done(request):
    return render(request, 'courses/public/signup_done.html',
                  {'email': request.session.get('participant_signup_email', '')})


def confirm(request, uidb64, token):
    try:
        user = User.objects.get(pk=force_str(urlsafe_base64_decode(uidb64)), role=PARTICIPANT_ROLE)
    except (User.DoesNotExist, ValueError, TypeError, OverflowError):
        user = None
    if user is None or not mailing.confirmation_token.check_token(user, token):
        if user is not None and user.is_active:
            messages.info(request, _("Votre adresse est déjà confirmée : connectez-vous."))
            return redirect('login')
        return render(request, 'courses/public/confirm_invalid.html', status=400)
    user.is_active = True
    user.save(update_fields=['is_active'])
    login(request, user, backend='courses.backends.ParticipantBackend')
    messages.success(request, _("Votre compte est confirmé. Bienvenue !"))
    return redirect(request.session.pop('participant_signup_next', None) or 'participant_space')


class PasswordResetView(auth_views.PasswordResetView):
    template_name = 'courses/public/password_reset.html'
    email_template_name = 'courses/emails/password_reset.txt'
    html_email_template_name = 'courses/emails/password_reset.html'
    subject_template_name = 'courses/emails/password_reset_subject.txt'
    success_url = reverse_lazy('participant_password_reset_done')


class PasswordResetDoneView(auth_views.PasswordResetDoneView):
    template_name = 'courses/public/password_reset_done.html'


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = 'courses/public/password_reset_confirm.html'
    success_url = reverse_lazy('participant_password_reset_complete')


class PasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = 'courses/public/password_reset_complete.html'


@space_required
def password_change(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    for field in form.fields.values():
        field.widget.attrs['class'] = 'form-control'
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)   # la session reste ouverte avec le nouveau mot de passe
        messages.success(request, _("Votre mot de passe est modifié."))
        return redirect('participant_profile')
    return _space(request, 'courses/space/password.html', {'form': form}, active='password')
