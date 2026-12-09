"""Session login for the site's own USER table (not Django's auth_user)."""
from functools import wraps
from urllib.parse import urlencode

from django.shortcuts import redirect
from django.urls import reverse

from .models import Admin, User

SESSION_KEY = 'user_id'


def get_current_user(request):
    user_id = request.session.get(SESSION_KEY)
    if user_id is None:
        return None
    return User.objects.filter(pk=user_id).first()


def is_admin(user):
    return user is not None and Admin.objects.filter(user_id=user).exists()


def login_user(request, user):
    request.session.cycle_key()
    request.session[SESSION_KEY] = user.pk


def logout_user(request):
    request.session.flush()


def login_required(view_method):
    """For class-based view methods: send logged-out users to the login page."""
    @wraps(view_method)
    def wrapper(self, request, *args, **kwargs):
        if get_current_user(request) is None:
            return redirect(f"{reverse('login')}?{urlencode({'next': request.get_full_path()})}")
        return view_method(self, request, *args, **kwargs)
    return wrapper


def current_user(request):
    """Template context processor: makes current_user available in every template."""
    user = get_current_user(request)
    return {'current_user': user, 'current_user_is_admin': is_admin(user)}
