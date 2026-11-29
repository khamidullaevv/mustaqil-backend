from django.contrib import admin

from app.exams.models import ExamSession, ExamQuestion
from app.content.models import Problem, Topic, ChoiceOption, ProblemSolution, Hint, MatchingPair
from app.accounts.models import StudentProfile, School, Streak


admin.site.register([
	ExamSession,
	ExamQuestion,
	Problem,
	Topic,
	ChoiceOption,
	ProblemSolution,
	Hint,
	MatchingPair,
	StudentProfile,
	School,
	Streak,
])


