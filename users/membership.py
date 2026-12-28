"""Les trois onglets de la page « Membres » : demandes à examiner, membres actuels, refusés et désactivés."""
from django.db.models import BooleanField, Case, F, Q, Value, When
from django.urls import reverse

from site_web.models import MembershipApplication

from .counters import count_all, menu_counts
from .models import CustomUser

Status = MembershipApplication.Status
# Textes longs d'une demande, inutiles dans une liste
APPLICATION_TEXTS = ('research_interests', 'contribution', 'career_benefit', 'bio', 'how_heard', 'internal_notes')


def current_members():
    """Membres actuels, avec leur origine : `from_site` est vrai si la personne est arrivée par une demande sur le site.

    Un membre ajouté par l'équipe qui a rempli le formulaire ensuite reste « ajouté par l'équipe »."""
    arrived = Q(membership_application__isnull=False) & (
        Q(created_at__gte=F('membership_application__created_at')) | Q(participant_profile__isnull=False))
    return CustomUser.objects.filter(is_active=True, role__in=CustomUser.LISTED_ROLES).annotate(
        from_site=Case(When(arrived, then=Value(True)), default=Value(False), output_field=BooleanField()))


def member_since(member):
    """(date, explication) : validation de la demande pour qui est arrivé par le site, sinon début ou ajout par l'équipe."""
    application = getattr(member, 'membership_application', None)
    from_site = getattr(member, 'from_site', None)
    if from_site is None:
        from_site = application is not None and (
            member.created_at >= application.created_at or hasattr(member, 'participant_profile'))
    if from_site and application.reviewed_at:
        return application.reviewed_at, 'Demande validée'
    return member.date_started or member.created_at, "Ajouté par l'équipe"


def pending_applications(query=''):
    return _search(MembershipApplication.objects.filter(status=Status.PENDING), query)


def closed_applications(query=''):
    """Demandes refusées ou révoquées, sauf si la personne est redevenue membre entre-temps."""
    return _search(MembershipApplication.objects.filter(status__in=(Status.REJECTED, Status.REVOKED)).exclude(
        member__is_active=True, member__role__in=CustomUser.LISTED_ROLES), query)


def former_members(query=''):
    """Comptes inactifs dont le départ ne se lit dans aucune demande (membres ajoutés à la main, surtout)."""
    members = CustomUser.objects.filter(is_active=False, role__in=CustomUser.LISTED_ROLES).filter(
        Q(membership_application=None) | Q(membership_application__status=Status.APPROVED))
    if query:
        members = members.filter(Q(nom__icontains=query) | Q(prenom__icontains=query) | Q(email__icontains=query)
                                 | Q(department__icontains=query))
    return members


def closed_entries(query=''):
    """Refusés et désactivés, du plus récent au plus ancien, sous une forme commune aux deux origines."""
    entries = [{
        'name': a.full_name, 'position': a.get_academic_status_display(), 'institution': a.institution,
        'label': 'Refusé' if a.status == Status.REJECTED else 'Désactivé',
        'email': a.email, 'phone': a.phone,
        'when': a.revoked_at or a.reviewed_at or a.created_at,
        'reason': next((d.comment for d in a.decisions.all()), ''),
        'url': reverse('membership_application_detail', args=[a.pk]),
    } for a in closed_applications(query).prefetch_related('decisions')]
    entries += [{
        'name': m.get_full_name(), 'position': m.job_title, 'institution': m.department, 'label': 'Désactivé',
        'email': m.email, 'phone': m.phone_number,
        'when': m.updated_at, 'reason': '', 'url': reverse('user_detail', args=[m.pk]),
    } for m in former_members(query)]
    return sorted(entries, key=lambda entry: entry['when'], reverse=True)


def membership_tabs(request, current):
    applications = reverse('membership_application_list')
    counts = count_all(request.user, members=current_members(), closed=closed_applications(), former=former_members())
    return [
        {'label': 'Membres', 'url': reverse('user_list'), 'active': current == 'members', 'count': counts['members']},
        {'label': 'À examiner', 'url': applications, 'active': current == 'pending',
         'count': menu_counts(request)['pending_applications'], 'alert': True},
        {'label': 'Refusés et désactivés', 'url': f'{applications}?status=closed', 'active': current == 'closed',
         'count': counts['closed'] + counts['former']},
    ]


def _search(applications, query):
    if not query:
        return applications
    return applications.filter(
        Q(full_name__icontains=query) | Q(email__icontains=query) | Q(institution__icontains=query)
        | Q(research_interests__icontains=query))
