from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Sum, Count, Q, Avg, F
from django.utils import timezone
from django.http import JsonResponse
from datetime import datetime, timedelta
from decimal import Decimal

from core.models import (
    MenuDay, MenuItem, Dish, Payment, Subscription, 
    MealServing, MealType, PaymentType, PaymentStatus, 
    ServingStatus, DishReview, Product, Stock, 
    ProcurementRequest, ProcurementItem, ProcurementStatus
)
from users.models import StudentProfile
from .decorators import student_required, cook_required, admin_required


def index(request):
    """Главная страница с перенаправлением по ролям"""
    if request.user.is_authenticated:
        if hasattr(request.user, 'student_profile'):
            return redirect('student_menu')
        elif request.user.groups.filter(name='Повара').exists():
            return redirect('cook_dashboard')
        elif request.user.is_staff or request.user.groups.filter(name='Администраторы').exists():
            return redirect('admin_reports')
    return render(request, 'frontend/index.html')


# ==================== СТУДЕНТЫ ====================

@student_required
def student_menu(request):
    """Просмотр меню на текущую неделю"""
    today = timezone.now().date()
    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)
    
    menu_days = MenuDay.objects.filter(
        date__range=[week_start, week_end]
    ).prefetch_related('items__dish').order_by('date', 'meal_type')
    
    # Группируем по дням
    menu_by_date = {}
    for menu_day in menu_days:
        if menu_day.date not in menu_by_date:
            menu_by_date[menu_day.date] = {}
        menu_by_date[menu_day.date][menu_day.meal_type] = menu_day
    
    context = {
        'menu_by_date': menu_by_date,
        'week_start': week_start,
        'week_end': week_end,
        'today': today,
    }
    return render(request, 'frontend/student/menu.html', context)


@student_required
def student_payments(request):
    """История платежей и управление балансом"""
    if request.method == 'POST':
        payment_type = request.POST.get('payment_type')
        amount = Decimal(request.POST.get('amount', 0))
        
        if payment_type == 'ONE_TIME':
            for_date = request.POST.get('for_date')
            meal_type = request.POST.get('meal_type')
            
            Payment.objects.create(
                student=request.user,
                payment_type=PaymentType.ONE_TIME,
                amount=amount,
                for_date=for_date,
                meal_type=meal_type
            )
            messages.success(request, 'Разовая оплата добавлена')
            
        elif payment_type == 'SUBSCRIPTION':
            meals_count = int(request.POST.get('meals_count', 0))
            
            Payment.objects.create(
                student=request.user,
                payment_type=PaymentType.SUBSCRIPTION,
                amount=amount
            )
            
            subscription, created = Subscription.objects.get_or_create(
                student=request.user,
                defaults={'meals_left': 0, 'is_active': True}
            )
            subscription.meals_left += meals_count
            subscription.is_active = True
            subscription.save()
            
            messages.success(request, f'Абонемент пополнен на {meals_count} приёмов пищи')
        
        return redirect('student_payments')
    
    payments = Payment.objects.filter(student=request.user).order_by('-created_at')
    subscription = None
    try:
        subscription = Subscription.objects.get(student=request.user)
    except Subscription.DoesNotExist:
        pass
    
    context = {
        'payments': payments,
        'subscription': subscription,
    }
    return render(request, 'frontend/student/payments.html', context)


@student_required
def student_meals(request):
    """История получения питания"""
    servings = MealServing.objects.filter(
        student=request.user
    ).select_related('payment', 'subscription_used', 'issued_by').order_by('-date', '-meal_type')
    
    context = {
        'servings': servings,
    }
    return render(request, 'frontend/student/meals.html', context)


