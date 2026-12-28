"""Affichage des membres sur le site public : une décision des modérateurs, distincte de l'adhésion."""
import shutil
import tempfile
from importlib import import_module

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core import mail
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from articles.models import Article
from gallery.tests import png
from site_web.models import MembershipApplication

from .forms import CustomUserUpdateForm
from .testing import make_user

MEDIA = tempfile.mkdtemp()


def apply(**extra):
    data = dict(full_name='Diallo Awa', email='awa@test.org', city_country='Bamako, Mali', academic_status='doctorant',
                institution='USJPB', research_interests='Sahel', contribution='x', career_benefit='y', consent=True)
    return MembershipApplication.objects.create(**{**data, **extra})


class ApprovalTests(TestCase):
    def setUp(self):
        self.moderator = make_user('moderateur')
        self.client.force_login(self.moderator)
        self.application = apply()

    def approve(self, **data):
        self.client.post(reverse('membership_application_action', args=[self.application.pk, 'approve']), data)
        self.application.refresh_from_db()
        return self.application.member

    def test_approval_alone_does_not_show_the_member(self):
        member = self.approve()
        self.assertEqual((self.application.status, member.is_active, member.is_public), ('approved', True, False))
        html = mail.outbox[0].alternatives[0][0]
        self.assertIn('est validée', html)
        self.assertNotIn('Votre profil figure', html)

    def test_approve_and_show(self):
        self.assertTrue(self.approve(publish='1').is_shown_on_site)
        self.assertIn('Votre profil figure', mail.outbox[0].alternatives[0][0])

    def test_page_offers_both_choices(self):
        r = self.client.get(reverse('membership_application_detail', args=[self.application.pk]))
        self.assertContains(r, 'name="publish" value="1"')
        self.assertContains(r, "Valider l'adhésion")

    def test_evaluation_comes_first_and_the_rest_is_folded(self):
        self.application.social_facebook = 'https://facebook.com/awa'
        self.application.save()
        html = self.client.get(reverse('membership_application_detail', args=[self.application.pk])).content.decode()
        before, folded = html.split('<details', 1)
        for text in ('Doctorant(e)', 'USJPB', 'Sahel'):
            self.assertIn(text, before)
        self.assertNotIn('facebook.com/awa', before)
        self.assertIn('facebook.com/awa', folded)
        self.assertNotIn('<details open', html)

    def test_menu_only_offers_actions_possible_for_the_status(self):
        def offered():
            html = self.client.get(reverse('membership_application_detail', args=[self.application.pk])).content.decode()
            targets = {a for a in ('approve', 'reject', 'revoke', 'reset') if f'data-bs-target="#{a}"' in html}
            self.assertEqual(targets, {a for a in ('approve', 'reject', 'revoke', 'reset') if f'id="{a}"' in html})
            return targets
        self.assertEqual(offered(), {'approve', 'reject'})
        self.application.approve(self.moderator)
        self.application.revoke(self.moderator, 'x')
        self.assertEqual(offered(), {'approve', 'reset'})
        self.application.reject(self.moderator, 'x')
        self.assertEqual(offered(), {'approve', 'reset'})

    def test_one_person_has_a_single_sheet(self):
        page = reverse('membership_application_detail', args=[self.application.pk])
        self.assertEqual(self.client.get(page).status_code, 200)
        self.application.approve(self.moderator, 'Bon dossier')
        sheet = reverse('user_detail', args=[self.application.member.pk])
        self.assertRedirects(self.client.get(page), sheet)
        r = self.client.get(sheet)
        for text in ('id="demande"', 'Sahel', 'Bamako, Mali', 'Bon dossier', 'data-bs-target="#reset"', 'data-bs-target="#deactivate"'):
            self.assertContains(r, text)
        # Rien n'est répété : contact, fonction et institution ne figurent qu'en tête
        folded = r.content.decode().split('id="demande"')[1]
        for text in (self.application.email, 'USJPB', 'Doctorant(e)'):
            self.assertNotIn(text, folded.split('Compte</summary>')[0])
        self.application.revoke(self.moderator, 'x')
        self.assertRedirects(self.client.get(sheet), page)

    def test_contact_details_of_a_candidate_are_at_the_top(self):
        html = self.client.get(reverse('membership_application_detail', args=[self.application.pk])).content.decode()
        self.assertIn(self.application.email, html.split('<details')[0].split('ma-head-body')[1].split('ma-head-actions')[0])
        self.assertContains(self.client.get(reverse('membership_application_detail', args=[self.application.pk])), '>DA</span>')

    def test_approving_someone_already_shown_does_not_hide_them(self):
        existing = make_user('membre', is_public=True)
        self.application.email = existing.email
        self.application.save()
        self.assertTrue(self.approve().is_public)

    def test_revoked_member_needs_a_new_display_decision(self):
        self.approve(publish='1')
        self.application.revoke(self.moderator, 'x')
        self.assertFalse(self.approve().is_public)


