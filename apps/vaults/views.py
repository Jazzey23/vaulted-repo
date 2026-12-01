import json
import os
from decimal import Decimal
from django.conf import settings
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction, models
from django.db.models import Sum, Count, Q, OuterRef, Subquery, IntegerField
from django.db.models.functions import Coalesce
from django.urls import reverse
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django.utils import timezone
from .models import Vault, Folder, File
from .utils import generate_watermarked_image
from apps.payments.models import Payment

def home(request):
    return render(request, 'home.html')

@login_required(login_url='login')
def dashboard(request):
    user = request.user
    user_vaults = Vault.objects.filter(creator=user).prefetch_related('files').order_by('-created_at')

    now = timezone.now()

    # 1. Released this month: Succeeded payments or paid/released vaults this month
    payments_this_month = Payment.objects.filter(
        vault__creator=user,
        status='succeeded',
        paid_at__year=now.year,
        paid_at__month=now.month
    )
    month_released_cents = payments_this_month.aggregate(total=Sum('amount_cents'))['total'] or 0

    vaults_released_month = user_vaults.filter(
        status__in=['released', 'paid'],
        updated_at__year=now.year,
        updated_at__month=now.month
    ).aggregate(total=Sum('price_cents'))['total'] or 0

    total_released_cents = max(month_released_cents, vaults_released_month)
    if total_released_cents % 100 == 0:
        released_str = f"${total_released_cents // 100:,}"
    else:
        released_str = f"${total_released_cents / 100:,.2f}"

    released_count = user_vaults.filter(status__in=['released', 'paid']).count()
    if released_count > 0:
        released_sub = f"{released_count} vault{'s' if released_count != 1 else ''} unlocked"
    else:
        released_sub = "No payouts yet"

    # 2. Held in escrow: Pending or viewed vaults
    escrow_vaults = user_vaults.filter(status__in=['pending', 'viewed'])
    escrow_cents = escrow_vaults.aggregate(total=Sum('price_cents'))['total'] or 0
    escrow_count = escrow_vaults.count()
    if escrow_cents % 100 == 0:
        escrow_str = f"${escrow_cents // 100:,}"
    else:
        escrow_str = f"${escrow_cents / 100:,.2f}"
    escrow_sub = f"{escrow_count} vault{'s' if escrow_count != 1 else ''} pending"

    # 3. All-time client views
    total_views = user_vaults.aggregate(total=Sum('views_count'))['total'] or 0
    views_sub = "across all links" if total_views > 0 else "0 views recorded"

    # 4. Active vaults
    active_count = user_vaults.filter(is_archived=False).exclude(status__in=['released', 'paid', 'archived']).count()
    active_sub = "across all clients"

    metrics = {
        'released_month': released_str,
        'released_sub': released_sub,
        'escrow_amount': escrow_str,
        'escrow_sub': escrow_sub,
        'views_7d': str(total_views),
        'views_sub': views_sub,
        'active_vaults': str(active_count),
        'active_sub': active_sub,
    }

    vaults_list = []
    for v in user_vaults:
        badge_bg, badge_text = v.badge_styles
        thumb = v.thumbnail
        client_link = request.build_absolute_uri(reverse('public_vault', kwargs={'sharing_token': v.sharing_token}))
        has_paid_sales = v.payments.filter(status='succeeded').exists()
        vaults_list.append({
            'id': str(v.id),
            'sharing_token': str(v.sharing_token),
            'client_link': client_link,
            'title': v.title,
            'client_handle': v.client_handle or '@private link',
            'views_count': v.views_count,
            'files_count': v.files.count() if v.files.count() > 0 else '—',
            'price_formatted': v.formatted_price,
            'status': v.status_category,
            'status_label': v.status_label,
            'is_archived': v.is_archived,
            'has_paid_sales': has_paid_sales,
            'badge_bg': badge_bg,
            'badge_text': badge_text,
            'thumbnail': thumb,
            'created_at': v.created_at,
        })

    active_tab = request.GET.get('tab', 'created')
    if active_tab not in ['created', 'purchased']:
        active_tab = 'created'

    # Query purchased vaults for this user
    purchased_payments = Payment.objects.filter(
        client=user,
        status='succeeded'
    ).select_related('vault', 'vault__creator', 'vault__creator__profile').prefetch_related('vault__files').order_by('-paid_at')

    purchased_vaults_list = []
    for payment in purchased_payments:
        v = payment.vault
        creator_name = (
            v.creator.profile.display_name
            if hasattr(v.creator, 'profile') and v.creator.profile.display_name
            else (f"@{v.creator.username}" if v.creator.username else v.creator.email)
        )
        files_qs = v.files.all()
        total_files = len(files_qs)
        total_size = sum(f.file_size_bytes or 0 for f in files_qs)

        try:
            download_link = payment.download_link
        except Exception:
            download_link = None

        download_count = download_link.download_count if download_link else 0
        downloaded_at = download_link.downloaded_at if download_link else None

        if download_count == 0:
            download_badge_label = 'Ready to download'
            download_badge_class = 'bg-[#edf7ef] text-[#0a5530] border-[#6fc384]/40'
            is_new_download = True
        else:
            download_badge_label = f'Downloaded ({download_count}x)'
            download_badge_class = 'bg-stone-100 text-stone-600 border-stone-200'
            is_new_download = False

        price_str = f"${payment.amount_cents / 100:,.2f}" if payment.amount_cents % 100 != 0 else f"${payment.amount_cents // 100:,}"

        purchased_vaults_list.append({
            'payment_id': payment.id,
            'vault_id': v.id,
            'title': v.title,
            'sharing_token': str(v.sharing_token),
            'creator_name': creator_name,
            'client_link': reverse('public_vault', kwargs={'sharing_token': v.sharing_token}),
            'paid_at': payment.paid_at or payment.created_at,
            'price_formatted': price_str,
            'files_count': total_files,
            'total_size_bytes': total_size,
            'thumbnail': v.thumbnail,
            'is_archived': v.is_archived,
            'download_count': download_count,
            'downloaded_at': downloaded_at,
            'download_badge_label': download_badge_label,
            'download_badge_class': download_badge_class,
            'is_new_download': is_new_download,
            'download_token': download_link.token if download_link else None,
        })

    context = {
        'metrics': metrics,
        'vaults': vaults_list,
        'total_vaults_count': user_vaults.count(),
        'purchased_vaults': purchased_vaults_list,
        'purchased_count': len(purchased_vaults_list),
        'active_tab': active_tab,
        'user': user,
    }
    return render(request, 'vaults/dashboard.html', context)


