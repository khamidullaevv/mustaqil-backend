from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Custom user model with streak tracking fields."""
    current_streak = models.IntegerField(default=0)
    last_activity_date = models.DateField(null=True, blank=True)
    preferred_subject = models.ForeignKey(
        'Subject',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='users_with_preference',
    )

    def __str__(self):
        return self.username


class DailyTask(models.Model):
    """A daily task assigned to a user."""
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='daily_tasks',
    )
    date = models.DateField()
    question = models.ForeignKey(
        'Question',
        on_delete=models.SET_NULL,
        related_name='daily_tasks',
        null=True,
        blank=True,
    )
    completed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'date')
        ordering = ['-date']

    def __str__(self):
        return f'{self.user.username} - {self.date}'


class Subject(models.Model):
    """An exam subject (e.g., Mathematics, Physics, Uzbek language)."""
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to='subjects/', null=True, blank=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Topic(models.Model):
    """A topic within a subject."""
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name='topics',
    )
    name = models.CharField(max_length=100)
    order = models.PositiveIntegerField(default=0)
    image = models.ImageField(upload_to='topics/', null=True, blank=True)

    class Meta:
        unique_together = ('subject', 'name')
        ordering = ['order', 'name']

    def __str__(self):
        return f'{self.subject.name} / {self.name}'


class Question(models.Model):
    """A multiple-choice question."""
    DIFFICULTY_CHOICES = [
        ('easy', 'Easy'),
        ('medium', 'Medium'),
        ('hard', 'Hard'),
    ]

    topic = models.ForeignKey(
        Topic,
        on_delete=models.CASCADE,
        related_name='questions',
    )
    text = models.TextField()
    explanation = models.TextField(blank=True)
    difficulty = models.CharField(
        max_length=10,
        choices=DIFFICULTY_CHOICES,
        default='medium',
    )

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.text[:80]


class AnswerOption(models.Model):
    """An answer option for a question."""
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name='options',
    )
    text = models.CharField(max_length=500)
    is_correct = models.BooleanField(default=False)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.text[:50]} (correct={self.is_correct})'


class UserAttempt(models.Model):
    """A user's attempt at answering a question."""
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='attempts',
    )
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
    )
    selected_option = models.ForeignKey(
        AnswerOption,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    is_correct = models.BooleanField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user.username} - {self.question.id} - {self.is_correct}'


class Subscription(models.Model):
    """A user's subscription plan."""
    PLAN_CHOICES = [
        ('free', 'Free'),
        ('basic', 'Basic'),
        ('premium', 'Premium'),
    ]

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='subscription',
    )
    is_active = models.BooleanField(default=False)
    expires_at = models.DateTimeField(null=True, blank=True)
    plan = models.CharField(
        max_length=10,
        choices=PLAN_CHOICES,
        default='free',
    )

    def __str__(self):
        return f'{self.user.username} - {self.plan}'


class Order(models.Model):
    """A payment order."""
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('paid', 'Paid'),
        ('failed', 'Failed'),
    ]
    PROVIDER_CHOICES = [
        ('click', 'Click'),
        ('payme', 'Payme'),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default='pending',
    )
    provider = models.CharField(
        max_length=10,
        choices=PROVIDER_CHOICES,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user.username} - {self.amount} - {self.status}'


class UserDailyStats(models.Model):
    """Daily streak and question statistics for a user."""
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='daily_stats',
    )
    date = models.DateField()
    questions_answered = models.PositiveIntegerField(default=0)
    correct_answers = models.PositiveIntegerField(default=0)
    streak_at_end_of_day = models.PositiveIntegerField(default=0)
    time_spent_seconds = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ('user', 'date')
        ordering = ['date']

    def __str__(self):
        return f'{self.user.username} - {self.date} - Q:{self.questions_answered} C:{self.correct_answers}'


class TopicMastery(models.Model):
    """Per-topic mastery tracking for a user."""
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='topic_mastery',
    )
    topic = models.ForeignKey(
        Topic,
        on_delete=models.CASCADE,
        related_name='mastery_records',
    )
    attempts = models.PositiveIntegerField(default=0)
    correct = models.PositiveIntegerField(default=0)
    accuracy = models.FloatField(default=0.0)
    last_attempt_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('user', 'topic')
        ordering = ['accuracy']

    def __str__(self):
        return f'{self.user.username} - {self.topic.name} - {self.attempts} attempts, {self.correct} correct'


class UserProfile(models.Model):
    """User profile with avatar and customization."""
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    avatar = models.ImageField(upload_to='avatars/', null=True, blank=True)
    bio = models.TextField(max_length=500, blank=True)
    display_name = models.CharField(max_length=100, blank=True)
    theme_preference = models.CharField(
        max_length=20,
        choices=[('light', 'Light'), ('dark', 'Dark'), ('system', 'System')],
        default='system',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.username} profile'