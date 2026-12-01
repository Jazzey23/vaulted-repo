import json
import os
import shutil
from django.conf import settings
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from apps.accounts.models import CustomUser
from apps.vaults.models import Vault, Folder, File
from apps.payments.models import Payment
from apps.downloads.models import DownloadLink

class VaultsViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = CustomUser.objects.create_user(
            email='remy@studio.com',
            password='TestPassword123!',
            username='remy_studio'
        )
        if hasattr(self.user, 'profile'):
            self.user.profile.display_name = 'Remy'
            self.user.profile.save()

    def tearDown(self):
        media_vaults = os.path.join(settings.MEDIA_ROOT, 'vaults')
        if os.path.exists(media_vaults):
            shutil.rmtree(media_vaults, ignore_errors=True)

    def test_home_page_renders_ok(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'VAULTED')

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.headers['Location'])

    def test_dashboard_empty_state_and_demo_seed(self):
        self.client.login(email='remy@studio.com', password='TestPassword123!')
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No vaults in your database yet')
        self.assertContains(response, 'Load demo vaults')

        # Test seeding demo vaults
        seed_response = self.client.post(reverse('seed_demo_vaults'))
        self.assertRedirects(seed_response, reverse('dashboard'))
        self.assertEqual(Vault.objects.filter(creator=self.user).count(), 5)

        # Dashboard now displays the seeded vaults from DB
        res_after_seed = self.client.get(reverse('dashboard'))
        self.assertContains(res_after_seed, 'Aurora — Ref Sheet')
        self.assertContains(res_after_seed, 'Guild Banner Set')
        self.assertContains(res_after_seed, 'Chibi Emote Pack')
        self.assertContains(res_after_seed, 'Album Cover — v3')
        self.assertContains(res_after_seed, 'Tarot Deck (22)')

    def test_create_vault_page_renders_tree_elements(self):
        self.client.login(email='remy@studio.com', password='TestPassword123!')
        response = self.client.get(reverse('create_vault'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'vaults/create_vault.html')
        self.assertContains(response, 'New vault')
        self.assertContains(response, 'Upload files or whole folders')
        self.assertContains(response, 'New folder')
        self.assertContains(response, '+ Files')
        self.assertContains(response, 'Upload')
        self.assertContains(response, 'Vault root')
        self.assertNotContains(response, 'Client Handle / Name')

    def test_create_vault_with_nested_folder_tree(self):
        self.client.login(email='remy@studio.com', password='TestPassword123!')

        tree = [
            {'id': 'f_school', 'name': 'school', 'parentId': None},
            {'id': 'f_automata', 'name': 'Automata', 'parentId': 'f_school'}
        ]
        files_meta = [
            {'name': 'Automata.txt', 'size': 13631488, 'folderId': 'f_automata'}
        ]

        response = self.client.post(reverse('create_vault'), {
            'title': 'Automata Final Deliverables',
            'client_handle': '@nyx.games',
            'price': '480.00',
            'status': 'pending',
            'description': 'Deliverable files in nested school/Automata directory',
            'tree_structure': json.dumps(tree),
            'files_meta': json.dumps(files_meta),
        })

        vault = Vault.objects.get(title='Automata Final Deliverables', creator=self.user)
        self.assertRedirects(response, reverse('vault_detail', kwargs={'vault_id': vault.id}))
        self.assertEqual(vault.price_cents, 48000)
        self.assertEqual(vault.client_handle, '@nyx.games')

        # Check Folder hierarchy
        school_folder = Folder.objects.get(vault=vault, name='school')
        self.assertIsNone(school_folder.parent_folder)

        automata_folder = Folder.objects.get(vault=vault, name='Automata')
        self.assertEqual(automata_folder.parent_folder, school_folder)

        # Check File
        file_obj = File.objects.get(vault=vault, original_filename='Automata.txt')
        self.assertEqual(file_obj.folder, automata_folder)
        self.assertEqual(file_obj.file_size_bytes, 13631488)
        self.assertEqual(file_obj.file_type, 'txt')

    def test_vault_detail_view_and_client_tab(self):
        self.client.login(email='remy@studio.com', password='TestPassword123!')
        vault = Vault.objects.create(
            creator=self.user,
            title='Test Explorer Vault',
            client_handle='@studio.kettle',
            price_cents=10000,
            status='pending'
        )
        folder = Folder.objects.create(vault=vault, name='SubAssets')
        File.objects.create(
            vault=vault,
            folder=folder,
            original_filename='preview.png',
            file_type='png',
            storage_path='vaults/test/preview.png',
            file_size_bytes=2048
        )

        response = self.client.get(reverse('vault_detail', kwargs={'vault_id': vault.id}))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'vaults/vault_detail.html')
        self.assertContains(response, 'Test Explorer Vault')
        self.assertContains(response, 'SubAssets')
        self.assertContains(response, 'preview.png')
        self.assertContains(response, 'Client Vault Link')
        self.assertContains(response, 'Delete vault')

    def test_creator_vault_detail_previews_correct_image(self):
        self.client.login(email='remy@studio.com', password='TestPassword123!')
        
        # 1. Test Aurora vault
        aurora_vault = Vault.objects.create(
            creator=self.user,
            title='Aurora — Ref Sheet',
            client_handle='@studio.kettle',
            price_cents=48000,
            status='pending'
        )
        File.objects.create(
            vault=aurora_vault,
            original_filename='aurora_full_ref.png',
            file_type='image/png',
            storage_path=f"vaults/{aurora_vault.id}/aurora_full_ref.png",
            file_size_bytes=5000000
        )

        response = self.client.get(reverse('vault_detail', kwargs={'vault_id': aurora_vault.id}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'images/vault-aurora.png')
        self.assertEqual(aurora_vault.thumbnail, 'images/vault-aurora.png')

        # Check files_json contains the correct preview url
        files_json = response.context['files_json']
        self.assertIn('images/vault-aurora.png', files_json)

        # 2. Test Guild vault
        guild_vault = Vault.objects.create(
            creator=self.user,
            title='Guild Banner Set',
            client_handle='@nyx.games',
            price_cents=125000,
            status='pending'
        )
        File.objects.create(
            vault=guild_vault,
            original_filename='banner_hero.png',
            file_type='image/png',
            storage_path=f"vaults/{guild_vault.id}/banner_hero.png",
            file_size_bytes=5000000
        )
        g_resp = self.client.get(reverse('vault_detail', kwargs={'vault_id': guild_vault.id}))
        self.assertContains(g_resp, 'images/vault-guild.png')
        self.assertIn('images/vault-guild.png', g_resp.context['files_json'])

        # 3. Test Chibi vault
        chibi_vault = Vault.objects.create(
            creator=self.user,
            title='Chibi Emote Pack',
            client_handle='@lunacast',
            price_cents=24000,
            status='viewed'
        )
        File.objects.create(
            vault=chibi_vault,
            original_filename='emote_hype.png',
            file_type='image/png',
            storage_path=f"vaults/{chibi_vault.id}/emote_hype.png",
            file_size_bytes=5000000
        )
        c_resp = self.client.get(reverse('vault_detail', kwargs={'vault_id': chibi_vault.id}))
        self.assertContains(c_resp, 'images/vault-chibi.png')
        self.assertIn('images/vault-chibi.png', c_resp.context['files_json'])

        # 4. Test Album Cover vault
        album_vault = Vault.objects.create(
            creator=self.user,
            title='Album Cover — v3',
            client_handle='@reverb.fm',
            price_cents=90000,
            status='paid'
        )
        File.objects.create(
            vault=album_vault,
            original_filename='album_art_3000px.png',
            file_type='image/png',
            storage_path=f"vaults/{album_vault.id}/album_art_3000px.png",
            file_size_bytes=5000000
        )
        a_resp = self.client.get(reverse('vault_detail', kwargs={'vault_id': album_vault.id}))
        self.assertContains(a_resp, 'images/vault-album.png')
        self.assertIn('images/vault-album.png', a_resp.context['files_json'])

    def test_upload_actual_image_file_previews_correctly(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.login(email='remy@studio.com', password='TestPassword123!')
        
        # Test creating vault with real uploaded file
        img_content = b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82'
        uploaded = SimpleUploadedFile("custom_commission.png", img_content, content_type="image/png")
        
        files_meta = [{'name': 'custom_commission.png', 'size': len(img_content), 'folderId': None}]
        
        response = self.client.post(reverse('create_vault'), {
            'title': 'Custom Artwork Project',
            'client_handle': '@artclient',
            'price': '350.00',
            'files_meta': json.dumps(files_meta),
            'tree_structure': '[]',
            'uploaded_files': uploaded
        })
        
        vault = Vault.objects.get(title='Custom Artwork Project')
        self.assertRedirects(response, reverse('vault_detail', kwargs={'vault_id': vault.id}))
        
        # Open vault in creator side
        detail_resp = self.client.get(reverse('vault_detail', kwargs={'vault_id': vault.id}))
        self.assertEqual(detail_resp.status_code, 200)
        files_json = detail_resp.context['files_json']
        self.assertIn('/media/vaults/', files_json)
        self.assertIn('custom_commission.png', files_json)

        # Also test direct upload in vault_detail POST
        uploaded_extra = SimpleUploadedFile("extra_sketch.png", img_content, content_type="image/png")
        post_resp = self.client.post(reverse('vault_detail', kwargs={'vault_id': vault.id}), {
            'files': uploaded_extra
        })
        self.assertRedirects(post_resp, reverse('vault_detail', kwargs={'vault_id': vault.id}))
        detail_resp2 = self.client.get(reverse('vault_detail', kwargs={'vault_id': vault.id}))
        self.assertIn('extra_sketch.png', detail_resp2.context['files_json'])

    def test_public_vault_view(self):
        vault = Vault.objects.create(
            creator=self.user,
            title='Aurora — Ref Sheet',
            client_handle='@studio.kettle',
            price_cents=48000,
            status='pending',
            views_count=0
        )
        File.objects.create(
            vault=vault,
            original_filename='aurora_full_ref.png',
            file_type='image/png',
            storage_path=f"vaults/{vault.id}/aurora_full_ref.png",
            file_size_bytes=2400000
        )
        response = self.client.get(reverse('public_vault', kwargs={'sharing_token': vault.sharing_token}))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'vaults/public_vault.html')
        self.assertContains(response, 'Aurora — Ref Sheet')
        self.assertContains(response, '$480')
        self.assertContains(response, 'Low-res preview')
        self.assertContains(response, 'PREVIEW')
        self.assertContains(response, 'Sign up to unlock ($480)')
        self.assertContains(response, 'Watermark Protected')
        self.assertContains(response, 'images/vault-aurora.png')

        # Check views count incremented
        vault.refresh_from_db()
        self.assertEqual(vault.views_count, 1)

    def test_delete_vault_hard_deletes_when_no_sales(self):
        self.client.login(email='remy@studio.com', password='TestPassword123!')
        vault = Vault.objects.create(
            creator=self.user,
            title='To Be Deleted',
            price_cents=5000,
            status='draft'
        )
        vault_id = vault.id

        # POST to delete
        response = self.client.post(reverse('delete_vault', kwargs={'vault_id': vault_id}))
        self.assertRedirects(response, reverse('dashboard'))
        self.assertFalse(Vault.objects.filter(id=vault_id).exists())

    def test_delete_vault_soft_deletes_when_paid_orders_exist(self):
        from apps.payments.models import Payment
        self.client.login(email='remy@studio.com', password='TestPassword123!')
        vault = Vault.objects.create(
            creator=self.user,
            title='Sold Vault',
            price_cents=12000,
            status='paid'
        )
        buyer = CustomUser.objects.create_user(
            email='paidbuyer@studio.com',
            password='TestPassword123!',
            username='paidbuyer'
        )
        # Create a successful payment
        Payment.objects.create(
            vault=vault,
            client=buyer,
            client_email='paidbuyer@studio.com',
            amount_cents=12000,
            gateway_reference_id='pi_test_123',
            status='succeeded'
        )

        # POST to delete
        response = self.client.post(reverse('delete_vault', kwargs={'vault_id': vault.id}))
        self.assertRedirects(response, reverse('dashboard'))

        # Vault MUST NOT be deleted from DB
        vault.refresh_from_db()
        self.assertTrue(Vault.objects.filter(id=vault.id).exists())
        self.assertTrue(vault.is_archived)
        self.assertEqual(vault.status, 'archived')

    def test_payment_protect_prevents_raw_hard_delete(self):
        from apps.payments.models import Payment
        from django.db.models import ProtectedError
        vault = Vault.objects.create(
            creator=self.user,
            title='Protected Vault',
            price_cents=5000,
            status='paid'
        )
        Payment.objects.create(
            vault=vault,
            client_email='buyer@test.com',
            amount_cents=5000,
            gateway_reference_id='pi_protect_123',
            status='succeeded'
        )
        # Directly invoking vault.delete() should raise ProtectedError
        with self.assertRaises(ProtectedError):
            vault.delete()

    def test_archived_vault_public_view_states(self):
        from apps.payments.models import Payment
        vault = Vault.objects.create(
            creator=self.user,
            title='Archived Display Vault',
            price_cents=5000,
            status='archived',
            is_archived=True
        )
        buyer = CustomUser.objects.create_user(
            email='archivedbuyer@studio.com',
            password='TestPassword123!',
            username='archivedbuyer'
        )
        Payment.objects.create(
            vault=vault,
            client=buyer,
            client_email='archivedbuyer@studio.com',
            amount_cents=5000,
            gateway_reference_id='pi_archived_123',
            status='succeeded'
        )
        url = reverse('public_vault', kwargs={'sharing_token': vault.sharing_token})

        # 1. Unauthenticated / Non-buyer sees Vault Unlisted notice
        unauth_resp = self.client.get(url)
        self.assertEqual(unauth_resp.status_code, 200)
        self.assertContains(unauth_resp, 'Vault Unlisted')
        self.assertContains(unauth_resp, 'This vault has been closed by the creator')

        # 2. Authenticated buyer who paid sees Purchased & Preserved
        self.client.login(email='archivedbuyer@studio.com', password='TestPassword123!')
        buyer_resp = self.client.get(url)
        self.assertEqual(buyer_resp.status_code, 200)
        self.assertContains(buyer_resp, 'Purchased & Preserved')
        self.assertContains(buyer_resp, 'Archived by creator')

    def test_cannot_delete_other_user_vault(self):
        other_user = CustomUser.objects.create_user(
            email='other@studio.com',
            password='TestPassword123!',
            username='other_user'
        )
        other_vault = Vault.objects.create(
            creator=other_user,
            title='Other User Vault',
            price_cents=5000,
            status='draft'
        )

        # Logged in as self.user
        self.client.login(email='remy@studio.com', password='TestPassword123!')
        response = self.client.post(reverse('delete_vault', kwargs={'vault_id': other_vault.id}))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Vault.objects.filter(id=other_vault.id).exists())

    def test_public_vault_with_uploaded_image_sets_initial_preview_url(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.login(email='remy@studio.com', password='TestPassword123!')
        
        img_content = b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82'
        uploaded = SimpleUploadedFile("custom_photo.png", img_content, content_type="image/png")
        
        files_meta = [{'name': 'custom_photo.png', 'size': len(img_content), 'folderId': None}]
        
        self.client.post(reverse('create_vault'), {
            'title': 'Original Photo Vault',
            'client_handle': '@photoclient',
            'price': '100.00',
            'files_meta': json.dumps(files_meta),
            'tree_structure': '[]',
            'uploaded_files': uploaded
        })
        
        vault = Vault.objects.get(title='Original Photo Vault')
        public_resp = self.client.get(reverse('public_vault', kwargs={'sharing_token': vault.sharing_token}))
        self.assertEqual(public_resp.status_code, 200)
        self.assertIn('initial_preview_url', public_resp.context)
        self.assertIsNotNone(public_resp.context['initial_preview_url'])
        self.assertIn('custom_photo.png', public_resp.context['initial_preview_url'])

    def test_delete_file_cleans_up_storage(self):
        from apps.vaults.models import File
        self.client.login(email='remy@studio.com', password='TestPassword123!')
        vault = Vault.objects.create(
            creator=self.user,
            title='Delete File Vault',
            price_cents=1000
        )
        file_obj = File.objects.create(
            vault=vault,
            original_filename='deleteme.png',
            file_type='image/png',
            storage_path=f"vaults/{vault.id}/deleteme.png",
            preview_path=f"vaults/{vault.id}/deleteme.png"
        )
        resp = self.client.post(reverse('delete_file', kwargs={'vault_id': vault.id, 'file_id': file_obj.id}))
        self.assertRedirects(resp, reverse('vault_detail', kwargs={'vault_id': vault.id}))
        self.assertFalse(File.objects.filter(id=file_obj.id).exists())

    def test_public_vault_auth_gating(self):
        vault = Vault.objects.create(
            creator=self.user,
            title='Auth Gating Vault',
            price_cents=4500,
            status='pending'
        )
        url = reverse('public_vault', kwargs={'sharing_token': vault.sharing_token})

        # 1. Unauthenticated visitor: Must see sign up gate
        unauth_resp = self.client.get(url)
        self.assertEqual(unauth_resp.status_code, 200)
        self.assertContains(unauth_resp, 'Sign up to unlock ($45)')
        self.assertContains(unauth_resp, f"/register/?next={url}")

        # 2. Authenticated as creator: Must see creator notice
        self.client.login(email='remy@studio.com', password='TestPassword123!')
        creator_resp = self.client.get(url)
        self.assertEqual(creator_resp.status_code, 200)
        self.assertContains(creator_resp, 'You created this vault')
        self.client.logout()

        # 3. Authenticated as a buyer: Must see pay button with buyer email
        buyer = CustomUser.objects.create_user(
            email='buyer@studio.com',
            password='TestPassword123!',
            username='buyer_user'
        )
        self.client.login(email='buyer@studio.com', password='TestPassword123!')
        buyer_resp = self.client.get(url)
        self.assertEqual(buyer_resp.status_code, 200)
        self.assertContains(buyer_resp, 'Pay $45 & unlock files')
        self.assertContains(buyer_resp, 'buyer@studio.com')

    def test_delete_folder_cleans_up_subfolders_and_files(self):
        from apps.vaults.models import Folder, File
        self.client.login(email='remy@studio.com', password='TestPassword123!')
        vault = Vault.objects.create(
            creator=self.user,
            title='Delete Folder Vault',
            price_cents=1000
        )
        parent_folder = Folder.objects.create(vault=vault, name='Parent')
        sub_folder = Folder.objects.create(vault=vault, name='Child', parent_folder=parent_folder)
        file_obj = File.objects.create(
            vault=vault,
            folder=sub_folder,
            original_filename='nested.png',
            file_type='image/png',
            storage_path=f"vaults/{vault.id}/nested.png"
        )
        resp = self.client.post(reverse('delete_folder', kwargs={'vault_id': vault.id, 'folder_id': parent_folder.id}))
        self.assertRedirects(resp, reverse('vault_detail', kwargs={'vault_id': vault.id}))
        self.assertFalse(Folder.objects.filter(id=parent_folder.id).exists())
        self.assertFalse(Folder.objects.filter(id=sub_folder.id).exists())
        self.assertFalse(File.objects.filter(id=file_obj.id).exists())

    def test_dashboard_dual_tabs_navigation(self):
        self.client.login(email='remy@studio.com', password='TestPassword123!')
        
        # 1. Created Vaults Tab
        resp_created = self.client.get(reverse('dashboard') + '?tab=created')
        self.assertEqual(resp_created.status_code, 200)
        self.assertContains(resp_created, 'Created Vaults')
        self.assertContains(resp_created, 'Purchased')
        self.assertContains(resp_created, 'Released this month')
        self.assertNotContains(resp_created, 'Drop deliverables to start a new vault')
        self.assertContains(resp_created, 'globalDropOverlay')

        # 2. Purchased Vaults Tab (empty state)
        resp_purchased = self.client.get(reverse('dashboard') + '?tab=purchased')
        self.assertEqual(resp_purchased.status_code, 200)
        self.assertContains(resp_purchased, 'Your Library')
        self.assertContains(resp_purchased, 'No purchases yet')
        self.assertNotContains(resp_purchased, 'Released this month')

    def test_dashboard_purchased_tab_with_payments_and_badges(self):
        from apps.payments.models import Payment
        from apps.downloads.models import DownloadLink
        from django.utils import timezone

        seller = CustomUser.objects.create_user(
            email='seller_art@studio.com',
            password='TestPassword123!',
            username='seller_art'
        )
        if hasattr(seller, 'profile'):
            seller.profile.display_name = 'Kettle Studio'
            seller.profile.save()

        vault = Vault.objects.create(
            creator=seller,
            title='Epic Fantasy Pack',
            price_cents=7500,
            status='paid'
        )
        File.objects.create(
            vault=vault,
            original_filename='fantasy_hero.png',
            file_type='image/png',
            storage_path=f"vaults/{vault.id}/fantasy_hero.png",
            file_size_bytes=5242880
        )

        payment = Payment.objects.create(
            vault=vault,
            client=self.user,
            client_email=self.user.email,
            amount_cents=7500,
            gateway_reference_id='pi_fantasy_7500',
            status='succeeded',
            paid_at=timezone.now()
        )
        download_link = DownloadLink.objects.create(
            vault=vault,
            payment=payment,
            expires_at=timezone.now() + timezone.timedelta(days=30),
            download_count=0
        )

        self.client.login(email='remy@studio.com', password='TestPassword123!')

        # 1. First check: 0 downloads -> Ready to download badge
        resp = self.client.get(reverse('dashboard') + '?tab=purchased')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Epic Fantasy Pack')
        self.assertContains(resp, 'Kettle Studio')
        self.assertContains(resp, '$75')
        self.assertContains(resp, 'Ready to download')
        self.assertContains(resp, '1 file')

        # 2. Increment download count -> Downloaded badge
        download_link.download_count = 3
        download_link.save()

        resp_after_download = self.client.get(reverse('dashboard') + '?tab=purchased')
        self.assertEqual(resp_after_download.status_code, 200)
        self.assertContains(resp_after_download, 'Downloaded (3x)')
        self.assertNotContains(resp_after_download, 'Ready to download')

    def test_unauthenticated_user_cannot_access_download_token_on_paid_vault(self):
        seller = CustomUser.objects.create_user(
            email='artist_seller@studio.com',
            password='TestPassword123!',
            username='artistseller'
        )
        vault = Vault.objects.create(
            creator=seller,
            title='Sold Deliverable Vault',
            price_cents=5000,
            status='paid'
        )
        buyer = CustomUser.objects.create_user(
            email='actual_buyer@studio.com',
            password='TestPassword123!',
            username='actualbuyer'
        )
        payment = Payment.objects.create(
            vault=vault,
            client=buyer,
            client_email=buyer.email,
            amount_cents=5000,
            gateway_reference_id='pi_sold_123',
            status='succeeded',
            paid_at=timezone.now()
        )
        DownloadLink.objects.create(
            vault=vault,
            payment=payment,
            token='secret-token-xyz',
            expires_at=timezone.now() + timezone.timedelta(days=30),
            download_count=0
        )

        url = reverse('public_vault', kwargs={'sharing_token': vault.sharing_token})

        # 1. Unauthenticated visitor must NOT see or receive download_token
        unauth_resp = self.client.get(url)
        self.assertEqual(unauth_resp.status_code, 200)
        self.assertFalse(unauth_resp.context['user_has_paid'])
        self.assertIsNone(unauth_resp.context['download_token'])
        self.assertNotContains(unauth_resp, 'secret-token-xyz')
        self.assertNotContains(unauth_resp, 'Download All (.ZIP)')

        # 2. Authenticated non-buyer must NOT receive download_token
        self.client.login(email='remy@studio.com', password='TestPassword123!')
        nonbuyer_resp = self.client.get(url)
        self.assertEqual(nonbuyer_resp.status_code, 200)
        self.assertFalse(nonbuyer_resp.context['user_has_paid'])
        self.assertIsNone(nonbuyer_resp.context['download_token'])
        self.assertNotContains(nonbuyer_resp, 'secret-token-xyz')
        self.client.logout()

        # 3. Authenticated actual buyer receives download_token
        self.client.login(email='actual_buyer@studio.com', password='TestPassword123!')
        buyer_resp = self.client.get(url)
        self.assertEqual(buyer_resp.status_code, 200)
        self.assertTrue(buyer_resp.context['user_has_paid'])
        self.assertEqual(buyer_resp.context['download_token'], 'secret-token-xyz')
        self.assertContains(buyer_resp, 'secret-token-xyz')
        self.assertContains(buyer_resp, 'Download All (.ZIP)')

    def test_create_vault_with_duplicate_filenames_in_different_folders(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.login(email='remy@studio.com', password='TestPassword123!')

        f1 = SimpleUploadedFile("asset.png", b"file1_content", content_type="image/png")
        f2 = SimpleUploadedFile("asset.png", b"file2_content", content_type="image/png")

        tree_structure = json.dumps([
            {'id': 'folder1', 'name': 'Folder One', 'parentId': None},
            {'id': 'folder2', 'name': 'Folder Two', 'parentId': None},
        ])
        files_meta = json.dumps([
            {'id': 'item1', 'name': 'asset.png', 'size': 13, 'folderId': 'folder1'},
            {'id': 'item2', 'name': 'asset.png', 'size': 13, 'folderId': 'folder2'},
        ])

        response = self.client.post(reverse('create_vault'), {
            'title': 'Duplicate Filenames Vault',
            'price': '50',
            'tree_structure': tree_structure,
            'files_meta': files_meta,
            'uploaded_files': [f1, f2]
        })
        vault = Vault.objects.get(title='Duplicate Filenames Vault')
        self.assertRedirects(response, reverse('vault_detail', kwargs={'vault_id': vault.id}))

        files = list(vault.files.all().order_by('id'))
        self.assertEqual(len(files), 2)
        self.assertEqual(files[0].original_filename, 'asset.png')
        self.assertEqual(files[1].original_filename, 'asset.png')
        # Ensure they are saved in their respective folders
        self.assertEqual(files[0].folder.name, 'Folder One')
        self.assertEqual(files[1].folder.name, 'Folder Two')
        # Ensure actual storage paths are distinct
        self.assertNotEqual(files[0].storage_path, files[1].storage_path)