@login_required(login_url='login')
def create_vault(request):
    if request.method == 'GET':
        return render(request, 'vaults/create_vault.html')

    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        client_handle = request.POST.get('client_handle', '').strip()
        price_input = request.POST.get('price', '').strip().replace('$', '').replace(',', '')
        status = request.POST.get('status', 'pending')
        description = request.POST.get('description', '').strip()

        if not title:
            messages.error(request, 'Vault title is required.')
            return redirect('create_vault')

        try:
            price_dollars = Decimal(price_input) if price_input else Decimal('0')
            price_cents = max(0, int(price_dollars * 100))
        except Exception:
            price_cents = 0

        if client_handle and not client_handle.startswith('@'):
            client_handle = f"@{client_handle}"

        valid_statuses = [choice[0] for choice in Vault.STATUS_CHOICES]
        vault_status = status if status in valid_statuses else 'pending'

        tree_structure_raw = request.POST.get('tree_structure', '[]')
        files_meta_raw = request.POST.get('files_meta', '[]')

        try:
            tree_structure = json.loads(tree_structure_raw) if tree_structure_raw else []
        except Exception:
            tree_structure = []

        try:
            files_meta = json.loads(files_meta_raw) if files_meta_raw else []
        except Exception:
            files_meta = []

        with transaction.atomic():
            vault = Vault.objects.create(
                creator=request.user,
                title=title,
                client_handle=client_handle or '',
                price_cents=price_cents,
                description=description,
                status=vault_status,
                views_count=0
            )

            folder_db_map = {}
            uncreated_folders = list(tree_structure)
            created_in_pass = True

            while uncreated_folders and created_in_pass:
                created_in_pass = False
                remaining = []
                for f_data in uncreated_folders:
                    fid = str(f_data.get('id'))
                    fname = f_data.get('name', 'New folder')
                    pid = f_data.get('parentId')

                    if not pid or str(pid) in ['null', 'root', '']:
                        folder_obj = Folder.objects.create(
                            vault=vault,
                            name=fname,
                            parent_folder=None
                        )
                        folder_db_map[fid] = folder_obj
                        created_in_pass = True
                    elif str(pid) in folder_db_map:
                        parent_obj = folder_db_map[str(pid)]
                        folder_obj = Folder.objects.create(
                            vault=vault,
                            name=fname,
                            parent_folder=parent_obj
                        )
                        folder_db_map[fid] = folder_obj
                        created_in_pass = True
                    else:
                        remaining.append(f_data)
                uncreated_folders = remaining

            for f_data in uncreated_folders:
                fid = str(f_data.get('id'))
                fname = f_data.get('name', 'New folder')
                folder_obj = Folder.objects.create(
                    vault=vault,
                    name=fname,
                    parent_folder=None
                )
                folder_db_map[fid] = folder_obj

            uploaded_files = request.FILES.getlist('uploaded_files') or request.FILES.getlist('files')
            from collections import defaultdict
            uploaded_by_name = defaultdict(list)
            for f in uploaded_files:
                uploaded_by_name[f.name].append(f)

            for meta in files_meta:
                fname = meta.get('name', '')
                fsize = meta.get('size', 0)
                client_folder_id = str(meta.get('folderId')) if meta.get('folderId') else None
                db_folder = folder_db_map.get(client_folder_id)

                file_list = uploaded_by_name.get(fname)
                real_file = file_list.pop(0) if file_list else None
                save_path = f"vaults/{vault.id}/{fname}"

                if real_file:
                    actual_path = default_storage.save(save_path, ContentFile(real_file.read()))
                    file_size = real_file.size
                    file_type = real_file.content_type[:50] if hasattr(real_file, 'content_type') and real_file.content_type else os.path.splitext(fname)[1][1:] or 'file'
                else:
                    actual_path = save_path
                    file_size = fsize
                    ext = os.path.splitext(fname)[1]
                    file_type = ext[1:] if ext else 'file'

                is_image = file_type.startswith('image') or os.path.splitext(fname)[1].lower() in ['.png', '.jpg', '.jpeg', '.webp', '.svg', '.gif']

                preview_path = None
                if is_image and real_file:
                    try:
                        real_file.seek(0)
                        wm_bytes, wm_mime, wm_ext = generate_watermarked_image(real_file.read())
                        real_file.seek(0)
                        if wm_bytes:
                            base_name, _ = os.path.splitext(os.path.basename(actual_path))
                            preview_filename = f"{base_name}_preview{wm_ext}"
                            preview_save_path = f"vaults/{vault.id}/previews/{preview_filename}"
                            preview_path = default_storage.save(preview_save_path, ContentFile(wm_bytes))
                    except Exception:
                        preview_path = None

                File.objects.create(
                    vault=vault,
                    folder=db_folder,
                    original_filename=fname,
                    file_type=file_type[:50],
                    storage_path=actual_path,
                    preview_path=preview_path,
                    file_size_bytes=file_size,
                    preview_status='completed'
                )

            if not files_meta and uploaded_files:
                for real_file in uploaded_files:
                    fname = real_file.name
                    save_path = f"vaults/{vault.id}/{fname}"
                    actual_path = default_storage.save(save_path, ContentFile(real_file.read()))
                    file_size = real_file.size
                    file_type = real_file.content_type[:50] if hasattr(real_file, 'content_type') and real_file.content_type else os.path.splitext(fname)[1][1:] or 'file'
                    is_image = file_type.startswith('image') or os.path.splitext(fname)[1].lower() in ['.png', '.jpg', '.jpeg', '.webp', '.svg', '.gif']
                    preview_path = None
                    if is_image:
                        try:
                            real_file.seek(0)
                            wm_bytes, wm_mime, wm_ext = generate_watermarked_image(real_file.read())
                            real_file.seek(0)
                            if wm_bytes:
                                base_name, _ = os.path.splitext(os.path.basename(actual_path))
                                preview_filename = f"{base_name}_preview{wm_ext}"
                                preview_save_path = f"vaults/{vault.id}/previews/{preview_filename}"
                                preview_path = default_storage.save(preview_save_path, ContentFile(wm_bytes))
                        except Exception:
                            preview_path = None

                    File.objects.create(
                        vault=vault,
                        folder=None,
                        original_filename=fname,
                        file_type=file_type[:50],
                        storage_path=actual_path,
                        preview_path=preview_path,
                        file_size_bytes=file_size,
                        preview_status='completed'
                    )

        messages.success(request, f"Vault \"{vault.title}\" created successfully!")
        return redirect('vault_detail', vault_id=vault.id)

    return redirect('dashboard')


