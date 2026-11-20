from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils.text import slugify
from .models import CustomUser, Profile

@receiver(post_save, sender=CustomUser)
def create_or_update_user_profile(sender, instance, created, **kwargs):
    if created:
        email_prefix = instance.email.split('@')[0] if instance.email else 'user'
        base_slug = slugify(instance.username or email_prefix) or 'creator'
        slug = base_slug
        counter = 1
        while Profile.objects.filter(public_slug=slug).exists():
            slug = f"{base_slug}-{counter}"
            counter += 1

        Profile.objects.get_or_create(
            user=instance,
            defaults={
                'display_name': instance.username or email_prefix,
                'public_slug': slug
            }
        )
