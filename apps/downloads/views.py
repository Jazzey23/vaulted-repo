import os
from datetime import timedelta
import zipstream
from django.conf import settings
from django.core.files.storage import default_storage
from django.http import Http404, HttpResponse, StreamingHttpResponse, FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.text import slugify

from apps.downloads.models import DownloadLink
from apps.vaults.models import File


def _get_or_validate_download_link(request, token):
    """
    Validates the download token.
    If the link is expired but the authenticated user is the buyer (payment.client),
    auto-renews the link for 30 days to guarantee permanent access.
    """
    download_link = get_object_or_404(
        DownloadLink.objects.select_related('vault', 'payment', 'payment__client'),
        token=token
    )

    # Check expiration
    if download_link.expires_at < timezone.now():
        if request.user.is_authenticated and download_link.payment.client == request.user:
            download_link.expires_at = timezone.now() + timedelta(days=30)
            download_link.save(update_fields=['expires_at'])
        else:
            return None, HttpResponse("This download link has expired. Please log into your account to access your purchased files.", status=410)

    # Increment download metrics
    download_link.download_count += 1
    download_link.downloaded_at = timezone.now()
    download_link.save(update_fields=['download_count', 'downloaded_at'])

    return download_link, None


def _build_folder_paths(vault):
    """
    Reconstructs the hierarchical relative paths for all folders in a vault.
    Returns a dict mapping folder_id -> relative folder path (e.g. "Designs/Icons").
    """
    folders = list(vault.folders.all())
    folder_map = {f.id: f for f in folders}
    cache = {}

    def get_path(f_id):
        if f_id in cache:
            return cache[f_id]
        folder = folder_map.get(f_id)
        if not folder:
            return ""
        if folder.parent_folder_id:
            parent_path = get_path(folder.parent_folder_id)
            full_path = f"{parent_path}/{folder.name}".strip('/')
        else:
            full_path = folder.name
        cache[f_id] = full_path
        return full_path

    for f in folders:
        get_path(f.id)

    return cache


def download_vault_zip(request, token):
    """
    Streams a complete vault ZIP dynamically using zipstream-ng (ZIP_STORED)
    without buffering in RAM or writing to disk. Preserves directory tree structure.
    """
    download_link, error_response = _get_or_validate_download_link(request, token)
    if error_response:
        return error_response

    vault = download_link.vault
    files = list(vault.files.select_related('folder').all())
    folder_paths = _build_folder_paths(vault)

    # Initialize zipstream with ZIP_STORED (fastest, constant memory footprint)
    zs = zipstream.ZipStream(compress_type=zipstream.ZIP_STORED)

    for f in files:
        if not f.storage_path or not default_storage.exists(f.storage_path):
            continue

        folder_prefix = folder_paths.get(f.folder_id, "")
        if folder_prefix:
            arcname = f"{folder_prefix}/{f.original_filename}"
        else:
            arcname = f.original_filename

        storage_file = default_storage.open(f.storage_path, 'rb')
        zs.add(storage_file, arcname)

    vault_slug = slugify(vault.title) or 'deliverables'
    filename = f"{vault_slug}.zip"

    response = StreamingHttpResponse(zs, content_type='application/zip')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


def download_single_file(request, token, file_id):
    """
    Streams or serves an individual deliverable file from a purchased vault.
    """
    download_link, error_response = _get_or_validate_download_link(request, token)
    if error_response:
        return error_response

    vault = download_link.vault
    file_obj = get_object_or_404(File, id=file_id, vault=vault)

    if not file_obj.storage_path or not default_storage.exists(file_obj.storage_path):
        raise Http404("File data not found in storage.")

    f_handle = default_storage.open(file_obj.storage_path, 'rb')
    content_type = file_obj.file_type or 'application/octet-stream'

    response = FileResponse(f_handle, content_type=content_type)
    response['Content-Disposition'] = f'attachment; filename="{file_obj.original_filename}"'
    if file_obj.file_size_bytes:
        response['Content-Length'] = str(file_obj.file_size_bytes)
    return response