@login_required(login_url='login')
def vault_detail(request, vault_id):
    vault = get_object_or_404(Vault, id=vault_id, creator=request.user)

    if request.method == 'POST':
        uploaded_files = request.FILES.getlist('uploaded_files') or request.FILES.getlist('files')
        folder_id = request.POST.get('folder_id')
        folder_obj = None
        if folder_id:
            try:
                folder_obj = vault.folders.filter(id=int(folder_id)).first()
            except (ValueError, TypeError):
                folder_obj = None
        for f in uploaded_files:
            save_path = f"vaults/{vault.id}/{f.name}"
            actual_path = default_storage.save(save_path, ContentFile(f.read()))
            ext = os.path.splitext(f.name)[1].lower()
            file_type = f.content_type[:50] if hasattr(f, 'content_type') and f.content_type else ext[1:] or 'file'
            is_image = file_type.startswith('image') or ext in ['.png', '.jpg', '.jpeg', '.webp', '.svg', '.gif']
            preview_path = None
            if is_image:
                try:
                    f.seek(0)
                    wm_bytes, wm_mime, wm_ext = generate_watermarked_image(f.read())
                    f.seek(0)
                    if wm_bytes:
                        base_name, _ = os.path.splitext(os.path.basename(actual_path))
                        preview_filename = f"{base_name}_preview{wm_ext}"
                        preview_save_path = f"vaults/{vault.id}/previews/{preview_filename}"
                        preview_path = default_storage.save(preview_save_path, ContentFile(wm_bytes))
                except Exception:
                    preview_path = None

            File.objects.create(
                vault=vault,
                folder=folder_obj,
                original_filename=f.name,
                file_type=file_type[:50],
                storage_path=actual_path,
                preview_path=preview_path,
                file_size_bytes=f.size,
                preview_status='completed'
            )
        messages.success(request, f"Uploaded {len(uploaded_files)} file(s) successfully.")
        return redirect('vault_detail', vault_id=vault.id)

    folder_file_count_subquery = File.objects.filter(folder=OuterRef('pk')) \
        .values('folder') \
        .annotate(cnt=Count('id')) \
        .values('cnt')

    folders_qs = vault.folders.all() \
        .select_related('parent_folder') \
        .annotate(
            file_count=Coalesce(
                Subquery(folder_file_count_subquery, output_field=IntegerField()), 0
            )
        )
    files_qs = vault.files.all().select_related('folder')

    folders_data = [
        {
            'id': str(f.id),
            'name': f.name,
            'parentId': str(f.parent_folder_id) if f.parent_folder_id else None,
            'fileCount': f.file_count,
        }
        for f in folders_qs
    ]

    files_data = []
    is_cloud_storage = hasattr(default_storage, 'bucket_name')
    for file in files_qs:
        file_url = None
        if is_cloud_storage:
            target_path = file.preview_path or file.storage_path
            if target_path:
                try:
                    file_url = default_storage.url(target_path)
                except Exception:
                    file_url = None
        else:
            if file.preview_path and default_storage.exists(file.preview_path):
                try:
                    file_url = default_storage.url(file.preview_path)
                except Exception:
                    file_url = f"/media/{file.preview_path.lstrip('/')}"
            elif file.storage_path and default_storage.exists(file.storage_path):
                try:
                    file_url = default_storage.url(file.storage_path)
                except Exception:
                    file_url = f"/media/{file.storage_path.lstrip('/')}"

        if not file_url:
            fname_lower = (file.original_filename or '').lower()
            v_title_lower = (vault.title or '').lower()
            if 'aurora' in fname_lower or 'aurora' in v_title_lower:
                file_url = "/static/images/vault-aurora.png"
            elif 'banner' in fname_lower or 'guild' in fname_lower or 'guild' in v_title_lower:
                file_url = "/static/images/vault-guild.png"
            elif 'emote' in fname_lower or 'chibi' in fname_lower or 'chibi' in v_title_lower:
                file_url = "/static/images/vault-chibi.png"
            elif 'album' in fname_lower or 'album' in v_title_lower:
                file_url = "/static/images/vault-album.png"
            elif 'tarot' in fname_lower or 'tarot' in v_title_lower:
                file_url = "/static/images/vault-tarot.png"
            elif any(fname_lower.endswith(ext) for ext in ['.png', '.jpg', '.jpeg', '.webp', '.svg', '.gif']):
                thumb = vault.thumbnail
                file_url = f"/static/{thumb}" if thumb and not thumb.startswith('/') else (thumb or "/static/images/demo-preview.png")

        files_data.append({
            'id': str(file.id),
            'name': file.original_filename,
            'size': file.file_size_bytes or 0,
            'folderId': str(file.folder_id) if file.folder_id else None,
            'type': file.file_type or '',
            'url': file_url,
        })

    total_size = sum(f.file_size_bytes or 0 for f in files_qs)
    client_link = request.build_absolute_uri(reverse('public_vault', kwargs={'sharing_token': vault.sharing_token}))

    context = {
        'vault': vault,
        'client_link': client_link,
        'folders_json': json.dumps(folders_data),
        'files_json': json.dumps(files_data),
        'total_files': files_qs.count(),
        'total_size': total_size,
        'folders_sql_query': str(folders_qs.query),
    }
    return render(request, 'vaults/vault_detail.html', context)


