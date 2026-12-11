from datetime import date, timedelta


def update_streak(user):
    """Update the user's streak based on their last activity date.

    Rules:
      - if last_activity_date == today: do nothing
      - if last_activity_date == yesterday: current_streak += 1
      - if earlier than yesterday or null: current_streak = 1
    After updating, set last_activity_date = today.
    Returns the new current_streak value.
    """
    today = date.today()
    last = user.last_activity_date

    if last == today:
        pass  # do nothing
    elif last == today - timedelta(days=1):
        user.current_streak += 1
    else:
        # earlier than yesterday or null
        user.current_streak = 1

    user.last_activity_date = today
    user.save(update_fields=['current_streak', 'last_activity_date'])
    return user.current_streak