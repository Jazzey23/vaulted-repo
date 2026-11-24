import os
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from apps.vaults.models import Vault, File
from apps.payments.models import Payment

User = get_user_model()

class Command(BaseCommand):
    help = 'Seeds sample Figma vaults into the database for a user'

    def add_arguments(self, parser):
        parser.add_argument('--email', type=str, help='Email of user to seed vaults for')

    def handle(self, *args, **options):
        email = options.get('email')
        if email:
            users = User.objects.filter(email=email)
            if not users.exists():
                self.stderr.write(self.style.ERROR(f"User with email '{email}' not found."))
                return
        else:
            users = User.objects.filter(role='creator')
            if not users.exists():
                users = User.objects.all()[:1]

        if not users.exists():
            self.stderr.write(self.style.ERROR("No users found to seed."))
            return

        for user in users:
            self.stdout.write(f"Seeding vaults for {user.email}...")
            demo_data = [
                {
                    'title': 'Aurora — Ref Sheet',
                    'client_handle': '@studio.kettle',
                    'price_cents': 48000,
                    'status': 'pending',
                    'views_count': 9,
                    'files': ['aurora_full_ref.png', 'aurora_palette.png', 'aurora_poses.psd', 'aurora_expressions.png', 'aurora_turnaround.psd', 'aurora_outfits.png', 'aurora_props.png', 'aurora_details.png', 'aurora_final.png'],
                },
                {
                    'title': 'Guild Banner Set',
                    'client_handle': '@nyx.games',
                    'price_cents': 125000,
                    'status': 'pending',
                    'views_count': 3,
                    'files': ['banner_hero.png', 'banner_sidebar.png', 'banner_square.png', 'banner_assets.zip'],
                },
                {
                    'title': 'Chibi Emote Pack',
                    'client_handle': '@lunacast',
                    'price_cents': 24000,
                    'status': 'viewed',
                    'views_count': 5,
                    'files': ['emote_hype.png', 'emote_gg.png', 'emote_cry.png', 'emote_rage.png'],
                },
                {
                    'title': 'Album Cover — v3',
                    'client_handle': '@reverb.fm',
                    'price_cents': 90000,
                    'status': 'paid',
                    'views_count': 14,
                    'files': ['album_art_3000px.png', 'album_art_vinyl.png', 'album_master.psd'],
                },
                {
                    'title': 'Tarot Deck (22)',
                    'client_handle': '@private link',
                    'price_cents': 160000,
                    'status': 'draft',
                    'views_count': 0,
                    'files': [],
                },
            ]

            static_img_map = {
                'Aurora — Ref Sheet': 'static/images/vault-aurora.png',
                'Guild Banner Set': 'static/images/vault-guild.png',
                'Chibi Emote Pack': 'static/images/vault-chibi.png',
                'Album Cover — v3': 'static/images/vault-album.png',
                'Tarot Deck (22)': 'static/images/vault-tarot.png',
            }

            created_count = 0
            for item in demo_data:
                vault, created = Vault.objects.get_or_create(
                    creator=user,
                    title=item['title'],
                    defaults={
                        'client_handle': item['client_handle'],
                        'price_cents': item['price_cents'],
                        'status': item['status'],
                        'views_count': item['views_count'],
                        'description': f"Deliverables for {item['client_handle']}",
                    }
                )
                if created:
                    created_count += 1
                    static_img_path = static_img_map.get(item['title'])
                    img_bytes = None
                    if static_img_path and os.path.exists(static_img_path):
                        with open(static_img_path, 'rb') as f_img:
                            img_bytes = f_img.read()

                    for fname in item['files']:
                        save_path = f"vaults/{vault.id}/{fname}"
                        is_img = fname.endswith('.png')
                        actual_path = save_path
                        if is_img and img_bytes:
                            try:
                                actual_path = default_storage.save(save_path, ContentFile(img_bytes))
                            except Exception:
                                actual_path = save_path

                        File.objects.create(
                            vault=vault,
                            original_filename=fname,
                            file_type='image/png' if is_img else 'application/octet-stream',
                            storage_path=actual_path,
                            preview_path=actual_path if is_img else None,
                            file_size_bytes=1024 * 1024 * 5,
                            preview_status='completed'
                        )
                    if item['status'] == 'paid':
                        Payment.objects.create(
                            vault=vault,
                            client_email='client@reverb.fm',
                            amount_cents=item['price_cents'],
                            gateway_reference_id=f"pi_demo_{vault.id}",
                            status='succeeded',
                            paid_at=timezone.now()
                        )

            self.stdout.write(self.style.SUCCESS(f"Successfully seeded {created_count} vaults for {user.email}!"))