@student_required
def student_profile(request):
    """Управление профилем и аллергенами"""
    profile = request.user.student_profile
    
    if request.method == 'POST':
        grade = request.POST.get('grade')
        allergen_ids = request.POST.getlist('allergens')
        preference_ids = request.POST.getlist('preferences')
        
        profile.grade = grade
        profile.allergens.set(allergen_ids)
        profile.preferences.set(preference_ids)
        profile.save()
        
        messages.success(request, 'Профиль обновлён')
        return redirect('student_profile')
    
    from users.models import Allergen, Preference
    
    context = {
        'profile': profile,
        'all_allergens': Allergen.objects.all(),
        'all_preferences': Preference.objects.all(),
    }
    return render(request, 'frontend/student/profile.html', context)


@student_required
def student_reviews(request):
    """Оставить отзыв о блюде"""
    if request.method == 'POST':
        dish_id = request.POST.get('dish_id')
        rating = int(request.POST.get('rating'))
        text = request.POST.get('text', '')
        
        dish = get_object_or_404(Dish, id=dish_id)
        
        DishReview.objects.create(
            student=request.user,
            dish=dish,
            rating=rating,
            text=text
        )
        
        messages.success(request, 'Отзыв добавлен')
        return redirect('student_reviews')
    
    # Блюда, которые студент получал
    recent_servings = MealServing.objects.filter(
        student=request.user,
        status=ServingStatus.ISSUED_BY_COOK
    ).select_related('date').order_by('-date')[:30]
    
    # Получаем блюда из меню этих дат
    dates_and_types = [(s.date, s.meal_type) for s in recent_servings]
    
    available_dishes = Dish.objects.filter(
        menu_items__menu_day__date__in=[d for d, _ in dates_and_types]
    ).distinct()
    
    my_reviews = DishReview.objects.filter(student=request.user).select_related('dish').order_by('-created_at')
    
    context = {
        'available_dishes': available_dishes,
        'my_reviews': my_reviews,
    }
    return render(request, 'frontend/student/reviews.html', context)


@student_required
def student_mark_meal(request):
    """Отметиться на приём пищи"""
    if request.method == 'POST':
        date = request.POST.get('date')
        meal_type = request.POST.get('meal_type')
        
        # Проверка наличия оплаты или абонемента
        has_payment = Payment.objects.filter(
            student=request.user,
            for_date=date,
            meal_type=meal_type,
            status=PaymentStatus.PAID
        ).exists()
        
        has_subscription = False
        subscription = None
        try:
            subscription = Subscription.objects.get(student=request.user, is_active=True)
            has_subscription = subscription.meals_left > 0
        except Subscription.DoesNotExist:
            pass
        
        if not has_payment and not has_subscription:
            return JsonResponse({'success': False, 'error': 'Нет оплаты или абонемента'})
        
        # Создаём отметку
        serving, created = MealServing.objects.get_or_create(
            student=request.user,
            date=date,
            meal_type=meal_type,
            defaults={
                'status': ServingStatus.MARKED_BY_STUDENT,
                'marked_at': timezone.now(),
                'subscription_used': subscription if has_subscription else None
            }
        )
        
        if created and has_subscription:
            subscription.meals_left -= 1
            subscription.save()
        
        return JsonResponse({'success': True, 'message': 'Отметка создана'})
    
    return JsonResponse({'success': False, 'error': 'Требуется POST'})


# ==================== ПОВАРА ====================

@cook_required
def cook_dashboard(request):
    """Главная страница повара"""
    today = timezone.now().date()
    
    # Меню на сегодня
    todays_menu = MenuDay.objects.filter(date=today).prefetch_related('items__dish')
    
    # Статистика по выдаче
    servings_today = MealServing.objects.filter(date=today)
    marked_count = servings_today.filter(status=ServingStatus.MARKED_BY_STUDENT).count()
    issued_count = servings_today.filter(status=ServingStatus.ISSUED_BY_COOK).count()
    
    context = {
        'todays_menu': todays_menu,
        'marked_count': marked_count,
        'issued_count': issued_count,
        'today': today,
    }
    return render(request, 'frontend/cook/dashboard.html', context)


