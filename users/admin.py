from django.contrib import admin
from .models import *

@admin.register(Allergen)
class AllergenAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "code")
    search_fields = ("name", "code")


@admin.register(Preference)
class PreferenceAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "code")
    search_fields = ("name", "code")


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "grade", "created_at")
    search_fields = ("user__username", "user__first_name", "user__last_name", "grade")
    list_filter = ("grade",)
    filter_horizontal = ("allergens", "preferences")


@admin.register(CookProfile)
class CookProfileAdmin(admin.ModelAdmin):
    list_display = ("user",)
    search_fields = ("user__username", "user__last_name", "user__first_name")
