from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('vaults/create/', views.create_vault, name='create_vault'),
    path('vaults/<int:vault_id>/', views.vault_detail, name='vault_detail'),
    path('vaults/<int:vault_id>/delete/', views.delete_vault, name='delete_vault'),
    path('vaults/<int:vault_id>/folders/<int:folder_id>/delete/', views.delete_folder, name='delete_folder'),
    path('vaults/<int:vault_id>/files/<int:file_id>/delete/', views.delete_file, name='delete_file'),
    path('v/<uuid:sharing_token>/', views.public_vault_view, name='public_vault'),
    path('vaults/seed-demo/', views.seed_demo_vaults_view, name='seed_demo_vaults'),
]
