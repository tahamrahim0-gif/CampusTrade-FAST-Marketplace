"""Template context processors for CampusTrade web layer."""

from django.http import HttpRequest

from web.auth import get_request_actor


def current_actor(request: HttpRequest) -> dict:
    return {"current_actor": get_request_actor(request)}
