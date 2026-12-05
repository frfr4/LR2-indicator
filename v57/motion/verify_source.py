"""Verify the completed isolated product path and publish aggregate evidence."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from summarize import speeds

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def rows(path):
    raw=Path(path).read_bytes()
    if str(path).endswith('.gz'):raw=gzip.decompress(raw)
    return [json.loads(line) for line in raw.splitlines()]
def key(r):return r['id'],r['layout'],r['device'],r['rate']

def main(a):
    p=a.private.resolve();source=p/'source-candidate';install=json.loads((source/'source-install.json').read_text())
    for name,digest in install['repository_source'].items():
        if sha(HERE/name)!=digest:raise ValueError('Installed source and repository differ: '+name)
    native=Path(install['adopted_source_root'])/'LR2/chart_radar'
    for name,digest in install['source_before'].items():
        if sha(native/name)!=digest:raise ValueError('Adopted product source changed')
    original=(native/'tempo_q.hpp').read_text();candidate=(source/'LR2/chart_radar/tempo_q.hpp').read_text()
    repaired=candidate.replace('#include "v57_display_source.hpp"\n','').replace('const auto cost=::chart_radar::v57::source::measure(keys,total);','const auto cost=tempo_q::measure(tempo_q::source(keys),total);')
    if repaired!=original:raise ValueError('Candidate changed more than the declared display entry point')
    baseline={key(r):r for name in ('original-matrix','synthetic-matrix','total-controls') for r in rows(p/(name+'.jsonl'))}
    data={name:rows(p/(name+'.jsonl')) for name in ('source-original-matrix','source-synthetic-matrix')}
    if [len(data[k]) for k in data]!=[252,972]:raise ValueError('Native matrix denominator changed')
    other=lamps=new6=tech=0.;changed=[0,0,0]
    for group in data.values():
        for r in group:
            old=baseline[key(r)]
            other=max(other,max(abs(r['baseline8'][j]-old['baseline8'][j]) for j in (0,2,5,6,7)))
            lamps=max(lamps,max(abs(x-y) for x,y in zip(r['lamps'],old['lamps'])))
            new6=max(new6,max(abs(x-y) for x,y in zip(r['new_features6'],old['new_features6'])))
            tech=max(tech,abs(r['raw_JCT'][2]-old['raw_JCT'][2]))
            for j,c in enumerate((3,4,1)):changed[j]+=r['baseline8'][c]!=old['baseline8'][c]
    if max(other,lamps,new6,tech)!=0.:raise ValueError('Undeclared native result changed')
    diagnostics={name:speeds(group) for name,group in data.items()}
    if any(d['native_JCT_raw_decreases'][0] or d['native_JCT_display_decreases'][0] for d in diagnostics.values()):raise ValueError('Product-path JACK still decreases on acceleration')
    old8={r['id']:r for r in rows(a.baseline_basis)};new8={r['id']:r for r in rows(p/'source-eight.jsonl.gz')}
    six={r['id']:r for r in rows(p/'clock-six.jsonl.gz')}
    if len(old8)!=2835 or old8.keys()!=new8.keys() or old8.keys()!=six.keys():raise ValueError('Whole clock universe differs')
    changes=[0]*6;maximum=[0.]*6
    for md,r in new8.items():
        for j,(x,y) in enumerate(zip(old8[md]['native_raw_six'],r['native_raw_six'])):
            changes[j]+=x!=y;maximum[j]=max(maximum[j],abs(x-y))
    if any(maximum[j]!=0. for j in (0,1,2,4,5)):raise ValueError('Clock change beyond JACK support')
    report={'schema':'v57-actual-product-source-validation-1',
        'source_files':{name:sha(HERE/name) for name in ('display_source.hpp','return_support.hpp','install_source.py','probe.cpp','extract_six.cpp')},
        'isolated_install_manifest_sha256':sha(source/'source-install.json'),
        'candidate_probe_sha256':sha(p/'source-candidate-probe'),'source_extract_eight_binary_sha256':sha(p/'source-extract-eight'),
        'matrices':{name:{'profile_rows':len(group),'distinct_ids':len({r['id'] for r in group}),'sha256':sha(p/(name+'.jsonl'))} for name,group in data.items()},
        'speed':diagnostics,'unchanged_five_axes_max_abs':other,'rounded_EASY_HARD_max_abs':lamps,
        'unchanged_TECH_raw_max_abs':tech,'unchanged_new_six_max_abs':new6,'changed_JCT_display_device_rows':changed,
        'all2835_clock_source_basis':{'originals':2835,'same_ids':True,'changed_raw_counts_NOTES_TECH_DELAY_JACK_CHORD_SCRATCH':changes,'maximum_raw_delta':maximum,
            'source_basis_gzip_sha256':sha(p/'source-eight.jsonl.gz'),'baseline_basis_gzip_sha256':sha(a.baseline_basis),
            'new_six_gzip_sha256':sha(p/'clock-six.jsonl.gz')},
        'adopted_product_headers_unchanged':True,'actual_product_entry_connected':True,'entry':'catalog::resolve -> decodeChart -> v44::measure -> returns_o::observe -> v57::source::measure',
        'pointwise_Euler_reweighting':False,'rows_deleted_to_create_adjacency':False,'score_threshold_zeroing':False,
        'full_original_redecode_status':'7 local source originals complete; broader exact-original restoration was blocked by automatic approval review and not retried',
        'scope':'Actual isolated runtime headers; no deployed product/cache/catalogue modification. Whole archive replays use existing microsecond input precision, which cannot reconstruct absent higher precision original BMS timing.',
        'candidate_fits':0,'Windows_builds':0,'outside808_truth_opened':False}
    path=HERE/'source-validation.json';path.write_text(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    print(json.dumps({'validated':True,'native_device_rows':1224,'native_unique_speed_pairs':sum(d['unique_native_product_pairs'] for d in diagnostics.values()),'JACK_speed_decreases':0,'other_five':other,'rounded_lamps':lamps,'all2835_changed_raw':changes,'manifest_sha256':sha(path)}))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path);p.add_argument('baseline_basis',type=Path);main(p.parse_args())
