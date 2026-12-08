from django.db import connection
from django.http import HttpResponse, JsonResponse


def health_check(request):
    """Liveness/readiness endpoint verifying database connectivity."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return JsonResponse({"status": "unhealthy", "database": "unavailable"}, status=503)
    return JsonResponse({"status": "ok", "database": "connected"})


def robots_txt(request):
    """Serve robots.txt disallowing admin and internal API endpoints."""
    content = (
        "User-agent: *\n"
        "Disallow: /admin/\n"
        "Disallow: /accounts/\n"
        "Disallow: /api/\n"
        "Disallow: /chatbot/chat/\n"
    )
    return HttpResponse(content, content_type="text/plain")
