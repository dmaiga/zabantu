from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from site_web import mailing
from site_web.models import MembershipApplication
from ..listing import paginate
from ..membership import closed_entries, membership_tabs, pending_applications
from ..permissions import moderator_required


@moderator_required
def membership_application_list(request):
    """Onglets « À examiner » (par défaut) et « Refusés et désactivés » (?status=closed) de la page Membres."""
    query = request.GET.get('q', '').strip()
    closed = request.GET.get('status') == 'closed'
    entries = closed_entries(query) if closed else pending_applications(query)
    page_obj, querystring = paginate(request, entries)
    return render(request, 'users/membership_application_list.html', {
        'page_obj': page_obj,
        'querystring': querystring,
        'query': query,
        'closed': closed,
        'tabs': membership_tabs(request, 'closed' if closed else 'pending'),
    })


@moderator_required
def membership_application_detail(request, pk):
    application = get_object_or_404(
        MembershipApplication.objects.select_related('member', 'reviewed_by', 'revoked_by')
        .prefetch_related('decisions__decided_by'), pk=pk,
    )
    # Une personne, une fiche : demande validée, tout est sur celle du membre
    if application.status == MembershipApplication.Status.APPROVED and application.member:
        return redirect('user_detail', id=application.member_id)
    fields = ('scholar_link', 'social_linkedin', 'personal_website', 'social_facebook', 'social_twitter', 'social_instagram')
    links = [(application._meta.get_field(name).verbose_name, getattr(application, name))
             for name in fields if getattr(application, name)]
    return render(request, 'users/membership_application_detail.html', {'application': application, 'links': links})


@require_POST
@moderator_required
def membership_application_action(request, pk, action):
    application = get_object_or_404(MembershipApplication, pk=pk)
    Status = MembershipApplication.Status
    name = application.full_name
    comment = request.POST.get('comment', '').strip()

    if action == 'approve' and application.status in (Status.PENDING, Status.REJECTED, Status.REVOKED):
        public = request.POST.get('publish') == '1'
        application.approve(request.user, comment, public=public)
        shown = application.member.is_shown_on_site
        visibility = "Son profil est affiché sur le site." if shown else "Son profil n'est pas affiché sur le site."
        if mailing.send_application_approved(application):
            messages.success(request, f"L'adhésion de {name} a été validée et un e-mail de bienvenue lui a été envoyé. {visibility}")
        else:
            messages.warning(request, f"L'adhésion de {name} a été validée, mais l'e-mail de bienvenue n'a pas pu être envoyé. {visibility}")
    elif action == 'reject' and application.status != Status.REJECTED:
        if not comment:
            messages.error(request, "Indiquez la raison du refus afin de la conserver dans l'historique.")
            return redirect('membership_application_detail', pk=pk)
        application.reject(request.user, comment)
        messages.success(request, f"La demande de {name} a été refusée.")
    elif action == 'revoke' and application.status == Status.APPROVED:
        if not comment:
            messages.error(request, "Indiquez le motif de la révocation afin de le conserver dans l'historique.")
            return redirect('membership_application_detail', pk=pk)
        application.revoke(request.user, comment)
        messages.success(request, f"L'adhésion de {name} a été révoquée.")
    elif action == 'reset' and application.status != Status.PENDING:
        if not comment:
            messages.error(request, "Indiquez pourquoi la demande est remise en attente.")
            return redirect('membership_application_detail', pk=pk)
        application.reset_to_pending(request.user, comment)
        messages.success(request, f"La demande de {name} est de nouveau en attente.")
    else:
        messages.error(request, "Action impossible pour le statut actuel de cette demande.")
    return redirect('membership_application_detail', pk=pk)
