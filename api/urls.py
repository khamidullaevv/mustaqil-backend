from django.urls import path
from . import views

urlpatterns = [
    path('', views.root, name='root'),
    path('auth/register/', views.auth_register, name='auth-register'),
    path('auth/login/', views.auth_login, name='auth-login'),
    path('auth/me/', views.auth_me, name='auth-me'),
    path('subjects/', views.subject_list, name='subject-list'),
    path('subjects/<slug:slug>/topics/', views.subject_topics, name='subject-topics'),
    path('subjects/<slug:slug>/select/', views.select_subject, name='subject-select'),
    path('progress/', views.user_progress, name='user-progress'),
    path('progress/<slug:slug>/', views.user_progress_subject, name='user-progress-subject'),
    path('streak/complete/', views.streak_complete, name='streak-complete'),
    path('tasks/today/', views.today_task, name='today-task'),
    path('tasks/complete/', views.complete_task, name='complete-task'),
    path('leaderboard/', views.leaderboard, name='leaderboard'),
    path('health/', views.health, name='health'),
]