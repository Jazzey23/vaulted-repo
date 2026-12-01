from django.test import RequestFactory, TestCase, override_settings

from vaulted.views import custom_400, custom_403, custom_404, custom_500


class FallbackHandlerTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    @override_settings(DEBUG=False)
    def test_unknown_url_renders_fallback_404(self):
        response = self.client.get('/this-feature-is-not-implemented/')
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, 'Not Yet Available', status_code=404)
        self.assertContains(response, 'Back to Home', status_code=404)

    @override_settings(DEBUG=False)
    def test_static_files_served_when_debug_false(self):
        response = self.client.get('/static/icons/nav-logo.svg')
        self.assertEqual(response.status_code, 200)
        response.close()

    def test_error_handler_views_return_expected_statuses(self):
        request = self.factory.get('/')
        for view, expected_status in (
            (custom_400, 400),
            (custom_403, 403),
            (custom_404, 404),
            (custom_500, 500),
        ):
            response = view(request)
            self.assertEqual(response.status_code, expected_status)
