from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    # Главная
    path('', views.index, name='index'),

    # Аутентификация
    path('login/', auth_views.LoginView.as_view(template_name='frontend/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='index'), name='logout'),
    path('register/', views.register, name='register'),

    # Студенты
    path('student/menu/', views.student_menu, name='student_menu'),
    path('student/payments/', views.student_payments, name='student_payments'),
    path('student/meals/', views.student_meals, name='student_meals'),
    path('student/profile/', views.student_profile, name='student_profile'),
    path('student/reviews/', views.student_reviews, name='student_reviews'),
    path('student/mark-meal/', views.student_mark_meal, name='student_mark_meal'),
    path('student/unmark-meal/', views.student_unmark_meal, name='student_unmark_meal'),

    # Повара
    path('cook/dashboard/', views.cook_dashboard, name='cook_dashboard'),
    path('cook/servings/', views.cook_servings, name='cook_servings'),
    path('cook/menu-plan/', views.cook_menu_plan, name='cook_menu_plan'),
    path('cook/inventory/', views.cook_inventory, name='cook_inventory'),
    path('cook/procurement/', views.cook_procurement, name='cook_procurement'),

    # Администраторы
    path('management/reports/', views.admin_reports, name='admin_reports'),
    path('management/procurement-review/', views.admin_procurement_review, name='admin_procurement_review'),
    path('management/students/', views.admin_students, name='admin_students'),
]
