"""Espace participant : tableau de bord, cours, publications, profil et adhésion."""
import mimetypes

from django.contrib import messages
from django.db.models import Count, Prefetch, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _

from site_web.models import MembershipApplication
from users.listing import paginate

from ..backends import has_space
from ..forms import EnrollmentForm, MemberPublicProfileForm, MembershipLightForm, ParticipantProfileForm
from ..models import Cohort, Course, CourseFile, CourseFileDownload, Enrollment, ParticipantProfile
from .access import _login_url, _space, course_access_required, space_required


def _accepted(user):
    """Inscriptions acceptées dont l'accès aux cours est ouvert."""
    today = timezone.localdate()
    not_started = Q(cohort__access_starts_on__gt=today)
    expired = Q(cohort__access_type=Cohort.AccessType.LIMITED, cohort__access_ends_on__lt=today)
    return (Enrollment.objects.filter(user=user, status=Enrollment.Status.ACCEPTED, cohort__deleted_at=None)
            .exclude(not_started | expired)
            .select_related('cohort')
            .prefetch_related(Prefetch('cohort__courses', queryset=Course.objects.prefetch_related('files'))))


def _open_cohorts_for(user):
    cohorts = list(Cohort.objects.open().prefetch_related('courses').order_by('closes_on'))
    mine = dict(Enrollment.objects.filter(user=user, cohort__in=cohorts).values_list('cohort_id', 'status'))
    for cohort in cohorts:
        cohort.my_status = mine.get(cohort.pk)
    return [cohort for cohort in cohorts if cohort.my_status != Enrollment.Status.REVOKED]


def _membership(user):
    """État de l'adhésion du compte : 'member', 'pending', 'rejected', ou None (aucune demande)."""
    if user.role in ('membre', 'moderateur', 'admin'):
        return 'member'
    application = MembershipApplication.objects.filter(email__iexact=user.email).order_by('-created_at').first()
    if application is None:
        return None
    return {'pending': 'pending', 'approved': 'member'}.get(application.status, 'rejected')


@space_required
def dashboard(request):
    user = request.user
    accepted = list(_accepted(user))
    courses = [course for enrollment in accepted for course in enrollment.cohort.courses.all()]
    open_cohorts = _open_cohorts_for(user)
    return _space(request, 'courses/space/dashboard.html', {
        'accepted': accepted,
        'courses': courses[:6],
        'course_count': len(courses),
        'pending': Enrollment.objects.filter(user=user, status=Enrollment.Status.PENDING).select_related('cohort'),
        'available': [c for c in open_cohorts if not c.my_status],
        'membership': _membership(user),
    }, active='dashboard')


@space_required
def my_courses(request):
    return _space(request, 'courses/space/courses.html', {'accepted': _accepted(request.user)}, active='courses')


@course_access_required
def course_detail(request, pk):
    course = get_object_or_404(Course.objects.prefetch_related('files'), pk=pk)
    if not course.is_accessible_by(request.user):
        raise Http404
    if not has_space(request.user):   # aperçu d'un modérateur
        return render(request, 'courses/space/course_detail.html', {'course': course, 'preview': True})
    return _space(request, 'courses/space/course_detail.html', {'course': course}, active='courses')


@course_access_required
def course_file(request, pk):
    """Lecture sécurisée d'un fichier dans le navigateur, après contrôle de l'accès."""
    item = get_object_or_404(CourseFile.objects.select_related('course'), pk=pk)
    if not item.course.is_accessible_by(request.user):
        raise Http404
    try:
        handle = item.file.open('rb')
    except FileNotFoundError:
        raise Http404
    if has_space(request.user):   # assiduité, visible dans la fiche du participant (l'équipe n'est pas comptée)
        CourseFileDownload.objects.create(user=request.user, course_file=item)
    content_type = mimetypes.guess_type(item.filename)[0] or 'application/octet-stream'
    # La lecture est le comportement par défaut ; le lecteur du navigateur laisse ensuite
    # l'utilisateur télécharger le document s'il le souhaite.
    response = FileResponse(handle, as_attachment=request.GET.get('download') == '1', filename=item.filename, content_type=content_type)
    response['X-Robots-Tag'] = 'noindex'
    response['Cache-Control'] = 'private, no-store'
    return response


@space_required
def my_trainings(request):
    enrollments = (Enrollment.objects.filter(user=request.user)
                   .select_related('cohort').prefetch_related('cohort__courses'))
    return _space(request, 'courses/space/trainings.html', {
        'open_cohorts': _open_cohorts_for(request.user), 'enrollments': enrollments}, active='trainings')