class PublicPagesTests(TestCase):
    def setUp(self):
        self.hidden = make_user('membre', prenom='Cachette')
        self.shown = make_user('membre', prenom='Visible', is_public=True)

    def test_hidden_member_is_absent_everywhere(self):
        for name in ('home', 'about', 'public_member_list'):
            r = self.client.get(reverse(name))
            self.assertContains(r, 'Visible', msg_prefix=name)
            self.assertNotContains(r, 'Cachette', msg_prefix=name)
        sitemap = self.client.get('/sitemap.xml').content.decode()
        self.assertIn(reverse('public_member_detail', args=[self.shown.pk]), sitemap)
        self.assertNotIn(reverse('public_member_detail', args=[self.hidden.pk]), sitemap)

    def test_hidden_member_page_is_not_found(self):
        self.assertEqual(self.client.get(reverse('public_member_detail', args=[self.shown.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('public_member_detail', args=[self.hidden.pk])).status_code, 404)

    def test_hidden_author_keeps_their_name_without_a_link_or_photo(self):
        get_user_model().objects.filter(pk=self.hidden.pk).update(profile_picture='profiles/secret.png')
        article = Article.objects.create(title='Étude', status='published', content='x')
        article.authors.add(self.hidden, self.shown)
        r = self.client.get(reverse('public_article_detail', args=[article.slug]))
        self.assertContains(r, 'Cachette')
        self.assertNotContains(r, reverse('public_member_detail', args=[self.hidden.pk]))
        self.assertNotContains(r, 'secret')
        self.assertContains(r, reverse('public_member_detail', args=[self.shown.pk]))


class VisibilityActionTests(TestCase):
    def setUp(self):
        self.member = make_user('membre')

    def url(self, action='afficher', member=None):
        return reverse('member_visibility', args=[(member or self.member).pk, action])

    def is_public(self):
        self.member.refresh_from_db()
        return self.member.is_public

    def test_only_moderators_and_by_post(self):
        self.assertEqual(self.client.post(self.url()).status_code, 302)          # anonyme : connexion
        self.client.force_login(self.member)
        self.assertEqual(self.client.post(self.url()).status_code, 403)
        self.client.force_login(make_user('moderateur'))
        self.assertEqual(self.client.get(self.url()).status_code, 405)
        self.assertFalse(self.is_public())

    def test_show_then_hide_twice_and_keep_the_filters(self):
        self.client.force_login(make_user('moderateur'))
        r = self.client.post(self.url() + '?page=1&q=Test')
        self.assertRedirects(r, reverse('user_list') + '?page=1&q=Test')
        self.assertTrue(self.is_public())
        for _ in range(2):   # double envoi : sans effet
            r = self.client.post(self.url('masquer') + '?fiche=1')
            self.assertRedirects(r, reverse('user_detail', args=[self.member.pk]))
            self.assertFalse(self.is_public())

    def test_inactive_account_and_other_roles_cannot_be_shown(self):
        self.client.force_login(make_user('admin'))
        self.member.is_active = False
        self.member.save()
        self.client.post(self.url())
        self.assertFalse(self.is_public())
        self.assertEqual(self.client.post(self.url(member=make_user('participant'))).status_code, 404)

    def test_list_shows_the_state_and_offers_the_right_action(self):
        shown = make_user('membre', is_public=True)
        self.client.force_login(make_user('moderateur'))
        r = self.client.get(reverse('user_list'), {'q': 'membre'})
        self.assertContains(r, f"{self.url()}?page=1&amp;q=membre")
        self.assertContains(r, self.url('masquer', shown))

    def test_a_member_cannot_show_themselves_from_the_form(self):
        self.assertNotIn('is_public', CustomUserUpdateForm(instance=self.member, editor=self.member).fields)
        self.assertIn('is_public', CustomUserUpdateForm(instance=self.member, editor=make_user('moderateur')).fields)


class MembersPageTests(TestCase):
    """Une seule page « Membres » : demandes, membres actuels, refusés et désactivés."""

    def setUp(self):
        self.moderator = make_user('moderateur')
        self.client.force_login(self.moderator)

    def names(self, **params):
        page = self.client.get(reverse('membership_application_list'), params).context['page_obj']
        return [e['name'] if isinstance(e, dict) else e.full_name for e in page]

    def test_single_menu_entry_with_the_pending_count(self):
        apply()
        r = self.client.get(reverse('user_list'))
        self.assertNotContains(r, '</i> Adhésions')
        self.assertContains(r, 'title="Demandes à examiner">1</span>')
        self.assertEqual([(t['label'], t['count']) for t in r.context['tabs']],
                         [('Membres', 1), ('À examiner', 1), ('Refusés et désactivés', 0)])

    def test_a_person_moves_between_tabs_with_the_decisions(self):
        application = apply()
        self.assertEqual((self.names(), self.names(status='closed')), (['Diallo Awa'], []))
        application.approve(self.moderator)
        self.assertEqual((self.names(), self.names(status='closed')), ([], []))
        self.assertContains(self.client.get(reverse('user_list')), 'Awa')
        application.revoke(self.moderator, 'Absence prolongée')
        self.assertEqual(self.names(status='closed'), ['Diallo Awa'])
        self.assertContains(self.client.get(reverse('membership_application_list'), {'status': 'closed'}), 'Absence prolongée')
        self.assertNotContains(self.client.get(reverse('user_list')), 'Awa')
        application.approve(self.moderator)
        self.assertEqual(self.names(status='closed'), [])

    def test_member_added_by_hand_can_be_removed_and_brought_back(self):
        member = make_user('membre', prenom='Fatou', is_public=True)
        self.assertContains(self.client.get(reverse('user_detail', args=[member.pk])), 'data-bs-target="#deactivate"')
        self.client.post(reverse('member_group', args=[member.pk, 'desactiver']))
        member.refresh_from_db()
        self.assertEqual((member.is_active, member.is_public), (False, False))
        self.assertEqual(self.names(status='closed'), ['Fatou TEST'])
        self.assertContains(self.client.get(reverse('user_detail', args=[member.pk])), 'Réactiver')
        self.client.post(reverse('member_group', args=[member.pk, 'reactiver']))
        member.refresh_from_db()
        self.assertEqual((member.is_active, member.is_public), (True, False))

    def test_removing_a_member_with_an_application_needs_a_reason_and_revokes_it(self):
        application = apply()
        application.approve(self.moderator)
        url = reverse('member_group', args=[application.member.pk, 'desactiver'])
        self.client.post(url)
        application.refresh_from_db()
        self.assertEqual(application.status, 'approved')
        self.client.post(url, {'comment': 'Départ'})
        application.refresh_from_db()
        self.assertEqual((application.status, application.revocation_reason), ('revoked', 'Départ'))
        self.assertFalse(application.member.is_active)
        r = self.client.post(reverse('member_group', args=[application.member.pk, 'reactiver']))
        self.assertRedirects(r, reverse('membership_application_detail', args=[application.pk]))

    def test_moderators_cannot_be_removed_and_members_cannot_remove(self):
        self.assertEqual(self.client.post(reverse('member_group', args=[self.moderator.pk, 'desactiver'])).status_code, 404)
        member = make_user('membre')
        self.assertEqual(self.client.get(reverse('member_group', args=[member.pk, 'desactiver'])).status_code, 405)
        self.client.force_login(member)
        self.assertEqual(self.client.post(reverse('member_group', args=[member.pk, 'desactiver'])).status_code, 403)

    def test_origin_filter_and_membership_date(self):
        team = make_user('membre', prenom='Ancienne', phone_number='+223 70 00 00 01')
        application = apply(email='site@t.org', full_name='Site Venue')
        application.approve(self.moderator)
        late = apply(email=team.email)   # membre déjà connu qui remplit le formulaire ensuite
        late.approve(self.moderator)

        def found(**params):
            return {m.pk for m in self.client.get(reverse('user_list'), params).context['page_obj']}
        self.assertEqual(found(origin='site'), {application.member.pk})
        self.assertEqual(found(origin='team'), {team.pk, self.moderator.pk})
        self.assertEqual(found(), {application.member.pk, team.pk, self.moderator.pk})
        self.assertEqual(found(origin='nope'), found())
        r = self.client.get(reverse('user_list'), {'origin': 'site'})
        self.assertContains(r, 'Demande validée')
        self.assertContains(r, application.reviewed_at.strftime('%d/%m/%Y'))
        r = self.client.get(reverse('user_list'), {'origin': 'team'})
        for text in ('Ajouté par l', team.email, '+223 70 00 00 01'):
            self.assertContains(r, text)

    def test_nothing_offers_a_permanent_deletion(self):
        member = make_user('membre')
        for url in (reverse('user_list'), reverse('user_detail', args=[member.pk])):
            r = self.client.get(url)
            self.assertNotContains(r, 'Supprimer')
            self.assertContains(r, reverse('member_group', args=[member.pk, 'desactiver']))
        self.assertEqual(self.client.post(f'/users/delete/{member.pk}/', {'confirmation': 'SUPPRIMER'}).status_code, 404)

    def test_action_from_the_list_returns_to_the_list(self):
        member = make_user('membre')
        r = self.client.post(reverse('member_group', args=[member.pk, 'desactiver']) + '?page=1&origin=team')
        self.assertRedirects(r, reverse('user_list') + '?page=1&origin=team')

    def test_lists_do_not_query_per_row(self):
        def queries(url):
            with CaptureQueriesContext(connection) as captured:
                self.assertEqual(self.client.get(url).status_code, 200)
            return len(captured)
        urls = [reverse('user_list'), reverse('membership_application_list'),
                reverse('membership_application_list') + '?status=closed']
        def add(i):
            make_user('membre')
            make_user('membre', is_active=False)
            apply(email=f'p{i}@t.org')
            apply(email=f'r{i}@t.org').reject(self.moderator, 'x')
        add(0)
        before = [queries(u) for u in urls]
        for i in range(1, 6):
            add(i)
        self.assertEqual([queries(u) for u in urls], before)


class MemberSheetTests(TestCase):
    """Fiches sans photo : des initiales, jamais une image introuvable."""

    def setUp(self):
        self.member = make_user('membre', prenom='Awa', is_public=True, phone_number='+223 70 00 00 01', job_title='Doctorante')
        self.moderator = make_user('moderateur', prenom='Oumar')

    def test_public_page_without_a_photo_shows_the_initials(self):
        r = self.client.get(reverse('public_member_detail', args=[self.member.pk]))
        self.assertContains(r, '<span class="team-initials" aria-hidden="true">AT</span>', html=True)
        self.assertNotContains(r, 'default-profile')
        self.assertNotContains(r, 'class="team-photo-img"')

    def test_own_profiles_without_a_photo_show_the_initials(self):
        self.client.force_login(self.moderator)
        r = self.client.get(reverse('profile'))
        self.assertContains(r, '>OT</span>')
        self.assertNotContains(r, 'default-profile')

    def test_backoffice_sheet_gives_the_contact_details_at_the_top(self):
        self.client.force_login(self.moderator)
        html = self.client.get(reverse('user_detail', args=[self.member.pk])).content.decode()
        head = html[html.index('ma-head'):html.index('Biographie')]
        for text in ('AT', 'Doctorante', self.member.email, '+223 70 00 00 01', 'Membre depuis le', 'ajouté par l'):
            self.assertIn(text, head)

    def test_membership_date_is_the_same_in_the_list_and_on_the_sheet(self):
        application = apply()
        application.approve(self.moderator)
        MembershipApplication.objects.filter(pk=application.pk).update(reviewed_at='2026-03-05T10:00:00Z')
        self.client.force_login(self.moderator)
        for url in (reverse('user_list'), reverse('user_detail', args=[application.member.pk])):
            self.assertContains(self.client.get(url), '05/03/2026')

    def test_a_name_without_letters_does_not_break_the_initials(self):
        self.assertEqual(get_user_model()(prenom='', nom='').initials, '?')


@override_settings(MEDIA_ROOT=MEDIA)
class ApplicationPhotoTests(TestCase):
    """La photo envoyée dans le formulaire suit la personne, et ne se perd pas."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.moderator = make_user('moderateur')
        self.client.force_login(self.moderator)
        self.application = apply(profile_picture=png('awa.png'))
        self.application.approve(self.moderator)
        self.member = self.application.member

    def edit(self, **changes):
        form = CustomUserUpdateForm(instance=self.member, editor=self.moderator)
        data = {k: '' if v is None else v for k, v in form.initial.items() if k != 'profile_picture'}
        self.client.post(reverse('update_user', args=[self.member.pk]), {**data, 'is_active': 'on', **changes})
        self.member.refresh_from_db()

    def test_candidate_photo_is_shown_and_kept_after_approval_and_edition(self):
        pending = apply(email='b@test.org', profile_picture=png('b.png'))
        r = self.client.get(reverse('membership_application_detail', args=[pending.pk]))
        self.assertContains(r, 'class="avatar"')
        self.assertContains(r, 'membership/photos/')
        self.assertIn('awa', self.member.profile_picture.name)
        self.edit(job_title='Doctorante')
        self.assertEqual(self.member.job_title, 'Doctorante')
        self.assertIn('awa', self.member.profile_picture.name)

    def test_removed_photo_can_be_taken_back_from_the_application(self):
        self.assertContains(self.client.get(reverse('update_user', args=[self.member.pk])), 'Supprimer cette photo')
        self.edit(**{'profile_picture-clear': 'on'})
        self.assertFalse(self.member.profile_picture)
        self.assertContains(self.client.get(reverse('user_detail', args=[self.member.pk])), 'Utiliser cette photo')
        self.client.post(reverse('member_use_application_photo', args=[self.member.pk]))
        self.member.refresh_from_db()
        self.assertTrue(self.member.profile_picture.storage.exists(self.member.profile_picture.name))
        self.assertNotContains(self.client.get(reverse('user_detail', args=[self.member.pk])), 'Utiliser cette photo')

    def test_only_moderators_and_never_over_an_existing_photo(self):
        url, before = reverse('member_use_application_photo', args=[self.member.pk]), self.member.profile_picture.name
        self.client.post(url)
        self.member.refresh_from_db()
        self.assertEqual(self.member.profile_picture.name, before)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.force_login(make_user('membre'))
        self.assertEqual(self.client.post(url).status_code, 403)


class MigrationTests(TestCase):
    def test_current_active_members_stay_visible(self):
        active, moderator = make_user('membre'), make_user('moderateur')
        others = [make_user('membre', is_active=False), make_user('participant'), make_user('admin')]
        import_module('users.migrations.0007_customuser_is_public').show_current_members(apps, None)
        public = set(get_user_model().objects.filter(is_public=True).values_list('pk', flat=True))
        self.assertEqual(public, {active.pk, moderator.pk})
        self.assertFalse(public & {u.pk for u in others})
