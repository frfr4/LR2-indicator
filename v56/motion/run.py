"""Verify reviewed seed mechanics and native TOTAL/JACK control conditions."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SEEDS = ("87b137ad26eb67ffd0c171d7b2f5a245", "5beb02468f70abc4a7ffcd8e0736bbe4", "8bd56cf7937a7d812d1f8428e40eed13")
CONTROLS = ("adc8062565ea3b203d5953d86c637d1d", "90709c02ee7092b30907df62ed3bed40")

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def dump(path, value): path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")

def main(args):
    if args.private.resolve().is_relative_to(REPO): raise ValueError("Private output must stay outside Git")
    args.private.mkdir(parents=True, exist_ok=True)
    chosen = {r["md5"]: r for r in json.loads((REPO / "v55/gauge/representatives.json").read_text())["selected"]}
    old_motion = {r["md5"]: r for r in json.loads((REPO / "v55/gauge/source-motion.json").read_text())["charts"]}
    paths = {md: args.originals / (md + ".bms") for md in (*SEEDS, *CONTROLS)}
    for md, path in paths.items():
        assert sha(path) == chosen[md]["original"]["sha256"]
    binary = args.private / "source_probe"
    subprocess.run(["g++", "-std=c++17", "-O2", "-I", str(args.native / "LR2/chart_radar"), str(HERE / "source.cpp"), "-o", str(binary)], check=True)
    def work(item):
        name, command = item
        raw = subprocess.check_output(command)
        (args.private / (name + ".jsonl")).write_bytes(raw)
        return [json.loads(line) for line in raw.splitlines()]
    jobs = [("source-profiles", [str(binary), *map(str, paths.values())]),
            ("source-speeds", [str(binary), "--speeds", *[str(paths[md]) for md in SEEDS]])]
    with ThreadPoolExecutor(max_workers=2) as pool: profiles, speeds = pool.map(work, jobs)
    assert len(profiles) == 5 and len(speeds) == 54
    assert all(r["TOTAL_invariant_hands"] and r["TOTAL_invariant_neutral_basis"] for r in profiles)
    checks = []
    for md in SEEDS:
        for order in ("1234567", "7654321", "1357246", "6427531", "1324657", "7564231"):
            rows = sorted([r for r in speeds if r["md5"] == md and r["layout"] == order], key=lambda r:r["speed"])
            assert len(rows) == 3
            for a,b in zip(rows, rows[1:]):
                checks.append({key: b[key] + 1e-9 >= a[key] for key in ("JACK_raw", "JACK_display")})
    source = []
    with np.load(args.dataset / "development.npz", allow_pickle=False) as d:
        diff = []
        for r in profiles:
            md = r["md5"]; i = np.flatnonzero(d["md"] == md).item()
            h = np.array([c["profile"] for c in r["conditions"]]).reshape(6,2,6,10)
            diff.append(float(np.abs(h - d["hand"][i]).max()))
            if md not in SEEDS: continue
            assert old_motion[md]["LN_heads"] == 0
            source.append(dict(md5=md, title=chosen[md]["title"], original_sha256=sha(paths[md]),
                original_motion=old_motion[md], conditions=r["conditions"]))
        channels=d["hand_channels"].tolist(); moments=d["hand_moments"].tolist()
    result = dict(schema="v56-reviewed-three-motion-evidence-1", source_sha256=sha(HERE / "source.cpp"),
        runner_sha256=sha(Path(__file__)), binary_sha256=sha(binary),
        prior_cohort_sha256=sha(args.dataset / "development.npz"), seeds=source,
        channels=channels, moments=moments,
        total_control_originals=5, total_control_profile_pairs=60, total_hand_profile_failures=0,
        total_neutral_basis_failures=0, native_profile_maximum_archive_difference=max(diff),
        JACK=dict(native_chart_measurements=54, reviewed_originals=3, layouts=6, rates=[.98,1.,1.02],
                  unique_adjacent_speed_pairs=len(checks), raw_failures=sum(not r["JACK_raw"] for r in checks),
                  display_failures=sum(not r["JACK_display"] for r in checks),
                  device_scope="JACK is the unchanged product score, not a separate device-specific lamp; profiles retain both devices."),
        scope="Source observations only. Section traces preserve preceding hand debt. Window chosen by integrated existing Effort, not truth/residual. No numerical difficulty labels assigned to seeds.",
        new_fits=0, outside808_opened=False, Windows_builds=0, product_changes=0)
    dump(HERE / "evidence.json", result)
    print(json.dumps({k:result[k] for k in ("native_profile_maximum_archive_difference","JACK","total_hand_profile_failures","total_neutral_basis_failures")}))

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("native","originals","dataset","private"): p.add_argument(name,type=Path)
    main(p.parse_args())
