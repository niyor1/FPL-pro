"""Generate scenarios while rotating positions independently at each deadline."""

from contextlib import contextmanager
from contextvars import ContextVar
from random import Random

from src.core import CFG, digest, require
from src.generation import frozen_scenarios
from src.generation.frozen_scenarios import cached, card, sample, scenario
from src.ingest.run import history

__all__ = ["cached", "card", "cases", "sample", "scenario"]


# The locked tradeoff module imports cases directly. Scope historical replay
# to the current caller so normal generation always uses the new rotation.
_frozen = ContextVar("frozen_sampling", default=False)


@contextmanager
def frozen_sampling():
    token = _frozen.set(True)
    try:
        yield
    finally:
        _frozen.reset(token)


def cases(season, weeks, count, seed=CFG["seed"]):
    require(0 < count and weeks, "Need positive count and weeks")
    # The registered GW20–23 experiment generates one week at a time.
    if len(weeks) == 1 or _frozen.get():
        yield from frozen_scenarios.cases(season, weeks, count, seed)
        return
    paths = history(season)
    require(
        set(weeks) <= paths.keys(),
        "Missing snapshots. Run python -m src.ingest.run archive",
    )
    made = set()
    for n in range(count * 10):
        cycle, slot = divmod(n, len(weeks))
        rng = Random(f"{seed}-{weeks}-{n}")
        s, players, forecasts = cached(paths[weeks[slot]])
        # Shift the starting position on each pass through the weeks.
        squad, out = sample(players, rng, (cycle + slot) % 4 + 1)
        h = rng.choice(list(forecasts))
        case = scenario(s, players, squad, out, forecasts[h], h, rng)
        if not case:
            continue
        key = digest([case["snapshot"], out, h, case["cards"]])
        if key in made:
            continue
        made.add(key)
        yield case
        if len(made) == count:
            return
    raise ValueError("Insufficient unique examples")
