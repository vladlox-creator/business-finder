"""Guess how long a search still takes.

I measured eight cities with version 1.3. Both steps, looking for websites and checking them, need
about half a minute and then 0.7 to 0.8 seconds for every one. Many run at the same time, and a few
slow websites are always the last.
"""

START = 30  # seconds
EACH = 0.75
LAST_ONES = 25  # the slow websites at the end


def estimate(count: int) -> float:
    """Return the seconds for one step with so many websites."""
    return START + EACH * count if count else 0


def seconds_left(done: int, total: int, elapsed: float) -> float:
    """Return the seconds that this step still needs.

    At the beginning only the guess counts, and then more and more how fast it really is.
    """
    if not total or done >= total:
        return 0
    share = done / total
    expected = (estimate(total) - LAST_ONES) * share
    pace = elapsed / expected if expected else 1
    return (estimate(total) - expected) * (1 - share + share * pace)


def in_words(seconds: float) -> str:
    """85 becomes 1 min 25 s, and 600 becomes 10 min."""
    seconds = round(seconds)
    if seconds < 60:
        return f"{seconds} s"
    if seconds < 300:
        return f"{seconds // 60} min {seconds % 60} s".removesuffix(" 0 s")
    if seconds < 3600:
        return f"{round(seconds / 60)} min"
    return f"{seconds // 3600} h {seconds % 3600 // 60} min"


def about(seconds: float) -> str:
    """Nobody knows it to the second, so this is rounded up to a minute."""
    minutes = int(-(-seconds // 60))
    if minutes <= 1:
        return "Less than a minute left"
    return f"About {in_words(minutes * 60) if minutes < 60 else in_words(seconds)} left"
