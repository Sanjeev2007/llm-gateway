"""Counts tries in memory, so that a flood of them costs the database nothing. A restart forgets them all."""
from collections import OrderedDict, deque
from collections.abc import Callable, Hashable
import math
import time

# More than this many are never kept: whoever tried longest ago is forgotten first.
MOST_NAMES = 10_000


class TriesCount:
    """Lets each name, such as a username or an address, try `limit` times within `seconds`.

    After that it has to wait until fewer are left in the last `seconds`, or, with `wait_from_last`, until `seconds`
    after its last try. The clock is one that never jumps, whatever happens to the time of day.
    """

    def __init__(
        self,
        limit: int,
        seconds: float,
        *,
        wait_from_last: bool = False,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._limit = limit
        self._seconds = seconds
        self._wait_from_last = wait_from_last
        self._clock = clock
        # When each name's newest tries were. The name that tried last is at the end.
        self._tries: OrderedDict[Hashable, deque[float]] = OrderedDict()

    def seconds_left(self, name: Hashable) -> int:
        """How long this name still has to wait. 0: it may try."""
        tries = self._tries.get(name, ())
        if len(tries) < self._limit:
            return 0
        waits_from = tries[-1] if self._wait_from_last else tries[0]
        return max(0, math.ceil(waits_from + self._seconds - self._clock()))

    def add(self, name: Hashable) -> None:
        now = self._clock()
        too_old = now - self._seconds
        tries = self._tries.setdefault(name, deque(maxlen=self._limit))
        while tries and tries[0] <= too_old:
            tries.popleft()
        tries.append(now)
        self._tries.move_to_end(name)
        while len(self._tries) > MOST_NAMES or next(iter(self._tries.values()))[-1] <= too_old:
            self._tries.popitem(last=False)

    def count_or_wait(self, *names: Hashable) -> int:
        """Count a try for each of these names. If one of them has to wait, nothing is counted: gives the seconds."""
        seconds = max(self.seconds_left(name) for name in names)
        if seconds == 0:
            for name in names:
                self.add(name)
        return seconds

    def take_back(self, name: Hashable) -> None:
        """Its last try doesn't count after all."""
        tries = self._tries.get(name)
        if tries:
            tries.pop()
        if not tries:
            self.clear(name)

    def clear(self, name: Hashable) -> None:
        self._tries.pop(name, None)
