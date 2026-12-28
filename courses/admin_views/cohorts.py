"""Cohortes : gestion, archives, ouverture et annonce."""
from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from users.listing import paginate
from users.permissions import moderator_required

from .. import mailing
from ..forms import CohortAnnounceForm, CohortForm
from ..models import Cohort, Enrollment
from .common import _back, _form_page


@moderator_required
def cohort_list(request):
    cohorts = Cohort.objects.available().annotate(
        n_pending=Count('enrollments', filter=Q(enrollments__status=Enrollment.Status.PENDING)),
        n_accepted=Count('enrollments', filter=Q(enrollments__status=Enrollment.Status.ACCEPTED)),
        n_courses=Count('courses', distinct=True),
    ).order_by('-opens_on')
    page_obj, querystring = paginate(request, cohorts)
    return render(request, 'courses/admin/cohort_list.html', {'page_obj': page_obj, 'querystring': querystring})


@moderator_required
def cohort_archive_list(request):
    cohorts = Cohort.objects.filter(deleted_at__isnull=False).annotate(
        n_pending=Count('enrollments', filter=Q(enrollments__status=Enrollment.Status.PENDING)),
        n_accepted=Count('enrollments', filter=Q(enrollments__status=Enrollment.Status.ACCEPTED)),
        n_courses=Count('courses', distinct=True),
    ).order_by('-deleted_at')
    page_obj, querystring = paginate(request, cohorts)
    return render(request, 'courses/admin/cohort_list.html', {
        'page_obj': page_obj, 'querystring': querystring, 'archived': True,
    })


@moderator_required
def cohort_create(request):
    form = CohortForm(request.POST or None)
    if form.is_valid():
        cohort = form.save(commit=False)
        cohort.created_by = request.user
        cohort.save()
        form.save_m2m()
        messages.success(request, "Cohorte créée. Vous pouvez maintenant l'annoncer par e-mail (ou passer cette étape).")
        return redirect('cohort_admin_announce', pk=cohort.pk)
    return _form_page(request, form, "Nouvelle cohorte", reverse('cohort_admin_list'),
                      "La cohorte apparaît sur la page « Formations » pendant ses dates d'inscription ; les participants "
                      "sont prévenus par e-mail le jour de l'ouverture.")


@moderator_required
def cohort_update(request, pk):
    cohort = get_object_or_404(Cohort.objects.available(), pk=pk)
    form = CohortForm(request.POST or None, instance=cohort)
    if form.is_valid():
        form.save()
        messages.success(request, "Cohorte mise à jour.")
        return redirect('cohort_admin_detail', pk=pk)
    return _form_page(request, form, f"Modifier « {cohort.name} »", reverse('cohort_admin_detail', args=[pk]))


@require_POST
@moderator_required
def cohort_delete(request, pk):
    cohort = get_object_or_404(Cohort.objects.available(), pk=pk)
    name = cohort.name
    cohort.deleted_at = timezone.now()
    cohort.deleted_by = request.user
    cohort.is_active = False
    cohort.save(update_fields=['deleted_at', 'deleted_by', 'is_active'])
    messages.success(request, f"Cohorte « {name} » retirée et archivée. Son historique est conservé.")
    return redirect('cohort_admin_list')


@require_POST
@moderator_required
def cohort_restore(request, pk):
    cohort = get_object_or_404(Cohort.objects.filter(deleted_at__isnull=False), pk=pk)
    cohort.deleted_at = None
    cohort.deleted_by = None
    cohort.is_active = True
    cohort.save(update_fields=['deleted_at', 'deleted_by', 'is_active'])
    messages.success(request, f"Cohorte « {cohort.name} » restaurée.")
    return redirect('cohort_admin_archives')


@moderator_required
def cohort_detail(request, pk):
    cohort = get_object_or_404(Cohort.objects.available().prefetch_related('courses'), pk=pk)
    counts = dict(cohort.enrollments.values_list('status').annotate(n=Count('id')))
    candidates = cohort.enrollments.select_related('user').order_by('-created_at')[:6]
    return render(request, 'courses/admin/cohort_detail.html', {
        'cohort': cohort,
        'candidates': candidates,
        'total': sum(counts.values()),
        'statuses': [(value, label, counts.get(value, 0)) for value, label in Enrollment.Status.choices],
    })


