from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from site_web import mailing
from ..filters import MemberFilterForm
from ..listing import paginate
from ..forms import CustomMemberCreationForm, CustomUserCreationForm, CustomUserUpdateForm
from ..permissions import moderator_required
from ..membership import APPLICATION_TEXTS, current_members, member_since, membership_tabs
from ..models import CustomUser


@moderator_required
def create_user_view(request):
    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST, request.FILES) 
        if form.is_valid():
            form.save()
            messages.success(request, "Utilisateur créé avec succès!")
            return redirect('dashboard')
    else:
        form = CustomUserCreationForm()
    
    return render(request, 'users/register.html', {'form': form})


@moderator_required
def user_list_view(request):
    """Onglet « Membres » : les membres actuels. Les demandes et les départs ont leur onglet (membership_application_list)."""
    form = MemberFilterForm(request.GET)
    # Participants des formations exclus : ils ont leur propre liste (Formations > Participants)
    members = form.apply(current_members().select_related('membership_application').defer(
        'bio', 'bio_en', *(f'membership_application__{name}' for name in APPLICATION_TEXTS)).order_by('nom', 'prenom'))
    page_obj, querystring = paginate(request, members)
    for member in page_obj:
        member.since, member.since_label = member_since(member)
    return render(request, 'users/user_list.html', {
        'form': form,
        'page_obj': page_obj,
        'querystring': querystring,
        'back': f'?page={page_obj.number}' + (f'&{querystring}' if querystring else ''),   # retour après une action
        'origins': form.fields['origin'].choices,
        'tabs': membership_tabs(request, 'members'),
    })


@moderator_required
def user_detail_view(request, id):
    user = get_object_or_404(
        CustomUser.objects.select_related('membership_application')
        .prefetch_related('membership_application__decisions__decided_by'), id=id)
    application = getattr(user, 'membership_application', None)
    # Une personne, une fiche : refusée ou désactivée, c'est celle de sa demande, où l'on revient sur la décision
    if application and not user.is_active and application.status != application.Status.APPROVED:
        return redirect('membership_application_detail', pk=application.pk)
    user.since, user.since_label = member_since(user)
    return render(request, 'users/user_detail.html', {
        'user_detail': user,
        'application': application,
        'links': [(label, url) for label, url in (
            ('Google Scholar', user.scholar_link), ('LinkedIn', user.social_linkedin), ('Site web', user.personal_website),
            ('Facebook', user.social_facebook), ('Twitter / X', user.social_twitter), ('Instagram', user.social_instagram),
        ) if url],
    })


def _back(request, member):
    """Retour à la fiche (?fiche=1) ou à la liste, avec ses filtres et sa page."""
    params = request.GET.copy()
    if params.pop('fiche', None):
        return redirect('user_detail', id=member.pk)
    query = params.urlencode()
    return redirect(reverse('user_list') + (f'?{query}' if query else ''))


@require_POST
@moderator_required
def member_visibility(request, pk, action):
    """Affiche ou masque un membre sur le site public, sans toucher à son compte ni à son adhésion.

    L'action est explicite (et non une bascule) : un double envoi ne change rien."""
    member = get_object_or_404(CustomUser, pk=pk, role__in=CustomUser.LISTED_ROLES)
    if action == 'afficher' and not member.is_active:
        messages.error(request, f"Le compte de {member.get_full_name()} est inactif : réactivez-le avant de l'afficher.")
    else:
        member.is_public = action == 'afficher'
        member.save(update_fields=['is_public', 'updated_at'])
        state = "est affiché sur le site" if member.is_public else "n'est plus affiché sur le site"
        messages.success(request, f"Le profil de {member.get_full_name()} {state}.")

    return _back(request, member)


