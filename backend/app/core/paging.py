"""A list is shown a page at a time: its query reads one row more than that, to tell if there's more."""
from collections.abc import Sequence

PAGE_SIZE = 50
ROWS_TO_READ = PAGE_SIZE + 1


def first_page(rows: Sequence) -> tuple[Sequence, bool]:
    """The page to show of the rows read, and whether there are more behind it."""
    return rows[:PAGE_SIZE], len(rows) > PAGE_SIZE
