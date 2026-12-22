from rest_framework import serializers
from .models import User, DailyTask, Subject, Topic, Question, AnswerOption, UserAttempt, UserDailyStats, TopicMastery, UserProfile


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'current_streak', 'last_activity_date']


class DailyTaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = DailyTask
        fields = ['id', 'date', 'question', 'completed', 'created_at']


class UserProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserProfile
        fields = ['avatar', 'bio', 'display_name', 'theme_preference']