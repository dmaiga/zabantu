from unittest import mock

from django.test import TestCase


class HealthTests(TestCase):
    def test_says_ok_without_cache_or_data(self):
        with self.assertNumQueries(1):
            r = self.client.get('/health')
        self.assertEqual((r.status_code, r.content), (200, b'ok'))
        self.assertIn('no-store', r['Cache-Control'])

    def test_reports_an_unreachable_database(self):
        with mock.patch('zabantu.health.connection.cursor', side_effect=OSError):
            self.assertEqual(self.client.get('/health').status_code, 503)

    def test_debug_toolbar_is_off_in_tests(self):
        self.assertNotIn(b'djDebug', self.client.get('/zabantu/').content)
