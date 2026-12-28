"""Inscriptions : décisions, une à une ou groupées."""
from django.contrib import messages
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from users.listing import paginate
from users.permissions import moderator_required

from .. import mailing
from ..models import Cohort, Enrollment
from .common import _back


ACTION_LABELS = {'accept': 'acceptée(s)', 'reject': 'refusée(s)', 'revoke': 'révoquée(s)'}


def _decide(request, enrollments, action):
    """Applique la décision aux inscriptions qui le permettent et prévient chaque participant. Renvoie (faites, e-mails en échec)."""
    done, mail_failures = 0, 0
    for enrollment in enrollments:
        if enrollment.decide(action, request.user):
            done += 1
            if not mailing.send_decision(enrollment):
                mail_failures += 1
    return done, mail_failures


def _report(request, done, skipped, mail_failures, action):
    if done:
        messages.success(request, f"{done} inscription(s) {ACTION_LABELS[action]} ; participant(s) prévenu(s) par e-mail.")
    if skipped:
        messages.warning(request, f"{skipped} inscription(s) ignorée(s) : action impossible pour leur statut.")
    if mail_failures:
        messages.warning(request, f"{mail_failures} e-mail(s) n'ont pas pu être envoyés (décision enregistrée).")
    if not done and not skipped:
        messages.error(request, "Aucune inscription sélectionnée.")


@require_POST
@moderator_required
def enrollment_action(request, pk, action):
    enrollment = get_object_or_404(Enrollment.objects.select_related('user', 'cohort'), pk=pk)
    if enrollment.cohort.deleted_at:
        raise Http404
    if action not in ACTION_LABELS:
        raise Http404
    done, failures = _decide(request, [enrollment], action)
    _report(request, done, 0 if done else 1, failures, action)
    return redirect(_back(request, reverse('cohort_admin_enrollments', args=[enrollment.cohort_id])))


@moderator_required
def enrollment_bulk(request, pk):
    cohort = get_object_or_404(Cohort.objects.available(), pk=pk)
    if request.method == 'GET':
        enrollments = cohort.enrollments.select_related('user__participant_profile', 'decided_by')
        status_filter = request.GET.get('status', '')
        if status_filter in Enrollment.Status.values:
            enrollments = enrollments.filter(status=status_filter)
        page_obj, querystring = paginate(request, enrollments, per_page=50)
        counts = dict(cohort.enrollments.values_list('status').annotate(n=Count('id')))
        return render(request, 'courses/admin/cohort_enrollments.html', {
            'cohort': cohort, 'page_obj': page_obj, 'querystring': querystring,
            'status_filter': status_filter, 'total': sum(counts.values()),
            'statuses': [(value, label, counts.get(value, 0)) for value, label in Enrollment.Status.choices],
        })
    action = request.POST.get('action')
    if action not in ACTION_LABELS:
        messages.error(request, "Action inconnue.")
        return redirect('cohort_admin_enrollments', pk=pk)
    selected = list(cohort.enrollments.filter(pk__in=request.POST.getlist('ids')).select_related('user'))
    done, failures = _decide(request, selected, action)
    _report(request, done, len(selected) - done, failures, action)
    return redirect(_back(request, reverse('cohort_admin_enrollments', args=[pk])))
