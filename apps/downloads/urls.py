from django.urls import path
from apps.downloads import views

urlpatterns = [
    path('download/<str:token>/', views.download_vault_zip, name='download_vault_zip'),
    path('download/<str:token>/file/<int:file_id>/', views.download_single_file, name='download_single_file'),
]
