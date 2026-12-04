"""동결 지문 확인 뒤 기존 보호 패널·속도·C++ 가격을 한 번 검산한다."""
import argparse
from collections import defaultdict
import io
import json
from pathlib import Path
import subprocess
import sys
import numpy as np
from train import old,physical,write

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'validation'))
from held import candidate,data_inputs,labels_and_peak,table,historical,blind,AXES,sha


def title(panel):
    return {name:{k:v[k] for k in ('charts','families','named_first','named_top3_mean') if k in v}
            for name,v in panel.items() if isinstance(v,dict)}


def evaluate(private):
    dest=private/'jackroles-recovery-20261204'
    frozen=dest/'frozen.json';pfile=dest/'predictions.tsv'
    rec=json.loads(frozen.read_text());assert rec['predictions']==sha(pfile)
    marker={'frozen_sha256':sha(frozen),'prediction_sha256':sha(pfile)}
    pin=dest/'held-receipt.json'
    if pin.exists() and json.loads(pin.read_text())!=marker:raise ValueError('보호 결과를 개봉한 동결본과 다름')
    write(pin,marker)
    e,d,base,family,role=data_inputs(private);ext=d/'external'
    extra={r['md5']:np.array([float(r['axis_'+a.lower().replace('-','')]) for a in AXES]) for r in table(ext/'native.tsv')}
    s=dict(base,**extra);raw=candidate(pfile,s)
    assert set(raw)==set(s)
    cents=lambda a:np.floor(a*100+.5)/100.
    pred={k:cents(v) for k,v in raw.items()}
    outside={r['md5']:r['family'] for r in table(ext/'charts.tsv')}
    wide={r['md5']:r['family'] for r in table(ext/'old-crosswalk.tsv')}
    rs=defaultdict(set)
    for k in base:rs[wide[k]].add(role[k])
    training={wide[k] for k in base if role[k] in ('train','select')}
    confirm={k for k in base if role[k]=='confirm'}
    clean={k for k in confirm if wide[k] not in training}
    strict={k for k in clean if rs[wide[k]]=={'confirm'} and wide[k] not in set(outside.values())}
    assert (len(confirm),len(clean),len(strict))==(545,537,450)
    ruler=json.loads((e/'validation/comparison.json').read_text())['ruler_intercept_slope']
    protected={}
    for name,ids,fam,folder,ref in [('confirm',confirm,family,d/'confirm',base),('expanded',clean,wide,d/'confirm',base),
            ('strict',strict,wide,d/'confirm',base),('external',{r['md5'] for r in table(ext/'charts.tsv') if r['role']=='external_confirm'},outside,ext/'external_confirm',extra)]:
        t=labels_and_peak(folder,pred,ref,fam,ids,ruler)
        protected[name]=dict(charts=t['charts'],families=t['families'],S=title(t['S_labels']),
                             candidate=title(t['labels']),peak=t['reference_peak'])
    j=historical(table(private/'blind30-followup-20261204/techgrip/splits.tsv'),base,pred,family)['all']
    b=blind(private,base,pred,family)
    b30={n:{a:v[a]['hits_and_denominators']['주축_또는_결합'] for a in ('initial','revised_explicit')} for n,v in b.items() if n in ('S','candidate')}
    ordered=np.array(sorted(raw))
    x=physical(dest/'features.tsv',ordered)[:,:,1]
    prices=np.array(rec['selected']['memory']['full'])
    roles=old.TARGETS
    raw_s={r['md5']:[float(r[k]) for k in old.RAW] for r in table(private/'jackroles-20261204/baseline/raw-s.tsv')}
    base_raw=np.array([raw_s[md] for md in ordered]);y=np.array([raw[k][list(roles)] for k in ordered])
    def native(weights):
        f=io.StringIO();np.savetxt(f,weights.reshape(1,-1),fmt='%.17g');np.savetxt(f,np.c_[base_raw,x[1].reshape(-1,9)],fmt='%.17g')
        return np.loadtxt(io.StringIO(subprocess.check_output([dest/'score'],input=f.getvalue(),text=True)))
    raw_err=float(abs(native(prices)-y).max())
    nonzero=np.array(rec['no_S_diagnostic']['coefficients'])
    check_err=float(abs(native(nonzero)-base_raw-np.einsum('nrt,rt->nr',x[1],nonzero)).max())
    assert max(raw_err,check_err)<1e-8
    raw_sp=private/'jackruns-20261204/validation/s-raw.npz'
    assert sha(raw_sp)=='a45f347009b163665b9ee11f8791f7947dfe7928ab0c9615f0d28e6b70eb93cb'
    with np.load(raw_sp) as z:clocks=dict(zip(z['md5'].tolist(),z['jack'],strict=True))
    # The anchor has no hand-map factor, so reordering the seven lanes only
    # relabels its event timestamps and the same target lane's own history.
    dose=np.einsum('snk,k->ns',x[:,:,2],prices[2]);speed=np.array([clocks[m] for m in ordered])+dose[:,None,:]
    assert speed.shape==(7188,6,3)
    declines=int((np.diff(speed,axis=2)<0).sum());assert not declines
    protect_gate=True
    for g in ('strict','external'):
        for level,s0 in protected[g]['S'].items():
            if not s0['charts']:continue
            a=protected[g]['candidate'][level]
            protect_gate&=a['named_first']>=s0['named_first'] and a['named_top3_mean']>=s0['named_top3_mean']
    for name in ('user_top1','specialist_top1','jack_or_chord'):
        assert j['S'][name][1]==j['candidate'][name][1]
        protect_gate&=j['candidate'][name][0]>=j['S'][name][0]
    protect_gate&=j['peak']['candidate']['mae']<=j['peak']['S']['mae']+1e-12
    for k in b30['S']:protect_gate&=b30['candidate'][k][0]>=b30['S'][k][0]
    for g in ('strict','confirm','expanded','external'):
        reference=protected[g]['peak']
        if reference['S']['charts']:
            protect_gate&=reference['candidate']['mae']<=reference['S']['mae']+1e-12
    out=dict(marker=marker,protected=protected,historical=j,blind=b30,unchanged_other_axes=5*7188,
             cpp_max_abs=raw_err,nonzero_diagnostic_cpp_max_abs=check_err,raw_JACK_speed_pairs=7188*6*2,
             raw_JACK_declines=declines,protected_nonworse=bool(protect_gate),
             adopt=bool(protect_gate and rec['development_pass'] and not declines))
    write(dest/'validation.json',out)
    print(out['adopt'],out['protected_nonworse'],j['peak']['candidate']['mae'],b30,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path);evaluate(p.parse_args().private.resolve())
