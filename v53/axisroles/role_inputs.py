"""원곡군 차단, 물리 입력, 독립 합성 대조와 계산 자료의 버전을 고정한다."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'fingering'))
from radar_s import trainset, panels, PRIMARY, roles
from layout_controls import orders, speeds, patterns, synthetic_charts, check_m

CORE = ' '.join(orders)
EXTRA = ['6542371','4175263','3215647','5173642']
SHA_CLOCKS = '848c728013b5b0f68ad28441b5f2fd6fec9ed45def059985c06bcec74b8670a7'


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def atomic(path, value):
    tmp = path.with_suffix('.writing')
    with tmp.open('w') as fp:
        json.dump(value, fp, sort_keys=True, indent=2, allow_nan=False, ensure_ascii=False)
        fp.write('\n')
        fp.flush()
        os.fsync(fp.fileno())
    tmp.replace(path)


def measured(exe, cache):
    stamps = {k: digest(v) for k,v in {
        'clocks':Path('clocks'), 's_inputs':Path('s_inputs.npz'), 'native':exe,
        'candidate':HERE/'roles.hpp','candidate_geometry':HERE.parent/'chordstudy/regrip.hpp',
        'hand_geometry':HERE.parent/'fingering/hands_s.hpp','official_curve':HERE.parent/'research/results/scale-reference.csv',
        'probe':HERE/'probe.cpp','data':__file__,
        'training':HERE/'train.py','learning':HERE/'role_model.py',
        'report':HERE/'role_report.py','synthetic_generator':HERE.parent/'fingering/layout_controls.py',
        'weak_labels':HERE.parent/'compound/community-tags.tsv',
        'user_review':HERE.parent/'review/round1.tsv',
        'legacy_speed':HERE.parent/'rounds/results/speed_input.tsv.gz'}.items()}
    assert stamps['clocks'] == SHA_CLOCKS
    name = hashlib.sha256(json.dumps(stamps,sort_keys=True).encode()).hexdigest()
    private = cache / name
    private.mkdir(exist_ok=True, parents=True)
    marker = private/'versions.json'
    if marker.exists():
        assert json.loads(marker.read_text()) == stamps
    else:
        atomic(marker,stamps)
    features = private/'motion.npz'
    if not features.is_file():
        with Path('clocks').open('rb') as src, tempfile.TemporaryFile() as dst:
            subprocess.run([exe,'clocks',CORE],stdin=src,stdout=dst,check=True)
            dst.seek(0)
            raw = [line.decode().split() for line in dst]
        md = np.array([row[0] for row in raw])
        values = np.array([row[1:] for row in raw], float).reshape(len(md),3,12,5)
        assert np.isfinite(values).all() and np.all(np.diff(values,axis=1) >= 0.)
        tmp = private/'motion.partial.npz'
        np.savez(tmp, md=md, work=values)
        tmp.replace(features)
    return private


# Positive vs control: the keyboard heads, total duration and scratch side
# agree in each pair. C controls split simultaneous notes into even singles.
# Training patterns are separate from the existing 13 regression patterns.
TRAIN = [('jack_single',[2,2,16,16], [2,16,4,32], 3),
         ('jack_pivot',[5,9,6,10], [5,10,5,10], 3),
         ('chord_left',[3,12,3,12], None, 4),
         ('chord_right',[24,96,24,96], None, 4),
         ('chord_both',[17,34,12,65], None, 4),
         ('chord_overlap',[3,6,12,24], None, 4)]


def synthetic_training(exe, tmp):
    paths = []
    for label, pos, neg, _ in TRAIN:
        for bpm in [95,145,205]:
            for tag, seq in [('pos', pos),('control', neg or pos)]:
                events = []
                for i in range(96):
                    tick = 120 + 12*i
                    mask = seq[i%len(seq)]
                    if neg is None and tag=='control':
                        bits = [1<<i for i in range(7) if mask & (1<<i)]
                        events.extend((tick+6*j, bit) for j,bit in enumerate(bits))
                    else:
                        events.append((tick,mask))
                # Shared closing singleton fixes chart duration in every pair.
                events.append((120+96*12,64))
                path = tmp/f'{label}-{tag}-{bpm}.bms'
                path.write_bytes(check_m.controls_f.bms(events).replace(b'#BPM 150',f'#BPM {bpm}'.encode()))
                paths.append(path)
    return read_synth(exe,paths,orders)


def read_synth(exe,paths,layouts):
    output = subprocess.check_output([exe,'bms',' '.join(layouts),*paths],text=True)
    result = {}
    for row in output.splitlines():
        case,order,*nums = row.split()
        assert (case,order) not in result
        v = np.asarray(nums,float)
        result[case,order] = (v[:2],v[2:].reshape(2,5))
    assert len(result) == len(paths)*len(layouts)
    return result


def prepare(exe, private):
    with np.load('s_inputs.npz') as data:
        study,ids,solo,legacy_dev,y = trainset(data)
        family,md,x = (data[k] for k in ('family','md','radar'))
        easydev = data['dev']
    with np.load(private/'motion.npz') as features:
        assert np.array_equal(md,features['md'])
        motion = features['work']
    # These families were evaluated before this experiment. No fitting,
    # normalisation, rank target or parameter search may read their labels.
    arm,mentions = panels(study)
    held = (np.isfinite(y)&~legacy_dev)
    review = study.p[ids].any(1) | study.s[ids].any(1)
    blocked = held | solo[ids] | arm[ids] | review
    dev = easydev & (study.c.split[ids]=='development') & ~np.isin(family,family[blocked])
    assert set(family[dev]).isdisjoint(family[blocked])
    assert (len(ids),int(dev.sum()),int(held.sum())) == (2835,1418,428)
    truth = study.hard
    old_scale = (study.c.split=='development') & (truth>=3) & (truth<=26)
    clean = held & ~np.isin(family,study.c.family[old_scale]) & ~np.isin(family,family[legacy_dev])
    strict = held & (study.c.split[ids]!='development')
    assert set(family[strict]).isdisjoint(study.c.family[study.c.split=='development'])
    labels = study.tags[ids]
    seq = private/'synthetic.npz'
    if not seq.is_file():
        pairs = [[],[]]
        with tempfile.TemporaryDirectory(dir=private) as tmp:
            raw = synthetic_training(exe,Path(tmp))
        for label, _, _, axis in TRAIN:
            for bpm in [95,145,205]:
                for order in orders:
                    pos = raw[f'{label}-pos-{bpm}',order]
                    neg = raw[f'{label}-control-{bpm}',order]
                    # Keep both devices and all layouts in one parent-pattern
                    # group. Their combined weight is that of one pattern.
                    for device in range(2):
                        pairs[axis-3].append([pos[0][axis-3],neg[0][axis-3],
                                              *pos[1][device],*neg[1][device]])
        path = private/'synthetic.partial.npz'
        np.savez(path,jack=pairs[0],chord=pairs[1])
        path.replace(seq)
    with np.load(seq) as f:
        synthetic = [f['jack'],f['chord']]
    return dict(study=study,ids=ids,solo=solo[ids],arm=arm[ids],user=review,dev=dev,
                family=family,md=md,x=x,y=y,held=held,clean=clean,strict=strict,
                role=labels,mentions=mentions[ids],hard=truth[ids],work=motion,synthetic=synthetic)
