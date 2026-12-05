"""Publish source facts and anonymous native diagnostics, never private labels/predictions."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return [json.loads(line) for line in Path(path).read_text().splitlines()]
def dump(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
def key(r):return r['id'],r['layout'],r['device'],r['rate']

def speeds(rows):
    indexed={key(r):r for r in rows};pairs=0;native_pairs=0;bad=[0]*6;raw=[0]*3;rounded=[0]*3
    raw_min=[0.]*3;feature_min=[0.]*6
    for r in rows:
        next_rate={.98:1.,1.:1.02}.get(r['rate'])
        if next_rate is None:continue
        b=indexed[r['id'],r['layout'],r['device'],next_rate];pairs+=1
        for j,(x,y) in enumerate(zip(r['new_features6'],b['new_features6'])):
            delta=y-x;feature_min[j]=min(feature_min[j],delta);bad[j]+=delta < -1.e-9
        if r['device']!='keyboard':continue
        native_pairs+=1
        for j,column in enumerate((3,4,1)):
            delta=b['raw_JCT'][j]-r['raw_JCT'][j];raw_min[j]=min(raw_min[j],delta);raw[j]+=delta < -1.e-9
            rounded[j]+=b['baseline8'][column] < r['baseline8'][column]-1.e-9
    return {'unique_device_feature_pairs':pairs,'feature_scalar_comparisons':pairs*6,
            'new_six_raw_decreases':bad,'new_six_minimum_delta':feature_min,
            'unique_native_product_pairs':native_pairs,'native_JCT_raw_decreases':raw,
            'native_JCT_display_decreases':rounded,'native_JCT_minimum_raw_delta':raw_min}

def main(a):
    private=a.private.resolve()
    names=('original-matrix','synthetic-matrix','total-controls')
    groups={name:read(private/(name+'.jsonl')) for name in names}
    for name,count in zip(names,(180,972,72)):
        if len(groups[name])!=count:raise ValueError('Incomplete matrix '+name)
    manifests={name:json.loads((private/(name+'-manifest.json')).read_text()) for name in names}
    for name,manifest in manifests.items():
        if manifest['matrix_sha256']!=sha(private/(name+'.jsonl')):raise ValueError('Matrix changed')
    former={key(r):r for name in names[:2] for r in read(private/'prefit-v1'/(name+'.jsonl'))}
    maximum=0.;compared=0
    for name in names[:2]:
        for r in groups[name]:
            if key(r) not in former:continue
            old=former[key(r)];compared+=1
            for field in ('features8','baseline8','raw_JCT','lamps'):
                maximum=max(maximum,max(abs(x-y) for x,y in zip(r[field],old[field])))
    if compared!=756 or maximum!=0.:raise ValueError('Unmodified native baseline changed')
    original_meta=json.loads((private/'originals.json').read_text())
    observations=[]
    for meta in original_meta['originals']:
        row=next(r for r in groups['original-matrix'] if r['id']==meta['md5'] and r['layout']=='1234567' and r['device']=='keyboard' and r['rate']==1.)
        observations.append({'md5':meta['md5'],'sha256':meta['sha256'],'title':meta['tags'].get('title'),
            **{k:row[k] for k in ('total','normal_total','key_heads','LN_heads','LN_key_heads','direct_lane_runs_1_2_3_4plus','long_lane_reinputs','shared_core_events','short_handoff_events')},
            'new_feature_peak_seconds':[list(pair) for pair in zip(row['new_peak_start6'],row['new_peak_end6'])],
            'common_pressure_peak_seconds':[w[:2] for w in row['common_pressure_peak_windows8']]})
    synthetic=[]
    for r in groups['synthetic-matrix']:
        if r['layout']=='1234567' and r['device']=='keyboard' and r['rate']==1.:
            synthetic.append({k:r[k] for k in ('id','key_heads','raw_JCT','baseline8','new_features6','direct_lane_runs_1_2_3_4plus','long_lane_reinputs','shared_core_events','short_handoff_events')})
    total={}
    for name,rows in groups.items():
        unique=[r for r in rows if r['device']=='keyboard']
        total[name]={'unique_native_actual_default_comparisons':len(unique),
            'nonidentical_neutral_coordinate_cases':sum(not r['TOTAL_neutral_input_equal'] for r in unique),
            'maximum_neutral_coordinate_difference':max(r['TOTAL_neutral_input_max_abs'] for r in unique)}
    result={'schema':'v57-motion-source-diagnostics-2','private_matrix_manifests':manifests,
            'mechanics_sha256':sha(HERE/'mechanics.hpp'),'probe_sha256':sha(HERE/'probe.cpp'),
            'source_review':'source-review.md','source_observations':observations,
            'source_denominators':{'original_decodes':5,'unique_transformed_native_conditions':90,'native_measures_including_default_TOTAL':180,'device_feature_rows':180,
                'TOTAL_control_original_decodes':2,'TOTAL_control_native_conditions':36,'TOTAL_control_measures_including_default_TOTAL':72,'TOTAL_control_device_feature_rows':72,
                'synthetic_fixtures':27,'synthetic_native_conditions':486,'synthetic_measures_including_default_TOTAL':972,'synthetic_device_feature_rows':972},
            'baseline_identity_against_prefit_v1':{'compared_profile_rows':compared,'maximum_native_output_difference':maximum},
            'speed_diagnostics':{k:speeds(v) for k,v in groups.items()},'TOTAL_native_diagnostics':total,
            'new_six_TOTAL_scope':'All six use only original keyboard onset times, lane masks, physical layout/device and finger state. TOTAL is not an input. This does not claim all existing native gauge coordinates are TOTAL-invariant.',
            'synthetic_reference_condition':synthetic,'candidate_fits':0,'outside808_opened':False,
            'product_changed':False,'Windows_builds':0,
            'limitations':['No new human absolute radar labels; these are mechanical and current-native observations.',
                'The native display is shared between the two device observations; device rows are not independent product predictions.',
                'Actual-clock branch diagnostics are not final L192 integral attributions.',
                'No event in the six new features is not evidence of no JACK/CHORD/TECH difficulty.',
                'Native JACK raw/display reversals on added synthetic cases are retained as baseline defects, not waived.',
                'The selected volcanic chart is a different variant from the formerly accepted gauge-panel volcanic seed.']}
    dump(HERE/'evidence.json',result)
    print(json.dumps({'source_originals':5,'native_conditions':90,'device_rows':180,'new_six_decreases':sum(sum(x['new_six_raw_decreases']) for x in result['speed_diagnostics'].values()),
                      'baseline_maximum_difference':maximum,'native_synthetic_speed':result['speed_diagnostics']['synthetic-matrix']}),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path);main(p.parse_args())
