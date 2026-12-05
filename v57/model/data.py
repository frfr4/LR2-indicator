"""Read only the frozen v57 model cohorts and public source-band metadata."""
import gzip
import hashlib
import json
from pathlib import Path
import numpy as np
from metrics import finite,groups


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(private,metadata):
    private=Path(private);metadata=Path(metadata)
    inputs=json.loads((private/"inputs.json").read_text())
    baseline=json.loads((private/"baseline.json").read_text())
    secondary=json.loads((private/"secondary-inputs.json").read_text())
    for name,key in (("inputs.json","input_sha256"),("secondary-inputs.json","secondary_input_sha256"),("basis.jsonl.gz","native_basis_sha256")):
        if sha(private/name)!=baseline[key]:raise ValueError("Fixed input changed: "+name)
    for name,digest in baseline["metadata_sha256"].items():
        if sha(metadata/(name+".json"))!=digest:raise ValueError("Source-band metadata changed")
    features={r["id"]:r for line in gzip.open(private/"basis.jsonl.gz","rt") if (r:=json.loads(line))}
    md={name:json.loads((metadata/(name+".json")).read_text()) for name in baseline["metadata_sha256"]}
    extended=baseline["historical144_native_six_plus_archived_stamina_soflan"]
    rows=inputs["roles91"];historical=secondary["historical97"];specialists=inputs["specialists47"]
    ids=sorted(inputs["catalogue2640"])
    x=lambda seq:finite("features",[features[r["md5"]]["features"] for r in seq],(len(seq),8))
    out={"inputs":inputs,"baseline":baseline,"features":features,"metadata":md,
         "rows":rows,"x":x(rows),"base":finite("current91",[r["baseline"] for r in rows],(91,8)),
         "groups":groups(rows,md),"historical_rows":historical,"historical_x":x(historical),
         "historical_base":finite("historical97",[extended[r["md5"]] for r in historical],(97,8)),
         "historical_groups":groups(historical,md),"specialist_rows":specialists,"specialist_x":x(specialists),
         "specialist_base":finite("specialists47",[extended[r["md5"]] for r in specialists],(47,8)),
         "catalogue_ids":ids,"catalogue_base":finite("catalogue",[inputs["catalogue2640"][i] for i in ids],(2640,8)),
         "catalogue_x":finite("catalogue_features",[features[i]["features"] for i in ids],(2640,8))}
    return out
