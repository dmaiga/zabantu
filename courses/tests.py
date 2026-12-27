"""Lot 5 : formations (comptes participants, cours, cohortes, inscriptions, annonces)."""
import re
import shutil
import tempfile
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.utils import timezone, translation

from site_web.tests_helpers import human
from users.testing import make_user

from articles.models import Article, Guelekan

from . import mailing
from .models import Cohort, CohortAnnouncement, Course, CourseFile, Enrollment, ParticipantProfile

User = get_user_model()
_PRIVATE = tempfile.mkdtemp()
PASSWORD = 'Un-mot-de-passe-solide-42'


def en(name, *args):
    with translation.override('en'):
        return reverse(name, args=args)


def participant(email='awa@example.org', language='fr', active=True, notify=True):
    user = User.objects.create_user(username=email, email=email, password=PASSWORD, prenom='Awa', nom='Traoré',
                                    role='participant', is_active=active)
    ParticipantProfile.objects.create(user=user, status='professionnel', organization='ONG Sahel',
                                      language=language, notify_cohorts=notify)
    return user


def cohort(name='Méthodes quantitatives', days_open=(-1, 10), **kw):
    today = timezone.localdate()
    return Cohort.objects.create(name=name, opens_on=today + timedelta(days=days_open[0]),
                                 closes_on=today + timedelta(days=days_open[1]),
                                 access_starts_on=kw.pop('access_starts_on', today), **kw)


def pdf(name='cours.pdf'):
    return SimpleUploadedFile(name, b'%PDF-1.4 test', content_type='application/pdf')


SIGNUP = {'prenom': 'Moussa', 'nom': 'Diarra', 'email': 'Moussa@Example.org', 'status': 'professionnel',
          'organization': 'Banque', 'password1': PASSWORD, 'password2': PASSWORD, 'consent': 'on'}


class SignupAndLoginTests(TestCase):
    def test_signup_creates_an_inactive_participant_and_sends_the_confirmation(self):
        r = self.client.post(reverse('participant_signup'), human(SIGNUP))
        self.assertRedirects(r, reverse('participant_signup_done'))
        user = User.objects.get(email='moussa@example.org')
        self.assertEqual((user.role, user.is_active, user.username), ('participant', False, 'moussa@example.org'))
        self.assertEqual((user.participant_profile.status, user.participant_profile.language), ('professionnel', 'fr'))
        self.assertEqual(mail.outbox[-1].subject, 'Confirmez votre compte Zabantu')
        link = re.search(r'http://testserver(/zabantu/compte/confirmer/[^"]+/)', mail.outbox[-1].alternatives[0][0]).group(1)
        r = self.client.get(link)
        self.assertRedirects(r, reverse('participant_space'))
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.client.logout()
        r = self.client.get(link)                                # lien à usage unique
        self.assertRedirects(r, reverse('login'))

    def test_signup_from_the_english_site(self):
        self.client.post(en('participant_signup'), human(SIGNUP))
        self.assertEqual(User.objects.get().participant_profile.language, 'en')
        self.assertEqual(mail.outbox[-1].subject, 'Confirm your Zabantu account')
        self.assertIn('/en/zabantu/compte/confirmer/', mail.outbox[-1].alternatives[0][0])

    def test_signup_keeps_the_training_destination_until_confirmation(self):
        destination = reverse('training_enroll', args=[42])
        self.client.post(reverse('participant_signup'), {**human(SIGNUP), 'next': destination})
        user = User.objects.get()
        token = mailing.confirmation_token.make_token(user)
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        self.assertRedirects(self.client.get(reverse('participant_confirm', args=[uid, token])), destination,
                             fetch_redirect_response=False)

    def test_signup_rejects_an_external_destination(self):
        self.client.post(reverse('participant_signup'), {**human(SIGNUP), 'next': 'https://example.net/steal'})
        user = User.objects.get()
        token = mailing.confirmation_token.make_token(user)
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        self.assertRedirects(self.client.get(reverse('participant_confirm', args=[uid, token])),
                             reverse('participant_space'))

    def test_email_already_used(self):
        User.objects.filter(pk=make_user('membre').pk).update(email='moussa@example.org')
        r = self.client.post(reverse('participant_signup'), human(SIGNUP))
        self.assertContains(r, 'Un compte existe déjà avec cette adresse')

    def test_single_login_sends_participants_to_their_space(self):
        participant(active=False)
        r = self.client.post(reverse('login'), {'identifier': 'awa@example.org', 'password': PASSWORD})
        self.assertContains(r, "pas encore confirmée")
        User.objects.filter(email='awa@example.org').update(is_active=True)
        r = self.client.post(reverse('login'), {'identifier': 'AWA@example.org', 'password': PASSWORD})
        self.assertRedirects(r, reverse('participant_space'))

    def test_single_login_sends_the_team_to_the_backoffice(self):
        User.objects.filter(pk=make_user('moderateur').pk).update(email='modo@example.org')
        for identifier in ('modo@example.org', User.objects.get(email='modo@example.org').username):
            self.client.logout()
            r = self.client.post(reverse('login'), {'identifier': identifier, 'password': 'secret-pass-123'})
            self.assertRedirects(r, reverse('dashboard'), fetch_redirect_response=False, msg_prefix=identifier)

    def test_old_participant_login_address_redirects(self):
        self.assertRedirects(self.client.get('/en/zabantu/compte/connexion/?next=/x/'), '/en/zabantu/connexion/?next=/x/',
                             fetch_redirect_response=False)

    def test_password_reset_email_points_to_the_public_pages(self):
        participant()
        self.client.post(en('participant_password_reset'), {'email': 'awa@example.org'})
        self.assertIn('/en/zabantu/compte/mot-de-passe/', mail.outbox[-1].body)


