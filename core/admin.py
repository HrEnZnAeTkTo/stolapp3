from django.contrib import admin
from .models import Dish, MenuDay, MenuItem, Payment, Subscription, MealServing


# Register your models here.

@admin.register(Dish)
class DishAdmin(admin.ModelAdmin):
    search_fields = ("name",)
    list_display = ("id", "name", "is_active")

class MenuItemInline(admin.TabularInline):
    model = MenuItem
    extra = 0

@admin.register(MenuDay)
class MenuDayAdmin(admin.ModelAdmin):
    list_display = ("date", "meal_type", "meal_price")
    list_filter = ("meal_type", "date")
    inlines = (MenuItemInline,)

@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("id", "student", "payment_type", "status", "amount", "for_date", "meal_type", "created_at")
    list_filter = ("payment_type", "status", "meal_type")
    search_fields = ("student__username",)

@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("student", "meals_left", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("student__username",)

@admin.register(MealServing)
class MealServingAdmin(admin.ModelAdmin):
    list_display = ("student", "date", "meal_type", "status", "issued_by", "marked_at", "issued_at")
    list_filter = ("meal_type", "status", "date")
    search_fields = ("student__username",)
