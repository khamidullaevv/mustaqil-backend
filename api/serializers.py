from rest_framework import serializers
from .models import User, DailyTask


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'current_streak', 'last_activity_date']


class DailyTaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = DailyTask
        fields = ['id', 'date', 'task_content', 'completed', 'created_at']