@login_required(login_url='login')
def delete_vault(request, vault_id):
    vault = get_object_or_404(Vault, id=vault_id, creator=request.user)
    if request.method == 'POST':
        title = vault.title
        has_paid_orders = vault.payments.filter(status='succeeded').exists()

        if has_paid_orders:
            # Soft delete (archive): keep files and DB records intact for paying buyers
            vault.is_archived = True
            vault.status = 'archived'
            vault.save(update_fields=['is_archived', 'status', 'updated_at'])
            messages.info(
                request,
                f"Vault \"{title}\" has been archived and unlisted from public view. Deliverables remain preserved for clients who purchased it."
            )
            return redirect('dashboard')

        # Hard delete (only when no completed purchases exist)
        # Note: File records handle physical storage deletion via post_delete signal
        vault.delete()
        messages.success(request, f"Vault \"{title}\" has been deleted.")
        return redirect('dashboard')

    return redirect('vault_detail', vault_id=vault_id)


@login_required(login_url='login')
def delete_folder(request, vault_id, folder_id):
    vault = get_object_or_404(Vault, id=vault_id, creator=request.user)
    folder = get_object_or_404(Folder, id=folder_id, vault=vault)
    if request.method == 'POST':
        folder_name = folder.name
        # Subfolders and associated File records cascade-delete and trigger cleanup_file_storage signal
        folder.delete()
        messages.success(request, f"Folder \"{folder_name}\" has been deleted.")
    return redirect('vault_detail', vault_id=vault_id)


