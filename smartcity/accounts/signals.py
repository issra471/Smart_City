from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver

from .models import ConnectionLog


def _client_ip(request):
    if not request:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR") or None


@receiver(user_logged_in)
def record_user_login(sender, request, user, **kwargs):
    user_agent = (request.META.get("HTTP_USER_AGENT", "") if request else "")[:255]
    ConnectionLog.objects.create(
        user=user,
        ip_address=_client_ip(request),
        user_agent=user_agent,
    )