@cook_required
def cook_servings(request):
    """Выдача питания"""
    today = timezone.now().date()
    
    if request.method == 'POST':
        serving_id = request.POST.get('serving_id')
        serving = get_object_or_404(MealServing, id=serving_id)
        
        serving.status = ServingStatus.ISSUED_BY_COOK
        serving.issued_at = timezone.now()
        serving.issued_by = request.user
        serving.save()
        
        # Обновляем счётчик выданных порций
        menu_items = MenuItem.objects.filter(
            menu_day__date=serving.date,
            menu_day__meal_type=serving.meal_type
        )
        for item in menu_items:
            item.issued_portions = F('issued_portions') + 1
            item.save()
        
        return JsonResponse({'success': True})
    
    # Список отметившихся студентов
    marked_servings = MealServing.objects.filter(
        date=today,
        status=ServingStatus.MARKED_BY_STUDENT
    ).select_related('student__student_profile').order_by('meal_type', 'marked_at')
    
    context = {
        'marked_servings': marked_servings,
        'today': today,
    }
    return render(request, 'frontend/cook/servings.html', context)


@cook_required
def cook_menu_plan(request):
    """Планирование меню"""
    if request.method == 'POST':
        date = request.POST.get('date')
        meal_type = request.POST.get('meal_type')
        meal_price = Decimal(request.POST.get('meal_price', '0'))
        
        menu_day, created = MenuDay.objects.get_or_create(
            date=date,
            meal_type=meal_type,
            defaults={'meal_price': meal_price}
        )
        
        if not created:
            menu_day.meal_price = meal_price
            menu_day.save()
        
        # Добавляем блюда
        dish_ids = request.POST.getlist('dishes')
        for dish_id in dish_ids:
            planned = int(request.POST.get(f'planned_{dish_id}', 0))
            MenuItem.objects.get_or_create(
                menu_day=menu_day,
                dish_id=dish_id,
                defaults={'planned_portions': planned}
            )
        
        messages.success(request, 'Меню добавлено')
        return redirect('cook_menu_plan')
    
    # Показываем меню на следующую неделю
    today = timezone.now().date()
    next_week_start = today + timedelta(days=(7 - today.weekday()))
    next_week_end = next_week_start + timedelta(days=6)
    
    menu_days = MenuDay.objects.filter(
        date__range=[next_week_start, next_week_end]
    ).prefetch_related('items__dish').order_by('date', 'meal_type')
    
    dishes = Dish.objects.filter(is_active=True)
    
    context = {
        'menu_days': menu_days,
        'dishes': dishes,
        'next_week_start': next_week_start,
        'next_week_end': next_week_end,
    }
    return render(request, 'frontend/cook/menu_plan.html', context)


@cook_required
def cook_inventory(request):
    """Управление складом"""
    products = Product.objects.select_related('stock').all()
    
    if request.method == 'POST':
        product_id = request.POST.get('product_id')
        qty_change = Decimal(request.POST.get('qty_change', '0'))
        
        product = get_object_or_404(Product, id=product_id)
        stock, created = Stock.objects.get_or_create(product=product)
        stock.qty = F('qty') + qty_change
        stock.save()
        stock.refresh_from_db()
        
        messages.success(request, f'Склад обновлён: {product.name}')
        return redirect('cook_inventory')
    
    context = {
        'products': products,
    }
    return render(request, 'frontend/cook/inventory.html', context)


@cook_required
def cook_procurement(request):
    """Заявки на закупку"""
    if request.method == 'POST':
        comment = request.POST.get('comment', '')
        product_ids = request.POST.getlist('products')
        
        procurement = ProcurementRequest.objects.create(
            created_by=request.user,
            comment=comment
        )
        
        for product_id in product_ids:
            qty = Decimal(request.POST.get(f'qty_{product_id}', '0'))
            if qty > 0:
                ProcurementItem.objects.create(
                    request=procurement,
                    product_id=product_id,
                    qty=qty
                )
        
        messages.success(request, 'Заявка на закупку создана')
        return redirect('cook_procurement')
    
    my_requests = ProcurementRequest.objects.filter(
        created_by=request.user
    ).prefetch_related('items__product').order_by('-created_at')
    
    products = Product.objects.all()
    
    context = {
        'my_requests': my_requests,
        'products': products,
    }
    return render(request, 'frontend/cook/procurement.html', context)


