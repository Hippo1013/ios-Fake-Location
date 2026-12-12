"""Distance-indexed random samples and cubic curves for the track runner."""

import math
import random
from dataclasses import dataclass
from itertools import pairwise
from statistics import NormalDist


def gaussian_vector(rng: random.Random, stddev: float, limit: float, dimensions: int):
    """Draw the large-scale offset inside an interval (pace) or disk (shift)."""
    while True:
        vector = tuple(rng.gauss(0, stddev) for _ in range(dimensions))
        if math.hypot(*vector) <= limit:
            return vector


def random_anchors(length: float, interval: float, rng: random.Random) -> list[float]:
    """Vary spacing by up to 35%, leaving room for a full final interval."""
    low, high = 0.65 * interval, 1.35 * interval
    anchors = [0.0]
    while (remaining := length - anchors[-1]) > high:
        step = rng.uniform(low, min(high, remaining - low))
        anchors.append(anchors[-1] + step)
    return [*anchors, length]


@dataclass(frozen=True)
class DistanceNoise:
    """A bounded local fluctuation with one characteristic distance in metres."""

    interval: float
    stddev: float
    limit: float

    def sample(self, length: float, rng: random.Random):
        anchors = random_anchors(length, self.interval, rng)
        widths = [b - a for a, b in pairwise(anchors)]
        # A stationary Gaussian process with correlation exp(-distance / interval).
        # Map quantiles to a truncated normal without rejecting a correlated draw.
        normal = NormalDist()
        mass = math.erf(self.limit / (math.sqrt(2) * self.stddev))
        z = rng.gauss(0, 1)
        interior = []
        for width in widths[:-1]:
            rho = math.exp(-width / self.interval)
            z = rho * z + math.sqrt(1 - rho * rho) * rng.gauss(0, 1)
            q = 0.5 + mass * (normal.cdf(z) - 0.5)
            interior.append(self.stddev * normal.inv_cdf(q))
        return anchors, widths, interior


@dataclass(frozen=True, slots=True)
class Cubic:
    """Hermite segment on [0, 1]. Multiply the integral by segment width."""

    a: float
    b: float
    c: float
    d: float

    @classmethod
    def between(cls, start, end, left=0.0, right=0.0):
        delta = end - start
        return cls(start, left, 3 * delta - 2 * left - right, left + right - 2 * delta)

    def value(self, u):
        return self.a + u * (self.b + u * (self.c + u * self.d))

    def derivative(self, u):
        return self.b + u * (2 * self.c + u * 3 * self.d)

    def integral(self, u):
        return u * (self.a + u * (self.b / 2 + u * (self.c / 3 + u * self.d / 4)))


def bounded_segments(widths, values):
    """Join samples with continuous slopes and no overshoot, flat at both ends."""
    slopes = [(b - a) / h for h, (a, b) in zip(widths, pairwise(values), strict=True)]
    # The harmonic mean is at most twice either secant in magnitude.
    tangents = [0.0]
    for left, right in pairwise(slopes):
        tangents.append(2 * left * right / (left + right) if left * right > 0 else 0.0)
    tangents.append(0.0)
    return [
        Cubic.between(values[i], values[i + 1], h * tangents[i], h * tangents[i + 1])
        for i, h in enumerate(widths)
    ]
