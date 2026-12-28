"""Participants."""
from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, render

from users.listing import paginate
from users.permissions import moderator_required

from ..models import CourseFileDownload, Enrollment
from .common import _back_get

User = get_user_model()


@moderator_required
def participant_list(request):
    participants = (User.objects.filter(participant_profile__isnull=False).select_related('participant_profile')
                    .annotate(n_enrollments=Count('enrollments')).order_by('-date_joined'))
    query = request.GET.get('q', '').strip()
    if query:
        participants = participants.filter(Q(nom__icontains=query) | Q(prenom__icontains=query) | Q(email__icontains=query)
                                           | Q(participant_profile__organization__icontains=query))
    page_obj, querystring = paginate(request, participants)
    return render(request, 'courses/admin/participant_list.html',
                  {'page_obj': page_obj, 'querystring': querystring, 'query': query})


@moderator_required
def participant_detail(request, pk):
    """Fiche d'un participant pour décider : profil, chaque demande en entier, historique des formations,
    assiduité (téléchargements des documents de cours), adhésion."""
    from site_web.models import MembershipApplication
    person = get_object_or_404(User.objects.select_related('participant_profile'), pk=pk,
                               participant_profile__isnull=False)
    enrollments = list(person.enrollments.filter(cohort__deleted_at=None).select_related('cohort', 'decided_by')
                       .prefetch_related('cohort__courses__files'))
    downloads = CourseFileDownload.objects.filter(user=person)
    by_file = {}
    for course_file_id, downloaded_at in downloads.values_list('course_file_id', 'downloaded_at'):
        count, last = by_file.get(course_file_id, (0, None))
        by_file[course_file_id] = (count + 1, max(last, downloaded_at) if last else downloaded_at)
    progress = []   # par cours accessible : fichiers ouverts / fichiers du cours, dernier téléchargement
    seen = set()
    for enrollment in enrollments:
        if enrollment.status != Enrollment.Status.ACCEPTED:
            continue
        for course in enrollment.cohort.courses.all():
            if course.pk in seen:
                continue
            seen.add(course.pk)
            files = list(course.files.all())
            opened = [by_file[f.pk] for f in files if f.pk in by_file]
            progress.append({
                'course': course, 'cohort': enrollment.cohort, 'files': len(files), 'opened': len(opened),
                'downloads': sum(n for n, _last in opened), 'last': max((last for _n, last in opened), default=None),
            })
    return render(request, 'courses/admin/participant_detail.html', {
        'person': person,
        'profile': person.participant_profile,
        'enrollments': enrollments,
        'highlight': request.GET.get('inscription', ''),
        'progress': progress,
        'download_count': downloads.count(),
        'last_download': downloads.values_list('downloaded_at', flat=True).first(),
        'applications': MembershipApplication.objects.filter(email__iexact=person.email).order_by('-created_at'),
        'back': _back_get(request),
    })
