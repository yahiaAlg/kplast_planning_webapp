from django.http import HttpRequest

from cutting.attention import admin_attention


def attention(request: HttpRequest) -> dict:
    user = getattr(request, "user", None)
    return {"attention": admin_attention(user) if user and user.is_authenticated else []}