@require_POST
@moderator_required
def cohort_toggle(request, pk):
    cohort = get_object_or_404(Cohort.objects.available(), pk=pk)
    cohort.is_active = not cohort.is_active
    cohort.save(update_fields=['is_active'])
    if cohort.is_active:
        messages.success(request, f"Cohorte « {cohort.name} » réactivée : elle réapparaît sur le site pendant ses dates d'inscription.")
    else:
        messages.success(request, f"Cohorte « {cohort.name} » désactivée : elle n'apparaît plus sur le site et n'accepte plus "
                                  "d'inscription. Les participants acceptés gardent l'accès à leurs cours.")
    return redirect(_back(request, reverse('cohort_admin_detail', args=[pk])))


def _default_announcement(request, cohort):
    from django.utils.formats import date_format
    from django.utils.html import escape, linebreaks
    from site_web.mailing import absolute_url
    url = absolute_url(reverse('training_list'))   # adresse officielle du site (SITE_URL), comme les autres e-mails
    courses = ''.join(f'<li>{escape(c.title)}</li>' for c in cohort.courses.all())
    parts = [f'<p>Une nouvelle formation du groupe de recherche Zabantu ouvre ses inscriptions : <strong>{escape(cohort.name)}</strong>.</p>']
    if cohort.description:
        parts.append(linebreaks(escape(cohort.description)))
    if courses:
        parts.append(f'<p>Cours proposés :</p><ul>{courses}</ul>')
    parts.append(f"<p>Inscriptions du {date_format(cohort.opens_on, 'j F Y')} au {date_format(cohort.closes_on, 'j F Y')}, "
                 f"avec un compte participant gratuit : <a href=\"{url}\">voir la formation et s'inscrire</a>.</p>")
    return {'subject': cohort.announcement_subject or f"Nouvelle formation Zabantu : {cohort.name}",
            'message': cohort.announcement_message or ''.join(parts)}


@moderator_required
def cohort_announce(request, pk):
    """Campagne e-mail annonçant la cohorte aux abonnés de l'info-lettre et aux anciens participants."""
    from site_web.models import NewsletterSubscriber
    cohort = get_object_or_404(Cohort.objects.available().prefetch_related('courses'), pk=pk)
    if not cohort.is_active:
        messages.error(request, "Cette cohorte est désactivée : réactivez-la avant de l'annoncer.")
        return redirect('cohort_admin_detail', pk=pk)
    form = CohortAnnounceForm(request.POST or None, initial=_default_announcement(request, cohort))
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        result = mailing.announce_cohort(cohort, request.user, data['subject'], data['message'],
                                         data['to_subscribers'], data['to_participants'])
        parts = []
        if data['to_participants']:
            parts.append(f"{result['participants'][0]} participant(s)")
        if result['subscribers'] is not None:
            parts.append(f"{result['subscribers'][0]} abonné(s)")
        failed = result['participants'][1] + (result['subscribers'][1] if result['subscribers'] else 0)
        if failed:
            messages.warning(request, f"Annonce envoyée à {', '.join(parts)} ; {failed} envoi(s) en échec, retentés plus tard ou depuis « Envois e-mail ».")
        else:
            messages.success(request, f"Annonce envoyée à {', '.join(parts)}.")
        return redirect('cohort_admin_detail', pk=pk)
    return render(request, 'courses/admin/cohort_announce.html', {
        'cohort': cohort, 'form': form, 'submit_label': "Envoyer l'annonce",
        'back_url': reverse('cohort_admin_detail', args=[pk]), 'back_label': 'Passer et voir la cohorte',
        'subscriber_count': NewsletterSubscriber.objects.filter(is_active=True).count(),
        'participant_count': mailing.former_participants(cohort).count(),
    })
