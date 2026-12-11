from django.urls import path
from . import views

urlpatterns = [
    path('streak/complete/', views.streak_complete, name='streak-complete'),
    path('tasks/today/', views.today_task, name='today-task'),
    path('tasks/complete/', views.complete_task, name='complete-task'),
    path('leaderboard/', views.leaderboard, name='leaderboard'),
    path('health/', views.health, name='health'),
]