from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils.text import slugify
from apps.accounts.models import Profile

User = get_user_model()

class LoginForm(forms.Form):
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'placeholder': 'you@studio.com',
            'autocomplete': 'email',
        })
    )
    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={
            'placeholder': '••••••••',
            'autocomplete': 'current-password',
        })
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean_email(self):
        email = self.cleaned_data.get('email', '')
        return email.strip().lower()

    def clean(self):
        cleaned_data = super().clean()
        email = cleaned_data.get('email')
        password = cleaned_data.get('password')

        if email and password:
            self.user_cache = authenticate(
                self.request,
                email=email,
                password=password
            )
            if self.user_cache is None:
                raise ValidationError(
                    "Invalid email or password.",
                    code='invalid_login'
                )
            if not self.user_cache.is_active:
                raise ValidationError(
                    "This account is inactive.",
                    code='inactive'
                )
        return cleaned_data

    def get_user(self):
        return self.user_cache


class RegisterForm(forms.Form):
    ROLE_CHOICES = (
        ('creator', 'Creator'),
        ('client', 'Client'),
    )

    role = forms.ChoiceField(
        choices=ROLE_CHOICES,
        initial='creator',
        required=True
    )
    display_name = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={
            'placeholder': 'Remy Lin',
        })
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'placeholder': 'you@studio.com',
            'autocomplete': 'email',
        })
    )
    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={
            'placeholder': '••••••••',
            'autocomplete': 'new-password',
        })
    )

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError(
                "An account with this email already exists.",
                code='duplicate_email'
            )
        return email

    def clean_password(self):
        password = self.cleaned_data.get('password')
        if password:
            validate_password(password)
        return password

    def clean_display_name(self):
        display_name = self.cleaned_data.get('display_name', '')
        return display_name.strip() if display_name else ''

    def clean_role(self):
        role = self.cleaned_data.get('role', 'creator')
        if role not in dict(self.ROLE_CHOICES):
            return 'creator'
        return role

    def save(self):
        email = self.cleaned_data['email']
        password = self.cleaned_data['password']
        role = self.cleaned_data['role']
        display_name = self.cleaned_data.get('display_name') or email.split('@')[0]

        # Generate a unique username from email
        base_username = email.split('@')[0]
        username = base_username
        counter = 1
        while User.objects.filter(username__iexact=username).exists():
            username = f"{base_username}{counter}"
            counter += 1

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            role=role
        )

        # Update profile with display name and custom slug if provided
        if hasattr(user, 'profile'):
            profile = user.profile
            profile.display_name = display_name
            base_slug = slugify(display_name) or username
            slug = base_slug
            counter = 1
            while Profile.objects.filter(public_slug=slug).exclude(id=profile.id).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            profile.public_slug = slug
            profile.save()

        return user
