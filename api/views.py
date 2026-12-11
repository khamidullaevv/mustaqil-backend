from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from django.utils import timezone

from .models import User, DailyTask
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
    """Return today's task for the current user, creating a placeholder if none exists."""
    user = request.user
    today = timezone.localdate()
    task = DailyTask.objects.filter(user=user, date=today).first()
    if not task:
        task = DailyTask.objects.create(
            user=user,
            date=today,
            task_content="Complete today's learning goal.",
            completed=False,
        )
    serializer = DailyTaskSerializer(task)
    return Response(serializer.data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def complete_task(request):
    """Mark today's task as completed and update the user's streak."""
    user = request.user
    today = timezone.localdate()
    task = DailyTask.objects.filter(user=user, date=today).first()
    if not task:
        task = DailyTask.objects.create(
            user=user,
            date=today,
            task_content="Complete today's learning goal.",
            completed=False,
        )
    task.completed = True
    task.save(update_fields=['completed'])
    update_streak(user)
    user.refresh_from_db()
    return Response({
        'completed': True,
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