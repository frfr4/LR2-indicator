"""Compare native v54 and source-corrected product paths on public originals.

May process completed local files while the independent, publicly sourced
restorer runs. This program makes no network requests and never reads labels.
Every original stays in the 2640 denominator; failures are retained.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import time

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
def sha(raw):return hashlib.sha256(raw).hexdigest()
def dump(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(path.suffix+'.tmp');temporary.write_text(json.dumps(value,sort_keys=True,allow_nan=False)+'\n');temporary.replace(path)

def main(a):
    spec=importlib.util.spec_from_file_location('public_catalog_source',REPO/'v57/integration/restore_public_catalog.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    ids,provenance=module.public_ids();expected=set(ids)
    private=a.private.resolve();originals=a.originals.resolve()
    if private.is_relative_to(REPO):raise ValueError('Individual native outputs must remain private')
    binaries={'baseline':a.baseline.resolve(),'candidate':a.candidate.resolve()}
    binary_hash={k:sha(v.read_bytes()) for k,v in binaries.items()}
    directories={k:private/'exact-native'/digest for k,digest in binary_hash.items()}
    for directory in directories.values():directory.mkdir(parents=True,exist_ok=True)
    source_manifest=originals/'manifest.json'
    def process(md):
        path=originals/(md+'.bms');raw=path.read_bytes();fingerprint=sha(raw)
        if hashlib.md5(raw).hexdigest()!=md:raise ValueError('Original MD5 mismatch')
        result={'md5':md,'original_sha256':fingerprint,'source_bytes':len(raw)}
        for name,binary in binaries.items():
            cached=directories[name]/(md+'.json')
            if cached.exists():value=json.loads(cached.read_text())
            else:
                run=subprocess.run([str(binary),str(path)],capture_output=True,text=True,timeout=180)
                if run.returncode:raise RuntimeError(name+': '+run.stderr[-3000:])
                lines=run.stdout.splitlines()
                if len(lines)!=1:raise ValueError('Unexpected native record count')
                value=json.loads(lines[0]);value['original_sha256']=fingerprint;value['binary_sha256']=binary_hash[name]
                if value['id']!=md:raise ValueError('Native output identity differs')
                dump(cached,value)
            if value['original_sha256']!=fingerprint or value['binary_sha256']!=binary_hash[name]:raise ValueError('Cached native provenance mismatch')
            result[name]=value
        return result
    partial=bool(a.available_only)
    prefix='actual-native-partial-' if partial else 'actual-native-'
    failure_name='native-catalogue-partial-failures.json' if partial else 'native-catalogue-failures.json'
    progress_name='native-catalogue-partial-progress.json' if partial else 'native-catalogue-progress.json'
    report_name='source-native-catalogue-partial.json' if partial else 'source-native-catalogue.json'
    completed={};failures={};submitted=set();active={};started=time.monotonic();last_progress=started
    if partial:
        for md in ids:
            path=originals/(md+'.bms')
            if not path.is_file() or hashlib.md5(path.read_bytes()).hexdigest()!=md:
                failures[md]='Original unavailable in fixed local snapshot';submitted.add(md)
    unavailable_at_start=len(failures)
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        while len(completed)+len(failures)<len(ids):
            for md in ids:
                if len(active)>=a.workers*2:break
                if md in submitted:continue
                path=originals/(md+'.bms')
                if not path.is_file():continue
                # The downloader writes each public file once. A partial write
                # is retried locally; it is never treated as a valid original.
                if hashlib.md5(path.read_bytes()).hexdigest()!=md:continue
                active[pool.submit(process,md)]=md;submitted.add(md)
            if active:
                done,_=wait(active,timeout=.5,return_when=FIRST_COMPLETED)
                for future in done:
                    md=active.pop(future)
                    try:completed[md]=future.result()
                    except Exception as exc:failures[md]=f'{type(exc).__name__}: {exc}'
            else:time.sleep(.5)
            now=time.monotonic()
            if now-last_progress>=15. or len(completed)+len(failures)==len(ids):
                print(json.dumps({'native_completed':len(completed),'native_failures':len(failures),'public_denominator':len(ids),'inflight':len(active),'elapsed_seconds':round(now-started,1)}),flush=True);last_progress=now
                dump(private/progress_name,{'completed':len(completed),'failures':len(failures),'denominator':len(ids),'binary_sha256':binary_hash,'available_only':partial})
            if not partial and source_manifest.exists():
                manifest=json.loads(source_manifest.read_text());source_rows={r['md5']:r for r in manifest['rows']}
                if set(source_rows)!=expected:raise ValueError('Public restoration denominator changed')
                for md in ids:
                    if md not in submitted and not source_rows[md]['ok']:failures[md]='Original unavailable: '+source_rows[md]['reason'];submitted.add(md)
            if now-started>a.watch_seconds:
                for md in ids:
                    if md not in submitted:failures[md]='Original unavailable before declared watch limit';submitted.add(md)
    dump(private/failure_name,failures)
    for name in binaries:
        packed=b'\n'.join(json.dumps(completed[md][name],sort_keys=True,allow_nan=False).encode() for md in ids if md in completed)+b'\n'
        (private/(prefix+name+'.jsonl.gz')).write_bytes(gzip.compress(packed,mtime=0))
    fields=('S_input_easy','S_input_hard','gauge_cost_easy','gauge_cost_hard','S_raw','lamps','features6_mean')
    maximum={k:0. for k in fields};other=0.;tech=0.;trait_changes=0;changed=[0]*8
    catalog_rows={r[0]:r for line in gzip.decompress(module.SOURCE.read_bytes()).decode().splitlines() if (r:=line.split())}
    catalog={md:list(map(float,r[1:9])) for md,r in catalog_rows.items()}
    drift_count=[0]*8;drift_max=[0.]*8
    existing_fields=('late','recovery_shortfall','poor_cents','HARD','EASY')
    existing_count={k:0 for k in existing_fields};existing_max={k:0. for k in existing_fields}
    source_deltas={k:[] for k in ('JACK','CHORD','TECH')}
    for md,r in completed.items():
        x,y=r['baseline'],r['candidate']
        for field in fields:maximum[field]=max(maximum[field],max(abs(a-b) for a,b in zip(x[field],y[field])))
        other=max(other,max(abs(x['score8'][j]-y['score8'][j]) for j in (0,2,5,6,7)))
        tech=max(tech,abs(x['raw_JCT'][2]-y['raw_JCT'][2]))
        trait_changes+=any(x[k]!=y[k] for k in ('gauge_valid','heads','total','normal_total','flags','rank','late','recovery_shortfall','poor_cents'))
        for j in range(8):
            changed[j]+=x['score8'][j]!=y['score8'][j]
            delta=x['score8'][j]-catalog[md][j];drift_count[j]+=delta!=0.;drift_max[j]=max(drift_max[j],abs(delta))
        actual_fields=[x['late'],x['recovery_shortfall'],x['poor_cents'],x['lamps'][1],x['lamps'][0]]
        for j,k,value in zip(range(9,14),existing_fields,actual_fields):
            delta=value-float(catalog_rows[md][j]);existing_count[k]+=delta!=0.;existing_max[k]=max(existing_max[k],abs(delta))
        for k,j in zip(source_deltas,(3,4,1)):source_deltas[k].append(y['score8'][j]-x['score8'][j])
    preserved=other==0. and tech==0. and trait_changes==0 and all(v==0. for v in maximum.values())
    report={'schema':'v57-exact-public-original-native-comparison-1','requested_public_originals':len(ids),'completed_originals':len(completed),'failed_originals':len(failures),
        'input_provenance':provenance,'binary_sha256':binary_hash,'probe_source_sha256':sha((HERE/'product_probe.cpp').read_bytes()),
        'candidate_vs_same_BMS_v54':{'maximum_unchanged_five_axes':other,'maximum_unchanged_TECH_raw':tech,'maximum_absolute_difference':maximum,'changed_traits':trait_changes,'changed_display_counts_by_axis':changed},
        'existing_catalogue_vs_same_BMS_v54':{'different_display_counts_by_axis':drift_count,'maximum_absolute_difference_by_axis':drift_max,
            'lamp_trait_different_counts':existing_count,'lamp_trait_maximum_absolute_difference':existing_max,'meaning':'Existing source/clock/catalogue difference, not a candidate change'},
        'candidate_source_only_display_deltas':{k:{'decreased':sum(d<0. for d in v),'increased':sum(d>0. for d in v),'unchanged':sum(d==0. for d in v),'mean':sum(v)/len(v),'minimum':min(v),'maximum':max(v)} for k,v in source_deltas.items()},
        'private_output_sha256':{name:sha((private/(prefix+name+'.jsonl.gz')).read_bytes()) for name in binaries},
        'private_failure_manifest_sha256':sha((private/failure_name).read_bytes()),
        'all_native_preservation_passed':not failures and preserved,
        'available_originals_native_preservation_passed':bool(completed) and preserved and len(failures)==unavailable_at_start,
        'available_only_snapshot':partial,'unavailable_originals_at_snapshot':unavailable_at_start,
        'native_computation_failures':len(failures)-unavailable_at_start,
        'runner_sha256':sha(Path(__file__).read_bytes()),
        'network_requests':0,'new_labels_opened':0,'outside808_truth_opened':False,'candidate_fits':0,'Windows_builds':0}
    dump(HERE/report_name,report);print(json.dumps(report,sort_keys=True),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('originals',type=Path);p.add_argument('private',type=Path);p.add_argument('baseline',type=Path);p.add_argument('candidate',type=Path)
    p.add_argument('--workers',type=int,default=3);p.add_argument('--watch-seconds',type=float,default=3600.);p.add_argument('--available-only',action='store_true');main(p.parse_args())
