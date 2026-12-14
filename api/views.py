from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.authentication import TokenAuthentication, SessionAuthentication
from rest_framework.authtoken.models import Token
from django.contrib.auth import authenticate
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils import timezone

from .models import User, DailyTask, Question, AnswerOption, UserAttempt, Subject, Topic
from .serializers import UserSerializer, DailyTaskSerializer
from .streak import update_streak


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
            pass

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