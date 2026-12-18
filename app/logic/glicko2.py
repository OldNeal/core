"""Glicko-2 updates, with one answer treated as a rating period."""

from dataclasses import dataclass
from math import exp, log, pi, sqrt

SCALE = 173.7178
TAU = 0.5


@dataclass(frozen=True)
class Rating:
    value: float = 1000.0
    deviation: float = 350.0
    volatility: float = 0.06


def update_rating(player: Rating, opponents: list[tuple[Rating, float]]) -> Rating:
    """Apply one period using the opponents' ratings before that period."""
    mu = (player.value - 1500) / SCALE
    phi = player.deviation / SCALE
    if not opponents:
        return Rating(player.value, min(350.0, SCALE * sqrt(phi * phi + player.volatility ** 2)), player.volatility)
    terms = []
    for opponent, score in opponents:
        opponent_mu = (opponent.value - 1500) / SCALE
        opponent_phi = opponent.deviation / SCALE
        g = 1 / sqrt(1 + 3 * opponent_phi ** 2 / pi ** 2)
        exponent = max(-700, min(700, -g * (mu - opponent_mu)))
        expected = 1 / (1 + exp(exponent))
        terms.append((g, expected, score))
    variance = 1 / max(1e-12, sum(g * g * e * (1 - e) for g, e, _ in terms))
    improvement = variance * sum(g * (score - e) for g, e, score in terms)
    a = log(player.volatility ** 2)

    def f(x):
        ex = exp(x)
        return ex * (improvement ** 2 - phi ** 2 - variance - ex) / (2 * (phi ** 2 + variance + ex) ** 2) - (x - a) / TAU ** 2

    left = a
    if improvement ** 2 > phi ** 2 + variance:
        right = log(improvement ** 2 - phi ** 2 - variance)
    else:
        k = 1
        while f(a - k * TAU) < 0:
            k += 1
        right = a - k * TAU
    fl, fr = f(left), f(right)
    while abs(right - left) > 1e-6:
        middle = left + (left - right) * fl / (fr - fl)
        fm = f(middle)
        if fm * fr <= 0:
            left, fl = right, fr
        else:
            fl /= 2
        right, fr = middle, fm
    volatility = exp(left / 2)
    phi_star = sqrt(phi ** 2 + volatility ** 2)
    new_phi = 1 / sqrt(1 / phi_star ** 2 + 1 / variance)
    new_mu = mu + new_phi ** 2 * sum(g * (score - e) for g, e, score in terms)
    return Rating(1500 + SCALE * new_mu, min(350.0, SCALE * new_phi), volatility)
