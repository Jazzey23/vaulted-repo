from django.urls import path
from . import views

urlpatterns = [
    path('vaults/<uuid:sharing_token>/checkout/', views.create_checkout_session, name='create_checkout_session'),
    path('payments/webhook/', views.stripe_webhook, name='stripe_webhook'),
    path('orders/<int:payment_id>/success/', views.payment_success, name='payment_success'),
]
