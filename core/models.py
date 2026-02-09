from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import UniqueConstraint

# Create your models here.
# WORK IN PROGRESS (Alpha version)

class MealType(models.TextChoices):
    BREAKFAST = "BREAKFAST", "Завтрак"
    LUNCH = "LUNCH", "Обед"


class Dish(models.Model):
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return self.name


class MenuDay(models.Model):
    date = models.DateField()
    meal_type = models.CharField(max_length=16, choices=MealType.choices)
    meal_price = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            UniqueConstraint(fields=["date", "meal_type"], name="uniq_menu_day_mealtype")
        ]

    def __str__(self) -> str:
        return f"{self.date} / {self.get_meal_type_display()}"


class MenuItem(models.Model):
    menu_day = models.ForeignKey(MenuDay, on_delete=models.CASCADE, related_name="items")
    dish = models.ForeignKey(Dish, on_delete=models.PROTECT, related_name="menu_items")

    planned_portions = models.PositiveIntegerField(default=0)
    cooked_portions = models.PositiveIntegerField(default=0)
    issued_portions = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            UniqueConstraint(fields=["menu_day", "dish"], name="uniq_menuitem_day_dish")
        ]

    def __str__(self) -> str:
        return f"{self.menu_day}: {self.dish}"


class PaymentType(models.TextChoices):
    ONE_TIME = "ONE_TIME", "Разовая"
    SUBSCRIPTION = "SUBSCRIPTION", "Абонемент"


class PaymentStatus(models.TextChoices):
    PAID = "PAID", "Оплачено"
    CANCELED = "CANCELED", "Отменено"


class Payment(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="payments")

    payment_type = models.CharField(max_length=16, choices=PaymentType.choices)
    status = models.CharField(max_length=16, choices=PaymentStatus.choices, default=PaymentStatus.PAID)

    amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))

    for_date = models.DateField(blank=True, null=True)
    meal_type = models.CharField(max_length=16, choices=MealType.choices, blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.student} {self.payment_type} {self.amount} {self.status}"


class Subscription(models.Model):
    student = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscription")
    meals_left = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.student}: {self.meals_left} meals"


class ServingStatus(models.TextChoices):
    MARKED_BY_STUDENT = "MARKED_BY_STUDENT", "Отмечено учеником"
    ISSUED_BY_COOK = "ISSUED_BY_COOK", "Выдано поваром"


class MealServing(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="servings")
    date = models.DateField()
    meal_type = models.CharField(max_length=16, choices=MealType.choices)

    status = models.CharField(max_length=20, choices=ServingStatus.choices)

    marked_at = models.DateTimeField(blank=True, null=True)
    issued_at = models.DateTimeField(blank=True, null=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="issued_servings"
    )

    payment = models.ForeignKey(Payment, on_delete=models.SET_NULL, null=True, blank=True)
    subscription_used = models.ForeignKey(Subscription, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        constraints = [
            UniqueConstraint(fields=["student", "date", "meal_type"], name="uniq_serving_student_day_mealtype")
        ]

    def __str__(self) -> str:
        return f"{self.student} {self.date} {self.meal_type} {self.status}"

class DishReview(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="dish_reviews")
    dish = models.ForeignKey(Dish, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField()
    text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

class Unit(models.TextChoices):
    PCS = "PCS", "шт"
    KG = "KG", "кг"
    L = "L", "л"


class Product(models.Model):
    name = models.CharField(max_length=120, unique=True)
    unit = models.CharField(max_length=8, choices=Unit.choices, default=Unit.PCS)

    def __str__(self) -> str:
        return self.name


class Stock(models.Model):
    product = models.OneToOneField(Product, on_delete=models.CASCADE, related_name="stock")
    qty = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("0.000"))
    updated_at = models.DateTimeField(auto_now=True)


class ProcurementStatus(models.TextChoices):
    NEW = "NEW", "Новая"
    APPROVED = "APPROVED", "Согласована"
    REJECTED = "REJECTED", "Отклонена"


class ProcurementRequest(models.Model):
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="procurements")
    created_at = models.DateTimeField(auto_now_add=True)

    status = models.CharField(max_length=16, choices=ProcurementStatus.choices, default=ProcurementStatus.NEW)

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_procurements"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    comment = models.TextField(blank=True)


class ProcurementItem(models.Model):
    request = models.ForeignKey(ProcurementRequest, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    qty = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("0.000"))
