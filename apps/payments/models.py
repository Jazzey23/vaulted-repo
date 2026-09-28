from django.db import models
from django.conf import settings
from apps.vaults.models import Vault

class Payment(models.Model):
    vault = models.ForeignKey(Vault, on_delete=models.CASCADE, related_name='payments')
    client = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='payments')
    client_email = models.EmailField()
    amount_cents = models.IntegerField()
    currency = models.CharField(max_length=3, default='USD')
    gateway_reference_id = models.CharField(max_length=255, unique=True)
    
    STATUS_CHOICES = (
        ('initiated', 'Initiated'),
        ('succeeded', 'Succeeded'),
        ('failed', 'Failed'),
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='initiated')
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['vault']),
            models.Index(fields=['client']),
        ]