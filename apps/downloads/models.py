import secrets
from django.db import models
from apps.vaults.models import Vault
from apps.payments.models import Payment

def generate_secure_token():
    return secrets.token_urlsafe(32)

class DownloadLink(models.Model):
    vault = models.ForeignKey(Vault, on_delete=models.CASCADE, related_name='download_links')
    payment = models.OneToOneField(Payment, on_delete=models.CASCADE, related_name='download_link')
    token = models.CharField(max_length=255, unique=True, default=generate_secure_token)
    expires_at = models.DateTimeField()
    download_count = models.IntegerField(default=0)
    downloaded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['vault']),
        ]