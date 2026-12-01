"""
URL configuration for vaulted project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
"""
from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.conf.urls.static import static
from django.views.static import serve

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('apps.vaults.urls')),
    path('', include('apps.accounts.urls')),
    path('', include('apps.payments.urls')),
    path('', include('apps.downloads.urls')),
    re_path(r'^static/(?P<path>.*)$', serve, {'document_root': settings.STATICFILES_DIRS[0]}),
    re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
]

handler400 = 'vaulted.views.custom_400'
handler403 = 'vaulted.views.custom_403'
handler404 = 'vaulted.views.custom_404'
handler500 = 'vaulted.views.custom_500'
