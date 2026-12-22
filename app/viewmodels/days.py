"""Days, and spans of them, as a page says them."""


def full_day(day):
    return f'{day:%B} {day.day}, {day.year}'


def day_span(first, last, year=True):
    """"Dec 21 – 27, 2026", saying no month or year twice."""
    if first.year != last.year:
        return f'{first:%b} {first.day}, {first.year} – {last:%b} {last.day}, {last.year}'
    text = f'{first:%b} {first.day}'
    if last != first:
        text += f' – {last.day}' if last.month == first.month else f' – {last:%b} {last.day}'
    return f'{text}, {last.year}' if year else text


__all__ = ['day_span', 'full_day']
