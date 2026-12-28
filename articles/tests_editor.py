"""Éditeur de texte riche : Summernote partout, envoi d'images réservé au backoffice."""
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django_summernote.models import Attachment
from django_summernote.widgets import SummernoteWidget

from articles.forms import AcademicForm
from articles.models import Article
from gallery.tests import png
from users.testing import make_user

MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA)
class UploadTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def send(self):
        return self.client.post(reverse('django_summernote-upload_attachment'), {'files': [png()]})

    def test_only_the_backoffice_can_send_images(self):
        self.assertIn(self.send().status_code, (302, 403))                     # visiteur
        for user in (make_user('participant', backoffice_access=False), make_user('membre', backoffice_access=False)):
            self.client.force_login(user)
            self.assertIn(self.send().status_code, (302, 403), user.role)
        self.assertEqual(Attachment.objects.count(), 0)
        self.client.force_login(make_user('moderateur'))
        self.assertEqual(self.send().status_code, 200)
        self.assertEqual(Attachment.objects.count(), 1)


class SingleEditorTests(TestCase):
    def test_french_and_english_texts_use_the_same_editor(self):
        fields = AcademicForm().fields
        self.assertIsInstance(fields['abstract'].widget, SummernoteWidget)
        self.assertIsInstance(fields['abstract_en'].widget, SummernoteWidget)

    def test_django_admin_edits_and_keeps_the_html(self):
        self.client.force_login(get_user_model().objects.create_superuser(
            username='racine', email='racine@test.org', password='x', nom='R', prenom='A'))
        article = Article.objects.create(title='Étude', content='<p>Texte <strong>gras</strong></p>', status='draft')
        r = self.client.get(reverse('admin:articles_article_change', args=[article.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'summernote')
        self.assertEqual(self.client.get(reverse('admin:articles_guelekan_add')).status_code, 200)
