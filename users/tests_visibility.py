"""Affichage des membres sur le site public : une décision des modérateurs, distincte de l'adhésion."""
from importlib import import_module

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse

from articles.models import Article
from site_web.models import MembershipApplication

from .forms import CustomUserUpdateForm
from .testing import make_user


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
        r = self.client.post(self.url() + '?page=1&role=membre')
        self.assertRedirects(r, reverse('user_list') + '?page=1&role=membre')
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

    def test_list_badges_and_filter(self):
        shown = make_user('membre', is_public=True)
        self.client.force_login(make_user('moderateur'))
        for value, expected in (('yes', {shown.pk}), ('no', {self.member.pk})):
            r = self.client.get(reverse('user_list'), {'visibility': value, 'role': 'membre'})
            self.assertEqual({m.pk for m in r.context['page_obj']}, expected)
        r = self.client.get(reverse('user_list'), {'role': 'membre'})
        self.assertContains(r, f"{self.url()}?page=1&amp;role=membre")
        self.assertContains(r, self.url('masquer', shown))
        self.assertEqual(self.client.get(reverse('user_detail', args=[shown.pk])).status_code, 200)

    def test_a_member_cannot_show_themselves_from_the_form(self):
        self.assertNotIn('is_public', CustomUserUpdateForm(instance=self.member, editor=self.member).fields)
        self.assertIn('is_public', CustomUserUpdateForm(instance=self.member, editor=make_user('moderateur')).fields)


class MigrationTests(TestCase):
    def test_current_active_members_stay_visible(self):
        active, moderator = make_user('membre'), make_user('moderateur')
        others = [make_user('membre', is_active=False), make_user('participant'), make_user('admin')]
        import_module('users.migrations.0007_customuser_is_public').show_current_members(apps, None)
        public = set(get_user_model().objects.filter(is_public=True).values_list('pk', flat=True))
        self.assertEqual(public, {active.pk, moderator.pk})
        self.assertFalse(public & {u.pk for u in others})
