import mimetypes
import posixpath
from urllib.parse import urljoin

from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible
from django.utils.encoding import filepath_to_uri


def normalize_media_name(name: str) -> str:
    """Normalize a relative media path and block directory traversal."""
    cleaned = str(name or "").replace("\\", "/").lstrip("/")
    if not cleaned:
        raise SuspiciousFileOperation("Empty media path.")
    normalized = posixpath.normpath(cleaned)
    if (
        normalized in (".", "..")
        or normalized.startswith("../")
        or "/../" in normalized
        or posixpath.isabs(normalized)
    ):
        raise SuspiciousFileOperation(f"Invalid media path: {name!r}")
    return normalized


@deconstructible
class DatabaseMediaStorage(Storage):
    """Store uploaded user media blobs in Django's database for stateless hosts."""

    def _open(self, name, mode="rb"):
        from .models import StoredMedia

        norm_name = normalize_media_name(name)
        record = StoredMedia.objects.filter(name=norm_name).first()
        if record is None:
            raise FileNotFoundError(f"Media file not found: {norm_name}")
        return ContentFile(bytes(record.content), name=norm_name)

    def _save(self, name, content):
        from .models import StoredMedia

        norm_name = normalize_media_name(name)
        if hasattr(content, "seek"):
            content.seek(0)
        data = content.read()
        if isinstance(data, str):
            data = data.encode("utf-8")

        raw_ct = getattr(content, "content_type", "") or ""
        if not raw_ct:
            raw_ct = mimetypes.guess_type(norm_name)[0] or "application/octet-stream"
        content_type = raw_ct.split(";", 1)[0].strip()[:150] or "application/octet-stream"

        StoredMedia.objects.update_or_create(
            name=norm_name,
            defaults={
                "content": data,
                "content_type": content_type,
                "size": len(data),
            },
        )
        return norm_name

    def delete(self, name):
        if not name:
            return
        from .models import StoredMedia

        try:
            norm_name = normalize_media_name(name)
        except SuspiciousFileOperation:
            return
        StoredMedia.objects.filter(name=norm_name).delete()

    def exists(self, name):
        if not name:
            return False
        from .models import StoredMedia

        try:
            norm_name = normalize_media_name(name)
        except SuspiciousFileOperation:
            return False
        return StoredMedia.objects.filter(name=norm_name).exists()

    def size(self, name):
        from .models import StoredMedia

        norm_name = normalize_media_name(name)
        size = StoredMedia.objects.filter(name=norm_name).values_list("size", flat=True).first()
        if size is None:
            raise FileNotFoundError(f"Media file not found: {norm_name}")
        return size

    def get_modified_time(self, name):
        from .models import StoredMedia

        norm_name = normalize_media_name(name)
        updated_at = (
            StoredMedia.objects.filter(name=norm_name).values_list("updated_at", flat=True).first()
        )
        if updated_at is None:
            raise FileNotFoundError(f"Media file not found: {norm_name}")
        return updated_at

    def url(self, name):
        if not name:
            return ""
        norm_name = normalize_media_name(name)
        return urljoin(settings.MEDIA_URL, filepath_to_uri(norm_name))
