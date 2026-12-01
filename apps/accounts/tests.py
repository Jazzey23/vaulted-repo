from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from apps.accounts.models import Profile
from apps.accounts.forms import LoginForm, RegisterForm

User = get_user_model()

class AccountsBackendTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='remylin',
            email='remy@studio.com',
            password='StrongPassword123!',
            role='creator'
        )

    def test_profile_auto_created_via_signal(self):
        """Signal automatically generates a Profile with display_name and public_slug."""
        self.assertTrue(hasattr(self.user, 'profile'))
        self.assertEqual(self.user.profile.display_name, 'remylin')
        self.assertTrue(self.user.profile.public_slug.startswith('remylin'))

    def test_email_auth_backend_case_insensitive(self):
        """EmailAuthBackend authenticates regardless of email casing."""
        from apps.accounts.backends import EmailAuthBackend
        backend = EmailAuthBackend()

        # Lowercase
        auth_user = backend.authenticate(None, email='remy@studio.com', password='StrongPassword123!')
        self.assertIsNotNone(auth_user)
        self.assertEqual(auth_user.id, self.user.id)

        # Uppercase / mixed case
        auth_user_upper = backend.authenticate(None, email='REMY@STUDIO.COM', password='StrongPassword123!')
        self.assertIsNotNone(auth_user_upper)

        # Invalid password
        auth_wrong_pw = backend.authenticate(None, email='remy@studio.com', password='WrongPassword')
        self.assertIsNone(auth_wrong_pw)

        # Non-existent email
        auth_nonexistent = backend.authenticate(None, email='ghost@studio.com', password='StrongPassword123!')
        self.assertIsNone(auth_nonexistent)

    def test_inactive_user_cannot_authenticate(self):
        self.user.is_active = False
        self.user.save()
        from apps.accounts.backends import EmailAuthBackend
        backend = EmailAuthBackend()
        auth_user = backend.authenticate(None, email='remy@studio.com', password='StrongPassword123!')
        self.assertIsNone(auth_user)


class AccountsFormTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='existinguser',
            email='existing@studio.com',
            password='StrongPassword123!',
            role='creator'
        )

    def test_login_form_valid(self):
        form = LoginForm(data={
            'email': 'existing@studio.com',
            'password': 'StrongPassword123!'
        })
        self.assertTrue(form.is_valid())
        self.assertEqual(form.get_user(), self.user)

    def test_login_form_invalid_credentials(self):
        form = LoginForm(data={
            'email': 'existing@studio.com',
            'password': 'WrongPassword123!'
        })
        self.assertFalse(form.is_valid())
        self.assertIn('Invalid email or password.', form.non_field_errors())

    def test_register_form_success(self):
        form = RegisterForm(data={
            'display_name': 'Artist Alice',
            'email': 'alice@studio.com',
            'password': 'ComplexPassword123!'
        })
        self.assertTrue(form.is_valid())
        user = form.save()
        self.assertEqual(user.email, 'alice@studio.com')
        self.assertEqual(user.role, 'creator')
        self.assertEqual(user.profile.display_name, 'Artist Alice')

    def test_register_form_unified_capabilities(self):
        """Unified accounts are created with creator role allowing vault creation and purchases."""
        form = RegisterForm(data={
            'display_name': 'Client Bob',
            'email': 'bob@client.com',
            'password': 'ComplexPassword123!'
        })
        self.assertTrue(form.is_valid())
        user = form.save()
        self.assertEqual(user.role, 'creator')

    def test_register_form_duplicate_email(self):
        form = RegisterForm(data={
            'role': 'creator',
            'display_name': 'Another',
            'email': 'existing@studio.com',
            'password': 'ComplexPassword123!'
        })
        self.assertFalse(form.is_valid())
        self.assertIn('email', form.errors)


class AccountsViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@studio.com',
            password='ValidPassword123!',
            role='creator'
        )

    def test_login_view_get(self):
        response = self.client.get(reverse('login'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'accounts/login.html')

    def test_login_view_post_success(self):
        response = self.client.post(reverse('login'), {
            'email': 'test@studio.com',
            'password': 'ValidPassword123!'
        })
        self.assertRedirects(response, reverse('dashboard'))
        # Check session has user
        self.assertTrue('_auth_user_id' in self.client.session)

    def test_login_view_with_next_redirect(self):
        target = reverse('home')
        response = self.client.post(f"{reverse('login')}?next={target}", {
            'email': 'test@studio.com',
            'password': 'ValidPassword123!'
        })
        self.assertRedirects(response, target)

    def test_login_view_post_invalid(self):
        response = self.client.post(reverse('login'), {
            'email': 'test@studio.com',
            'password': 'WrongPassword!'
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invalid email or password.')

    def test_register_view_get(self):
        response = self.client.get(reverse('register'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'accounts/register.html')

    def test_register_view_post_success(self):
        response = self.client.post(reverse('register'), {
            'display_name': 'New Creator',
            'email': 'newcreator@studio.com',
            'password': 'SecretPassword123!'
        })
        self.assertRedirects(response, reverse('dashboard'))
        self.assertTrue(User.objects.filter(email='newcreator@studio.com').exists())
        # User is automatically logged in after registration
        self.assertTrue('_auth_user_id' in self.client.session)

    def test_register_view_with_next_redirect(self):
        target = reverse('home')
        response = self.client.post(f"{reverse('register')}?next={target}", {
            'display_name': 'New Creator',
            'email': 'gatedbuyer@studio.com',
            'password': 'SecretPassword123!'
        })
        self.assertRedirects(response, target)

    def test_logout_view(self):
        self.client.login(email='test@studio.com', password='ValidPassword123!')
        response = self.client.get(reverse('logout'))
        self.assertRedirects(response, reverse('home'))
        self.assertFalse('_auth_user_id' in self.client.session)

    def test_authenticated_user_redirected_from_login(self):
        self.client.login(email='test@studio.com', password='ValidPassword123!')
        response = self.client.get(reverse('login'))
        self.assertRedirects(response, reverse('dashboard'))
