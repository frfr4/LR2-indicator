"""Neutral within-chart motion views; no labels, TOTAL, LN or chart identities."""
import numpy as np

GROUPS = ("RETURN_GRIP", "HAND_SKEW", "PERSIST_RECOVERY")
CHANNELS = dict(RETURN_GRIP=(1, 2, 3, 4, 5), HAND_SKEW=(6, 7, 8, 9))
STRENGTH = .55  # Active fit_s.MODEL.scale hand-group input energy, fixed before fitting.


def summarize(values):
    # n × layout × device × temporal coordinate × action.
    # Device conditions stay separate; six layouts are repeated measurements.
    return np.concatenate((values.mean(axis=1).reshape(len(values), -1),
                           values.std(axis=1).reshape(len(values), -1)), axis=1)


def group(hand, gauge, name):
    if hand.ndim != 5 or hand.shape[1:] != (6, 2, 6, 10) or not np.isfinite(hand).all() or (hand < 0).any():
        raise ValueError("Invalid neutral six-layout/two-device observations")
    if name in CHANNELS:
        moments = (1, 5, 4) if gauge == 0 else (1, 0, 2)
        value = np.take(np.take(hand, moments, axis=3), CHANNELS[name], axis=4)
        return summarize(np.log1p(value))
    if name == "PERSIST_RECOVERY":
        moments = (4, 5) if gauge == 0 else (0, 2)
        # Log contrasts preserve an unbounded positive magnitude on each side.
        # They describe phase/persistence, not a score limit or output ordering.
        value = np.log1p(np.take(hand, moments, axis=3)[..., 1:])
        value -= np.log1p(hand[:, :, :, 1:2, 1:])
        return summarize(value)
    raise ValueError(name)


def design(d, gauge, name):
    z, weight = d["X"][gauge], d["S_input_weight"][gauge]
    if name in ("S", "FP_CONTROL"):
        return z, weight
    chosen = GROUPS if name == "MOTION_ALL" else (name,)
    extras = [group(d["hand"], gauge, item) for item in chosen]
    weights = [np.full(x.shape[1], STRENGTH / np.sqrt(len(chosen) * x.shape[1])) for x in extras]
    return np.column_stack((z, *extras)), np.concatenate((weight, *weights))
