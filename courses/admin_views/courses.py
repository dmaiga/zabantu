"""Cours et fichiers."""
from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from users.listing import paginate
from users.permissions import moderator_required

from ..forms import CourseFileTitleForm, CourseFilesForm, CourseForm
from ..models import Course, CourseFile
from .common import _form_page


@moderator_required
def course_list(request):
    courses = (Course.objects.annotate(
        n_files=Count('files', distinct=True),
        n_cohorts=Count('cohorts', filter=Q(cohorts__deleted_at=None), distinct=True),
    )
               .order_by('title'))
    query = request.GET.get('q', '').strip()
    if query:
        courses = courses.filter(Q(title__icontains=query) | Q(summary__icontains=query))
    page_obj, querystring = paginate(request, courses)
    return render(request, 'courses/admin/course_list.html', {'page_obj': page_obj, 'querystring': querystring, 'query': query})


@moderator_required
def course_create(request):
    form = CourseForm(request.POST or None)
    if form.is_valid():
        course = form.save(commit=False)
        course.created_by = request.user
        course.save()
        messages.success(request, "Cours créé. Ajoutez maintenant ses fichiers.")
        return redirect('course_admin_detail', pk=course.pk)
    return _form_page(request, form, "Nouveau cours", reverse('course_admin_list'),
                      "Les fichiers s'ajoutent ensuite, depuis la fiche du cours.")


@moderator_required
def course_update(request, pk):
    course = get_object_or_404(Course, pk=pk)
    form = CourseForm(request.POST or None, instance=course)
    if form.is_valid():
        form.save()
        messages.success(request, "Cours mis à jour.")
        return redirect('course_admin_detail', pk=course.pk)
    return _form_page(request, form, f"Modifier « {course.title} »", reverse('course_admin_detail', args=[pk]))


@moderator_required
def course_detail(request, pk):
    course = get_object_or_404(Course, pk=pk)
    files_form = CourseFilesForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and files_form.is_valid():
        start = course.files.count()
        for index, upload in enumerate(files_form.cleaned_data['files']):
            CourseFile.objects.create(course=course, file=upload, order=start + index)
        messages.success(request, f"{len(files_form.cleaned_data['files'])} fichier(s) ajouté(s).")
        return redirect('course_admin_detail', pk=pk)
    return render(request, 'courses/admin/course_detail.html', {
        'course': course, 'files_form': files_form, 'cohorts': course.cohorts.filter(deleted_at=None)})


@require_POST
@moderator_required
def course_file_update(request, pk):
    item = get_object_or_404(CourseFile, pk=pk)
    form = CourseFileTitleForm(request.POST, instance=item)
    if form.is_valid():
        form.save()
        messages.success(request, "Fichier mis à jour.")
    else:
        messages.error(request, "Titre ou ordre invalide.")
    return redirect('course_admin_detail', pk=item.course_id)


@require_POST
@moderator_required
def course_file_delete(request, pk):
    item = get_object_or_404(CourseFile, pk=pk)
    course_id, name = item.course_id, item.display_name
    item.file.delete(save=False)
    item.delete()
    messages.success(request, f"Fichier « {name} » supprimé.")
    return redirect('course_admin_detail', pk=course_id)


@require_POST
@moderator_required
def course_delete(request, pk):
    course = get_object_or_404(Course, pk=pk)
    for item in course.files.all():
        item.file.delete(save=False)
    title = course.title
    course.delete()
    messages.success(request, f"Cours « {title} » supprimé avec ses fichiers.")
    return redirect('course_admin_list')
