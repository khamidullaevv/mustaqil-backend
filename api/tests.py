from datetime import date, timedelta
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status
from api.streak import update_streak
from api.models import DailyTask

User = get_user_model()


class StreakLogicTests(TestCase):
    """Unit tests for the update_streak function."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser',
            password='testpass123',
        )

    def test_streak_do_nothing_when_active_today(self):
        """If last_activity_date == today, do nothing (streak unchanged)."""
        self.user.current_streak = 5
        self.user.last_activity_date = date.today()
        self.user.save()

        new_streak = update_streak(self.user)
        self.user.refresh_from_db()

        self.assertEqual(new_streak, 5)
        self.assertEqual(self.user.current_streak, 5)
        self.assertEqual(self.user.last_activity_date, date.today())

    def test_streak_increments_when_active_yesterday(self):
        """If last_activity_date == yesterday, current_streak += 1."""
        self.user.current_streak = 3
        self.user.last_activity_date = date.today() - timedelta(days=1)
        self.user.save()

        new_streak = update_streak(self.user)
        self.user.refresh_from_db()

        self.assertEqual(new_streak, 4)
        self.assertEqual(self.user.current_streak, 4)
        self.assertEqual(self.user.last_activity_date, date.today())

    def test_streak_resets_when_inactive_or_null(self):
        """If last_activity_date is earlier than yesterday or null, current_streak = 1."""
        # Case: earlier than yesterday
        self.user.current_streak = 10
        self.user.last_activity_date = date.today() - timedelta(days=5)
        self.user.save()

        new_streak = update_streak(self.user)
        self.user.refresh_from_db()
        self.assertEqual(new_streak, 1)
        self.assertEqual(self.user.current_streak, 1)
        self.assertEqual(self.user.last_activity_date, date.today())

        # Case: null last_activity_date
        self.user.current_streak = 7
        self.user.last_activity_date = None
        self.user.save()

        new_streak = update_streak(self.user)
        self.user.refresh_from_db()
        self.assertEqual(new_streak, 1)
        self.assertEqual(self.user.current_streak, 1)
        self.assertEqual(self.user.last_activity_date, date.today())


class APITestCase(TestCase):
    """Base test case with an authenticated client."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='apiuser',
            password='apipass123',
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)


class DailyTaskEndpointTests(APITestCase):
    """Tests for daily task endpoints."""

    def test_today_task_creates_placeholder_when_none(self):
        """GET /api/tasks/today/ creates a placeholder task if none exists."""
        today = timezone.localdate()
        self.assertFalse(DailyTask.objects.filter(user=self.user, date=today).exists())

        response = self.client.get('/api/tasks/today/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['task_content'], "Complete today's learning goal.")
        self.assertFalse(response.data['completed'])
        self.assertTrue(DailyTask.objects.filter(user=self.user, date=today).exists())

    def test_today_task_returns_existing(self):
        """GET /api/tasks/today/ returns existing task."""
        today = timezone.localdate()
        task = DailyTask.objects.create(
            user=self.user,
            date=today,
            task_content='Practice reading comprehension',
            completed=False,
        )
        response = self.client.get('/api/tasks/today/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['id'], task.id)
        self.assertEqual(response.data['task_content'], 'Practice reading comprehension')

    def test_complete_task_marks_completed_and_updates_streak(self):
        """POST /api/tasks/complete/ marks task completed and calls update_streak."""
        today = timezone.localdate()
        DailyTask.objects.create(
            user=self.user,
            date=today,
            task_content='Test task',
            completed=False,
        )

        response = self.client.post('/api/tasks/complete/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['completed'])

        task = DailyTask.objects.get(user=self.user, date=today)
        self.assertTrue(task.completed)
        self.user.refresh_from_db()
        self.assertEqual(self.user.current_streak, 1)
        self.assertEqual(self.user.last_activity_date, today)


class StreakEndpointTests(APITestCase):
    """Tests for streak endpoint."""

    def test_streak_complete(self):
        """POST /api/streak/complete/ updates streak and returns current value."""
        response = self.client.post('/api/streak/complete/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['current_streak'], 1)
        self.assertEqual(response.data['last_activity_date'], date.today())

        self.user.refresh_from_db()
        self.assertEqual(self.user.current_streak, 1)


class LeaderboardTests(APITestCase):
    """Tests for leaderboard endpoint."""

    def test_top_10_ordered_by_streak_descending(self):
        """GET /api/leaderboard/ returns top 10 ordered by current_streak descending with rank."""
        # Create 15 users with streaks 1-15
        for i in range(15):
            u = User.objects.create_user(username=f'user{i}', password='pass')
            u.current_streak = i + 1
            u.save()

        response = self.client.get('/api/leaderboard/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('top', response.data)
        self.assertIn('my_rank', response.data)
        self.assertEqual(len(response.data['top']), 10)

        # Verify ordered by current_streak descending
        streaks = [entry['current_streak'] for entry in response.data['top']]
        self.assertEqual(streaks, sorted(streaks, reverse=True))

        # Verify each entry has username, current_streak, rank (no id)
        for idx, entry in enumerate(response.data['top']):
            self.assertEqual(entry['rank'], idx + 1)
            self.assertIn('username', entry)
            self.assertIn('current_streak', entry)
            self.assertNotIn('id', entry)

    def test_my_rank_outside_top_10(self):
        """my_rank is correct for a user outside the top 10."""
        # Current user (apiuser) has streak 0
        # Create 15 users with streaks 1-15 (all higher than apiuser)
        for i in range(15):
            u = User.objects.create_user(username=f'user{i}', password='pass')
            u.current_streak = i + 1
            u.save()

        response = self.client.get('/api/leaderboard/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # 15 users have higher streak than apiuser (streak 0), so rank = 16
        self.assertEqual(response.data['my_rank'], 16)
        # Current user should not be in top 10
        top_usernames = [entry['username'] for entry in response.data['top']]
        self.assertNotIn(self.user.username, top_usernames)


class HealthCheckTests(TestCase):
    """Tests for health check endpoint."""

    def test_health_endpoint(self):
        """GET /api/health/ returns status ok."""
        client = APIClient()
        response = client.get('/api/health/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, {'status': 'ok'})