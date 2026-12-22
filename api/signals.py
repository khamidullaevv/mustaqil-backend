from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from .models import UserAttempt, UserDailyStats, TopicMastery, UserProfile, User


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    """Create a UserProfile when a new User is created."""
    if created:
        UserProfile.objects.create(user=instance)


@receiver(post_save, sender=UserAttempt)
def update_user_stats_on_attempt(sender, instance, created, **kwargs):
    """Update UserDailyStats and TopicMastery when a UserAttempt is created."""
    if not created:
        return

    user = instance.user
    today = timezone.localdate()

    # --- Update UserDailyStats ---
    daily_stat, _ = UserDailyStats.objects.get_or_create(
        user=user,
        date=today,
        defaults={
            'questions_answered': 0,
            'correct_answers': 0,
            'streak_at_end_of_day': user.current_streak,
            'time_spent_seconds': 0,
        },
    )
    daily_stat.questions_answered += 1
    if instance.is_correct:
        daily_stat.correct_answers += 1
    daily_stat.streak_at_end_of_day = user.current_streak
    daily_stat.save()

    # --- Update TopicMastery ---
    topic = instance.question.topic
    mastery, _ = TopicMastery.objects.get_or_create(
        user=user,
        topic=topic,
        defaults={
            'attempts': 0,
            'correct': 0,
            'accuracy': 0.0,
            'last_attempt_at': None,
        },
    )
    mastery.attempts += 1
    if instance.is_correct:
        mastery.correct += 1
    mastery.accuracy = round(mastery.correct / mastery.attempts, 2) if mastery.attempts > 0 else 0.0
    mastery.last_attempt_at = timezone.now()
    mastery.save()