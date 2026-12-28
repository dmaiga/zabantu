"""Page publique « Formations »."""
from django.shortcuts import render

from ..models import Cohort, Enrollment


def training_list(request):
    cohorts = Cohort.objects.open().prefetch_related('courses').order_by('closes_on')
    mine = {}
    if request.user.is_authenticated:
        mine = dict(Enrollment.objects.filter(user=request.user, cohort__in=cohorts).values_list('cohort_id', 'status'))
    for cohort in cohorts:
        cohort.my_status = mine.get(cohort.pk)
    return render(request, 'courses/public/training_list.html', {'cohorts': cohorts})
