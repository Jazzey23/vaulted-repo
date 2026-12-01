import json
from datetime import timedelta
from unittest.mock import patch, MagicMock

from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.vaults.models import Vault, File
from apps.payments.models import Payment
from apps.downloads.models import DownloadLink


class PaymentsCheckoutTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.seller = CustomUser.objects.create_user(
            email='artist@studio.com',
            password='TestPassword123!',
            username='artist'
        )
        self.buyer = CustomUser.objects.create_user(
            email='client@buyer.com',
            password='TestPassword123!',
            username='buyer'
        )
        self.vault = Vault.objects.create(
            creator=self.seller,
            title='Cosmic Concept Art',
            price_cents=6000,
            status='pending'
        )
        File.objects.create(
            vault=self.vault,
            original_filename='cosmic_highres.psd',
            file_type='image/vnd.adobe.photoshop',
            storage_path=f"vaults/{self.vault.id}/cosmic_highres.psd",
            file_size_bytes=10485760
        )

    def test_checkout_requires_login(self):
        url = reverse('create_checkout_session', kwargs={'sharing_token': self.vault.sharing_token})
        response = self.client.post(url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.headers['Location'])

    def test_creator_cannot_buy_own_vault(self):
        self.client.login(email='artist@studio.com', password='TestPassword123!')
        url = reverse('create_checkout_session', kwargs={'sharing_token': self.vault.sharing_token})
        response = self.client.post(url)
        self.assertRedirects(response, reverse('vault_detail', kwargs={'vault_id': self.vault.id}))
        self.assertEqual(Payment.objects.count(), 0)

    def test_cannot_buy_archived_vault(self):
        self.vault.is_archived = True
        self.vault.status = 'archived'
        self.vault.save()

        self.client.login(email='client@buyer.com', password='TestPassword123!')
        url = reverse('create_checkout_session', kwargs={'sharing_token': self.vault.sharing_token})
        response = self.client.post(url)
        self.assertRedirects(response, reverse('public_vault', kwargs={'sharing_token': self.vault.sharing_token}))
        self.assertEqual(Payment.objects.count(), 0)

    def test_simulation_mode_creates_succeeded_payment_and_download_link(self):
        self.client.login(email='client@buyer.com', password='TestPassword123!')
        url = reverse('create_checkout_session', kwargs={'sharing_token': self.vault.sharing_token})

        response = self.client.post(url)
        # Should redirect to payment_success view
        payment = Payment.objects.filter(vault=self.vault, client=self.buyer).first()
        self.assertIsNotNone(payment)
        self.assertRedirects(response, reverse('payment_success', kwargs={'payment_id': payment.id}))

        self.assertEqual(payment.status, 'succeeded')
        self.assertEqual(payment.amount_cents, 6000)
        self.assertIsNotNone(payment.paid_at)

        # DownloadLink should be provisioned
        download_link = DownloadLink.objects.filter(payment=payment).first()
        self.assertIsNotNone(download_link)
        self.assertEqual(download_link.download_count, 0)
        self.assertTrue(download_link.expires_at > timezone.now())

    def test_live_stripe_session_redirection(self):
        self.client.login(email='client@buyer.com', password='TestPassword123!')
        url = reverse('create_checkout_session', kwargs={'sharing_token': self.vault.sharing_token})

        mock_session = MagicMock()
        mock_session.id = 'cs_test_session_123'
        mock_session.url = 'https://checkout.stripe.com/pay/cs_test_session_123'

        with self.settings(STRIPE_SECRET_KEY='sk_test_actual_key', PAYMENTS_TEST_MODE=False, PAYMENTS_FORCE_LIVE=True):
            with patch('stripe.checkout.Session.create', return_value=mock_session):
                response = self.client.post(url)
                self.assertIn(response.status_code, [302, 303])
                self.assertEqual(response.headers['Location'], mock_session.url)

                payment = Payment.objects.get(vault=self.vault, client=self.buyer)
                self.assertEqual(payment.status, 'initiated')
                self.assertEqual(payment.gateway_reference_id, 'cs_test_session_123')

    def test_payment_success_renders_unlocked_view(self):
        self.client.login(email='client@buyer.com', password='TestPassword123!')
        payment = Payment.objects.create(
            vault=self.vault,
            client=self.buyer,
            client_email=self.buyer.email,
            amount_cents=6000,
            gateway_reference_id='pi_success_test',
            status='succeeded',
            paid_at=timezone.now()
        )
        DownloadLink.objects.create(
            vault=self.vault,
            payment=payment,
            expires_at=timezone.now() + timedelta(days=30),
            download_count=0
        )

        url = reverse('payment_success', kwargs={'payment_id': payment.id})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'payments/success.html')
        self.assertContains(response, 'Payment Confirmed')
        self.assertContains(response, 'Cosmic Concept Art')
        self.assertContains(response, '$60')
        self.assertContains(response, 'Saved to your account forever')

    def test_stripe_webhook_marks_payment_succeeded_and_provisions_link(self):
        payment = Payment.objects.create(
            vault=self.vault,
            client=self.buyer,
            client_email=self.buyer.email,
            amount_cents=6000,
            gateway_reference_id='cs_webhook_test_999',
            status='initiated'
        )

        webhook_payload = {
            'id': 'evt_test_123',
            'type': 'checkout.session.completed',
            'data': {
                'object': {
                    'id': 'cs_webhook_test_999',
                    'payment_status': 'paid',
                    'metadata': {
                        'payment_id': str(payment.id),
                        'vault_id': str(self.vault.id)
                    }
                }
            }
        }

        url = reverse('stripe_webhook')
        response = self.client.post(
            url,
            data=json.dumps(webhook_payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)

        payment.refresh_from_db()
        self.assertEqual(payment.status, 'succeeded')
        self.assertIsNotNone(payment.paid_at)

        # DownloadLink should now be provisioned
        download_link = DownloadLink.objects.filter(payment=payment).first()
        self.assertIsNotNone(download_link)
        self.assertEqual(download_link.download_count, 0)
