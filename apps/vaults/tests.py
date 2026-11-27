import json
import os
import shutil
from django.conf import settings
from django.test import TestCase, Client
from django.urls import reverse
from apps.accounts.models import CustomUser
from apps.vaults.models import Vault, Folder, File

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
        self.assertContains(response, 'Vaultwork')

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
        self.assertContains(response, 'Pay $480 & unlock files')
        self.assertContains(response, 'Watermark Protected')
        self.assertContains(response, 'images/vault-aurora.png')

        # Check views count incremented
        vault.refresh_from_db()
        self.assertEqual(vault.views_count, 1)

    def test_delete_vault(self):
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
