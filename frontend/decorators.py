from functools import wraps
from django.shortcuts import redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required


def student_required(view_func):
    """Декоратор для проверки, что пользователь - ученик"""
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if hasattr(request.user, 'student_profile'):
            return view_func(request, *args, **kwargs)
        messages.error(request, 'Доступ только для учеников')
        return redirect('index')
    return wrapper


def cook_required(view_func):
    """Декоратор для проверки, что пользователь - повар"""
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if request.user.groups.filter(name='Повара').exists():
            return view_func(request, *args, **kwargs)
        messages.error(request, 'Доступ только для поваров')
        return redirect('index')
    return wrapper


def admin_required(view_func):
    """Декоратор для проверки, что пользователь - администратор"""
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if request.user.is_staff or request.user.groups.filter(name='Администраторы').exists():
            return view_func(request, *args, **kwargs)
        messages.error(request, 'Доступ только для администраторов')
        return redirect('index')
    return wrapper
