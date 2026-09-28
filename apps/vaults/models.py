import uuid
from django.db import models
from django.conf import settings

class Vault(models.Model):
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='vaults')
    sharing_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    price_cents = models.IntegerField(default=0)
    currency = models.CharField(max_length=3, default='USD')
    
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('paid', 'Paid'),
        ('released', 'Released'),
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=['creator']),
            models.Index(fields=['creator', 'status']),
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