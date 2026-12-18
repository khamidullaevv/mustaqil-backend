from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.authentication import TokenAuthentication, SessionAuthentication
from rest_framework.authtoken.models import Token
from django.contrib.auth import authenticate
from django.db.models import Count, Sum, FloatField, ExpressionWrapper, F, Case, When
from django.shortcuts import get_object_or_404
from django.utils import timezone

from .models import User, DailyTask, Question, AnswerOption, UserAttempt, Subject, Topic
from .serializers import UserSerializer, DailyTaskSerializer
from .streak import update_streak


@api_view(['GET'])
@permission_classes([AllowAny])
def root(request):
    """API root — lists available endpoints."""
    return Response({
        'name': 'Mustaqil Backend API',
        'version': '1.0.0',
        'endpoints': {
            'auth': {
                'register': '/api/auth/register/',
                'login': '/api/auth/login/',
                'me': '/api/auth/me/',
            },
            'subjects': {
                'list': '/api/subjects/',
                'topics': '/api/subjects/<slug>/topics/',
                'select': '/api/subjects/<slug>/select/',
            },
            'progress': {
                'list': '/api/progress/',
                'detail': '/api/progress/<slug>/',
            },
            'tasks': {
                'today': '/api/tasks/today/',
                'complete': '/api/tasks/complete/',
            },
            'streak': {
                'complete': '/api/streak/complete/',
            },
            'leaderboard': '/api/leaderboard/',
            'health': '/api/health/',
        },
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def streak_complete(request):
    """Mark today as completed and update the user's streak."""
    user = request.user
    new_streak = update_streak(user)
    return Response({
        'current_streak': user.current_streak,
        'last_activity_date': user.last_activity_date,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def today_task(request):
    """Return today's task for the current user, linked to a Question."""
    user = request.user
    today = timezone.localdate()
    task = DailyTask.objects.filter(user=user, date=today).first()
    if not task:
        if user.preferred_subject:
            question = Question.objects.filter(
                topic__subject=user.preferred_subject
            ).order_by('?').first()
        else:
            question = Question.objects.order_by('?').first()
        if not question:
            return Response({'detail': 'No questions available yet'}, status=status.HTTP_200_OK)
        task = DailyTask.objects.create(
            user=user,
            date=today,
            question=question,
            completed=False,
        )

    if task.question:
        question_data = {
            'id': task.question.id,
            'text': task.question.text,
            'difficulty': task.question.difficulty,
            'topic_name': task.question.topic.name,
            'subject_name': task.question.topic.subject.name,
            'options': [
                {'id': opt.id, 'text': opt.text}
                for opt in task.question.options.all()
            ],
        }
    else:
        question_data = None

    return Response({
        'id': task.id,
        'date': task.date,
        'completed': task.completed,
        'created_at': task.created_at,
        'question': question_data,
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def complete_task(request):
    """Mark today's task as completed, record attempt, update streak."""
    user = request.user
    today = timezone.localdate()
    task = DailyTask.objects.filter(user=user, date=today).first()
    if not task:
        question = Question.objects.order_by('?').first()
        if not question:
            return Response({'detail': 'No questions available yet'}, status=status.HTTP_200_OK)
        task = DailyTask.objects.create(
            user=user,
            date=today,
            question=question,
            completed=False,
        )

    selected_option_id = request.data.get('selected_option_id')
    is_correct = False
    if selected_option_id is not None and task.question:
        try:
            selected_option = AnswerOption.objects.get(
                id=selected_option_id, question=task.question
            )
            is_correct = selected_option.is_correct
            UserAttempt.objects.create(
                user=user,
                question=task.question,
                selected_option=selected_option,
                is_correct=is_correct,
            )
        except AnswerOption.DoesNotExist:
            return Response(
                {'error': 'Invalid selected_option_id for this question'},
                status=status.HTTP_400_BAD_REQUEST,
            )

    task.completed = True
    task.save(update_fields=['completed'])
    update_streak(user)
    user.refresh_from_db()

    return Response({
        'completed': True,
        'is_correct': is_correct,
        'current_streak': user.current_streak,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def leaderboard(request):
    """Return top 10 users by streak and the current user's rank."""
    top_users = User.objects.order_by('-current_streak', 'username')[:10]
    top = [
        {
            'username': u.username,
            'current_streak': u.current_streak,
            'rank': idx + 1,
        }
        for idx, u in enumerate(top_users)
    ]

    current_user = request.user
    rank = User.objects.filter(
        current_streak__gt=current_user.current_streak
    ).count() + 1

    return Response({
        'top': top,
        'my_rank': rank,
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def health(request):
    """Health-check endpoint."""
    return Response({'status': 'ok'})


@api_view(['POST'])
@permission_classes([AllowAny])
def auth_register(request):
    """Register a new user and return an auth token."""
    username = request.data.get('username')
    password = request.data.get('password')
    email = request.data.get('email', '')

    if not username or not password:
        return Response(
            {'error': 'username and password are required'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if len(password) < 8:
        return Response(
            {'error': 'password must be at least 8 characters'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if User.objects.filter(username=username).exists():
        return Response(
            {'error': 'username already taken'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = User.objects.create_user(username=username, password=password, email=email)
    token, _ = Token.objects.get_or_create(user=user)

    return Response({
        'token': token.key,
        'user_id': user.id,
        'username': user.username,
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def auth_login(request):
    """Authenticate a user and return an auth token."""
    username = request.data.get('username')
    password = request.data.get('password')

    if not username or not password:
        return Response(
            {'error': 'username and password are required'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = authenticate(username=username, password=password)
    if not user:
        return Response(
            {'error': 'invalid credentials'},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    token, _ = Token.objects.get_or_create(user=user)

    return Response({
        'token': token.key,
        'user_id': user.id,
        'username': user.username,
    })


@api_view(['GET'])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated])
def auth_me(request):
    """Return the authenticated user's profile."""
    subscription = getattr(request.user, 'subscription', None)
    plan = subscription.plan if subscription else 'free'

    return Response({
        'user_id': request.user.id,
        'username': request.user.username,
        'current_streak': request.user.current_streak,
        'last_activity_date': request.user.last_activity_date,
        'subscription_plan': plan,
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def subject_list(request):
    """Return list of all Subjects with topic_count."""
    subjects = Subject.objects.annotate(topic_count=Count('topics')).order_by('name')
    data = [
        {
            'id': s.id,
            'name': s.name,
            'slug': s.slug,
            'description': s.description,
            'topic_count': s.topic_count,
        }
        for s in subjects
    ]
    return Response({'subjects': data})


@api_view(['GET'])
@permission_classes([AllowAny])
def subject_topics(request, slug):
    """Return list of Topics for a subject, ordered by order, with question_count."""
    subject = get_object_or_404(Subject, slug=slug)
    topics = subject.topics.annotate(question_count=Count('questions')).order_by('order')
    data = [
        {
            'id': t.id,
            'name': t.name,
            'order': t.order,
            'question_count': t.question_count,
        }
        for t in topics
    ]
    return Response({'topics': data})


@api_view(['POST'])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated])
def select_subject(request, slug):
    """Set current user's preferred_subject."""
    subject = get_object_or_404(Subject, slug=slug)
    request.user.preferred_subject = subject
    request.user.save(update_fields=['preferred_subject'])
    return Response({
        'selected': slug,
        'name': subject.name,
    })


@api_view(['GET'])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated])
def user_progress(request):
    """Return per-subject progress for the current user."""
    user = request.user

    subject_data = (
        UserAttempt.objects.filter(user=user)
        .values('question__topic__subject__id', 'question__topic__subject__name')
        .annotate(
            total_attempts=Count('id'),
            correct_attempts=Sum(
                Case(When(is_correct=True, then=1), default=0, output_field=FloatField())
            ),
        )
        .order_by('question__topic__subject__name')
    )

    subjects_data = []
    total_attempts_all = 0
    total_correct_all = 0

    for sd in subject_data:
        subject_id = sd['question__topic__subject__id']
        subject_name = sd['question__topic__subject__name']
        total = sd['total_attempts']
        correct = int(sd['correct_attempts'] or 0)
        accuracy = round(correct / total, 2) if total > 0 else 0.0

        total_attempts_all += total
        total_correct_all += correct

        # Weak topics: accuracy < 0.5 and attempts >= 2, ordered by accuracy asc, max 3
        weak_topics_qs = (
            UserAttempt.objects.filter(
                user=user,
                question__topic__subject_id=subject_id,
            )
            .values('question__topic__id', 'question__topic__name')
            .annotate(
                topic_attempts=Count('id'),
                topic_correct=Sum(
                    Case(When(is_correct=True, then=1), default=0, output_field=FloatField())
                ),
                topic_accuracy=ExpressionWrapper(
                    Sum(Case(When(is_correct=True, then=1), default=0, output_field=FloatField()))
                    / Count('id'),
                    output_field=FloatField(),
                ),
            )
            .filter(topic_attempts__gte=2, topic_accuracy__lt=0.5)
            .order_by('topic_accuracy')[:3]
        )

        weak_topics = [wt['question__topic__name'] for wt in weak_topics_qs]

        subjects_data.append({
            'subject_id': subject_id,
            'subject_name': subject_name,
            'total_attempts': total,
            'correct_attempts': correct,
            'accuracy': accuracy,
            'weak_topics': weak_topics,
        })

    overall_accuracy = (
        round(total_correct_all / total_attempts_all, 2) if total_attempts_all > 0 else 0.0
    )

    return Response({
        'subjects': subjects_data,
        'total_attempts': total_attempts_all,
        'total_correct': total_correct_all,
        'overall_accuracy': overall_accuracy,
    })


@api_view(['GET'])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated])
def user_progress_subject(request, slug):
    """Return per-subject progress with per-topic breakdown for one subject."""
    subject = get_object_or_404(Subject, slug=slug)
    user = request.user

    subject_data = (
        UserAttempt.objects.filter(user=user, question__topic__subject=subject)
        .aggregate(
            total_attempts=Count('id'),
            correct_attempts=Sum(
                Case(When(is_correct=True, then=1), default=0, output_field=FloatField())
            ),
        )
    )

    total = subject_data['total_attempts'] or 0
    correct = int(subject_data['correct_attempts'] or 0)
    accuracy = round(correct / total, 2) if total > 0 else 0.0

    topic_data = (
        UserAttempt.objects.filter(user=user, question__topic__subject=subject)
        .values('question__topic__id', 'question__topic__name')
        .annotate(
            topic_attempts=Count('id'),
            topic_correct=Sum(
                Case(When(is_correct=True, then=1), default=0, output_field=FloatField())
            ),
        )
        .order_by('question__topic__order')
    )

    topics = []
    for td in topic_data:
        t_attempts = td['topic_attempts']
        t_correct = int(td['topic_correct'] or 0)
        t_accuracy = round(t_correct / t_attempts, 2) if t_attempts > 0 else 0.0
        topics.append({
            'topic_id': td['question__topic__id'],
            'topic_name': td['question__topic__name'],
            'attempts': t_attempts,
            'correct': t_correct,
            'accuracy': t_accuracy,
        })

    return Response({
        'subject_id': subject.id,
        'subject_name': subject.name,
        'total_attempts': total,
        'correct_attempts': correct,
        'accuracy': accuracy,
        'topics': topics,
    })