@space_required
def publications(request):
    """Publications publiques, consultables sans quitter l'espace participant (mêmes contenus que le site public :
    uniquement celles déjà publiées, même filtre, même recherche)."""
    from articles.models import Article, Guelekan
    from site_web.views.publications import CATEGORY_LABELS, PUBLICATION_ORDER, _search

    current_filter = request.GET.get('type', '')
    search_query = request.GET.get('q', '').strip()

    if current_filter == 'guelekan':
        items = Guelekan.objects.filter(status='published')
        if search_query:
            items = items.filter(_search(search_query, Guelekan.TRANSLATED_FIELDS))
        items = items.order_by(*PUBLICATION_ORDER)
    else:
        items = Article.objects.filter(status='published')
        if current_filter:
            items = items.filter(article_type=current_filter)
        if search_query:
            items = items.filter(_search(search_query, Article.TRANSLATED_FIELDS))
        items = items.order_by(*PUBLICATION_ORDER).prefetch_related('authors')

    type_counts = dict(Article.objects.filter(status='published').values('article_type')
                       .annotate(n=Count('id')).values_list('article_type', 'n'))
    page_obj, querystring = paginate(request, items, per_page=12)
    return _space(request, 'courses/space/publications.html', {
        'page_obj': page_obj, 'querystring': querystring, 'current_filter': current_filter,
        'search_query': search_query, 'is_guelekan': current_filter == 'guelekan',
        'guelekan_count': Guelekan.objects.filter(status='published').count(),
        'category_data': [(key, label, type_counts.get(key, 0)) for key, label in CATEGORY_LABELS.items()],
        'total_count': sum(type_counts.values()),
    }, active='publications')


@space_required
def publication_detail(request, slug):
    """Détail d'une publication, sans quitter l'espace participant (même contenu que la page publique)."""
    from articles.models import Article
    article = get_object_or_404(Article, slug=slug, status='published')
    return _space(request, 'courses/space/publication_detail.html', {
        'article': article, 'authors': article.authors.all()}, active='publications')


@space_required
def guelekan_detail(request, slug):
    """Détail d'un séminaire Gɛlɛkan, sans quitter l'espace participant (même contenu que la page publique,
    hors galerie photo : réservée au site public)."""
    from articles.models import Guelekan
    guelekan = get_object_or_404(Guelekan, slug=slug, status='published')
    return _space(request, 'courses/space/guelekan_detail.html', {'guelekan': guelekan}, active='publications')


def enroll(request, pk):
    cohort = get_object_or_404(Cohort.objects.open().prefetch_related('courses'), pk=pk)
    if not request.user.is_authenticated:
        messages.info(request, _("Connectez-vous ou créez un compte gratuit pour vous inscrire."))
        return redirect(_login_url(request))
    if not has_space(request.user):
        messages.info(request, _("Les inscriptions aux formations se font avec un compte participant."))
        return redirect('training_list')
    if Enrollment.objects.filter(cohort=cohort, user=request.user).exists():
        messages.info(request, _("Vous êtes déjà inscrit(e) à cette formation : suivez votre demande dans « Mes formations »."))
        return redirect('participant_trainings')
    form = EnrollmentForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        enrollment = form.save(commit=False)
        enrollment.cohort, enrollment.user = cohort, request.user
        enrollment.save()
        ParticipantProfile.objects.filter(user=request.user).update(language=request.LANGUAGE_CODE)
        messages.success(request, _("Votre demande est envoyée. Vous recevrez la réponse de l'équipe par e-mail."))
        return redirect('participant_trainings')
    return _space(request, 'courses/space/enroll.html', {'cohort': cohort, 'form': form}, active='trainings')


@space_required
def profile(request):
    """Deux formulaires distincts sur la même page : le profil participant (toujours modifiable) et, une fois
    l'adhésion validée, le profil public affiché sur la page des membres. Chacun se soumet séparément."""
    posting_member_form = request.method == 'POST' and 'public_profile' in request.POST

    form = ParticipantProfileForm(request.POST if request.method == 'POST' and not posting_member_form else None,
                                  instance=request.user.participant_profile)
    if form.is_bound and form.is_valid():
        form.save()
        messages.success(request, _("Votre profil est enregistré."))
        return redirect('participant_profile')

    member_form = None
    if _membership(request.user) == 'member':
        member_form = MemberPublicProfileForm(request.POST if posting_member_form else None,
                                              request.FILES if posting_member_form else None,
                                              instance=request.user)
        if member_form.is_bound and member_form.is_valid():
            member_form.save()
            messages.success(request, _("Votre profil public est enregistré."))
            return redirect('participant_profile')

    return _space(request, 'courses/space/profile.html', {
        'form': form, 'member_form': member_form,
        'editing_public_profile': member_form is not None and (member_form.is_bound or request.GET.get('modifier') == 'profil'),
    }, active='profile')


@space_required
def membership(request):
    state = _membership(request.user)
    form = None
    if state is None:
        form = MembershipLightForm(request.POST or None, request.FILES or None,
                                   initial={'institution': request.user.participant_profile.organization})
        if request.method == 'POST' and form.is_valid():
            from site_web import mailing as site_mailing
            application = form.save(request.user, request.LANGUAGE_CODE)
            site_mailing.send_application_received(application)
            messages.success(request, _("Votre demande d'adhésion est envoyée. L'équipe vous répondra par e-mail."))
            return redirect('participant_membership')
    return _space(request, 'courses/space/membership.html', {'state': state, 'form': form}, active='membership')
