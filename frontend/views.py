from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth import login
from django.contrib import messages
from django.db.models import Sum, Count, Q, Avg, F, DecimalField
from django.db.models.functions import Coalesce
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


# КОНСТАНТЫ ЦЕН ДЛЯ АБОНЕМЕНТА (Можно вынести в settings)
PRICE_BREAKFAST = Decimal('80.00')
PRICE_LUNCH = Decimal('150.00')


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


def register(request):
    """Регистрация нового ученика"""
    if request.user.is_authenticated:
        return redirect('index')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        password2 = request.POST.get('password2', '')
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        grade = request.POST.get('grade', '').strip()

        errors = []
        if not username:
            errors.append('Введите имя пользователя')
        if not password:
            errors.append('Введите пароль')
        if password != password2:
            errors.append('Пароли не совпадают')
        if len(password) < 8:
            errors.append('Пароль должен содержать минимум 8 символов')
        if User.objects.filter(username=username).exists():
            errors.append('Пользователь с таким именем уже существует')

        if errors:
            for error in errors:
                messages.error(request, error)
            return render(request, 'frontend/register.html', {
                'username': username,
                'first_name': first_name,
                'last_name': last_name,
                'grade': grade,
            })

        user = User.objects.create_user(
            username=username,
            password=password,
            first_name=first_name,
            last_name=last_name,
        )
        StudentProfile.objects.create(user=user, grade=grade or None)

        login(request, user)
        messages.success(request, 'Регистрация прошла успешно!')
        return redirect('student_menu')

    return render(request, 'frontend/register.html')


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

    menu_by_date = {}
    for menu_day in menu_days:
        if menu_day.date not in menu_by_date:
            menu_by_date[menu_day.date] = {}
        menu_by_date[menu_day.date][menu_day.meal_type] = menu_day

    # ПОЛУЧАЕМ ТЕКУЩИЕ ЗАПИСИ СТУДЕНТА, чтобы показать кнопку "Отменить"
    my_servings = MealServing.objects.filter(
        student=request.user,
        date__range=[week_start, week_end]
    )
    # Создаем словарь {(дата, тип): serving_obj}
    servings_map = {(s.date, s.meal_type): s for s in my_servings}

    context = {
        'menu_by_date': menu_by_date,
        'week_start': week_start,
        'week_end': week_end,
        'today': today,
        'servings_map': servings_map, # Передаем в шаблон
    }
    return render(request, 'frontend/menu.html', context)


@student_required
def student_payments(request):
    """История платежей и управление балансом"""
    if request.method == 'POST':
        payment_type = request.POST.get('payment_type')

        if payment_type == 'ONE_TIME':
            for_date = request.POST.get('for_date')
            meal_type = request.POST.get('meal_type')

            menu_day = MenuDay.objects.filter(date=for_date, meal_type=meal_type).first()

            if not menu_day:
                messages.error(request, 'На эту дату меню еще не сформировано. Оплата невозможна.')
                return redirect('student_payments')

            already_paid = Payment.objects.filter(
                student=request.user,
                payment_type=PaymentType.ONE_TIME,
                for_date=for_date,
                meal_type=meal_type,
                status=PaymentStatus.PAID
            ).exists()

            if already_paid:
                messages.warning(request, 'Вы уже оплатили этот прием пищи.')
                return redirect('student_payments')

            Payment.objects.create(
                student=request.user,
                payment_type=PaymentType.ONE_TIME,
                amount=menu_day.meal_price,
                for_date=for_date,
                meal_type=meal_type
            )
            messages.success(request, f'Оплата прошла успешно: {menu_day.meal_price} ₽')

        elif payment_type == 'SUBSCRIPTION':
            try:
                meals_count = int(request.POST.get('meals_count', 0))
                sub_type = request.POST.get('sub_type') # 'breakfast', 'lunch', 'both'
            except (ValueError, TypeError):
                messages.error(request, 'Некорректные данные')
                return redirect('student_payments')

            if meals_count <= 0:
                messages.error(request, 'Количество приемов должно быть больше 0')
                return redirect('student_payments')

            # РАСЧЕТ СТОИМОСТИ НА СЕРВЕРЕ
            cost_per_meal = Decimal('0.00')
            if sub_type == 'breakfast':
                cost_per_meal = PRICE_BREAKFAST
            elif sub_type == 'lunch':
                cost_per_meal = PRICE_LUNCH
            elif sub_type == 'both':
                cost_per_meal = PRICE_BREAKFAST + PRICE_LUNCH
                # Если абонемент на "оба", то количество приемов фактически удваивается
                # Но в логике Subscription это просто count.
                # Если ученик покупает "10 дней (завтрак+обед)", он получает 20 "тикетов".
                meals_count = meals_count * 2
            else:
                messages.error(request, 'Выберите тип питания')
                return redirect('student_payments')

            total_amount = cost_per_meal * meals_count
            if sub_type == 'both':
                 # Корректировка: мы умножили meals_count на 2, значит цену умножать не надо дважды.
                 # cost_per_meal (230) * 10 дней = 2300.
                 # meals_count теперь 20.
                 # Итоговая сумма должна быть 2300.
                 # Пересчитаем для точности:
                 total_amount = (PRICE_BREAKFAST + PRICE_LUNCH) * (meals_count // 2)

            Payment.objects.create(
                student=request.user,
                payment_type=PaymentType.SUBSCRIPTION,
                amount=total_amount
            )
            subscription, created = Subscription.objects.get_or_create(
                student=request.user,
                defaults={'meals_left': 0, 'is_active': True}
            )
            subscription.meals_left += meals_count
            subscription.is_active = True
            subscription.save()
            messages.success(request, f'Абонемент пополнен на {meals_count} приемов. Сумма: {total_amount} ₽')

        return redirect('student_payments')

    payments = Payment.objects.filter(student=request.user).order_by('-created_at')
    subscription = None
    try:
        subscription = Subscription.objects.get(student=request.user)
    except Subscription.DoesNotExist:
        pass

    return render(request, 'frontend/payments.html', {
        'payments': payments,
        'subscription': subscription,
        'price_breakfast': PRICE_BREAKFAST,
        'price_lunch': PRICE_LUNCH,
    })


@student_required
def student_meals(request):
    """История получения питания"""
    servings = MealServing.objects.filter(
        student=request.user
    ).select_related('payment', 'subscription_used', 'issued_by').order_by('-date', '-meal_type')
    return render(request, 'frontend/meals.html', {'servings': servings})


@student_required
def student_profile(request):
    """Управление профилем и аллергенами"""
    profile = request.user.student_profile

    if request.method == 'POST':
        profile.grade = request.POST.get('grade')
        profile.allergens.set(request.POST.getlist('allergens'))
        profile.preferences.set(request.POST.getlist('preferences'))
        profile.save()
        messages.success(request, 'Профиль обновлён')
        return redirect('student_profile')

    from users.models import Allergen, Preference
    return render(request, 'frontend/profile.html', {
        'profile': profile,
        'all_allergens': Allergen.objects.all(),
        'all_preferences': Preference.objects.all(),
    })


@student_required
def student_reviews(request):
    """Оставить отзыв о блюде"""
    if request.method == 'POST':
        dish = get_object_or_404(Dish, id=request.POST.get('dish_id'))
        DishReview.objects.create(
            student=request.user,
            dish=dish,
            rating=int(request.POST.get('rating')),
            text=request.POST.get('text', '')
        )
        messages.success(request, 'Отзыв добавлен')
        return redirect('student_reviews')

    recent_servings = MealServing.objects.filter(
        student=request.user,
        status=ServingStatus.ISSUED_BY_COOK
    ).order_by('-date')[:30]

    dates_and_types = [(s.date, s.meal_type) for s in recent_servings]
    available_dishes = Dish.objects.filter(
        menu_items__menu_day__date__in=[d for d, _ in dates_and_types]
    ).distinct()

    my_reviews = DishReview.objects.filter(
        student=request.user
    ).select_related('dish').order_by('-created_at')

    return render(request, 'frontend/reviews.html', {
        'available_dishes': available_dishes,
        'my_reviews': my_reviews,
    })


@student_required
def student_mark_meal(request):
    """Отметиться на приём пищи"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Требуется POST'})

    date = request.POST.get('date')
    meal_type = request.POST.get('meal_type')

    # Проверка повторной отметки
    if MealServing.objects.filter(student=request.user, date=date, meal_type=meal_type).exists():
        return JsonResponse({'success': False, 'error': 'Вы уже отметились'})

    # Ищем разовую оплату
    payment = Payment.objects.filter(
        student=request.user,
        for_date=date,
        meal_type=meal_type,
        status=PaymentStatus.PAID
    ).first()

    # Ищем абонемент
    subscription = None
    has_subscription = False
    try:
        subscription = Subscription.objects.get(student=request.user, is_active=True)
        has_subscription = subscription.meals_left > 0
    except Subscription.DoesNotExist:
        pass

    if not payment and not has_subscription:
        return JsonResponse({'success': False, 'error': 'Нет оплаты или абонемента'})

    use_subscription = not payment and has_subscription
    MealServing.objects.create(
        student=request.user,
        date=date,
        meal_type=meal_type,
        status=ServingStatus.MARKED_BY_STUDENT,
        marked_at=timezone.now(),
        payment=payment,
        subscription_used=subscription if use_subscription else None,
    )

    if use_subscription:
        subscription.meals_left -= 1
        if subscription.meals_left == 0:
            subscription.is_active = False
        subscription.save()

    return JsonResponse({'success': True, 'message': 'Отметка создана'})


@student_required
def student_unmark_meal(request):
    """Отменить отметку (возврат средств/абонемента)"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Требуется POST'})

    date = request.POST.get('date')
    meal_type = request.POST.get('meal_type')

    try:
        serving = MealServing.objects.get(
            student=request.user,
            date=date,
            meal_type=meal_type
        )
    except MealServing.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Запись не найдена'})

    if serving.status == ServingStatus.ISSUED_BY_COOK:
        return JsonResponse({'success': False, 'error': 'Питание уже выдано, отмена невозможна'})

    # Возврат абонемента
    if serving.subscription_used:
        sub = serving.subscription_used
        sub.meals_left += 1
        sub.is_active = True
        sub.save()

    # Если использовалась разовая оплата - она просто освобождается (так как связь удаляется)
    # и может быть использована снова.

    serving.delete()
    return JsonResponse({'success': True, 'message': 'Запись отменена'})


# ==================== ПОВАРА И АДМИНЫ (без изменений) ====================
@cook_required
def cook_dashboard(request):
    if request.method == 'POST' and request.POST.get('action') == 'add_cooked':
        item_id = request.POST.get('item_id')
        amount = int(request.POST.get('amount', 0))
        item = get_object_or_404(MenuItem, id=item_id)
        item.cooked_portions = F('cooked_portions') + amount
        item.save()
        messages.success(request, f'Добавлено {amount} порций: {item.dish.name}')
        return redirect('cook_dashboard')

    today = timezone.now().date()
    todays_menu = MenuDay.objects.filter(date=today).prefetch_related('items__dish')
    servings_today = MealServing.objects.filter(date=today)

    return render(request, 'frontend/dashboard.html', {
        'todays_menu': todays_menu,
        'marked_count': servings_today.filter(status=ServingStatus.MARKED_BY_STUDENT).count(),
        'issued_count': servings_today.filter(status=ServingStatus.ISSUED_BY_COOK).count(),
        'today': today,
    })

@cook_required
def cook_servings(request):
    today = timezone.now().date()
    if request.method == 'POST':
        serving = get_object_or_404(MealServing, id=request.POST.get('serving_id'))
        if serving.status == ServingStatus.ISSUED_BY_COOK:
            return JsonResponse({'success': False, 'error': 'Уже выдано'})
        serving.status = ServingStatus.ISSUED_BY_COOK
        serving.issued_at = timezone.now()
        serving.issued_by = request.user
        serving.save()
        MenuItem.objects.filter(
            menu_day__date=serving.date,
            menu_day__meal_type=serving.meal_type
        ).update(issued_portions=F('issued_portions') + 1)
        return JsonResponse({'success': True})

    marked_servings = MealServing.objects.filter(
        date=today, status=ServingStatus.MARKED_BY_STUDENT
    ).select_related('student__student_profile').order_by('meal_type', 'marked_at')

    return render(request, 'frontend/servings.html', {'marked_servings': marked_servings, 'today': today})

@cook_required
def cook_menu_plan(request):
    if request.method == 'POST':
        date = request.POST.get('date')
        meal_type = request.POST.get('meal_type')
        meal_price = Decimal(request.POST.get('meal_price', '0'))
        menu_day, created = MenuDay.objects.get_or_create(
            date=date, meal_type=meal_type, defaults={'meal_price': meal_price}
        )
        if not created:
            menu_day.meal_price = meal_price
            menu_day.save()
        for dish_id in request.POST.getlist('dishes'):
            planned = int(request.POST.get(f'planned_{dish_id}', 0))
            MenuItem.objects.get_or_create(
                menu_day=menu_day, dish_id=dish_id, defaults={'planned_portions': planned}
            )
        messages.success(request, 'Меню добавлено')
        return redirect('cook_menu_plan')
    today = timezone.now().date()
    next_week_start = today + timedelta(days=(7 - today.weekday()))
    next_week_end = next_week_start + timedelta(days=6)
    return render(request, 'frontend/menu_plan.html', {
        'menu_days': MenuDay.objects.filter(
            date__range=[next_week_start, next_week_end]
        ).prefetch_related('items__dish').order_by('date', 'meal_type'),
        'dishes': Dish.objects.filter(is_active=True),
        'next_week_start': next_week_start,
        'next_week_end': next_week_end,
    })

@cook_required
def cook_inventory(request):
    if request.method == 'POST':
        product = get_object_or_404(Product, id=request.POST.get('product_id'))
        qty_change = Decimal(request.POST.get('qty_change', '0'))
        stock, _ = Stock.objects.get_or_create(product=product)
        stock.qty = F('qty') + qty_change
        stock.save()
        stock.refresh_from_db()
        messages.success(request, f'Склад обновлён: {product.name}')
        return redirect('cook_inventory')
    return render(request, 'frontend/inventory.html', {
        'products': Product.objects.select_related('stock').all(),
    })

@cook_required
def cook_procurement(request):
    if request.method == 'POST':
        procurement = ProcurementRequest.objects.create(
            created_by=request.user, comment=request.POST.get('comment', '')
        )
        for product_id in request.POST.getlist('products'):
            qty = Decimal(request.POST.get(f'qty_{product_id}', '0'))
            if qty > 0:
                ProcurementItem.objects.create(request=procurement, product_id=product_id, qty=qty)
        messages.success(request, 'Заявка на закупку создана')
        return redirect('cook_procurement')
    return render(request, 'frontend/procurement.html', {
        'my_requests': ProcurementRequest.objects.filter(
            created_by=request.user
        ).prefetch_related('items__product').order_by('-created_at'),
        'products': Product.objects.all(),
    })

@admin_required
def admin_reports(request):
    today = timezone.now().date()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)
    week_payments = Payment.objects.filter(
        created_at__date__gte=week_start, status=PaymentStatus.PAID
    ).aggregate(total=Sum('amount'), count=Count('id'))
    week_servings = MealServing.objects.filter(
        date__gte=week_start, status=ServingStatus.ISSUED_BY_COOK
    ).count()
    month_payments = Payment.objects.filter(
        created_at__date__gte=month_start, status=PaymentStatus.PAID
    ).aggregate(total=Sum('amount'), count=Count('id'))
    month_servings = MealServing.objects.filter(
        date__gte=month_start, status=ServingStatus.ISSUED_BY_COOK
    ).count()
    top_dishes = Dish.objects.annotate(
        avg_rating=Avg('reviews__rating'), review_count=Count('reviews')
    ).filter(review_count__gt=0).order_by('-avg_rating')[:10]
    return render(request, 'frontend/reports.html', {
        'week_payments': week_payments, 'week_servings': week_servings,
        'month_payments': month_payments, 'month_servings': month_servings,
        'top_dishes': top_dishes, 'today': today,
    })

