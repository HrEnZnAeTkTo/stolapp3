"""
Команда для заполнения БД тестовыми данными.
Использование: python manage.py seed
"""
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User, Group
from datetime import date, timedelta
from decimal import Decimal

from core.models import (
    Dish, MenuDay, MenuItem, Product, Stock,
    Payment, Subscription, MealServing,
    MealType, PaymentType, PaymentStatus, ServingStatus,
    Unit,
)
from users.models import Allergen, Preference, StudentProfile, CookProfile  # Добавили CookProfile


class Command(BaseCommand):
    help = 'Заполняет БД тестовыми данными для демонстрации'

    def handle(self, *args, **options):
        self.stdout.write('Создание тестовых данных...')

        # Группы
        cooks_group, _ = Group.objects.get_or_create(name='Повара')
        admins_group, _ = Group.objects.get_or_create(name='Администраторы')

        # Аллергены
        allergens_data = [
            ('Глютен', 'gluten'),
            ('Лактоза', 'lactose'),
            ('Орехи', 'nuts'),
            ('Яйца', 'eggs'),
            ('Рыба', 'fish'),
            ('Соя', 'soy'),
        ]
        for name, code in allergens_data:
            Allergen.objects.get_or_create(name=name, code=code)

        # Предпочтения
        prefs_data = [
            ('Вегетарианство', 'vegetarian'),
            ('Веганство', 'vegan'),
            ('Без сахара', 'sugar_free'),
            ('Халяль', 'halal'),
        ]
        for name, code in prefs_data:
            Preference.objects.get_or_create(name=name, code=code)

        # Суперпользователь / админ
        if not User.objects.filter(username='admin').exists():
            admin_user = User.objects.create_superuser(
                'admin', 'admin@school.local', 'admin123!',
                first_name='Админ', last_name='Системный'
            )
            admin_user.groups.add(admins_group)
            self.stdout.write(self.style.SUCCESS('  Админ: admin / admin123!'))

        # Повар
        if not User.objects.filter(username='cook').exists():
            cook_user = User.objects.create_user(
                'cook', password='cook1234!',
                first_name='Мария', last_name='Иванова'
            )
            cook_user.groups.add(cooks_group)
            # СОЗДАЕМ ПРОФИЛЬ ПОВАРА
            CookProfile.objects.create(user=cook_user)
            self.stdout.write(self.style.SUCCESS('  Повар: cook / cook1234!'))

        # Ученики
        students_data = [
            ('student1', 'Иван', 'Петров', '9А'),
            ('student2', 'Анна', 'Сидорова', '10Б'),
            ('student3', 'Дмитрий', 'Козлов', '11А'),
        ]
        for username, first, last, grade in students_data:
            if not User.objects.filter(username=username).exists():
                user = User.objects.create_user(
                    username, password='student1!',
                    first_name=first, last_name=last
                )
                StudentProfile.objects.create(user=user, grade=grade)
                self.stdout.write(self.style.SUCCESS(f'  Ученик: {username} / student1!'))

        # Блюда
        dishes_data = [
            ('Каша овсяная', 'Овсяная каша на молоке с маслом'),
            ('Омлет', 'Омлет из двух яиц'),
            ('Чай с сахаром', ''),
            ('Бутерброд с сыром', 'Белый хлеб, масло, сыр'),
            ('Борщ', 'Борщ со сметаной'),
            ('Котлета куриная', 'Котлета из куриного филе'),
            ('Пюре картофельное', 'Картофельное пюре с маслом'),
            ('Компот', 'Компот из сухофруктов'),
            ('Салат овощной', 'Огурцы, помидоры, масло'),
            ('Макароны с сыром', 'Макароны, сыр, масло'),
        ]
        for name, desc in dishes_data:
            Dish.objects.get_or_create(name=name, defaults={'description': desc})

        # Продукты
        products_data = [
            ('Молоко', Unit.L),
            ('Овсяные хлопья', Unit.KG),
            ('Яйца', Unit.PCS),
            ('Масло сливочное', Unit.KG),
            ('Картофель', Unit.KG),
            ('Курица', Unit.KG),
            ('Мука', Unit.KG),
            ('Сахар', Unit.KG),
            ('Сыр', Unit.KG),
            ('Макароны', Unit.KG),
        ]
        for name, unit in products_data:
            product, _ = Product.objects.get_or_create(name=name, defaults={'unit': unit})
            Stock.objects.get_or_create(product=product, defaults={'qty': Decimal('10.000')})

        # Меню на текущую неделю
        today = date.today()
        week_start = today - timedelta(days=today.weekday())

        breakfast_dishes = list(Dish.objects.filter(name__in=[
            'Каша овсяная', 'Омлет', 'Чай с сахаром', 'Бутерброд с сыром'
        ]))
        lunch_dishes = list(Dish.objects.filter(name__in=[
            'Борщ', 'Котлета куриная', 'Пюре картофельное', 'Компот', 'Салат овощной'
        ]))

        for i in range(5):  # Пн-Пт
            day = week_start + timedelta(days=i)

            # Завтрак
            menu_b, _ = MenuDay.objects.get_or_create(
                date=day, meal_type=MealType.BREAKFAST,
                defaults={'meal_price': Decimal('80.00')}
            )
            for dish in breakfast_dishes:
                MenuItem.objects.get_or_create(
                    menu_day=menu_b, dish=dish,
                    defaults={'planned_portions': 50}
                )

            # Обед
            menu_l, _ = MenuDay.objects.get_or_create(
                date=day, meal_type=MealType.LUNCH,
                defaults={'meal_price': Decimal('150.00')}
            )
            for dish in lunch_dishes:
                MenuItem.objects.get_or_create(
                    menu_day=menu_l, dish=dish,
                    defaults={'planned_portions': 50}
                )

        # Абонемент для student1
        student1 = User.objects.filter(username='student1').first()
        if student1:
            Payment.objects.get_or_create(
                student=student1,
                payment_type=PaymentType.SUBSCRIPTION,
                defaults={'amount': Decimal('1500.00'), 'status': PaymentStatus.PAID}
            )
            Subscription.objects.get_or_create(
                student=student1,
                defaults={'meals_left': 10, 'is_active': True}
            )

        # Разовая оплата для student2
        student2 = User.objects.filter(username='student2').first()
        if student2:
            Payment.objects.get_or_create(
                student=student2,
                payment_type=PaymentType.ONE_TIME,
                for_date=today,
                meal_type=MealType.LUNCH,
                defaults={'amount': Decimal('150.00'), 'status': PaymentStatus.PAID}
            )

        self.stdout.write(self.style.SUCCESS('\nТестовые данные успешно созданы!'))
        self.stdout.write(self.style.WARNING('\nУчётные записи:'))
        self.stdout.write('  admin    / admin123!   (администратор)')
        self.stdout.write('  cook     / cook1234!   (повар)')
        self.stdout.write('  student1 / student1!   (ученик, 9А, абонемент)')
        self.stdout.write('  student2 / student1!   (ученик, 10Б, разовая оплата)')
        self.stdout.write('  student3 / student1!   (ученик, 11А)')