@login_required(login_url='login')
def delete_file(request, vault_id, file_id):
    vault = get_object_or_404(Vault, id=vault_id, creator=request.user)
    file_obj = get_object_or_404(File, id=file_id, vault=vault)
    if request.method == 'POST':
        filename = file_obj.original_filename
        # Deletion cleans up physical storage via cleanup_file_storage post_delete signal
        file_obj.delete()
        messages.success(request, f"File \"{filename}\" has been deleted.")
    return redirect('vault_detail', vault_id=vault_id)


def public_vault_view(request, sharing_token):
    vault = get_object_or_404(Vault, sharing_token=sharing_token)

    # Increment view counter
    Vault.objects.filter(id=vault.id).update(views_count=models.F('views_count') + 1)
    vault.refresh_from_db()

    # Subquery: Count files belonging directly to each folder
    folder_file_count_subquery = File.objects.filter(folder=OuterRef('pk')) \
        .values('folder') \
        .annotate(cnt=Count('id')) \
        .values('cnt')

    # Folders query: Uses select_related (JOIN) AND Subquery (CORRELATED SUBQUERY)
    folders_qs = vault.folders.all() \
        .select_related('parent_folder') \
        .annotate(
            file_count=Coalesce(
                Subquery(folder_file_count_subquery, output_field=IntegerField()),
                0
            )
        )
    files_qs = vault.files.all().select_related('folder')

    folders_data = [
        {
            'id': str(f.id),
            'name': f.name,
            'parentId': str(f.parent_folder_id) if f.parent_folder_id else None,
            'fileCount': f.file_count,
        }
        for f in folders_qs
    ]

    files_data = []
    is_cloud_storage = hasattr(default_storage, 'bucket_name')
    for file in files_qs:
        ext = os.path.splitext(file.original_filename or '')[1].lower()
        is_image_file = (file.file_type or '').startswith('image') or ext in ['.png', '.jpg', '.jpeg', '.webp', '.svg', '.gif']
        is_video_file = (file.file_type or '').startswith('video') or ext in ['.mp4', '.mov', '.webm', '.mkv', '.avi', '.m4v']
        is_audio_file = (file.file_type or '').startswith('audio') or ext in ['.mp3', '.wav', '.ogg', '.m4a', '.aac', '.flac']

        # Ensure image has watermarked preview generated
        if is_image_file and file.storage_path and (not file.preview_path or file.preview_path == file.storage_path):
            try:
                if default_storage.exists(file.storage_path):
                    with default_storage.open(file.storage_path, 'rb') as orig_f:
                        wm_bytes, wm_mime, wm_ext = generate_watermarked_image(orig_f.read())
                        if wm_bytes:
                            base_name, _ = os.path.splitext(file.original_filename or 'file')
                            preview_filename = f"{base_name}_preview{wm_ext}"
                            preview_save_path = f"vaults/{vault.id}/previews/{preview_filename}"
                            saved_preview = default_storage.save(preview_save_path, ContentFile(wm_bytes))
                            file.preview_path = saved_preview
                            file.save(update_fields=['preview_path'])
            except Exception:
                pass

        file_url = None
        preview_url = None

        target_path = file.preview_path if is_image_file else file.storage_path
        if not target_path and is_image_file:
            target_path = file.storage_path

        if target_path:
            try:
                if is_cloud_storage:
                    file_url = default_storage.url(target_path)
                elif default_storage.exists(target_path):
                    file_url = default_storage.url(target_path)
            except Exception:
                file_url = None

        if not file_url and is_image_file:
            fname_lower = (file.original_filename or '').lower()
            v_title_lower = (vault.title or '').lower()
            if 'aurora' in fname_lower or 'aurora' in v_title_lower:
                file_url = "/static/images/vault-aurora.png"
            elif 'banner' in fname_lower or 'guild' in fname_lower or 'guild' in v_title_lower:
                file_url = "/static/images/vault-guild.png"
            elif 'emote' in fname_lower or 'chibi' in fname_lower or 'chibi' in v_title_lower:
                file_url = "/static/images/vault-chibi.png"
            elif 'album' in fname_lower or 'album' in v_title_lower:
                file_url = "/static/images/vault-album.png"
            elif 'tarot' in fname_lower or 'tarot' in v_title_lower:
                file_url = "/static/images/vault-tarot.png"
            else:
                thumb = vault.thumbnail
                file_url = f"/static/{thumb}" if thumb and not thumb.startswith('/') else (thumb or "/static/images/demo-preview.png")

        files_data.append({
            'id': str(file.id),
            'name': file.original_filename,
            'size': file.file_size_bytes or 0,
            'folderId': str(file.folder_id) if file.folder_id else None,
            'type': file.file_type or '',
            'is_image': is_image_file,
            'is_video': is_video_file,
            'is_audio': is_audio_file,
            'url': file_url,
            'preview_status': file.preview_status,
        })

    total_size = sum(f.file_size_bytes or 0 for f in files_qs)

    initial_preview_url = None
    for f in files_data:
        ext = os.path.splitext(f['name'])[1].lower()
        if ext in ['.png', '.jpg', '.jpeg', '.webp', '.svg', '.gif'] and f.get('url'):
            initial_preview_url = f['url']
            break

    vault_title_lower = vault.title.lower()
    if 'aurora' in vault_title_lower:
        demo_preview_image = 'images/vault-aurora.png'
    elif 'guild' in vault_title_lower or 'banner' in vault_title_lower:
        demo_preview_image = 'images/vault-guild.png'
    elif 'chibi' in vault_title_lower or 'emote' in vault_title_lower:
        demo_preview_image = 'images/vault-chibi.png'
    elif 'album' in vault_title_lower:
        demo_preview_image = 'images/vault-album.png'
    elif 'tarot' in vault_title_lower:
        demo_preview_image = 'images/vault-tarot.png'
    else:
        demo_preview_image = 'images/vault-aurora.png'

    creator_name = (
        vault.creator.profile.display_name
        if hasattr(vault.creator, 'profile') and vault.creator.profile.display_name
        else (f"@{vault.creator.username}" if vault.creator.username else vault.creator.email)
    )

    user_has_paid = False
    download_token = None
    if request.user.is_authenticated:
        paid_payment = vault.payments.filter(client=request.user, status='succeeded').first()
        if paid_payment:
            user_has_paid = True
            try:
                if hasattr(paid_payment, 'download_link') and paid_payment.download_link:
                    download_token = paid_payment.download_link.token
            except Exception:
                download_token = None

    context = {
        'vault': vault,
        'creator_name': creator_name,
        'demo_preview_image': demo_preview_image,
        'initial_preview_url': initial_preview_url,
        'folders_json': json.dumps(folders_data),
        'files_json': json.dumps(files_data),
        'total_files': files_qs.count(),
        'total_size': total_size,
        'folders_sql_query': str(folders_qs.query),
        'user_has_paid': user_has_paid,
        'is_archived': vault.is_archived,
        'download_token': download_token,
    }
    return render(request, 'vaults/public_vault.html', context)


