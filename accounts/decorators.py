from functools import wraps
from django.contrib import messages
from django.shortcuts import redirect


def role_required(allowed_roles=None):
    if allowed_roles is None:
        allowed_roles = []

    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                messages.error(request, "Please login first.")
                return redirect('accounts:home')

            profile = getattr(request.user, 'user_profile', None)
            if not profile:
                messages.error(request, "User profile not found.")
                return redirect('accounts:home')

            if profile.role not in allowed_roles:
                messages.error(request, "You are not authorized to access this page.")
                return redirect('accounts:dashboard_router')

            if profile.is_blocked:
                messages.error(request, "Your account is blocked.")
                return redirect('accounts:logout')

            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator