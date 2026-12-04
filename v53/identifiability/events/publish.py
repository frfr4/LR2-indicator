"""개발 분할 ID와 외부 출처 해시를 검산하여 공개 가능한 집계만 출력한다."""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np


def require(condition, message):
    if not condition:
        raise ValueError(message)


def durations(work, report):
    root = work/'sidecars'/report['binary_sha256']/report['verifier_sha256']
    all_durations = {'key':[], 'scratch':[]}
    solo = {'key':0, 'scratch':0}
    after_last_head = {'key':0, 'scratch':0}
    for md, expected in report['charts'].items():
        with gzip.open(root/(md+'.json.gz'), 'rt') as stream:
            data = json.load(stream)
        require(data['source_sha256']==expected['sha256'], 'sidecar input hash')
        heads = {row[0] for row in data['edges'] if row[1]}
        end = max(heads, default=0.)
        for lane, start, tail, _, judged in data['notes']:
            if not judged or start==tail:
                continue
            group = 'scratch' if lane==7 else 'key'
            all_durations[group].append(tail-start)
            solo[group] += tail not in heads
            after_last_head[group] += tail>end
    stats={}
    for group, values in all_durations.items():
        require(len(values)==report['summary'][group+'_holds'], 'hold count')
        quantiles = np.quantile(values,[.1,.5,.9,1.]).round(6).tolist() if values else []
        stats[group] = dict(intervals=len(values), seconds_p10_median_p90_max=quantiles,
                            tails_without_new_head=solo[group], tails_after_last_head=after_last_head[group])
    return stats


def public(prepared, work, sources):
    ext = json.loads((work/'coverage.json').read_bytes())
    dev = json.loads((work/'development.json').read_bytes())
    controls = json.loads((work/'controls.json').read_bytes())
    original = json.loads(sources.read_bytes())['charts']
    ext_md = {k:v['sha256'] for k,v in ext['charts'].items()}
    require(ext_md == {r['md5']:r['sha256'] for r in original} and len(ext_md)==6, 'external source hashes')
    for version in ('binary_sha256','verifier_sha256'):
        require(dev[version] == ext[version], 'extractor version mismatch')
    with np.load(prepared,allow_pickle=False) as data:
        mask = data['dev']
        md, families = data['md'], data['family']
        require(len(md)==2835 and mask.sum()==2027 and len(set(md))==len(md), 'split shape')
        development = dict(zip(md[mask].tolist(),families[mask].tolist()))
        held = set(md[~mask].tolist())
        require(set(development.values()).isdisjoint(families[~mask]), 'split family overlap')
    processed = set(dev['charts'])
    require(processed <= development.keys() and processed.isdisjoint(held), 'unexpected chart')
    require(set(ext_md).isdisjoint(md), 'external chart overlap')
    for report in (dev,ext):
        summary = report['summary']
        require(summary['charts']==len(report['charts']) and summary['failed']==0 and not report['errors'],
                'incomplete report')
    require(dev['summary']['archive_matches']==len(processed) and len(processed)>0, 'clock verification')
    require(controls['mask_device_layout_checks']==3072 and controls['real_chart_layouts']==36 and
            controls['synthetic_layouts']==6 and controls['fixed_and_whole_mirrors_differ']>0, 'controls')
    return {
        'development': dict(available=len(development), missing=len(development)-len(processed),
                            recovered_families=len({development[k] for k in processed}),
                            total_families=len(set(development.values())),
                            with_holds_families=len({development[k] for k in processed
                                if dev['charts'][k]['key_holds'] or dev['charts'][k]['scratch_holds']}),
                            hold_durations=durations(work,dev), **dev['summary']),
        'external_sources': dict(hold_durations=durations(work,ext), **ext['summary']),
        'controls': controls,
    }


if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('prepared',type=Path)
    p.add_argument('private_results',type=Path)
    p.add_argument('external_sources_json',type=Path)
    args=p.parse_args()
    print(json.dumps(public(args.prepared,args.private_results,args.external_sources_json),
                     indent=2,sort_keys=True,allow_nan=False))
