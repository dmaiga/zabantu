"""Backoffice des galeries et des photos : droits, envoi, modification, suppression."""
import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from gallery.models import Gallery, Photo
from users.testing import make_user

MEDIA = tempfile.mkdtemp()


def png(name='photo.png', color='green'):
    buffer = io.BytesIO()
    Image.new('RGB', (20, 20), color).save(buffer, 'PNG')
    return SimpleUploadedFile(name, buffer.getvalue(), content_type='image/png')


@override_settings(MEDIA_ROOT=MEDIA)
class GalleryBase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.member, self.other = make_user('membre'), make_user('membre')
        self.moderator = make_user('moderateur')
        self.gallery = Gallery.objects.create(title='Colloque 2025', created_by=self.member)
        self.photo = Photo.objects.create(title='Ouverture', image=png(), gallery=self.gallery, uploaded_by=self.member)


class AccessTests(GalleryBase):
    def pages(self):
        return [reverse('gallery_list'), reverse('gallery_create'), reverse('photo_list'), reverse('photo_create'),
                reverse('gallery_detail', args=[self.gallery.slug]), reverse('gallery_update', args=[self.gallery.slug]),
                reverse('gallery_delete', args=[self.gallery.slug]), reverse('photo_detail', args=[self.photo.pk]),
                reverse('photo_update', args=[self.photo.pk]), reverse('photo_delete', args=[self.photo.pk])]

    def test_anonymous_is_sent_to_login_everywhere(self):
        for url in self.pages():
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302, url)
            self.assertIn('/zabantu/connexion/', r.url, url)

    def test_moderator_opens_every_page(self):
        self.client.force_login(self.moderator)
        for url in self.pages():
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_only_moderators_delete(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.post(reverse('photo_delete', args=[self.photo.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse('gallery_delete', args=[self.gallery.slug])).status_code, 403)
        self.client.force_login(self.moderator)
        r = self.client.post(reverse('photo_delete', args=[self.photo.pk]))
        self.assertRedirects(r, reverse('gallery_detail', args=[self.gallery.slug]))
        self.client.get(reverse('gallery_delete', args=[self.gallery.slug]))   # la page de confirmation ne supprime rien
        self.assertTrue(Gallery.objects.exists())
        self.client.post(reverse('gallery_delete', args=[self.gallery.slug]))
        self.assertFalse(Gallery.objects.exists())


class GalleryTests(GalleryBase):
    def test_creation_records_the_author_and_a_unique_address(self):
        self.client.force_login(self.member)
        for _ in range(2):
            self.client.post(reverse('gallery_create'), {'title': 'Colloque 2025'})
        galleries = Gallery.objects.filter(title='Colloque 2025')
        self.assertEqual(len({g.slug for g in galleries}), 3)
        self.assertEqual(galleries.first().created_by, self.member)

    def test_title_without_latin_letters_still_gets_an_address(self):
        gallery = Gallery.objects.create(title='ߒߞߏ')
        self.assertTrue(gallery.slug)

    def test_update_is_for_the_author_and_moderators(self):
        url = reverse('gallery_update', args=[self.gallery.slug])
        for user, expected in ((self.other, 'Colloque 2025'), (self.member, 'Par son auteur'), (self.moderator, 'Par un modérateur')):
            self.client.force_login(user)
            self.client.post(url, {'title': expected if user != self.other else 'Intrus'})
            self.gallery.refresh_from_db()
            self.assertEqual(self.gallery.title, expected)


class PhotoTests(GalleryBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.member)

    def test_several_photos_at_once(self):
        r = self.client.post(reverse('photo_create'), {'gallery': self.gallery.pk, 'images': [png('a.png'), png('b.png')]})
        self.assertRedirects(r, reverse('gallery_detail', args=[self.gallery.slug]))
        self.assertEqual(self.gallery.photos.count(), 3)
        self.assertEqual(Photo.objects.get(title='a').uploaded_by, self.member)

    def test_sending_no_image_or_a_gallery_and_standalone_creates_nothing(self):
        self.client.post(reverse('photo_create'), {'gallery': self.gallery.pk})
        self.client.post(reverse('photo_create'), {'gallery': self.gallery.pk, 'is_standalone': 'on', 'images': [png()]})
        self.assertEqual(Photo.objects.count(), 1)

    def test_photo_without_gallery_is_standalone(self):
        self.client.post(reverse('photo_create'), {'images': [png('seule.png')]})
        self.assertTrue(Photo.objects.get(title='seule').is_standalone)
        self.assertContains(self.client.get(reverse('photo_list')), 'seule')

    def test_update_keeps_the_image_or_replaces_it(self):
        url, before = reverse('photo_update', args=[self.photo.pk]), self.photo.image.name
        r = self.client.post(url, {'gallery': self.gallery.pk})
        self.assertRedirects(r, reverse('gallery_detail', args=[self.gallery.slug]))
        self.photo.refresh_from_db()
        self.assertEqual(self.photo.image.name, before)
        self.client.post(url, {'gallery': self.gallery.pk, 'images': [png('nouvelle.png', 'red')]})
        self.photo.refresh_from_db()
        self.assertIn('nouvelle', self.photo.image.name)
        self.assertEqual(self.photo.title, 'Ouverture')

    def test_photo_page_loads_the_script_that_shows_its_size(self):
        self.assertContains(self.client.get(reverse('photo_detail', args=[self.photo.pk])), 'naturalWidth')

    def test_back_link_and_wording(self):
        r = self.client.get(reverse('photo_create'), {'gallery': self.gallery.pk})
        self.assertContains(r, f'href="{reverse("gallery_detail", args=[self.gallery.slug])}"')
        for wrong in ('abc', '999'):
            self.assertContains(self.client.get(reverse('photo_create'), {'gallery': wrong}), reverse('photo_list'))
        r = self.client.get(reverse('photo_update', args=[self.photo.pk]))
        self.assertContains(r, 'Modifier la photo')
        self.assertNotContains(r, 'Ajouter des photos')

    def test_title_can_be_chosen_and_changed(self):
        self.client.post(reverse('photo_create'), {'title': 'Table ronde', 'gallery': self.gallery.pk, 'images': [png('IMG_1.png')]})
        self.assertTrue(Photo.objects.filter(title='Table ronde').exists())
        self.client.post(reverse('photo_update', args=[self.photo.pk]), {'title': 'Clôture', 'gallery': self.gallery.pk})
        self.photo.refresh_from_db()
        self.assertEqual(self.photo.title, 'Clôture')

    def test_update_refuses_a_fake_image(self):
        before = self.photo.image.name
        fake = SimpleUploadedFile('faux.png', b'<?php echo 1; ?>')
        self.client.post(reverse('photo_update', args=[self.photo.pk]), {'gallery': self.gallery.pk, 'images': [fake]})
        self.photo.refresh_from_db()
        self.assertEqual(self.photo.image.name, before)

    def test_update_is_for_the_author_and_moderators(self):
        url = reverse('photo_update', args=[self.photo.pk])
        self.client.force_login(self.other)
        self.assertRedirects(self.client.get(url), reverse('photo_detail', args=[self.photo.pk]))
        self.client.force_login(self.moderator)
        self.assertEqual(self.client.get(url).status_code, 200)
