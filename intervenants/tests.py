"""Backoffice des intervenants : droits, liste, fiche, formulaire."""
from datetime import timedelta

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from events.models import Event, EventIntervenant
from intervenants.models import Intervenant
from users.testing import make_user


def person(i=0, **extra):
    data = dict(first_name='Awa', last_name=f'Diallo{i}', email=f'awa{i}@example.org', organization='USJPB', bio='Économiste',
                intervenant_type='speaker')
    return Intervenant.objects.create(**{**data, **extra})


class IntervenantTests(TestCase):
    def setUp(self):
        self.person = person()
        self.client.force_login(make_user('moderateur'))

    def form(self, **extra):
        return {'first_name': 'Moussa', 'last_name': 'Traoré', 'email': 'moussa@example.org', 'organization': 'IRD',
                'bio': 'Bio', 'intervenant_type': 'expert', 'is_available': 'on', **extra}

    def test_pages_are_closed_to_anonymous_and_deletion_to_members(self):
        self.client.logout()
        urls = [reverse('intervenant_list'), reverse('intervenant_create')] + [
            reverse(name, args=[self.person.pk]) for name in ('intervenant_detail', 'intervenant_update')]
        for url in urls:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302, url)
            self.assertIn('/zabantu/connexion/', r.url, url)
        delete = reverse('intervenant_delete', args=[self.person.pk])
        self.assertEqual(self.client.post(delete).status_code, 302)
        self.client.force_login(make_user('membre'))
        self.assertEqual(self.client.post(delete).status_code, 403)
        self.assertTrue(Intervenant.objects.filter(pk=self.person.pk).exists())

    def test_create_then_update(self):
        self.client.post(reverse('intervenant_create'), self.form())
        created = Intervenant.objects.get(email='moussa@example.org')
        r = self.client.post(reverse('intervenant_update', args=[created.pk]), self.form(organization='CNRS'))
        self.assertRedirects(r, reverse('intervenant_detail', args=[created.pk]))
        created.refresh_from_db()
        self.assertEqual(created.organization, 'CNRS')

    def test_email_is_unique_but_can_be_kept_on_update(self):
        r = self.client.post(reverse('intervenant_create'), self.form(email=self.person.email))
        self.assertIn('email', r.context['form'].errors)
        self.assertEqual(Intervenant.objects.count(), 1)
        r = self.client.post(reverse('intervenant_update', args=[self.person.pk]), self.form(email=self.person.email))
        self.assertEqual(r.status_code, 302)

    def test_links_are_completed_and_their_site_checked(self):
        self.client.post(reverse('intervenant_create'), self.form(linkedin='https://www.linkedin.com/in/moussa/', website='exemple.org'))
        created = Intervenant.objects.get(email='moussa@example.org')
        self.assertEqual(created.linkedin, 'https://www.linkedin.com/in/moussa')
        self.assertRegex(created.website, r'^https?://exemple\.org$')
        r = self.client.post(reverse('intervenant_create'), self.form(email='x@example.org', linkedin='https://exemple.org/moussa'))
        self.assertIn('linkedin', r.context['form'].errors)

    def test_filters(self):
        person(1, intervenant_type='expert', is_available=False, organization='IRD')

        def found(**params):
            return {i.last_name for i in self.client.get(reverse('intervenant_list'), params).context['page_obj']}
        self.assertEqual(found(type='expert'), {'Diallo1'})
        self.assertEqual(found(availability='available'), {'Diallo0'})
        self.assertEqual(found(q='ird'), {'Diallo1'})
        self.assertEqual(found(type='inconnu'), {'Diallo0', 'Diallo1'})

    def test_detail_lists_the_events(self):
        event = Event.objects.create(title='Séminaire sur le Sahel', date=timezone.now() + timedelta(days=3))
        EventIntervenant.objects.create(event=event, intervenant=self.person)
        self.assertContains(self.client.get(reverse('intervenant_detail', args=[self.person.pk])), 'Séminaire sur le Sahel')

    def test_list_does_not_query_per_row(self):
        def queries():
            with CaptureQueriesContext(connection) as captured:
                self.client.get(reverse('intervenant_list'))
            return len(captured)
        before = queries()
        for i in range(2, 12):
            person(i)
        self.assertEqual(queries(), before)
