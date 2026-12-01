import json
import os
import sys
import uuid
from datetime import timedelta
import stripe

from django.conf import settings
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.csrf import csrf_exempt
from django.http import HttpResponse, JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.contrib import messages

from apps.vaults.models import Vault
from apps.payments.models import Payment
from apps.downloads.models import DownloadLink


@login_required(login_url='login')
def create_checkout_session(request, sharing_token):
    vault = get_object_or_404(Vault, sharing_token=sharing_token)

    # 1. Verification checks
    if vault.is_archived:
        messages.error(request, "This vault has been archived and is no longer accepting orders.")
        return redirect('public_vault', sharing_token=sharing_token)

    if vault.creator == request.user:
        messages.info(request, "You are the creator of this vault.")
        return redirect('vault_detail', vault_id=vault.id)

    # Check if client has already bought this vault
    already_paid = Payment.objects.filter(
        vault=vault,
        client=request.user,
        status='succeeded'
    ).exists()
    if already_paid:
        messages.info(request, "You have already purchased this vault. Access your files anytime below.")
        return redirect(reverse('dashboard') + '?tab=purchased')

    # 2. Create pending Payment record in database
    payment = Payment.objects.create(
        vault=vault,
        client=request.user,
        client_email=request.user.email,
        amount_cents=vault.price_cents,
        currency=vault.currency,
        gateway_reference_id=f"init_{uuid.uuid4().hex[:16]}",
        status='initiated'
    )

    stripe_secret = getattr(settings, 'STRIPE_SECRET_KEY', '')

    # 3. Development / Test simulation mode (when no Stripe secret key or testing)
    is_sim_mode = (
        not stripe_secret
        or stripe_secret.startswith('mock_')
        or getattr(settings, 'PAYMENTS_TEST_MODE', False)
        or ('test' in sys.argv and not getattr(settings, 'PAYMENTS_FORCE_LIVE', False))
    )
    if is_sim_mode:
        payment.status = 'succeeded'
        payment.paid_at = timezone.now()
        payment.gateway_reference_id = f"sim_{uuid.uuid4().hex[:16]}"
        payment.save(update_fields=['status', 'paid_at', 'gateway_reference_id'])

        if vault.status in ['pending', 'viewed']:
            vault.status = 'paid'
            vault.save(update_fields=['status'])

        # Provision download link
        DownloadLink.objects.get_or_create(
            vault=vault,
            payment=payment,
            defaults={
                'expires_at': timezone.now() + timedelta(days=30),
                'download_count': 0
            }
        )
        return redirect('payment_success', payment_id=payment.id)

    # 4. Live / Stripe Test Mode integration
    stripe.api_key = stripe_secret
    success_url = request.build_absolute_uri(
        reverse('payment_success', kwargs={'payment_id': payment.id})
    ) + '?session_id={CHECKOUT_SESSION_ID}'
    cancel_url = request.build_absolute_uri(
        reverse('public_vault', kwargs={'sharing_token': vault.sharing_token})
    )

    try:
        checkout_session = stripe.checkout.Session.create(
            customer_email=request.user.email,
            client_reference_id=str(request.user.id),
            metadata={
                'vault_id': str(vault.id),
                'payment_id': str(payment.id),
                'user_id': str(request.user.id),
            },
            line_items=[{
                'price_data': {
                    'currency': vault.currency.lower(),
                    'unit_amount': vault.price_cents,
                    'product_data': {
                        'name': vault.title,
                        'description': f"Deliverable files for {vault.title}",
                    },
                },
                'quantity': 1,
            }],
            mode='payment',
            success_url=success_url,
            cancel_url=cancel_url,
        )
        payment.gateway_reference_id = checkout_session.id
        payment.save(update_fields=['gateway_reference_id'])
        return redirect(checkout_session.url)
    except Exception as e:
        payment.status = 'failed'
        payment.save(update_fields=['status'])
        messages.error(request, f"Unable to start payment: {str(e)}")
        return redirect('public_vault', sharing_token=sharing_token)


@csrf_exempt
def stripe_webhook(request):
    if request.method != 'POST':
        return HttpResponse(status=405)

    payload = request.body
    sig_header = request.META.get('HTTP_STRIPE_SIGNATURE')
    webhook_secret = getattr(settings, 'STRIPE_WEBHOOK_SECRET', '')

    event = None
    if webhook_secret and sig_header:
        try:
            event = stripe.Webhook.construct_event(
                payload, sig_header, webhook_secret
            )
        except Exception:
            return HttpResponse(status=400)
    else:
        try:
            event = json.loads(payload)
        except Exception:
            return HttpResponse(status=400)

    event_type = event.get('type')
    if event_type in ['checkout.session.completed', 'payment_intent.succeeded']:
        session_obj = event.get('data', {}).get('object', {})
        session_id = session_obj.get('id')
        metadata = session_obj.get('metadata') or {}
        payment_id = metadata.get('payment_id')

        payment = None
        if payment_id:
            payment = Payment.objects.filter(id=payment_id).first()
        if not payment and session_id:
            payment = Payment.objects.filter(gateway_reference_id=session_id).first()

        if payment and payment.status != 'succeeded':
            payment.status = 'succeeded'
            payment.paid_at = timezone.now()
            payment.save(update_fields=['status', 'paid_at'])

            v = payment.vault
            if v.status in ['pending', 'viewed']:
                v.status = 'paid'
                v.save(update_fields=['status'])

            # Provision download link
            DownloadLink.objects.get_or_create(
                vault=v,
                payment=payment,
                defaults={
                    'expires_at': timezone.now() + timedelta(days=30),
                    'download_count': 0
                }
            )

    return JsonResponse({'status': 'received'})


@login_required(login_url='login')
def payment_success(request, payment_id):
    payment = get_object_or_404(Payment, id=payment_id, client=request.user)
    session_id = request.GET.get('session_id')
    stripe_secret = getattr(settings, 'STRIPE_SECRET_KEY', '')

    # If status is still initiated, check if Stripe already processed it
    if payment.status == 'initiated' and session_id and stripe_secret and not stripe_secret.startswith('mock_'):
        try:
            stripe.api_key = stripe_secret
            checkout_session = stripe.checkout.Session.retrieve(session_id)
            if checkout_session.payment_status == 'paid':
                payment.status = 'succeeded'
                payment.paid_at = timezone.now()
                payment.save(update_fields=['status', 'paid_at'])

                v = payment.vault
                if v.status in ['pending', 'viewed']:
                    v.status = 'paid'
                    v.save(update_fields=['status'])

                DownloadLink.objects.get_or_create(
                    vault=v,
                    payment=payment,
                    defaults={
                        'expires_at': timezone.now() + timedelta(days=30),
                        'download_count': 0
                    }
                )
        except Exception:
            pass

    # Retrieve associated download link
    try:
        download_link = payment.download_link
    except Exception:
        # Guarantee a download link is provisioned if payment is succeeded
        if payment.status == 'succeeded':
            download_link = DownloadLink.objects.create(
                vault=payment.vault,
                payment=payment,
                expires_at=timezone.now() + timedelta(days=30),
                download_count=0
            )
        else:
            download_link = None

    vault = payment.vault
    total_files = vault.files.count()
    total_size = sum(f.file_size_bytes or 0 for f in vault.files.all())

    context = {
        'payment': payment,
        'vault': vault,
        'download_link': download_link,
        'total_files': total_files,
        'total_size': total_size,
    }
    return render(request, 'payments/success.html', context)
