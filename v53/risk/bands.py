"""Track positive specialist labels and scale residuals by public skill for the 1,000-player cohort."""
import gzip

import numpy as np

from audit import Data
from cohort import AXES, PRIMARY, keyed
from input_tables import HERE, R, write_rows


def run():
    data = Data()
    cohort = data.c
    catalogs = []
    for path in (HERE.parent / "research/results/charts-v53.tsv.gz", R / "charts-v53.tsv.gz"):
        with gzip.open(path, "rt", encoding="utf8") as stream:
            rows = keyed(stream.read().splitlines())
        catalogs.append(np.array([rows[key][:8] for key in cohort.keys], float))

    output = []
    for lamp in ("hard", "easy"):
        stars = data.s("walkure_" + lamp)
        for grade in range(3, 27):
            # Include 26.xx in the final band. The main audit uses a closed [3.00,26.00] range.
            eligible = (stars >= grade) & (stars < grade + 1) & data.pop & ~data.caution
            absolute_error = np.abs(data.error[eligible]) if lamp == "hard" else np.array([])
            for axis in ("NOTES", "JACK", "CHORD", "DELAY", "SCRATCH"):
                mask = eligible & np.array([axis in labels for labels in cohort.labels])
                cells = [lamp, grade, axis, int(eligible.sum()), int(mask.sum())]
                for catalog in catalogs:
                    scores = catalog[mask]
                    value = scores[:, AXES.index(axis)]
                    # A tie is credited only if all tied axes fit inside the requested rank.
                    ranks = (scores[:, PRIMARY] >= value[:, None]).sum(axis=1)
                    cells.extend(int(((value > 0) & (ranks <= limit)).sum()) for limit in (1, 2))
                cells.extend([round(float(np.median(absolute_error)), 2) if absolute_error.size else "NA",
                              int((absolute_error > 100).sum()) if absolute_error.size else "NA"])
                output.append(cells)
    write_rows(R / "pattern-by-reference-skill.tsv",
               ["lamp", "reference_skill", "axis", "all_charts", "registered", "B_top1", "B_top2",
                "C_top1", "C_top2", "hard_median_abs_peak_error", "hard_over_100"], output)


if __name__ == "__main__":
    run()