# ==================== АДМИНИСТРАТОРЫ ====================

@admin_required
def admin_reports(request):
    """Отчёты и статистика"""
    today = timezone.now().date()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)
    
    # Статистика за неделю
    week_payments = Payment.objects.filter(
        created_at__date__gte=week_start,
        status=PaymentStatus.PAID
    ).aggregate(
        total=Sum('amount'),
        count=Count('id')
    )
    
    week_servings = MealServing.objects.filter(
        date__gte=week_start,
        status=ServingStatus.ISSUED_BY_COOK
    ).count()
    
    # Статистика за месяц
    month_payments = Payment.objects.filter(
        created_at__date__gte=month_start,
        status=PaymentStatus.PAID
    ).aggregate(
        total=Sum('amount'),
        count=Count('id')
    )
    
    month_servings = MealServing.objects.filter(
        date__gte=month_start,
        status=ServingStatus.ISSUED_BY_COOK
    ).count()
    
    # Топ блюд по отзывам
    top_dishes = Dish.objects.annotate(
        avg_rating=Avg('reviews__rating'),
        review_count=Count('reviews')
    ).filter(review_count__gt=0).order_by('-avg_rating')[:10]
    
    context = {
        'week_payments': week_payments,
        'week_servings': week_servings,
        'month_payments': month_payments,
        'month_servings': month_servings,
        'top_dishes': top_dishes,
        'today': today,
    }
    return render(request, 'frontend/admin/reports.html', context)


@admin_required
def admin_procurement_review(request):
    """Согласование заявок на закупку"""
    if request.method == 'POST':
        procurement_id = request.POST.get('procurement_id')
        action = request.POST.get('action')
        comment = request.POST.get('comment', '')
        
        procurement = get_object_or_404(ProcurementRequest, id=procurement_id)
        
        if action == 'approve':
            procurement.status = ProcurementStatus.APPROVED
            procurement.reviewed_by = request.user
            procurement.reviewed_at = timezone.now()
            procurement.comment = comment
            procurement.save()
            
            # Обновляем склад
            for item in procurement.items.all():
                stock, created = Stock.objects.get_or_create(product=item.product)
                stock.qty = F('qty') + item.qty
                stock.save()
            
            messages.success(request, 'Заявка согласована, склад обновлён')
            
        elif action == 'reject':
            procurement.status = ProcurementStatus.REJECTED
            procurement.reviewed_by = request.user
            procurement.reviewed_at = timezone.now()
            procurement.comment = comment
            procurement.save()
            
            messages.success(request, 'Заявка отклонена')
        
        return redirect('admin_procurement_review')
    
    pending_requests = ProcurementRequest.objects.filter(
        status=ProcurementStatus.NEW
    ).prefetch_related('items__product', 'created_by').order_by('created_at')
    
    reviewed_requests = ProcurementRequest.objects.exclude(
        status=ProcurementStatus.NEW
    ).prefetch_related('items__product', 'created_by', 'reviewed_by').order_by('-reviewed_at')[:20]
    
    context = {
        'pending_requests': pending_requests,
        'reviewed_requests': reviewed_requests,
    }
    return render(request, 'frontend/admin/procurement_review.html', context)


@admin_required
def admin_students(request):
    """Управление учениками"""
    students = StudentProfile.objects.select_related('user').prefetch_related(
        'allergens', 'preferences'
    ).all()
    
    # Статистика по каждому студенту
    for student in students:
        student.total_servings = MealServing.objects.filter(
            student=student.user,
            status=ServingStatus.ISSUED_BY_COOK
        ).count()
        
        student.total_payments = Payment.objects.filter(
            student=student.user,
            status=PaymentStatus.PAID
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0')
    
    context = {
        'students': students,
    }
    return render(request, 'frontend/admin/students.html', context)