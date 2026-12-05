"""Replace the old hand block, preserving its input energy and other groups."""
import numpy as np
import features


def design(d, gauge, training):
    if training.shape != (len(d["md"]),):
        raise ValueError("Missing fixed train-fold membership")
    base, weight = d["X"][gauge], d["S_input_weight"][gauge]
    # Active S is base73 + physical-hand42 + sequence48. No target is read.
    if base.shape[1] != 163 or not np.isclose(np.sum(weight[73:115] ** 2), features.STRENGTH ** 2):
        raise ValueError("Frozen S hand-block layout/energy changed")
    extra = [features.group(d["hand"], gauge, name) for name in features.GROUPS]
    new_weight = [np.full(x.shape[1], features.STRENGTH / np.sqrt(3 * x.shape[1])) for x in extra]
    return np.column_stack((base[:, :73], *extra, base[:, 115:])), np.concatenate((weight[:73], *new_weight, weight[115:]))
