from django.db import models
from .accounts.models import *
from .content.models import *
from .exams.models import *
from .mistakes.models import *

class Language(models.TextChoices):
    ENGLISH = "en", "English"
    UZBEK = "uz", "Uzbek"
    RUSSIAN = "ru", "Russian"