@require_POST
@moderator_required
def member_use_application_photo(request, pk):
    """Reprend la photo envoyée avec la demande d'adhésion, pour un membre qui n'en a pas."""
    member = get_object_or_404(CustomUser.objects.select_related('membership_application'), pk=pk,
                               membership_application__isnull=False)
    if member.profile_picture:
        messages.error(request, "Ce membre a déjà une photo : remplacez-la depuis « Modifier ».")
    elif member.membership_application.copy_photo_to(member):
        member.save(update_fields=['profile_picture', 'updated_at'])
        messages.success(request, f"La photo de la demande est maintenant celle de {member.get_full_name()}.")
    else:
        messages.error(request, "La demande ne contient pas de photo.")
    return redirect('user_detail', id=pk)


@require_POST
@moderator_required
def member_group(request, pk, action):
    """Désactive un membre (rien n'est supprimé), ou réactive un ancien membre qui n'a pas de demande d'adhésion.

    Avec une demande, la désactivation est une révocation (motif obligatoire, historique) et le retour passe par la demande."""
    member = get_object_or_404(CustomUser, pk=pk, role='membre')
    application = getattr(member, 'membership_application', None)
    name = member.get_full_name()
    if action == 'desactiver':
        if application and application.status == application.Status.APPROVED:
            comment = request.POST.get('comment', '').strip()
            if not comment:
                messages.error(request, "Indiquez le motif de la désactivation afin de le conserver dans l'historique.")
                return _back(request, member)
            application.revoke(request.user, comment)
        else:
            member.leave_group()
        messages.success(request, f"{name} est désactivé(e) et n'apparaît plus parmi les membres.")
    elif application and application.status != application.Status.APPROVED:
        messages.error(request, "Revenez sur la décision depuis la demande d'adhésion.")
        return redirect('membership_application_detail', pk=application.pk)
    else:
        member.is_active = True
        member.save(update_fields=['is_active', 'updated_at'])
        messages.success(request, f"{name} est de nouveau membre. Son profil n'est pas affiché sur le site.")
    return _back(request, member)


@moderator_required
def create_member_view(request):
    if request.user.role not in ['admin', 'moderateur']:
        return redirect('login')

    if request.method == 'POST':
        form = CustomMemberCreationForm(request.POST, request.FILES)
        if form.is_valid():
            member = form.save()
            messages.success(request, "Le membre a été créé avec succès.")
            if member.backoffice_access:
                _notify_access_granted(request, member)
            return redirect('user_list')  # ou admin_dashboard
    else:
        form = CustomMemberCreationForm()
    return render(request, 'users/create_member.html', {'form': form, 'back_url': reverse('user_list')})


def _notify_access_granted(request, member):
    if mailing.send_access_granted(member):
        messages.info(request, f"{member.get_full_name()} a reçu un e-mail pour activer son accès.")
    else:
        messages.warning(request, f"L'e-mail d'accès à {member.get_full_name()} n'a pas pu être envoyé.")


@login_required
def update_user_view(request, pk):
    user_to_update = get_object_or_404(CustomUser, pk=pk)

    # On modifie son propre profil ; seuls les modérateurs modifient celui des autres,
    # et seuls les administrateurs touchent à un compte administrateur.
    is_self = request.user.pk == user_to_update.pk
    if not is_self and (not request.user.can_moderate or (user_to_update.is_admin and not request.user.is_admin)):
        raise PermissionDenied

    if request.method == 'POST':
        had_access = user_to_update.backoffice_access
        form = CustomUserUpdateForm(request.POST, request.FILES, instance=user_to_update, editor=request.user)
        if form.is_valid():
            updated_user = form.save()
            if updated_user.backoffice_access and not had_access and not is_self:
                _notify_access_granted(request, updated_user)
            
            # Message différent selon qui est modifié
            if request.user.pk == user_to_update.pk:
                messages.success(request, "Votre profil a été mis à jour avec succès.")
            else:
                messages.success(request, f"Le profil de {updated_user.get_full_name()} a été mis à jour.")
            
            return redirect('user_list')
    else:
        form = CustomUserUpdateForm(instance=user_to_update, editor=request.user)
    
    context = {
        'form': form,
        'user_to_update': user_to_update,
        'is_self_update': request.user.pk == user_to_update.pk,
        'back_url': reverse('profile') if is_self else reverse('user_detail', args=[user_to_update.pk]),
    }
    return render(request, 'users/update_user.html', context)
