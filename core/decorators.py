from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import redirect
from functools import wraps


def cto_required(view_func):
    """Only CTO / Admin role or superuser can access."""
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_cto():
            messages.error(request, 'You need CTO / Executive access for this page.')
            return redirect('dashboard_home')
        return view_func(request, *args, **kwargs)
    return wrapper


def project_manager_required(view_func):
    """CTO or Project Manager role can access."""
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not (request.user.is_cto() or request.user.is_project_manager()):
            messages.error(request, 'You need Project Manager or CTO access for this page.')
            return redirect('dashboard_home')
        return view_func(request, *args, **kwargs)
    return wrapper


def team_lead_required(view_func):
    """CTO, Project Manager, or Team Lead role can access."""
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_lead_or_above():
            messages.error(request, 'You need Team Lead or higher access for this page.')
            return redirect('dashboard_home')
        return view_func(request, *args, **kwargs)
    return wrapper


# Backward-compatible aliases
admin_required = cto_required
manager_required = project_manager_required
