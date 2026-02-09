from django.db import models
from django.contrib.auth.models import User


class Allergen(models.Model):
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=50, unique=True)

    def __str__(self):
        return self.name


class Preference(models.Model):
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=50, unique=True)

    def __str__(self):
        return self.name


class StudentProfile(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='student_profile',
        unique=True
    )

    grade = models.CharField(
        max_length=20,
        blank=True,
        null=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    allergens = models.ManyToManyField(
        Allergen,
        related_name="students",
        blank=True
    )

    preferences = models.ManyToManyField(
        Preference,
        related_name="students",
        blank=True
    )

    def __str__(self):
        return f'Профиль ученика: {self.user.username}'


class CookProfile(models.Model):
    """Профиль повара"""
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='cook_profile',
        unique=True
    )
    # Можно добавить дополнительные поля (например, разряд, цех), если потребуется

    def __str__(self):
        return f'Повар: {self.user.get_full_name() or self.user.username}'
