import uuid
import os
from django.db import models
from django.conf import settings
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.core.files.storage import default_storage

class Vault(models.Model):
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='vaults')
    sharing_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    price_cents = models.IntegerField(default=0)
    currency = models.CharField(max_length=3, default='USD')
    
    STATUS_CHOICES = (
        ('draft', 'Draft'),
        ('pending', 'Pending'),
        ('viewed', 'Viewed'),
        ('paid', 'Paid'),
        ('released', 'Released'),
        ('archived', 'Archived'),
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    is_archived = models.BooleanField(default=False)
    client_handle = models.CharField(max_length=100, blank=True, null=True, default='')
    views_count = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def formatted_price(self):
        cents = self.price_cents or 0
        if cents % 100 == 0:
            return f"${cents // 100:,}"
        return f"${cents / 100:,.2f}"

    @property
    def status_category(self):
        mapping = {
            'pending': 'awaiting',
            'viewed': 'awaiting',
            'paid': 'released',
            'released': 'released',
            'draft': 'drafts',
            'archived': 'archived',
        }
        return mapping.get(self.status, 'drafts')

    @property
    def status_label(self):
        labels = {
            'pending': 'Awaiting',
            'viewed': 'Viewed',
            'paid': 'Paid',
            'released': 'Released',
            'draft': 'Draft',
            'archived': 'Archived',
        }
        return labels.get(self.status, self.get_status_display())

    @property
    def badge_styles(self):
        styles = {
            'pending': ('bg-[rgba(184,242,77,0.6)]', 'text-[#072e1d]'),
            'viewed': ('bg-[#d3ecd8]', 'text-[#0a5530]'),
            'paid': ('bg-[#0c6d38]', 'text-[#fbfdf9]'),
            'released': ('bg-[#0c6d38]', 'text-[#fbfdf9]'),
            'draft': ('bg-[rgba(7,46,29,0.08)]', 'text-[rgba(7,46,29,0.55)]'),
            'archived': ('bg-amber-100', 'text-amber-900'),
        }
        return styles.get(self.status, ('bg-[rgba(7,46,29,0.08)]', 'text-[rgba(7,46,29,0.55)]'))

    @property
    def thumbnail(self):
        title_lower = (self.title or '').lower()
        if 'aurora' in title_lower:
            return 'images/vault-aurora.png'
        elif 'guild' in title_lower or 'banner' in title_lower:
            return 'images/vault-guild.png'
        elif 'chibi' in title_lower or 'emote' in title_lower:
            return 'images/vault-chibi.png'
        elif 'album' in title_lower:
            return 'images/vault-album.png'
        elif 'tarot' in title_lower:
            return 'images/vault-tarot.png'

        for file in self.files.all():
            if file.preview_path:
                return file.preview_path
            fname = (file.original_filename or '').lower()
            if any(fname.endswith(ext) for ext in ['.png', '.jpg', '.jpeg', '.webp', '.svg', '.gif']):
                if 'aurora' in fname:
                    return 'images/vault-aurora.png'
                elif 'guild' in fname or 'banner' in fname:
                    return 'images/vault-guild.png'
                elif 'chibi' in fname or 'emote' in fname:
                    return 'images/vault-chibi.png'
                elif 'album' in fname:
                    return 'images/vault-album.png'
                elif 'tarot' in fname:
                    return 'images/vault-tarot.png'

        return 'images/demo-preview.png'

    def __str__(self):
        return f"{self.title} ({self.status})"

    class Meta:
        indexes = [
            models.Index(fields=['creator']),
            models.Index(fields=['creator', 'status']),
            models.Index(fields=['creator', 'is_archived']),
        ]

class Folder(models.Model):
    vault = models.ForeignKey(Vault, on_delete=models.CASCADE, related_name='folders')
    parent_folder = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, related_name='subfolders')
    name = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['vault']),
            models.Index(fields=['parent_folder']),
        ]

class File(models.Model):
    vault = models.ForeignKey(Vault, on_delete=models.CASCADE, related_name='files')
    folder = models.ForeignKey(Folder, on_delete=models.CASCADE, null=True, blank=True, related_name='files')
    original_filename = models.CharField(max_length=255)
    file_type = models.CharField(max_length=50)
    storage_path = models.CharField(max_length=512)
    file_size_bytes = models.BigIntegerField(null=True, blank=True)
    
    PREVIEW_STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('not_applicable', 'Not Applicable'),
    )
    preview_status = models.CharField(max_length=20, choices=PREVIEW_STATUS_CHOICES, default='pending')
    preview_path = models.CharField(max_length=512, null=True, blank=True)
    preview_generated_at = models.DateTimeField(null=True, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['vault']),
            models.Index(fields=['folder']),
        ]


@receiver(post_delete, sender=File)
def cleanup_file_storage(sender, instance, **kwargs):
    """
    Automatically clean up file binaries from cloud or local storage
    whenever a File record is deleted directly or cascaded.
    """
    paths_to_delete = {instance.storage_path, instance.preview_path} - {None, ''}
    for path in paths_to_delete:
        try:
            default_storage.delete(path)
        except Exception:
            pass