class ParticipantIsolationTests(TestCase):
    def setUp(self):
        self.user = participant()
        self.client.force_login(self.user, backend='courses.backends.ParticipantBackend')

    def test_participant_cannot_enter_the_backoffice(self):
        for path in ('/users/dashboard/', reverse('article_create'), reverse('event_list'), reverse('course_admin_list')):
            r = self.client.get(path)
            self.assertRedirects(r, reverse('participant_space'), msg_prefix=path)

    def test_participant_is_never_shown_as_a_member_or_author(self):
        self.assertNotContains(self.client.get(reverse('public_member_list')), 'Traoré')
        from articles.forms import ArticleForm
        self.assertNotIn(self.user, ArticleForm().fields['authors'].queryset)
        moderator = make_user('moderateur')
        self.client.force_login(moderator)
        self.assertNotContains(self.client.get(reverse('user_list')), 'awa@example.org')
        self.assertContains(self.client.get(reverse('participant_admin_list')), 'awa@example.org')

    def test_navbar_shows_my_space(self):
        self.assertContains(self.client.get(reverse('home')), 'Mon espace')

    def test_space_is_a_separate_area_with_its_own_sidebar(self):
        for name in ('participant_space', 'participant_courses', 'participant_trainings', 'participant_profile',
                     'participant_password', 'participant_membership'):
            r = self.client.get(reverse(name))
            self.assertContains(r, 'class="sp-side"', msg_prefix=name)
            self.assertNotContains(r, 'class="zabantu-footer', msg_prefix=name)   # pas l'habillage du site public

    def test_password_change_keeps_the_session(self):
        r = self.client.post(reverse('participant_password'), {
            'old_password': PASSWORD, 'new_password1': 'Encore-plus-solide-77', 'new_password2': 'Encore-plus-solide-77'})
        self.assertRedirects(r, reverse('participant_profile'))
        self.assertEqual(self.client.get(reverse('participant_space')).status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Encore-plus-solide-77'))

    def test_profile_updates_identity(self):
        self.client.post(reverse('participant_profile'), {'prenom': 'Awa', 'nom': 'Keïta', 'status': 'chercheur',
                                                          'organization': 'USSGB', 'notify_cohorts': 'on'})
        self.user.refresh_from_db()
        self.assertEqual((self.user.nom, self.user.participant_profile.organization), ('KEÏTA', 'USSGB'))


class TrainingPagesTests(TestCase):
    def test_only_open_cohorts_are_listed_and_linked(self):
        cohort('Ouverte')
        cohort('Plus tard', days_open=(5, 20))
        cohort('Terminée', days_open=(-20, -1))
        r = self.client.get(reverse('training_list'))
        self.assertContains(r, 'Ouverte')
        self.assertNotContains(r, 'Plus tard')
        self.assertNotContains(r, 'Terminée')
        home = self.client.get(reverse('home'))
        self.assertContains(home, 'class="nav-open-pill"')                 # pastille dans le menu À propos
        self.assertContains(home, "Voir les formations et s'inscrire")      # section de l'accueil
        self.assertContains(home, 'Ouverte<small>')                         # la cohorte ouverte y est listée
        self.assertNotContains(home, 'Plus tard<small>')

    def test_no_link_or_banner_without_open_cohort(self):
        cohort('Plus tard', days_open=(5, 20))
        home = self.client.get(reverse('home'))
        self.assertContains(home, 'class="dropdown-item nav-trainings"')   # entrée permanente du menu
        self.assertNotContains(home, 'class="nav-open-pill"')
        self.assertContains(home, 'id="formations"')                      # section toujours présente
        self.assertContains(home, 'Prochaines formations')

    def test_english_name_on_the_english_page(self):
        cohort('Méthodes', name_en='Methods', description_en='Course for researchers')
        self.assertContains(self.client.get(en('training_list')), 'Methods')


class EnrollmentTests(TestCase):
    def setUp(self):
        self.cohort = cohort()
        self.user = participant()

    def test_anonymous_visitor_is_sent_to_login_then_back(self):
        url = reverse('training_enroll', args=[self.cohort.pk])
        r = self.client.get(url)
        self.assertRedirects(r, f"{reverse('login')}?next={url.replace('/', '%2F')}")

    def test_participant_enrolls_once(self):
        self.client.force_login(self.user, backend='courses.backends.ParticipantBackend')
        url = reverse('training_enroll', args=[self.cohort.pk])
        r = self.client.post(url, {'motivation': 'Renforcer mes analyses', 'expectations': ''})
        self.assertRedirects(r, reverse('participant_trainings'))
        self.assertEqual(Enrollment.objects.get().status, 'pending')
        self.assertRedirects(self.client.get(url), reverse('participant_trainings'))   # déjà inscrit
        self.assertEqual(Enrollment.objects.count(), 1)
        self.assertContains(self.client.get(reverse('training_list')), 'Demande en attente')

    def test_motivation_word_limit(self):
        self.client.force_login(self.user, backend='courses.backends.ParticipantBackend')
        r = self.client.post(reverse('training_enroll', args=[self.cohort.pk]), {'motivation': 'mot ' * 151})
        self.assertContains(r, 'Maximum 150 mots.')

    def test_closed_cohort_refuses_enrollment(self):
        closed = cohort('Terminée', days_open=(-20, -1))
        self.client.force_login(self.user, backend='courses.backends.ParticipantBackend')
        self.assertEqual(self.client.get(reverse('training_enroll', args=[closed.pk])).status_code, 404)


@override_settings(PRIVATE_MEDIA_ROOT=_PRIVATE)
class DecisionsAndAccessTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(_PRIVATE, ignore_errors=True)

    def setUp(self):
        self.course = Course.objects.create(title='Économétrie appliquée')
        self.file = CourseFile.objects.create(course=self.course, file=pdf('econometrie.pdf'))
        self.cohort = cohort()
        self.cohort.courses.add(self.course)
        self.user = participant(language='en')
        self.enrollment = Enrollment.objects.create(cohort=self.cohort, user=self.user, motivation='x')
        self.moderator = make_user('moderateur')

    def _as_participant(self):
        self.client.force_login(self.user, backend='courses.backends.ParticipantBackend')

    def test_course_files_are_stored_outside_media(self):
        path = Path(self.file.file.path)
        self.assertTrue(str(path).startswith(_PRIVATE))
        self.assertFalse(str(path).startswith(str(settings.MEDIA_ROOT)))

    def test_pending_participant_has_no_access(self):
        self._as_participant()
        self.assertEqual(self.client.get(reverse('participant_course', args=[self.course.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('participant_course_file', args=[self.file.pk])).status_code, 404)

    def test_accept_gives_access_and_sends_an_email_in_the_participant_language(self):
        self.client.force_login(self.moderator)
        self.client.post(reverse('enrollment_admin_action', args=[self.enrollment.pk, 'accept']))
        self.enrollment.refresh_from_db()
        self.assertEqual((self.enrollment.status, self.enrollment.decided_by), ('accepted', self.moderator))
        self.assertEqual(mail.outbox[-1].subject, 'Your enrolment in “Méthodes quantitatives” has been accepted')
        self._as_participant()
        self.assertContains(self.client.get(reverse('participant_space')), 'Économétrie appliquée')
        r = self.client.get(reverse('participant_course_file', args=[self.file.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertIn('inline; filename="econometrie.pdf"', r['Content-Disposition'])
        self.assertEqual(b''.join(r.streaming_content), b'%PDF-1.4 test')

    def test_accepted_participant_waits_until_cohort_access_start(self):
        self.cohort.access_starts_on = timezone.localdate() + timedelta(days=3)
        self.cohort.save(update_fields=['access_starts_on'])
        self.enrollment.decide('accept', self.moderator)
        self._as_participant()
        self.assertEqual(self.client.get(reverse('participant_course', args=[self.course.pk])).status_code, 404)
        response = self.client.get(reverse('participant_trainings'))
        self.assertContains(response, 'Accès à venir')
        self.assertContains(response, 'Accès aux cours à partir du')

    def test_revoke_removes_access(self):
        self.enrollment.decide('accept', self.moderator)
        self.client.force_login(self.moderator)
        self.client.post(reverse('enrollment_admin_action', args=[self.enrollment.pk, 'revoke']))
        self._as_participant()
        self.assertEqual(self.client.get(reverse('participant_course_file', args=[self.file.pk])).status_code, 404)

    def test_revoked_training_remains_visible_without_course_access(self):
        self.enrollment.decide('accept', self.moderator)
        self.enrollment.decide('revoke', self.moderator)
        self._as_participant()
        response = self.client.get(reverse('participant_trainings'))
        self.assertContains(response, self.cohort.name)
        self.assertContains(response, self.enrollment.get_status_display())
        self.assertNotContains(response, reverse('participant_course', args=[self.course.pk]))

    def test_accepted_training_links_to_its_course(self):
        self.enrollment.decide('accept', self.moderator)
        self._as_participant()
        response = self.client.get(reverse('participant_trainings'))
        self.assertContains(response, reverse('participant_course', args=[self.course.pk]))
        self.assertContains(response, self.course.title)

    def test_bulk_decision_skips_impossible_transitions(self):
        other = Enrollment.objects.create(cohort=self.cohort, user=participant('b@example.org'), motivation='y')
        other.decide('reject', self.moderator)
        self.client.force_login(self.moderator)
        r = self.client.post(reverse('enrollment_admin_bulk', args=[self.cohort.pk]),
                             {'action': 'reject', 'ids': [self.enrollment.pk, other.pk]}, follow=True)
        self.assertContains(r, '1 inscription(s) refusée(s)')
        self.assertContains(r, '1 inscription(s) ignorée(s)')
        self.assertEqual(len(mail.outbox), 1)

    def test_other_participants_and_visitors_have_no_access(self):
        self.enrollment.decide('accept', self.moderator)
        self.client.force_login(participant('c@example.org'), backend='courses.backends.ParticipantBackend')
        self.assertEqual(self.client.get(reverse('participant_course_file', args=[self.file.pk])).status_code, 404)
        self.client.logout()
        r = self.client.get(reverse('participant_course_file', args=[self.file.pk]))
        self.assertEqual(r.status_code, 302)

    def test_staff_can_preview_courses(self):
        self.client.force_login(self.moderator)
        self.assertEqual(self.client.get(reverse('participant_course', args=[self.course.pk])).status_code, 200)

    def test_backoffice_pages_and_file_upload(self):
        self.client.force_login(self.moderator)
        for name, args in (('course_admin_list', []), ('course_admin_detail', [self.course.pk]),
                           ('cohort_admin_list', []), ('cohort_admin_detail', [self.cohort.pk]),
                           ('participant_admin_list', []), ('course_admin_create', []), ('cohort_admin_create', [])):
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 200, name)
        r = self.client.post(reverse('course_admin_detail', args=[self.course.pk]),
                             {'files': [pdf('a.pdf'), pdf('b.pdf')]})
        self.assertEqual(self.course.files.count(), 3)
        r = self.client.post(reverse('course_admin_detail', args=[self.course.pk]),
                             {'files': [SimpleUploadedFile('virus.exe', b'MZ')]})
        self.assertContains(r, 'virus.exe : Format non accepté')
        self.assertEqual(self.course.files.count(), 3)


class AnnouncementTests(TestCase):
    def test_opening_is_announced_once_to_participants_who_want_it(self):
        participant('a@example.org', language='en')
        participant('b@example.org', notify=False)
        participant('c@example.org', active=False)
        make_user('membre')
        cohort('Méthodes', name_en='Methods')
        cohort('Plus tard', days_open=(3, 10))
        call_command('send_pending_emails', stdout=open('/dev/null', 'w'))
        self.assertEqual([m.to for m in mail.outbox], [['a@example.org']])
        self.assertEqual(mail.outbox[0].subject, 'New training open: Methods')
        call_command('send_pending_emails', stdout=open('/dev/null', 'w'))
        self.assertEqual(len(mail.outbox), 1)                          # une seule fois
        self.assertEqual(CohortAnnouncement.objects.exclude(sent_at=None).count(), 1)

    def test_participant_can_turn_announcements_off(self):
        user = participant()
        self.client.force_login(user, backend='courses.backends.ParticipantBackend')
        self.client.post(reverse('participant_profile'), {'prenom': 'Awa', 'nom': 'Traoré', 'status': 'chercheur',
                                                          'organization': 'USSGB'})
        user.participant_profile.refresh_from_db()
        self.assertEqual((user.participant_profile.status, user.participant_profile.notify_cohorts), ('chercheur', False))


class CacheTests(TestCase):
    def test_participant_signup_does_not_reset_the_page_cache(self):
        from site_web import content_cache
        before = content_cache.content_version()
        participant()
        self.assertEqual(content_cache.content_version(), before)


class MembershipFromTheSpaceTests(TestCase):
    """Un participant demande l'adhésion depuis son espace (formulaire allégé) ; validé, il devient membre et garde
    son espace ; révoqué, il redevient participant."""

    def setUp(self):
        self.user = participant()
        self.client.force_login(self.user, backend='courses.backends.ParticipantBackend')

    def _apply(self):
        return self.client.post(reverse('participant_membership'), {
            'city_country': 'Bamako, Mali', 'institution': 'ONG Sahel', 'phone': '',
            'research_interests': 'Économie rurale', 'contribution': 'Participer aux séminaires', 'consent': 'on'})

    def test_light_form_creates_a_prefilled_application(self):
        from site_web.models import MembershipApplication
        r = self._apply()
        self.assertRedirects(r, reverse('participant_membership'))
        application = MembershipApplication.objects.get()
        self.assertEqual((application.full_name, application.email, application.academic_status, application.status),
                         ('Awa TRAORÉ', 'awa@example.org', 'professionnel', 'pending'))
        self.assertEqual(mail.outbox[-1].subject, "Votre demande d'adhésion à Zabantu")
        self.assertContains(self.client.get(reverse('participant_membership')), "Demande en cours d")

    def test_approval_makes_a_member_who_keeps_the_space_and_revocation_brings_back_a_participant(self):
        from site_web.models import MembershipApplication
        self._apply()
        application = MembershipApplication.objects.get()
        moderator = make_user('moderateur')
        application.approve(moderator, public=True)
        self.user.refresh_from_db()
        self.assertEqual((self.user.role, self.user.is_active), ('membre', True))
        self.assertContains(self.client.get(reverse('public_member_list')), 'TRAORÉ')
        self.client.logout()
        r = self.client.post(reverse('login'), {'identifier': 'awa@example.org', 'password': PASSWORD})
        self.assertRedirects(r, reverse('participant_space'))                    # l'espace reste accessible
        self.assertContains(self.client.get(reverse('participant_membership')), 'Vous êtes membre')
        application.revoke(moderator)
        self.user.refresh_from_db()
        self.assertEqual((self.user.role, self.user.is_active), ('participant', True))


class ProfileMembershipSectionTests(TestCase):
    """L'adhésion se suit depuis le tableau de bord ; ni « Mon profil » ni la barre latérale ne la répètent."""

    def setUp(self):
        self.user = participant()
        self.client.force_login(self.user, backend='courses.backends.ParticipantBackend')

    def test_membership_entry_is_hidden_from_the_sidebar_but_the_page_stays_reachable(self):
        # « Mes cours » n'a pas de bloc adhésion dans le contenu : seule la barre latérale, commune à tout
        # l'espace, pourrait y faire référence.
        response = self.client.get(reverse('participant_courses'))
        self.assertNotContains(response, 'Mon adhésion')
        self.assertNotContains(response, reverse('participant_membership'))
        self.assertEqual(self.client.get(reverse('participant_membership')).status_code, 200)

    def test_dashboard_leads_to_the_application_until_the_person_is_a_member(self):
        self.assertContains(self.client.get(reverse('participant_space')), reverse('participant_membership'))
        self.user.role = 'membre'
        self.user.save(update_fields=['role'])
        self.assertNotContains(self.client.get(reverse('participant_space')), reverse('participant_membership'))

    def test_dashboard_shows_pending_state(self):
        from site_web.models import MembershipApplication
        MembershipApplication.objects.create(full_name='Awa Traoré', email=self.user.email,
                                             academic_status='professionnel')
        self.assertContains(self.client.get(reverse('participant_space')), "en cours d'examen")

    def test_profile_does_not_repeat_the_membership_state(self):
        for role in ('participant', 'membre'):
            self.user.role = role
            self.user.save(update_fields=['role'])
            response = self.client.get(reverse('participant_profile'))
            self.assertNotContains(response, 'groupe de recherche')
            self.assertNotContains(response, reverse('participant_membership'))

    def test_pages_never_show_internal_moderation_comments(self):
        from site_web.models import MembershipApplication
        application = MembershipApplication.objects.create(full_name='Awa Traoré', email=self.user.email,
                                                            academic_status='professionnel')
        application.reject(make_user('moderateur'), comment='Motivation insuffisante : commentaire interne')
        for name in ('participant_profile', 'participant_space', 'participant_membership'):
            response = self.client.get(reverse(name))
            self.assertNotContains(response, 'Motivation insuffisante')
        self.assertContains(response, "pas été retenue")


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class MemberPublicProfileEditTests(TestCase):
    """Lot F (suite) : une fois membre, un participant peut modifier le profil public affiché sur la page
    des membres, directement depuis « Mon profil »."""

    def setUp(self):
        self.user = participant()
        self.user.role = 'membre'
        self.user.is_public = True
        self.user.save(update_fields=['role', 'is_public'])
        self.client.force_login(self.user, backend='courses.backends.ParticipantBackend')

    def test_hidden_member_is_told_the_profile_is_not_displayed(self):
        self.user.is_public = False
        self.user.save(update_fields=['is_public'])
        self.assertContains(self.client.get(reverse('participant_membership')), 'pas affiché sur le site')
        self.assertContains(self.client.get(reverse('participant_profile')), "que si l'équipe choisit d'afficher")

    def test_member_sees_the_current_public_profile_read_only_with_an_edit_button(self):
        self.user.bio = 'Économiste rurale.'
        self.user.save(update_fields=['bio'])
        response = self.client.get(reverse('participant_profile'))
        self.assertContains(response, 'Profil public')
        self.assertContains(response, 'Économiste rurale.')
        self.assertNotContains(response, 'enctype="multipart/form-data"')       # pas de formulaire par défaut
        self.assertContains(response, '?modifier=profil')                      # bouton « Modifier »

    def test_the_edit_button_reveals_the_form(self):
        response = self.client.get(reverse('participant_profile'), {'modifier': 'profil'})
        self.assertContains(response, 'enctype="multipart/form-data"')

    def test_non_member_does_not_see_the_public_profile_section(self):
        other = participant('b@example.org')
        self.client.force_login(other, backend='courses.backends.ParticipantBackend')
        response = self.client.get(reverse('participant_profile'))
        self.assertNotContains(response, 'Profil public')

    def test_bio_html_is_rendered_not_shown_as_raw_tags(self):
        self.user.bio = '<p>Texte en <strong>gras</strong>.</p>'
        self.user.save(update_fields=['bio'])
        response = self.client.get(reverse('participant_profile'))
        self.assertContains(response, '<strong>gras</strong>')
        self.assertNotContains(response, '&lt;strong&gt;')

    def test_current_photo_is_shown_without_edition(self):
        from site_web.tests import _png
        self.user.profile_picture = _png('awa.png')
        self.user.save()
        response = self.client.get(reverse('participant_profile'))
        self.assertContains(response, self.user.profile_picture.url)

    def test_member_updates_their_public_profile(self):
        from site_web.tests import _png
        r = self.client.post(reverse('participant_profile'), {
            'public_profile': '1', 'bio': 'Économiste rurale.',
            'social_linkedin': 'https://www.linkedin.com/in/awa', 'profile_picture': _png('awa.png')})
        self.assertRedirects(r, reverse('participant_profile'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.bio, 'Économiste rurale.')
        self.assertEqual(self.user.social_linkedin, 'https://www.linkedin.com/in/awa')
        self.assertTrue(self.user.profile_picture)
        self.assertContains(self.client.get(reverse('public_member_detail', args=[self.user.pk])), 'Économiste rurale.')

    def test_updating_the_public_profile_does_not_touch_the_participant_profile(self):
        self.client.post(reverse('participant_profile'), {'public_profile': '1', 'bio': 'x'})
        self.user.refresh_from_db()
        self.assertEqual(self.user.participant_profile.organization, 'ONG Sahel')   # inchangé (factory participant())


class EnrollmentActionSafetyTests(TestCase):
    def setUp(self):
        self.enrollment = Enrollment.objects.create(cohort=cohort(), user=participant(), motivation='x')
        self.client.force_login(make_user('moderateur'))

    def test_external_return_address_is_ignored(self):
        r = self.client.post(reverse('enrollment_admin_action', args=[self.enrollment.pk, 'accept']),
                             {'next': 'https://exemple.com/piege'})
        self.assertRedirects(r, reverse('cohort_admin_enrollments', args=[self.enrollment.cohort_id]),
                             fetch_redirect_response=False)

    def test_unknown_action_is_a_404(self):
        r = self.client.post(reverse('enrollment_admin_action', args=[self.enrollment.pk, 'supprimer']))
        self.assertEqual(r.status_code, 404)


@override_settings(PRIVATE_MEDIA_ROOT=_PRIVATE)
class CohortActivationTests(TestCase):
    def setUp(self):
        self.cohort = cohort('Méthodes')
        self.moderator = make_user('moderateur')

    def test_disabled_cohort_disappears_and_refuses_enrollment(self):
        self.client.force_login(self.moderator)
        self.client.post(reverse('cohort_admin_toggle', args=[self.cohort.pk]))
        self.cohort.refresh_from_db()
        self.assertFalse(self.cohort.is_active)
        self.assertContains(self.client.get(reverse('cohort_admin_list')), 'Désactivée')
        self.client.logout()
        self.assertNotContains(self.client.get(reverse('training_list')), 'Méthodes')
        self.client.force_login(participant(), backend='courses.backends.ParticipantBackend')
        self.assertEqual(self.client.get(reverse('training_enroll', args=[self.cohort.pk])).status_code, 404)
        self.assertEqual(mailing.queue_open_cohorts(), 0)                     # pas d'annonce automatique

    def test_accepted_participants_keep_their_courses(self):
        course = Course.objects.create(title='Cours')
        item = CourseFile.objects.create(course=course, file=pdf())
        self.cohort.courses.add(course)
        user = participant()
        Enrollment.objects.create(cohort=self.cohort, user=user, motivation='x').decide('accept', self.moderator)
        Cohort.objects.filter(pk=self.cohort.pk).update(is_active=False)
        self.client.force_login(user, backend='courses.backends.ParticipantBackend')
        self.assertEqual(self.client.get(reverse('participant_course_file', args=[item.pk])).status_code, 200)

    def test_soft_delete_hides_the_cohort_and_shows_cancelled_to_participant(self):
        course = Course.objects.create(title='Cours annulé')
        item = CourseFile.objects.create(course=course, file=pdf('annule.pdf'))
        self.cohort.courses.add(course)
        user = participant()
        enrollment = Enrollment.objects.create(cohort=self.cohort, user=user, motivation='x')
        enrollment.decide('accept', self.moderator)

        self.client.force_login(self.moderator)
        self.client.post(reverse('cohort_admin_delete', args=[self.cohort.pk]))
        self.cohort.refresh_from_db()
        self.assertIsNotNone(self.cohort.deleted_at)
        self.assertEqual(self.cohort.deleted_by, self.moderator)
        self.assertFalse(self.cohort.is_active)
        cohort_list = self.client.get(reverse('cohort_admin_list'))
        self.assertNotIn(self.cohort, cohort_list.context['page_obj'])
        self.assertEqual(self.client.get(reverse('cohort_admin_detail', args=[self.cohort.pk])).status_code, 404)

        self.client.force_login(user, backend='courses.backends.ParticipantBackend')
        response = self.client.get(reverse('participant_trainings'))
        self.assertContains(response, self.cohort.name)
        self.assertContains(response, 'Retirée')
        self.assertNotContains(response, reverse('participant_course', args=[course.pk]))
        self.assertEqual(self.client.get(reverse('participant_course_file', args=[item.pk])).status_code, 404)


@override_settings(PRIVATE_MEDIA_ROOT=_PRIVATE)
class AccessDurationTests(TestCase):
    """Lot C : durée d'accès aux ressources, indépendante des dates de candidature."""

    def setUp(self):
        self.course = Course.objects.create(title='Cours')
        self.file = CourseFile.objects.create(course=self.course, file=pdf())
        self.moderator = make_user('moderateur')

    def _accept(self, access_type=Cohort.AccessType.UNLIMITED, access_ends_on=None):
        training = cohort(access_type=access_type, access_ends_on=access_ends_on)
        training.courses.add(self.course)
        user = participant()
        Enrollment.objects.create(cohort=training, user=user, motivation='x').decide('accept', self.moderator)
        return training, user

    def test_unlimited_access_has_no_end_date(self):
        training, user = self._accept()
        self.client.force_login(user, backend='courses.backends.ParticipantBackend')
        self.assertEqual(self.client.get(reverse('participant_course_file', args=[self.file.pk])).status_code, 200)
        response = self.client.get(reverse('participant_trainings'))
        self.assertContains(response, 'illimité')

    def test_limited_access_is_available_before_the_end_date(self):
        tomorrow = timezone.localdate() + timedelta(days=1)
        training, user = self._accept(access_type=Cohort.AccessType.LIMITED, access_ends_on=tomorrow)
        self.client.force_login(user, backend='courses.backends.ParticipantBackend')
        self.assertEqual(self.client.get(reverse('participant_course_file', args=[self.file.pk])).status_code, 200)

    def test_limited_access_is_cut_after_the_end_date(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        training, user = self._accept(access_type=Cohort.AccessType.LIMITED, access_ends_on=yesterday)
        self.client.force_login(user, backend='courses.backends.ParticipantBackend')
        self.assertEqual(self.client.get(reverse('participant_course', args=[self.course.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('participant_course_file', args=[self.file.pk])).status_code, 404)
        response = self.client.get(reverse('participant_trainings'))
        self.assertContains(response, training.name)
        self.assertContains(response, 'Accès expiré')
        self.assertNotContains(response, reverse('participant_course', args=[self.course.pk]))

    def test_cohort_requires_an_end_date_when_access_is_limited(self):
        training = cohort(access_type=Cohort.AccessType.LIMITED)
        with self.assertRaises(ValidationError):
            training.full_clean()

    def test_unlimited_cohort_rejects_an_end_date(self):
        training = cohort(access_type=Cohort.AccessType.UNLIMITED, access_ends_on=timezone.localdate())
        with self.assertRaises(ValidationError):
            training.full_clean()

    def test_cohort_form_clears_the_end_date_when_access_becomes_unlimited(self):
        training = cohort(access_type=Cohort.AccessType.LIMITED, access_ends_on=timezone.localdate() + timedelta(days=5))
        self.client.force_login(self.moderator)
        data = {'name': training.name, 'description': '', 'opens_on': training.opens_on, 'closes_on': training.closes_on,
                'access_starts_on': training.closes_on,
                'access_type': Cohort.AccessType.UNLIMITED, 'access_ends_on': '', 'name_en': '', 'description_en': ''}
        self.client.post(reverse('cohort_admin_update', args=[training.pk]), data)
        training.refresh_from_db()
        self.assertEqual(training.access_type, Cohort.AccessType.UNLIMITED)
        self.assertIsNone(training.access_ends_on)


class SpacePublicationsTests(TestCase):
    """Lot D : les publications publiques, consultables depuis l'espace participant."""

    def setUp(self):
        self.user = participant()

    def _as_participant(self):
        self.client.force_login(self.user, backend='courses.backends.ParticipantBackend')

    def test_only_published_content_is_listed(self):
        Article.objects.create(title='Publiée', status='published', content='x', article_type='analyse')
        Article.objects.create(title='Brouillon', status='draft', content='x', article_type='analyse')
        Article.objects.create(title='Programmée', status='scheduled', content='x', article_type='analyse',
                               publish_at=timezone.now() + timedelta(days=1))
        self._as_participant()
        response = self.client.get(reverse('participant_publications'))
        self.assertContains(response, 'Publiée')
        self.assertNotContains(response, 'Brouillon')
        self.assertNotContains(response, 'Programmée')

    def test_search_and_type_filter(self):
        Article.objects.create(title='Étude Sahel', status='published', content='x', article_type='analyse')
        Article.objects.create(title='Rapport annuel', status='published', content='x', article_type='rapport')
        self._as_participant()
        response = self.client.get(reverse('participant_publications'), {'q': 'Sahel'})
        self.assertContains(response, 'Étude Sahel')
        self.assertNotContains(response, 'Rapport annuel')
        response = self.client.get(reverse('participant_publications'), {'type': 'rapport'})
        self.assertContains(response, 'Rapport annuel')
        self.assertNotContains(response, 'Étude Sahel')

    def test_guelekan_seminars_are_reachable_through_their_own_filter(self):
        Guelekan.objects.create(title='Séminaire test', content='x', status='published')
        self._as_participant()
        response = self.client.get(reverse('participant_publications'))
        self.assertNotContains(response, 'Séminaire test')
        response = self.client.get(reverse('participant_publications'), {'type': 'guelekan'})
        self.assertContains(response, 'Séminaire test')

    def test_pagination(self):
        for n in range(13):
            Article.objects.create(title=f'Article {n}', status='published', content='x', article_type='analyse')
        self._as_participant()
        response = self.client.get(reverse('participant_publications'))
        self.assertEqual(len(response.context['page_obj']), 12)
        self.assertContains(self.client.get(reverse('participant_publications'), {'page': 2}), 'Article')

    def test_the_page_is_still_reachable_by_address_though_hidden_from_the_sidebar(self):
        # Entrée masquée en attendant une décision (voir todo, LOT D) : la page reste joignable par son adresse.
        self._as_participant()
        self.assertNotContains(self.client.get(reverse('participant_space')), reverse('participant_publications'))
        self.assertEqual(self.client.get(reverse('participant_publications')).status_code, 200)

    def test_the_list_links_to_the_space_detail_pages_not_the_public_site(self):
        article = Article.objects.create(title='Étude Sahel', slug='etude-sahel', status='published', content='x',
                                         article_type='analyse')
        guelekan = Guelekan.objects.create(title='Séminaire test', content='x', status='published')
        self._as_participant()
        response = self.client.get(reverse('participant_publications'))
        self.assertContains(response, reverse('participant_publication_detail', args=[article.slug]))
        self.assertNotContains(response, reverse('public_article_detail', args=[article.slug]))
        response = self.client.get(reverse('participant_publications'), {'type': 'guelekan'})
        self.assertContains(response, reverse('participant_guelekan_detail', args=[guelekan.slug]))
        self.assertNotContains(response, reverse('public_guelekan_detail', args=[guelekan.slug]))


class SpacePublicationDetailTests(TestCase):
    """Lot D : détail d'une publication, sans quitter l'espace participant."""

    def setUp(self):
        self.user = participant()

    def _as_participant(self):
        self.client.force_login(self.user, backend='courses.backends.ParticipantBackend')

    def test_published_article_is_reachable(self):
        article = Article.objects.create(title='Étude Sahel', status='published', content='<p>Contenu</p>',
                                         article_type='analyse')
        self._as_participant()
        response = self.client.get(reverse('participant_publication_detail', args=[article.slug]))
        self.assertContains(response, 'Étude Sahel')
        self.assertContains(response, 'Contenu')

    def test_draft_or_scheduled_article_is_not_reachable(self):
        draft = Article.objects.create(title='Brouillon', status='draft', content='x', article_type='analyse')
        scheduled = Article.objects.create(title='Programmée', status='scheduled', content='x',
                                           article_type='analyse', publish_at=timezone.now() + timedelta(days=1))
        self._as_participant()
        self.assertEqual(self.client.get(reverse('participant_publication_detail', args=[draft.slug])).status_code, 404)
        self.assertEqual(self.client.get(reverse('participant_publication_detail', args=[scheduled.slug])).status_code, 404)

    def test_published_guelekan_is_reachable(self):
        guelekan = Guelekan.objects.create(title='Séminaire test', content='<p>Compte-rendu</p>', status='published')
        self._as_participant()
        response = self.client.get(reverse('participant_guelekan_detail', args=[guelekan.slug]))
        self.assertContains(response, 'Séminaire test')
        self.assertContains(response, 'Compte-rendu')

    def test_detail_pages_require_the_participant_space(self):
        article = Article.objects.create(title='Étude Sahel', status='published', content='x', article_type='analyse')
        r = self.client.get(reverse('participant_publication_detail', args=[article.slug]))
        self.assertEqual(r.status_code, 302)


@override_settings(PRIVATE_MEDIA_ROOT=_PRIVATE)
class ParticipantDetailTests(TestCase):
    def setUp(self):
        self.course = Course.objects.create(title='Économétrie')
        self.files = [CourseFile.objects.create(course=self.course, file=pdf(f'{n}.pdf')) for n in 'ab']
        self.old = cohort('Session 2025', days_open=(-60, -30))
        self.old.courses.add(self.course)
        self.new = cohort('Session 2026')
        self.user = participant()
        self.moderator = make_user('moderateur')
        Enrollment.objects.create(cohort=self.old, user=self.user, motivation='Ancienne').decide('accept', self.moderator)
        long_text = 'Je souhaite approfondir mes méthodes. ' * 80
        self.enrollment = Enrollment.objects.create(cohort=self.new, user=self.user, motivation=long_text)

    def test_cohort_detail_links_to_dedicated_enrollment_management(self):
        self.client.force_login(self.moderator)
        r = self.client.get(reverse('cohort_admin_detail', args=[self.new.pk]))
        self.assertContains(r, reverse('cohort_admin_enrollments', args=[self.new.pk]))
        self.assertNotContains(r, 'Examiner')

    def test_enrollment_management_page_contains_examiner_and_bulk_actions(self):
        self.client.force_login(self.moderator)
        r = self.client.get(reverse('cohort_admin_enrollments', args=[self.new.pk]))
        self.assertContains(r, 'Examiner')
        self.assertContains(r, 'Accepter')
        self.assertContains(r, 'Refuser')
        self.assertContains(r, 'Révoquer')
        self.assertContains(r, f"{reverse('participant_admin_detail', args=[self.user.pk])}?inscription={self.enrollment.pk}")
        self.assertNotContains(r, self.enrollment.motivation)                       # pas le texte entier

    def test_detail_shows_history_full_requests_and_assiduity(self):
        self.client.force_login(self.user, backend='courses.backends.ParticipantBackend')
        self.client.get(reverse('participant_course_file', args=[self.files[0].pk]))
        self.client.get(reverse('participant_course_file', args=[self.files[0].pk]))
        self.client.force_login(self.moderator)
        self.client.get(reverse('participant_course_file', args=[self.files[1].pk]))   # l'équipe n'est pas comptée
        r = self.client.get(reverse('participant_admin_detail', args=[self.user.pk]))
        self.assertContains(r, 'Session 2025')
        self.assertContains(r, 'Session 2026')
        self.assertContains(r, self.enrollment.motivation.strip()[:60])
        self.assertContains(r, '1 / 2')                                              # documents ouverts
        self.assertEqual(r.context['progress'][0]['downloads'], 2)

    def test_decision_from_the_detail_returns_to_it(self):
        self.client.force_login(self.moderator)
        detail = reverse('participant_admin_detail', args=[self.user.pk])
        r = self.client.post(reverse('enrollment_admin_action', args=[self.enrollment.pk, 'accept']), {'next': detail})
        self.assertRedirects(r, detail, fetch_redirect_response=False)
        self.enrollment.refresh_from_db()
        self.assertEqual(self.enrollment.status, 'accepted')


class CohortAnnouncementCampaignTests(TestCase):
    def setUp(self):
        from site_web.models import NewsletterSubscriber
        self.moderator = make_user('moderateur')
        self.client.force_login(self.moderator)
        previous = cohort('Session 2025', days_open=(-60, -30))
        self.former = participant('ancien@example.org', language='en')
        Enrollment.objects.create(cohort=previous, user=self.former, motivation='x')
        participant('jamais-inscrit@example.org')
        NewsletterSubscriber.objects.create(email='lecteur@example.org')
        NewsletterSubscriber.objects.create(email='ANCIEN@example.org')         # aussi ancien participant

    def test_creating_a_cohort_leads_to_the_announcement(self):
        today = timezone.localdate()
        r = self.client.post(reverse('cohort_admin_create'), {
            'name': 'Session 2026', 'description': 'Méthodes mixtes', 'opens_on': today + timedelta(days=7),
            'closes_on': today + timedelta(days=30), 'access_starts_on': today + timedelta(days=30),
            'access_type': Cohort.AccessType.UNLIMITED})
        new = Cohort.objects.get(name='Session 2026')
        self.assertRedirects(r, reverse('cohort_admin_announce', args=[new.pk]), fetch_redirect_response=False)
        r = self.client.get(reverse('cohort_admin_announce', args=[new.pk]))
        self.assertContains(r, 'Nouvelle formation Zabantu : Session 2026')        # objet prérempli
        self.assertContains(r, 'Méthodes mixtes')                                 # message prérempli

    def test_announcement_reaches_subscribers_and_former_participants_once(self):
        from site_web.models import NewsletterCampaign
        new = cohort('Session 2026', days_open=(7, 30))
        r = self.client.post(reverse('cohort_admin_announce', args=[new.pk]), {
            'subject': 'Session 2026 ouverte', 'message': '<p>Inscrivez-vous !</p>',
            'to_subscribers': 'on', 'to_participants': 'on'})
        self.assertRedirects(r, reverse('cohort_admin_detail', args=[new.pk]), fetch_redirect_response=False)
        to = sorted(m.to[0].lower() for m in mail.outbox)
        self.assertEqual(to, ['ancien@example.org', 'lecteur@example.org'])        # une seule fois chacun
        self.assertTrue(all(m.subject == 'Session 2026 ouverte' for m in mail.outbox))
        self.assertIn('Inscrivez-vous !', mail.outbox[0].alternatives[0][0])
        campaign = NewsletterCampaign.objects.get()
        self.assertEqual((campaign.status, campaign.content_object), ('sent', new))  # visible dans Communication

    def test_disabled_cohort_cannot_be_announced(self):
        new = cohort('Session 2026', is_active=False)
        r = self.client.get(reverse('cohort_admin_announce', args=[new.pk]))
        self.assertRedirects(r, reverse('cohort_admin_detail', args=[new.pk]), fetch_redirect_response=False)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class MembershipPublicProfileTests(TestCase):
    def test_public_profile_is_sent_and_shown_on_the_members_page_once_approved(self):
        from site_web.models import MembershipApplication
        from site_web.tests import _png
        user = participant()
        self.client.force_login(user, backend='courses.backends.ParticipantBackend')
        r = self.client.get(reverse('participant_membership'))
        self.assertContains(r, 'Votre profil public')
        self.assertContains(r, 'enctype="multipart/form-data"')
        self.client.post(reverse('participant_membership'), {
            'city_country': 'Bamako, Mali', 'institution': 'ONG Sahel', 'research_interests': 'Économie rurale',
            'contribution': 'Séminaires', 'consent': 'on', 'bio': 'Économiste rurale.',
            'social_linkedin': 'https://www.linkedin.com/in/awa', 'profile_picture': _png('awa.png')})
        application = MembershipApplication.objects.get()
        self.assertEqual((application.bio, application.social_linkedin), ('Économiste rurale.', 'https://www.linkedin.com/in/awa'))
        self.assertTrue(application.profile_picture)
        application.approve(make_user('moderateur'))
        user.refresh_from_db()
        self.assertIn('Économiste rurale.', user.bio)
        self.assertEqual(user.social_linkedin, 'https://www.linkedin.com/in/awa')
        self.assertTrue(user.profile_picture)

    def test_public_profile_is_optional_and_photo_is_checked(self):
        self.client.force_login(participant(), backend='courses.backends.ParticipantBackend')
        r = self.client.post(reverse('participant_membership'), {
            'city_country': 'Bamako', 'institution': 'X', 'research_interests': 'Y', 'contribution': 'Z',
            'consent': 'on', 'profile_picture': SimpleUploadedFile('faux.png', b'pas une image')})
        self.assertContains(r, 'field-error')                                          # fausse image refusée
        r = self.client.post(reverse('participant_membership'), {
            'city_country': 'Bamako', 'institution': 'X', 'research_interests': 'Y', 'contribution': 'Z', 'consent': 'on'})
        self.assertRedirects(r, reverse('participant_membership'))                     # sans profil public : accepté