@admin_required
def admin_procurement_review(request):
    if request.method == 'POST':
        procurement = get_object_or_404(ProcurementRequest, id=request.POST.get('procurement_id'))
        action = request.POST.get('action')
        comment = request.POST.get('comment', '')
        if action == 'approve':
            procurement.status = ProcurementStatus.APPROVED
            procurement.reviewed_by = request.user
            procurement.reviewed_at = timezone.now()
            procurement.comment = comment
            procurement.save()
            for item in procurement.items.all():
                stock, _ = Stock.objects.get_or_create(product=item.product)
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
    return render(request, 'frontend/procurement_review.html', {
        'pending_requests': ProcurementRequest.objects.filter(
            status=ProcurementStatus.NEW
        ).prefetch_related('items__product', 'created_by').order_by('created_at'),
        'reviewed_requests': ProcurementRequest.objects.exclude(
            status=ProcurementStatus.NEW
        ).prefetch_related('items__product', 'created_by', 'reviewed_by').order_by('-reviewed_at')[:20],
    })

@admin_required
def admin_students(request):
    students = StudentProfile.objects.select_related('user').prefetch_related(
        'allergens', 'preferences'
    ).annotate(
        total_servings=Count(
            'user__servings', filter=Q(user__servings__status=ServingStatus.ISSUED_BY_COOK)
        ),
        total_payments=Coalesce(
            Sum('user__payments__amount', filter=Q(user__payments__status=PaymentStatus.PAID)),
            Decimal('0'), output_field=DecimalField()
        ),
    )
    return render(request, 'frontend/students.html', {'students': students})
