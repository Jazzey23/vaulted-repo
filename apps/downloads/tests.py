import io
import zipfile
from datetime import timedelta
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.downloads.models import DownloadLink
from apps.payments.models import Payment
from apps.vaults.models import Vault, Folder, File


class DownloadViewsTests(TestCase):
    def setUp(self):
        self.client = Client()

        # Users
        self.seller = CustomUser.objects.create_user(
            username='seller',
            email='seller@example.com',
            password='Password123!',
            role='creator'
        )
        self.buyer = CustomUser.objects.create_user(
            username='buyer',
            email='buyer@example.com',
            password='Password123!',
            role='creator'
        )
        self.other_user = CustomUser.objects.create_user(
            username='other',
            email='other@example.com',
            password='Password123!',
            role='creator'
        )

        # Vault
        self.vault = Vault.objects.create(
            creator=self.seller,
            title='Aurora Brand Package',
            price_cents=4500,
            status='paid',
        )

        # Folders
        self.root_folder = Folder.objects.create(vault=self.vault, name='Assets')
        self.nested_folder = Folder.objects.create(vault=self.vault, parent_folder=self.root_folder, name='Logos')

        # Files in storage
        file1_content = b'File 1 content data'
        file2_content = b'File 2 nested logo data'
        file3_content = b'File 3 root file data'

        path1 = default_storage.save(f"vaults/{self.vault.id}/file1.txt", ContentFile(file1_content))
        path2 = default_storage.save(f"vaults/{self.vault.id}/nested.png", ContentFile(file2_content))
        path3 = default_storage.save(f"vaults/{self.vault.id}/root.pdf", ContentFile(file3_content))

        self.file1 = File.objects.create(
            vault=self.vault,
            folder=self.root_folder,
            original_filename='file1.txt',
            file_type='text/plain',
            storage_path=path1,
            file_size_bytes=len(file1_content)
        )
        self.file2 = File.objects.create(
            vault=self.vault,
            folder=self.nested_folder,
            original_filename='nested.png',
            file_type='image/png',
            storage_path=path2,
            file_size_bytes=len(file2_content)
        )
        self.file3 = File.objects.create(
            vault=self.vault,
            folder=None,
            original_filename='root.pdf',
            file_type='application/pdf',
            storage_path=path3,
            file_size_bytes=len(file3_content)
        )

        # Payment & Download Link
        self.payment = Payment.objects.create(
            vault=self.vault,
            client=self.buyer,
            client_email=self.buyer.email,
            amount_cents=4500,
            status='succeeded',
            gateway_reference_id='cs_test_download_123',
            paid_at=timezone.now()
        )
        self.download_link = DownloadLink.objects.create(
            vault=self.vault,
            payment=self.payment,
            expires_at=timezone.now() + timedelta(days=30),
            download_count=0
        )

    def tearDown(self):
        # Clean up storage files
        for f in [self.file1, self.file2, self.file3]:
            try:
                if f.storage_path and default_storage.exists(f.storage_path):
                    default_storage.delete(f.storage_path)
            except Exception:
                pass

    def test_download_vault_zip_streaming_and_tree_preservation(self):
        """Streaming download should succeed and unpack into correct directory hierarchy."""
        url = reverse('download_vault_zip', kwargs={'token': self.download_link.token})
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/zip')
        self.assertIn('aurora-brand-package.zip', response['Content-Disposition'])

        # Read streaming bytes
        content_bytes = b''.join(response.streaming_content)
        self.assertGreater(len(content_bytes), 0)

        # Inspect ZIP archive structure
        with zipfile.ZipFile(io.BytesIO(content_bytes), 'r') as zf:
            namelist = zf.namelist()
            # Expect:
            # - Assets/file1.txt
            # - Assets/Logos/nested.png
            # - root.pdf
            self.assertIn('Assets/file1.txt', namelist)
            self.assertIn('Assets/Logos/nested.png', namelist)
            self.assertIn('root.pdf', namelist)

            self.assertEqual(zf.read('Assets/file1.txt'), b'File 1 content data')
            self.assertEqual(zf.read('Assets/Logos/nested.png'), b'File 2 nested logo data')
            self.assertEqual(zf.read('root.pdf'), b'File 3 root file data')

        # Check metrics updated
        self.download_link.refresh_from_db()
        self.assertEqual(self.download_link.download_count, 1)
        self.assertIsNotNone(self.download_link.downloaded_at)

    def test_download_single_file(self):
        """Single file endpoint streams exact binary deliverable with headers."""
        url = reverse('download_single_file', kwargs={'token': self.download_link.token, 'file_id': self.file1.id})
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/plain')
        self.assertIn('filename="file1.txt"', response['Content-Disposition'])

        content_bytes = b''.join(response.streaming_content)
        self.assertEqual(content_bytes, b'File 1 content data')

    def test_expired_token_unauthenticated_returns_410(self):
        """Expired tokens without logged-in buyer return 410 Gone."""
        self.download_link.expires_at = timezone.now() - timedelta(days=1)
        self.download_link.save()

        url = reverse('download_vault_zip', kwargs={'token': self.download_link.token})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 410)
        self.assertContains(response, "This download link has expired", status_code=410)

    def test_expired_token_auto_renews_for_logged_in_buyer(self):
        """If paying buyer logs in and accesses expired token, auto-renew for 30 days."""
        self.download_link.expires_at = timezone.now() - timedelta(days=1)
        self.download_link.save()

        self.client.force_login(self.buyer)
        url = reverse('download_vault_zip', kwargs={'token': self.download_link.token})
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.download_link.refresh_from_db()
        self.assertGreater(self.download_link.expires_at, timezone.now())

    def test_invalid_token_returns_404(self):
        """Non-existent token returns 404."""
        url = reverse('download_vault_zip', kwargs={'token': 'non-existent-token-xyz'})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)

    def test_download_single_file_unrelated_vault_file_404(self):
        """Attempting to download a file belonging to a different vault with this token returns 404."""
        other_vault = Vault.objects.create(creator=self.seller, title='Other', price_cents=1000)
        unrelated_file = File.objects.create(
            vault=other_vault,
            original_filename='secret.txt',
            file_type='text/plain',
            storage_path='vaults/dummy.txt'
        )

        url = reverse('download_single_file', kwargs={'token': self.download_link.token, 'file_id': unrelated_file.id})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)
