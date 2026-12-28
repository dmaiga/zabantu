"""Budget de requêtes du backoffice : une page ne doit pas en faire plus quand les données grandissent."""
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from articles.models import Article, Guelekan
from events.models import Event
from gallery.models import Gallery, Photo
from intervenants.models import Intervenant
from site_web.models import (
    ContactMessage, MembershipApplication, NewsletterCampaign, NewsletterSubscriber, PublicationDelivery, PublicationNotice,
)

from . import dashboard_data
from .counters import count_all, pending_querysets
from .testing import make_user


class QueryBudgetTests(TestCase):
    BUDGETS = {
        'dashboard': 18, 'user_list': 7, 'membership_application_list': 7, 'article_list': 7, 'guelekan_list': 7,
        'event_list': 7, 'gallery_list': 7, 'photo_list': 7, 'intervenant_list': 7, 'email_delivery_list': 9,
        'contact_message_list': 8, 'newsletter_list': 9, 'cohort_admin_list': 7, 'course_admin_list': 7,
        'participant_admin_list': 7,
    }

    def setUp(self):
        self.moderator = make_user('moderateur')
        self.client.force_login(self.moderator)

    def add(self, i):
        now = timezone.now()
        make_user('membre')
        article = Article.objects.create(title=f'Étude {i}', content='x', status='published', publish_at=now)
        seminar = Guelekan.objects.create(title=f'Séminaire {i}', content='x', status='published', publish_at=now)
        Event.objects.create(title=f'Atelier {i}', content='x', date=now + timedelta(days=i + 1), status='published')
        gallery = Gallery.objects.create(title=f'Galerie {i}')
        for n in range(3):
            Photo.objects.create(title=f'{i}-{n}', gallery=gallery, image='galleries/x.png')
        Photo.objects.create(title=f'seule {i}', image=SimpleUploadedFile('x.png', b''))
        Intervenant.objects.create(first_name='A', last_name=f'B{i}', email=f'i{i}@t.org', organization='O', bio='b',
                                   intervenant_type='speaker')
        MembershipApplication.objects.create(full_name=f'Awa {i}', email=f'a{i}@t.org', academic_status='autre',
                                             reviewed_at=now, reviewed_by=self.moderator, status='rejected')
        MembershipApplication.objects.create(full_name=f'Oumar {i}', email=f'o{i}@t.org', academic_status='autre')
        ContactMessage.objects.create(name='N', email=f'c{i}@t.org', subject='s', message='m')
        subscriber = NewsletterSubscriber.objects.create(email=f's{i}@t.org')
        NewsletterCampaign.objects.create(title=f'C{i}', subject='s', content='c', created_by=self.moderator)
        for content in (article, seminar):
            notice = PublicationNotice.objects.filter(object_id=content.pk, content_type__model=content._meta.model_name).first()
            notice = notice or PublicationNotice.objects.create(content_object=content)
            PublicationNotice.objects.filter(pk=notice.pk).update(sent_count=1)
            PublicationDelivery.objects.get_or_create(notice=notice, subscriber=subscriber)

    def queries(self, name):
        with CaptureQueriesContext(connection) as captured:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        return len(captured)

    def test_pages_stay_within_budget_and_do_not_grow_with_the_data(self):
        for i in range(3):
            self.add(i)
        before = {name: self.queries(name) for name in self.BUDGETS}
        for i in range(3, 10):
            self.add(i)
        listed = [g.title for g in self.client.get(reverse('gallery_list')).context['galleries']]
        self.assertEqual(listed[:2], ['Galerie 9', 'Galerie 8'])   # les plus récentes d'abord
        for name, budget in self.BUDGETS.items():
            after = self.queries(name)
            self.assertLessEqual(after, before[name], f'{name} : une requête par ligne')
            self.assertLessEqual(after, budget, name)

    def test_grouped_counts_match_one_by_one_counts(self):
        for i in range(3):
            self.add(i)
        querysets = {**pending_querysets(), 'members': type(self.moderator).objects.filter(is_active=True),
                     'none': Article.objects.filter(status='draft')}
        with self.assertNumQueries(1):
            counts = count_all(self.moderator, **querysets)
        self.assertEqual(counts, {name: queryset.count() for name, queryset in querysets.items()})
        self.assertEqual((counts['pending_applications'], counts['none']), (3, 0))

    def test_dashboard_of_a_simple_member_has_its_own_numbers(self):
        member = make_user('membre')
        article = Article.objects.create(title='Le mien', content='x', status='draft')
        article.authors.add(member)
        with self.assertNumQueries(1):
            counts = dashboard_data.counts(member)
        self.assertEqual((counts['drafts'], counts['published']), (1, 0))

    def test_announcement_of_a_deleted_content_is_still_listed(self):
        self.add(0)
        Article.objects.all().delete()
        self.assertContains(self.client.get(reverse('email_delivery_list')), 'contenu supprimé')
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)
