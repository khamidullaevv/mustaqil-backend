from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from django.utils import timezone

from .models import User, DailyTask, Question, AnswerOption, UserAttempt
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