@login_required(login_url='login')
def seed_demo_vaults_view(request):
    """Convenience action to seed initial demo vaults into the user's database account."""
    if request.method == 'POST':
        demo_data = [
            {
                'title': 'Aurora — Ref Sheet',
                'client_handle': '@studio.kettle',
                'price_cents': 48000,
                'status': 'pending',
                'views_count': 9,
                'files': ['aurora_full_ref.png', 'aurora_palette.png', 'aurora_poses.psd', 'aurora_expressions.png'],
            },
            {
                'title': 'Guild Banner Set',
                'client_handle': '@nyx.games',
                'price_cents': 125000,
                'status': 'pending',
                'views_count': 3,
                'files': ['banner_hero.png', 'banner_sidebar.png', 'banner_square.png', 'banner_assets.zip'],
            },
            {
                'title': 'Chibi Emote Pack',
                'client_handle': '@lunacast',
                'price_cents': 24000,
                'status': 'viewed',
                'views_count': 5,
                'files': ['emote_hype.png', 'emote_gg.png', 'emote_cry.png', 'emote_rage.png'],
            },
            {
                'title': 'Album Cover — v3',
                'client_handle': '@reverb.fm',
                'price_cents': 90000,
                'status': 'paid',
                'views_count': 14,
                'files': ['album_art_3000px.png', 'album_art_vinyl.png', 'album_master.psd'],
            },
            {
                'title': 'Tarot Deck (22)',
                'client_handle': '@private link',
                'price_cents': 160000,
                'status': 'draft',
                'views_count': 0,
                'files': [],
            },
        ]
        static_img_map = {
            'Aurora — Ref Sheet': 'static/images/vault-aurora.png',
            'Guild Banner Set': 'static/images/vault-guild.png',
            'Chibi Emote Pack': 'static/images/vault-chibi.png',
            'Album Cover — v3': 'static/images/vault-album.png',
            'Tarot Deck (22)': 'static/images/vault-tarot.png',
        }
        created_count = 0
        for item in demo_data:
            vault, created = Vault.objects.get_or_create(
                creator=request.user,
                title=item['title'],
                defaults={
                    'client_handle': item['client_handle'],
                    'price_cents': item['price_cents'],
                    'status': item['status'],
                    'views_count': item['views_count'],
                    'description': f"Deliverables for {item['client_handle']}",
                }
            )
            if created:
                created_count += 1
                static_img_path = static_img_map.get(item['title'])
                img_bytes = None
                if static_img_path and os.path.exists(static_img_path):
                    with open(static_img_path, 'rb') as f_img:
                        img_bytes = f_img.read()

                for fname in item['files']:
                    save_path = f"vaults/{vault.id}/{fname}"
                    is_img = fname.endswith('.png')
                    actual_path = save_path
                    if is_img and img_bytes:
                        try:
                            actual_path = default_storage.save(save_path, ContentFile(img_bytes))
                        except Exception:
                            actual_path = save_path

                    File.objects.create(
                        vault=vault,
                        original_filename=fname,
                        file_type='image/png' if is_img else 'application/octet-stream',
                        storage_path=actual_path,
                        preview_path=actual_path if is_img else None,
                        file_size_bytes=1024 * 1024 * 5,
                        preview_status='completed'
                    )

        messages.success(request, f"Loaded {created_count} demo vaults into your database!")
    return redirect('dashboard')
