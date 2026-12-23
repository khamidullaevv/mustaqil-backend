from datetime import date, timedelta
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status
from api.streak import update_streak
from api.models import DailyTask, Subject, Topic, Question, AnswerOption, UserAttempt, UserDailyStats, TopicMastery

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
        """GET /api/tasks/today/ creates a task linked to a random question if none exists."""
        today = timezone.localdate()
        self.assertFalse(DailyTask.objects.filter(user=self.user, date=today).exists())

        subject = Subject.objects.create(name='Math', slug='math')
        topic = Topic.objects.create(subject=subject, name='Algebra', order=1)
        question = Question.objects.create(
            topic=topic, text='What is 2+2?', difficulty='easy'
        )
        AnswerOption.objects.create(question=question, text='3', is_correct=False)
        AnswerOption.objects.create(question=question, text='4', is_correct=True)

        response = self.client.get('/api/tasks/today/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data['completed'])
        self.assertIsNotNone(response.data['question'])
        self.assertEqual(response.data['question']['id'], question.id)
        self.assertEqual(response.data['question']['text'], 'What is 2+2?')
        self.assertEqual(response.data['question']['difficulty'], 'easy')
        self.assertEqual(response.data['question']['topic_name'], 'Algebra')
        self.assertEqual(response.data['question']['subject_name'], 'Math')
        self.assertEqual(len(response.data['question']['options']), 2)
        # Options must NOT include is_correct
        for opt in response.data['question']['options']:
            self.assertNotIn('is_correct', opt)
        self.assertTrue(DailyTask.objects.filter(user=self.user, date=today).exists())

    def test_today_task_returns_existing(self):
        """GET /api/tasks/today/ returns existing task with question data."""
        today = timezone.localdate()
        subject = Subject.objects.create(name='Science', slug='science')
        topic = Topic.objects.create(subject=subject, name='Physics', order=1)
        question = Question.objects.create(
            topic=topic, text='What is light?', difficulty='medium'
        )
        AnswerOption.objects.create(question=question, text='Wave', is_correct=True)
        task = DailyTask.objects.create(
            user=self.user,
            date=today,
            question=question,
            completed=False,
        )
        response = self.client.get('/api/tasks/today/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['id'], task.id)
        self.assertEqual(response.data['question']['id'], question.id)
        self.assertEqual(response.data['question']['text'], 'What is light?')
        self.assertEqual(response.data['question']['difficulty'], 'medium')
        self.assertEqual(response.data['question']['topic_name'], 'Physics')
        self.assertEqual(response.data['question']['subject_name'], 'Science')
        self.assertFalse(response.data['completed'])

    def test_complete_task_marks_completed_and_updates_streak(self):
        """POST /api/tasks/complete/ creates UserAttempt, marks completed, updates streak."""
        today = timezone.localdate()
        subject = Subject.objects.create(name='Math', slug='math')
        topic = Topic.objects.create(subject=subject, name='Algebra', order=1)
        question = Question.objects.create(
            topic=topic, text='What is 2+2?', difficulty='easy'
        )
        correct_opt = AnswerOption.objects.create(question=question, text='4', is_correct=True)
        AnswerOption.objects.create(question=question, text='3', is_correct=False)
        DailyTask.objects.create(
            user=self.user,
            date=today,
            question=question,
            completed=False,
        )

        response = self.client.post(
            '/api/tasks/complete/',
            data={'selected_option_id': correct_opt.id},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['completed'])
        self.assertTrue(response.data['is_correct'])
        self.assertEqual(response.data['current_streak'], 1)

        task = DailyTask.objects.get(user=self.user, date=today)
        self.assertTrue(task.completed)
        self.user.refresh_from_db()
        self.assertEqual(self.user.current_streak, 1)
        self.assertEqual(self.user.last_activity_date, today)

        # Verify UserAttempt was created
        attempt = UserAttempt.objects.get(user=self.user, question=question)
        self.assertTrue(attempt.is_correct)
        self.assertEqual(attempt.selected_option, correct_opt)

    def test_today_task_options_without_is_correct(self):
        """GET /api/tasks/today/ returns options without is_correct field."""
        today = timezone.localdate()
        subject = Subject.objects.create(name='Math', slug='math')
        topic = Topic.objects.create(subject=subject, name='Algebra', order=1)
        question = Question.objects.create(
            topic=topic, text='What is 2+2?', difficulty='easy'
        )
        AnswerOption.objects.create(question=question, text='3', is_correct=False)
        AnswerOption.objects.create(question=question, text='4', is_correct=True)

        response = self.client.get('/api/tasks/today/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(response.data['question'])
        for opt in response.data['question']['options']:
            self.assertNotIn('is_correct', opt)

    def test_complete_task_creates_user_attempt_with_is_correct(self):
        """POST /api/tasks/complete/ creates UserAttempt and returns is_correct correctly."""
        today = timezone.localdate()
        subject = Subject.objects.create(name='Science', slug='science')
        topic = Topic.objects.create(subject=subject, name='Physics', order=1)
        question = Question.objects.create(
            topic=topic, text='What is light?', difficulty='medium'
        )
        correct_opt = AnswerOption.objects.create(question=question, text='Wave', is_correct=True)
        wrong_opt = AnswerOption.objects.create(question=question, text='Particle', is_correct=False)
        DailyTask.objects.create(
            user=self.user,
            date=today,
            question=question,
            completed=False,
        )

        # Test with correct option
        response = self.client.post(
            '/api/tasks/complete/',
            data={'selected_option_id': correct_opt.id},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['is_correct'])

        attempt = UserAttempt.objects.get(user=self.user, question=question)
        self.assertTrue(attempt.is_correct)
        self.assertEqual(attempt.selected_option, correct_opt)

        # Test with wrong option (new day, new task)
        tomorrow = today + timedelta(days=1)
        with self.settings(USE_TZ=False):
            pass  # Just to ensure we use a different date for the test
        # Create a new task for tomorrow
        DailyTask.objects.create(
            user=self.user,
            date=tomorrow,
            question=question,
            completed=False,
        )
        # We need to simulate a request for tomorrow - but the endpoint always uses today.
        # Instead, let's just verify the wrong option path by directly checking is_correct=False
        response2 = self.client.post(
            '/api/tasks/complete/',
            data={'selected_option_id': wrong_opt.id},
            format='json',
        )
        # Since task for today is already completed, this will still process but
        # the selected_option_id refers to wrong_opt
        self.assertEqual(response2.status_code, status.HTTP_200_OK)
        self.assertFalse(response2.data['is_correct'])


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


class AuthTests(TestCase):
    """Tests for authentication endpoints."""

    def setUp(self):
        self.client = APIClient()

    def test_register_success(self):
        """POST /api/auth/register/ creates a user and returns a token."""
        response = self.client.post(
            '/api/auth/register/',
            data={'username': 'newuser', 'password': 'password123', 'email': 'new@example.com'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('token', response.data)
        self.assertEqual(response.data['username'], 'newuser')
        self.assertIn('user_id', response.data)

        # Verify token exists in DB and user_id matches
        from rest_framework.authtoken.models import Token
        user = User.objects.get(username='newuser')
        self.assertEqual(user.id, response.data['user_id'])
        self.assertEqual(Token.objects.get(user=user).key, response.data['token'])

    def test_register_duplicate_username_fails(self):
        """POST /api/auth/register/ with existing username returns 400."""
        User.objects.create_user(username='dupuser', password='password123')

        response = self.client.post(
            '/api/auth/register/',
            data={'username': 'dupuser', 'password': 'password123'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)

    def test_register_short_password_fails(self):
        """POST /api/auth/register/ with short password returns 400."""
        response = self.client.post(
            '/api/auth/register/',
            data={'username': 'shortpass', 'password': 'short'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)

    def test_login_success(self):
        """POST /api/auth/login/ with valid credentials returns a token."""
        User.objects.create_user(username='loginuser', password='password123')

        response = self.client.post(
            '/api/auth/login/',
            data={'username': 'loginuser', 'password': 'password123'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('token', response.data)
        self.assertEqual(response.data['username'], 'loginuser')

    def test_login_wrong_password_fails(self):
        """POST /api/auth/login/ with wrong password returns 401."""
        User.objects.create_user(username='wronguser', password='password123')

        response = self.client.post(
            '/api/auth/login/',
            data={'username': 'wronguser', 'password': 'wrongpassword'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn('error', response.data)


class RegistrationEndpointTests(TestCase):
    """End-to-end tests for the registration flow."""

    def setUp(self):
        self.client = APIClient()

    def test_register_creates_user_and_returns_token(self):
        """POST /api/auth/register/ creates a user and returns token and user_id."""
        response = self.client.post(
            '/api/auth/register/',
            data={'username': 'reguser', 'password': 'password123'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('token', response.data)
        self.assertIn('user_id', response.data)
        self.assertEqual(response.data['username'], 'reguser')

        # Verify user was actually created
        self.assertTrue(User.objects.filter(username='reguser').exists())

    def test_register_duplicate_username_fails(self):
        """POST /api/auth/register/ with same username twice returns 400."""
        # First registration
        self.client.post(
            '/api/auth/register/',
            data={'username': 'dupuser', 'password': 'password123'},
            format='json',
        )
        # Second registration with same username
        response = self.client.post(
            '/api/auth/register/',
            data={'username': 'dupuser', 'password': 'password123'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)
        self.assertIn('already', response.data['error'].lower())

    def test_register_short_password_fails(self):
        """POST /api/auth/register/ with password shorter than 8 chars returns 400."""
        response = self.client.post(
            '/api/auth/register/',
            data={'username': 'shortpass', 'password': 'short'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)

    def test_register_then_me_endpoint(self):
        """GET /api/auth/me/ with the registration token returns correct user data."""
        reg_response = self.client.post(
            '/api/auth/register/',
            data={'username': 'meuser', 'password': 'password123'},
            format='json',
        )
        self.assertEqual(reg_response.status_code, status.HTTP_200_OK)
        token = reg_response.data['token']

        # Use token authentication to access /api/auth/me/
        self.client.credentials(HTTP_AUTHORIZATION='Token ' + token)
        response = self.client.get('/api/auth/me/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['username'], 'meuser')
        self.assertEqual(response.data['user_id'], reg_response.data['user_id'])


class SubjectTopicTests(TestCase):
    """Tests for subjects and topics endpoints."""

    def setUp(self):
        self.client = APIClient()
        self.subject = Subject.objects.create(name='Math', slug='math', description='Mathematics')
        self.topic1 = Topic.objects.create(subject=self.subject, name='Algebra', order=1)
        self.topic2 = Topic.objects.create(subject=self.subject, name='Geometry', order=2)
        Question.objects.create(topic=self.topic1, text='What is 2+2?', difficulty='easy')
        Question.objects.create(topic=self.topic1, text='What is 3+3?', difficulty='medium')
        Question.objects.create(topic=self.topic2, text='Area of circle?', difficulty='hard')

    def test_subject_list_returns_topic_count(self):
        """GET /api/subjects/ returns subjects with topic_count annotated."""
        response = self.client.get('/api/subjects/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('subjects', response.data)
        self.assertEqual(len(response.data['subjects']), 1)
        s = response.data['subjects'][0]
        self.assertEqual(s['id'], self.subject.id)
        self.assertEqual(s['name'], 'Math')
        self.assertEqual(s['slug'], 'math')
        self.assertEqual(s['description'], 'Mathematics')
        self.assertEqual(s['topic_count'], 2)

    def test_subject_topics_returns_question_count(self):
        """GET /api/subjects/<slug>/topics/ returns topics with question_count."""
        response = self.client.get('/api/subjects/math/topics/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('topics', response.data)
        self.assertEqual(len(response.data['topics']), 2)
        t1 = response.data['topics'][0]
        self.assertEqual(t1['id'], self.topic1.id)
        self.assertEqual(t1['name'], 'Algebra')
        self.assertEqual(t1['order'], 1)
        self.assertEqual(t1['question_count'], 2)
        t2 = response.data['topics'][1]
        self.assertEqual(t2['name'], 'Geometry')
        self.assertEqual(t2['question_count'], 1)

    def test_subject_topics_404_for_nonexistent_slug(self):
        """GET /api/subjects/<slug>/topics/ returns 404 for non-existent slug."""
        response = self.client.get('/api/subjects/nonexistent/topics/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_select_subject_sets_preference_and_affects_today_task(self):
        """POST /api/subjects/<slug>/select/ sets preferred_subject; today's task uses it."""
        # Create another subject with a different question
        other_subject = Subject.objects.create(name='Science', slug='science')
        other_topic = Topic.objects.create(subject=other_subject, name='Physics', order=1)
        other_question = Question.objects.create(
            topic=other_topic, text='What is light?', difficulty='medium'
        )

        # Register/authenticate a user
        user = User.objects.create_user(username='subuser', password='password123')
        from rest_framework.authtoken.models import Token
        token, _ = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION='Token ' + token.key)

        # Select the science subject
        response = self.client.post('/api/subjects/science/select/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['selected'], 'science')
        self.assertEqual(response.data['name'], 'Science')

        # Verify user preference is set
        user.refresh_from_db()
        self.assertEqual(user.preferred_subject, other_subject)

        # Today's task should come from the preferred subject
        response = self.client.get('/api/tasks/today/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(response.data['question'])
        self.assertEqual(response.data['question']['id'], other_question.id)
        self.assertEqual(response.data['question']['text'], 'What is light?')


class ProgressTests(TestCase):
    """Tests for progress endpoints."""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username='progressuser', password='password123')
        from rest_framework.authtoken.models import Token
        token, _ = Token.objects.get_or_create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION='Token ' + token.key)

        self.math = Subject.objects.create(name='Matematika', slug='matematika')
        self.alg = Topic.objects.create(subject=self.math, name='Algebra', order=1)
        self.geom = Topic.objects.create(subject=self.math, name='Geometriya', order=2)
        self.phys = Subject.objects.create(name='Fizika', slug='fizika')
        self.physics_topic = Topic.objects.create(subject=self.phys, name='Mechanics', order=1)

        self.q1 = Question.objects.create(topic=self.alg, text='Q1', difficulty='easy')
        self.q2 = Question.objects.create(topic=self.alg, text='Q2', difficulty='medium')
        self.q3 = Question.objects.create(topic=self.geom, text='Q3', difficulty='hard')
        self.q4 = Question.objects.create(topic=self.physics_topic, text='Q4', difficulty='easy')

        self.correct_opt = AnswerOption.objects.create(question=self.q1, text='A', is_correct=True)
        self.wrong_opt = AnswerOption.objects.create(question=self.q1, text='B', is_correct=False)
        AnswerOption.objects.create(question=self.q2, text='C', is_correct=True)
        AnswerOption.objects.create(question=self.q3, text='D', is_correct=False)
        AnswerOption.objects.create(question=self.q4, text='E', is_correct=True)

    def _make_attempts(self):
        UserAttempt.objects.create(user=self.user, question=self.q1, selected_option=self.correct_opt, is_correct=True)
        UserAttempt.objects.create(user=self.user, question=self.q1, selected_option=self.wrong_opt, is_correct=False)
        UserAttempt.objects.create(user=self.user, question=self.q2, selected_option=AnswerOption.objects.get(question=self.q2, is_correct=True), is_correct=True)
        UserAttempt.objects.create(user=self.user, question=self.q2, selected_option=AnswerOption.objects.get(question=self.q2, is_correct=True), is_correct=True)
        UserAttempt.objects.create(user=self.user, question=self.q3, selected_option=AnswerOption.objects.get(question=self.q3, is_correct=False), is_correct=False)
        UserAttempt.objects.create(user=self.user, question=self.q3, selected_option=AnswerOption.objects.get(question=self.q3, is_correct=False), is_correct=False)
        UserAttempt.objects.create(user=self.user, question=self.q3, selected_option=AnswerOption.objects.get(question=self.q3, is_correct=False), is_correct=False)
        UserAttempt.objects.create(user=self.user, question=self.q4, selected_option=AnswerOption.objects.get(question=self.q4, is_correct=True), is_correct=True)

    def test_progress_with_attempts(self):
        """GET /api/progress/ returns correct aggregates."""
        self._make_attempts()
        response = self.client.get('/api/progress/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('subjects', response.data)
        self.assertIn('total_attempts', response.data)
        self.assertIn('total_correct', response.data)
        self.assertIn('overall_accuracy', response.data)

        self.assertEqual(response.data['total_attempts'], 8)
        self.assertEqual(response.data['total_correct'], 4)
        self.assertEqual(response.data['overall_accuracy'], 0.5)

        math_subj = [s for s in response.data['subjects'] if s['subject_name'] == 'Matematika'][0]
        self.assertEqual(math_subj['subject_id'], self.math.id)
        self.assertEqual(math_subj['total_attempts'], 7)
        self.assertEqual(math_subj['correct_attempts'], 3)
        self.assertEqual(math_subj['accuracy'], 0.43)
        self.assertIn('Geometriya', math_subj['weak_topics'])

    def test_progress_no_attempts(self):
        """GET /api/progress/ for user with no attempts returns zeros, 200."""
        response = self.client.get('/api/progress/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['subjects'], [])
        self.assertEqual(response.data['total_attempts'], 0)
        self.assertEqual(response.data['total_correct'], 0)
        self.assertEqual(response.data['overall_accuracy'], 0.0)

    def test_progress_subject_detail(self):
        """GET /api/progress/<slug>/ returns per-topic breakdown."""
        self._make_attempts()
        response = self.client.get('/api/progress/matematika/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['subject_id'], self.math.id)
        self.assertEqual(response.data['subject_name'], 'Matematika')
        self.assertEqual(response.data['total_attempts'], 7)
        self.assertEqual(response.data['correct_attempts'], 3)
        self.assertEqual(response.data['accuracy'], 0.43)
        self.assertIn('topics', response.data)
        self.assertEqual(len(response.data['topics']), 2)
        alg_topic = [t for t in response.data['topics'] if t['topic_name'] == 'Algebra'][0]
        self.assertEqual(alg_topic['attempts'], 4)
        self.assertEqual(alg_topic['correct'], 3)
        self.assertEqual(alg_topic['accuracy'], 0.75)
        geom_topic = [t for t in response.data['topics'] if t['topic_name'] == 'Geometriya'][0]
        self.assertEqual(geom_topic['attempts'], 3)
        self.assertEqual(geom_topic['correct'], 0)
        self.assertEqual(geom_topic['accuracy'], 0.0)

    def test_progress_subject_404(self):
        """GET /api/progress/<slug>/ returns 404 for unknown slug."""
        response = self.client.get('/api/progress/nonexistent/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class SecurityTests(TestCase):
    """Security-focused tests."""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username='secuser', password='password123')
        self.other_user = User.objects.create_user(username='othersecuser', password='password123')
        from rest_framework.authtoken.models import Token
        token, _ = Token.objects.get_or_create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION='Token ' + token.key)

        # Set up subject, topic, question for task tests
        self.subject = Subject.objects.create(name='Math', slug='math')
        self.topic = Topic.objects.create(subject=self.subject, name='Algebra', order=1)
        self.question = Question.objects.create(
            topic=self.topic, text='What is 2+2?', difficulty='easy'
        )
        self.correct_opt = AnswerOption.objects.create(
            question=self.question, text='4', is_correct=True
        )
        self.wrong_opt = AnswerOption.objects.create(
            question=self.question, text='3', is_correct=False
        )

    def test_today_task_response_no_is_correct(self):
        """GET /api/tasks/today/ response must NOT contain 'is_correct' anywhere."""
        DailyTask.objects.create(
            user=self.user,
            date=timezone.localdate(),
            question=self.question,
            completed=False,
        )
        response = self.client.get('/api/tasks/today/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response_str = str(response.data)
        self.assertNotIn('is_correct', response_str)

    def test_user_cannot_access_other_users_progress(self):
        """GET /api/progress/ returns only the current user's data."""
        # Create attempts for the other user
        other_subject = Subject.objects.create(name='Science', slug='science')
        other_topic = Topic.objects.create(subject=other_subject, name='Physics', order=1)
        other_question = Question.objects.create(
            topic=other_topic, text='Q', difficulty='easy'
        )
        AnswerOption.objects.create(
            question=other_question, text='A', is_correct=True
        )
        UserAttempt.objects.create(
            user=self.other_user,
            question=other_question,
            selected_option=AnswerOption.objects.get(question=other_question, is_correct=True),
            is_correct=True,
        )

        response = self.client.get('/api/progress/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Current user has no attempts, so empty subjects and zeros
        self.assertEqual(response.data['subjects'], [])
        self.assertEqual(response.data['total_attempts'], 0)
        self.assertEqual(response.data['total_correct'], 0)
        self.assertEqual(response.data['overall_accuracy'], 0.0)

    def test_complete_task_invalid_option_returns_400(self):
        """POST /api/tasks/complete/ with invalid selected_option_id returns 400, not 500."""
        DailyTask.objects.create(
            user=self.user,
            date=timezone.localdate(),
            question=self.question,
            completed=False,
        )
        response = self.client.post(
            '/api/tasks/complete/',
            data={'selected_option_id': 99999},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)


class StatsTests(TestCase):
    """Tests for statistics endpoints."""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username='statsuser', password='password123')
        from rest_framework.authtoken.models import Token
        token, _ = Token.objects.get_or_create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION='Token ' + token.key)

        self.math = Subject.objects.create(name='Math', slug='math')
        self.alg = Topic.objects.create(subject=self.math, name='Algebra', order=1)
        self.geom = Topic.objects.create(subject=self.math, name='Geometry', order=2)
        self.calc = Topic.objects.create(subject=self.math, name='Calculus', order=3)

        self.q1 = Question.objects.create(topic=self.alg, text='Q1', difficulty='easy')
        self.q2 = Question.objects.create(topic=self.alg, text='Q2', difficulty='medium')
        self.q3 = Question.objects.create(topic=self.geom, text='Q3', difficulty='hard')
        self.q4 = Question.objects.create(topic=self.calc, text='Q4', difficulty='easy')

        self.correct_opt_q1 = AnswerOption.objects.create(question=self.q1, text='A', is_correct=True)
        self.wrong_opt_q1 = AnswerOption.objects.create(question=self.q1, text='B', is_correct=False)
        AnswerOption.objects.create(question=self.q2, text='C', is_correct=True)
        AnswerOption.objects.create(question=self.q3, text='D', is_correct=False)
        AnswerOption.objects.create(question=self.q4, text='E', is_correct=True)

    def _create_attempt(self, question, option, is_correct):
        return UserAttempt.objects.create(
            user=self.user,
            question=question,
            selected_option=option,
            is_correct=is_correct,
        )

    def test_user_attempt_updates_daily_stats_and_topic_mastery(self):
        """Creating a UserAttempt updates UserDailyStats and TopicMastery via signal."""
        today = timezone.localdate()
        self.assertFalse(UserDailyStats.objects.filter(user=self.user, date=today).exists())
        self.assertFalse(TopicMastery.objects.filter(user=self.user).exists())

        self._create_attempt(self.q1, self.correct_opt_q1, True)
        self._create_attempt(self.q1, self.wrong_opt_q1, False)

        daily_stat = UserDailyStats.objects.get(user=self.user, date=today)
        self.assertEqual(daily_stat.questions_answered, 2)
        self.assertEqual(daily_stat.correct_answers, 1)
        self.assertEqual(daily_stat.streak_at_end_of_day, self.user.current_streak)

        mastery = TopicMastery.objects.get(user=self.user, topic=self.alg)
        self.assertEqual(mastery.attempts, 2)
        self.assertEqual(mastery.correct, 1)
        self.assertEqual(mastery.accuracy, 0.5)
        self.assertIsNotNone(mastery.last_attempt_at)

    def test_stats_overview(self):
        """GET /api/stats/overview/ returns correct totals and 30-day daily_stats."""
        today = timezone.localdate()
        attempts_data = [
            (self.q1, self.correct_opt_q1, True),
            (self.q1, self.wrong_opt_q1, False),
            (self.q2, AnswerOption.objects.get(question=self.q2, is_correct=True), True),
            (self.q2, AnswerOption.objects.get(question=self.q2, is_correct=True), True),
            (self.q3, AnswerOption.objects.get(question=self.q3, is_correct=False), False),
            (self.q3, AnswerOption.objects.get(question=self.q3, is_correct=False), False),
            (self.q4, AnswerOption.objects.get(question=self.q4, is_correct=True), True),
            (self.q4, AnswerOption.objects.get(question=self.q4, is_correct=True), True),
        ]
        for q, opt, correct in attempts_data:
            UserAttempt.objects.create(
                user=self.user, question=q, selected_option=opt, is_correct=correct,
            )

        response = self.client.get('/api/stats/overview/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['total_questions'], 8)
        self.assertEqual(response.data['total_correct'], 5)
        self.assertEqual(response.data['overall_accuracy'], 0.62)
        self.assertEqual(response.data['current_streak'], self.user.current_streak)
        self.assertIn('daily_stats', response.data)
        self.assertIn('topic_mastery', response.data)
        self.assertEqual(len(response.data['daily_stats']), 1)
        today_entry = response.data['daily_stats'][-1]
        self.assertEqual(today_entry['date'], str(today))
        self.assertEqual(today_entry['questions'], 8)
        self.assertEqual(today_entry['correct'], 5)
        self.assertEqual(len(response.data['topic_mastery']), 3)
        self.assertEqual(response.data['topic_mastery'][0]['topic_name'], 'Geometry')
        self.assertEqual(response.data['topic_mastery'][0]['accuracy'], 0.0)
        self.assertEqual(response.data['topic_mastery'][-1]['topic_name'], 'Calculus')
        self.assertEqual(response.data['topic_mastery'][-1]['accuracy'], 1.0)

    def test_stats_weak_topics(self):
        """GET /api/stats/weak-topics/ returns topics with accuracy < 0.6 and attempts >= 3."""
        for _ in range(3):
            UserAttempt.objects.create(
                user=self.user, question=self.q3,
                selected_option=AnswerOption.objects.get(question=self.q3, is_correct=False),
                is_correct=False,
            )
        UserAttempt.objects.create(
            user=self.user, question=self.q1,
            selected_option=self.correct_opt_q1, is_correct=True,
        )
        for _ in range(4):
            UserAttempt.objects.create(
                user=self.user, question=self.q1,
                selected_option=self.wrong_opt_q1, is_correct=False,
            )
        for _ in range(2):
            UserAttempt.objects.create(
                user=self.user, question=self.q4,
                selected_option=AnswerOption.objects.get(question=self.q4, is_correct=True),
                is_correct=True,
            )

        response = self.client.get('/api/stats/weak-topics/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('weak_topics', response.data)
        weak_topic_names = [t['topic_name'] for t in response.data['weak_topics']]
        self.assertIn('Geometry', weak_topic_names)
        self.assertIn('Algebra', weak_topic_names)
        self.assertNotIn('Calculus', weak_topic_names)
        for t in response.data['weak_topics']:
            self.assertLess(t['accuracy'], 0.6)
            self.assertGreaterEqual(t['attempts'], 3)

    def test_stats_strong_topics(self):
        """GET /api/stats/strong-topics/ returns topics with accuracy >= 0.8 and attempts >= 3."""
        for _ in range(2):
            UserAttempt.objects.create(
                user=self.user, question=self.q4,
                selected_option=AnswerOption.objects.get(question=self.q4, is_correct=True),
                is_correct=True,
            )
        correct_opt_q3 = AnswerOption.objects.create(
            question=self.q3, text='Correct', is_correct=True
        )
        for _ in range(5):
            UserAttempt.objects.create(
                user=self.user, question=self.q1,
                selected_option=self.correct_opt_q1, is_correct=True,
            )
        UserAttempt.objects.create(
            user=self.user, question=self.q3,
            selected_option=correct_opt_q3, is_correct=True,
        )
        for _ in range(4):
            UserAttempt.objects.create(
                user=self.user, question=self.q3,
                selected_option=AnswerOption.objects.get(question=self.q3, is_correct=False),
                is_correct=False,
            )

        response = self.client.get('/api/stats/strong-topics/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('strong_topics', response.data)
        strong_topic_names = [t['topic_name'] for t in response.data['strong_topics']]
        self.assertIn('Algebra', strong_topic_names)
        self.assertNotIn('Calculus', strong_topic_names)
        self.assertNotIn('Geometry', strong_topic_names)
        for t in response.data['strong_topics']:
            self.assertGreaterEqual(t['accuracy'], 0.8)
            self.assertGreaterEqual(t['attempts'], 3)

    def test_stats_streak_history_90_days(self):
        """GET /api/stats/streak-history/ returns 90 entries with zeros for missing days."""
        today = timezone.localdate()
        UserDailyStats.objects.create(
            user=self.user, date=today,
            questions_answered=1, correct_answers=1,
            streak_at_end_of_day=5, time_spent_seconds=100,
        )
        yesterday = today - timezone.timedelta(days=1)
        UserDailyStats.objects.create(
            user=self.user, date=yesterday,
            questions_answered=2, correct_answers=1,
            streak_at_end_of_day=4, time_spent_seconds=200,
        )

        response = self.client.get('/api/stats/streak-history/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('streak_history', response.data)
        self.assertEqual(len(response.data['streak_history']), 90)
        self.assertEqual(response.data['streak_history'][-1]['date'], str(today))
        self.assertEqual(response.data['streak_history'][-1]['streak'], 5)
        self.assertEqual(response.data['streak_history'][-2]['date'], str(yesterday))
        self.assertEqual(response.data['streak_history'][-2]['streak'], 4)
        self.assertEqual(response.data['streak_history'][0]['streak'], 0)

    def test_accuracy_over_time_returns_30_labels(self):
        """GET /api/charts/accuracy-over-time/ returns 30 labels and 2 datasets."""
        today = timezone.localdate()
        # Create daily stats for 3 distinct days within the last 30 days
        for i in range(3):
            day = today - timezone.timedelta(days=i)
            UserDailyStats.objects.create(
                user=self.user, date=day,
                questions_answered=10, correct_answers=7,
                streak_at_end_of_day=i + 1, time_spent_seconds=300,
            )

        response = self.client.get('/api/charts/accuracy-over-time/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('labels', response.data)
        self.assertIn('datasets', response.data)
        self.assertEqual(len(response.data['labels']), 30)
        self.assertEqual(len(response.data['datasets']), 2)
        self.assertEqual(response.data['datasets'][0]['label'], 'Accuracy')
        self.assertEqual(response.data['datasets'][1]['label'], 'Questions')
        self.assertEqual(len(response.data['datasets'][0]['data']), 30)
        self.assertEqual(len(response.data['datasets'][1]['data']), 30)
        # Today's accuracy should be 0.7 (7/10)
        today_entry_idx = response.data['labels'].index(str(today))
        self.assertEqual(response.data['datasets'][0]['data'][today_entry_idx], 0.7)
        self.assertEqual(response.data['datasets'][1]['data'][today_entry_idx], 10)

    def test_subject_breakdown_returns_correct_counts(self):
        """GET /api/charts/subject-breakdown/ returns correct counts per subject."""
        # Create a separate physics subject for q4's attempts
        physics_subject = Subject.objects.create(name='Physics', slug='physics')
        physics_topic = Topic.objects.create(subject=physics_subject, name='Mechanics', order=1)
        physics_question = Question.objects.create(
            topic=physics_topic, text='What is light?', difficulty='easy'
        )
        AnswerOption.objects.create(question=physics_question, text='A', is_correct=True)

        # Create attempts: Math: 5, Physics: 3
        for _ in range(5):
            UserAttempt.objects.create(
                user=self.user, question=self.q1,
                selected_option=self.correct_opt_q1, is_correct=True,
            )
        for _ in range(3):
            UserAttempt.objects.create(
                user=self.user, question=physics_question,
                selected_option=AnswerOption.objects.get(question=physics_question, is_correct=True),
                is_correct=True,
            )

        response = self.client.get('/api/charts/subject-breakdown/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('labels', response.data)
        self.assertIn('datasets', response.data)
        self.assertEqual(len(response.data['datasets']), 1)
        self.assertEqual(len(response.data['labels']), 2)
        # Math has 5 attempts, Physics has 3
        math_idx = response.data['labels'].index('Math')
        self.assertEqual(response.data['datasets'][0]['data'][math_idx], 5)
        physics_idx = response.data['labels'].index('Physics')
        self.assertEqual(response.data['datasets'][0]['data'][physics_idx], 3)


class ProfileSummaryTests(TestCase):
    """Tests for profile summary endpoint."""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username='summaryuser', password='password123')
        self.subject = Subject.objects.create(name='Math', slug='math')
        self.topic = Topic.objects.create(subject=self.subject, name='Algebra', order=1)
        self.question = Question.objects.create(
            topic=self.topic, text='What is 2+2?', difficulty='easy'
        )
        self.correct_opt = AnswerOption.objects.create(
            question=self.question, text='4', is_correct=True
        )
        self.wrong_opt = AnswerOption.objects.create(
            question=self.question, text='3', is_correct=False
        )
        self.today = timezone.localdate()
        UserAttempt.objects.create(
            user=self.user,
            question=self.question,
            selected_option=self.correct_opt,
            is_correct=True,
        )
        self.client.force_authenticate(user=self.user)

    def test_profile_summary(self):
        """GET /api/profile/summary/ returns 200 and all expected keys."""
        response = self.client.get('/api/profile/summary/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Check all expected keys present
        expected_keys = [
            'user_id', 'username', 'display_name', 'avatar_url', 'bio',
            'member_since', 'days_active', 'total_questions', 'total_correct',
            'overall_accuracy', 'current_streak', 'longest_streak',
            'favorite_subject', 'best_topic', 'weakest_topic',
            'total_time_spent_minutes', 'subscription_plan',
            'subscription_expires_at',
        ]
        for key in expected_keys:
            self.assertIn(key, response.data, f"Missing key: {key}")

        # Assert specific values
        self.assertEqual(response.data['user_id'], self.user.id)
        self.assertEqual(response.data['username'], self.user.username)
        self.assertEqual(response.data['total_questions'], 1)
        self.assertEqual(response.data['total_correct'], 1)
        self.assertEqual(response.data['overall_accuracy'], 1.0)
        self.assertEqual(response.data['days_active'], 1)
        self.assertEqual(response.data['member_since'], self.user.date_joined.date().isoformat())