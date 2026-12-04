"""Build a research-only SP7 single-note replay from unchanged v53S judge/HP code."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

CACHE = "radar_v53s_11f9f99114b3356a_chart"


def part(text, first, following):
    start = text.index(first)
    return text[start:text.index(following, start)]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(source, out):
    os.umask(0o077)
    sources = {name: (source / name).read_bytes() for name in (
        "LR2/Scene04_Play.cpp", "LR2/LR2_bmsload.cpp",
        "LR2/chart_radar/gauge_reference.hpp", "LR2/chart_radar/catalog.hpp")}
    if CACHE.encode() not in sources["LR2/chart_radar/catalog.hpp"]:
        raise ValueError("expected the adopted v53S calculation source")
    scene = sources["LR2/Scene04_Play.cpp"].decode()
    load = sources["LR2/LR2_bmsload.cpp"].decode()
    bodies = {
        "judge": part(scene, "int ProcSinglenote(game *g,", "int ProcLongnote(game *g,"),
        "windows": part(load[load.index("//set judgetime and judgedamage"):],
                        "switch (rank)", "if (cfg->play.m_gambol"),
        # First ordinary-song block: NORMAL, HARD, DEATH and EASY, unchanged.
        "damage": part(load, "gp->player[p].judge_damage[0][5] = total[p] / (float)notes;",
                       "gp->player[p].judge_damage[4][5]"),
        "hp": part(scene, "for (int gauge = 0; gauge < 6; gauge++)", "if (g->config.play.m_gas)"),
    }
    out.mkdir(parents=True, exist_ok=True)
    for name, body in bodies.items():
        (out / (name + ".inc")).write_text(body, encoding="utf-8")
    wrapper = Path(__file__).with_name("engine.cpp")
    command = ["c++", "-std=c++17", "-O2", "-I" + str(out),
               "-I" + str(source / "LR2/chart_radar"), str(wrapper), "-o", str(out / "engine")]
    subprocess.run(command, check=True)
    here = Path(__file__).resolve().parent
    for name in ("hand", "source"):
        cmd = ["c++", "-std=c++17", "-O2", "-I" + str(source / "LR2/chart_radar"),
               "-I" + str(source / "dep/sqlite"), str(here / (name + ".cpp"))]
        if name == "source":
            cmd += [os.environ.get("SQLITE_LIB", "-l:libsqlite3.so.0")]
        subprocess.run(cmd + ["-o", str(out / name)], check=True)
    provenance = {
        "cache": CACHE,
        "upstream": "09b666a9595d81a1f13126bcf1c1850afa83381b",
        "source_sha256": {name: sha(raw) for name, raw in sources.items()},
        "extracted_sha256": {name + ".inc": sha(body.encode()) for name, body in bodies.items()},
        "wrapper_sha256": sha(wrapper.read_bytes()),
        "hand_wrapper_sha256": sha((here / "hand.cpp").read_bytes()),
        "source_wrapper_sha256": sha((here / "source.cpp").read_bytes()),
        "hands_s_sha256": sha((source / "LR2/chart_radar/hands_s.hpp").read_bytes()),
        "builder_sha256": sha(Path(__file__).read_bytes()),
        "compiler": subprocess.check_output(["c++", "--version"], text=True).splitlines()[0],
        "flags": ["-std=c++17", "-O2"],
        "input": "rank full_chart_heads integer_TOTAL entry_HP gauge n k; notes: lane ms focus; inputs: tick mask",
        "output": "tick lane target_index_within_lane grade focus selected_HP",
        "gauges": {"1": "HARD", "3": "EASY"},
        "gameplay": False,
        "fit_count": 0,
    }
    (out / "engine-provenance.json").write_text(
        json.dumps(provenance, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"engine": str(out / "engine"), "cache": CACHE,
                      "provenance": str(out / "engine-provenance.json")}, ensure_ascii=False))
    return provenance


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    build(args.source.resolve(), args.out.resolve())
