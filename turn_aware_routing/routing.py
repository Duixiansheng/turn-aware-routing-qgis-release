"""Shortest paths on directed road networks with pairwise turn rules."""

from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count
from math import isfinite
from typing import Hashable, Iterable, Mapping


@dataclass(frozen=True)
class Road:
    id: Hashable
    start: Hashable
    end: Hashable
    cost: float


@dataclass(frozen=True)
class Route:
    road_ids: tuple[Hashable, ...]
    cost: float


class RoadNetwork:
    """Validate a network once and solve routes for any of its vertices.

    Road IDs identify directed segments. Turn rules pair incoming and
    outgoing IDs. None prohibits a turn. Unlisted turns carry zero penalty.
    Costs must be finite, nonnegative, and expressed in the same unit.
    """

    def __init__(
        self,
        roads: Iterable[Road],
        turns: Mapping[tuple[Hashable, Hashable], float | None],
    ):
        self._by_id: dict[Hashable, Road] = {}
        self._outgoing: dict[Hashable, list[Road]] = {}
        for road in roads:
            if road.id in self._by_id:
                raise ValueError(f"Duplicate directed road ID: {road.id!r}")
            if not isfinite(road.cost) or road.cost < 0:
                raise ValueError(f"Invalid cost for road {road.id!r}")
            self._by_id[road.id] = road
            self._outgoing.setdefault(road.start, []).append(road)
            self._outgoing.setdefault(road.end, [])

        self._turns = dict(turns)
        for (incoming, outgoing), penalty in self._turns.items():
            before = self._by_id.get(incoming)
            after = self._by_id.get(outgoing)
            if before is None or after is None or before.end != after.start:
                raise ValueError(f"Turn must join adjacent directed roads: {incoming!r}, {outgoing!r}")
            if penalty is not None and (not isfinite(penalty) or penalty < 0):
                raise ValueError(f"Invalid turn penalty: {incoming!r}, {outgoing!r}")

    def shortest_path(self, start: Hashable, end: Hashable) -> Route | None:
        """Return an optimal path, or None if the destination is unreachable."""
        if start not in self._outgoing or end not in self._outgoing:
            raise ValueError("Origin and destination must be vertices in the road network")
        if start == end:
            return Route((), 0.0)

        origin = object()
        best = {origin: 0.0}
        parent = {}
        tie_breaker = count()
        queue = [(0.0, next(tie_breaker), origin)]
        while queue:
            cost, _, current = heappop(queue)
            if cost != best[current]:
                continue
            vertex = start if current is origin else self._by_id[current].end
            if vertex == end:
                ids = []
                while current is not origin:
                    ids.append(current)
                    current = parent[current]
                return Route(tuple(reversed(ids)), cost)
            for road in self._outgoing[vertex]:
                penalty = 0.0 if current is origin else self._turns.get((current, road.id), 0.0)
                if penalty is None:
                    continue
                candidate = cost + road.cost + penalty
                if not isfinite(candidate):
                    raise OverflowError("Route cost exceeds the supported numeric range")
                if road.id not in best or candidate < best[road.id]:
                    best[road.id] = candidate
                    parent[road.id] = current
                    heappush(queue, (candidate, next(tie_breaker), road.id))
        return None
