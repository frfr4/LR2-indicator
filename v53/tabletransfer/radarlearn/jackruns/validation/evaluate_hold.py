"""재타 모델의 동결 예측 한 벌에만 기존 레이더 평가를 적용한다."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
COMMON=HERE.parents[1]/'validation'
sys.path.insert(0,str(COMMON))
from evaluate import data_inputs, predictions, save_once, sha, table
from evidence import AXES, compare_labels
from panels import blind, historical, peak
from report import headline


def labels_and_peak(folder, model, base, family, keep, ruler):
    labels=[r for r in table(folder/'labels.tsv') if r['md5'] in keep]
    targets={r['md5']:ruler[0]+ruler[1]*float(r['hard']) for r in table(folder/'hard.tsv') if r['md5'] in keep}
    return {'charts':len(keep),'families':len({family[k] for k in keep}),
            'labels':headline(compare_labels(labels,base,model,family)),
            'S_labels':headline(compare_labels(labels,base,base,family)),
            'reference_peak':peak(targets,base,model,family)}


def evaluate_model(p, track):
    ex,d,base,family,role=data_inputs(p)
    model_dir=p/'jackruns-20261204'/track
    axis={'model':'JACK','alternation':'TECH'}[track]
    out=model_dir.parent/'validation'
    audit=json.loads((ex/'validation/comparison.json').read_bytes())
    ruler=audit['ruler_intercept_slope']
    src=model_dir/'predictions.tsv'
    external=model_dir/'external-predictions.tsv'
    model=predictions(src,base,{axis})
    extdir=d/'external'
    native=table(extdir/'native.tsv')
    extbase={r['md5']:np.array([float(r['axis_'+a.lower().replace('-','')]) for a in AXES]) for r in native}
    extpred=predictions(external,extbase,{axis})
    external_groups=table(extdir/'charts.tsv')
    extfam={r['md5']:r['family'] for r in external_groups}
    exp={r['md5']:r['family'] for r in table(extdir/'old-crosswalk.tsv')}
    assert len(base)==6420 and len(extbase)==len(extfam)==768
    receipt={'frozen_sha256':sha(model_dir/'frozen.json'),'predictions_sha256':sha(src),
             'external_predictions_sha256':sha(external),'charts_sha256':sha(d/'charts.tsv'),
             'confirm_evidence_sha256':sha(d/'confirm/labels.tsv'),
             'external_evidence_sha256':sha(extdir/'external_confirm/labels.tsv')}
    save_once(out/(track+'-receipt.json'),receipt)
    confirm={k for k in role if role[k]=='confirm'}
    expanded_dev={exp[k] for k in role if role[k] in ('train','select')}
    clean={k for k in confirm if exp[k] not in expanded_dev}
    origin_roles=defaultdict(set)
    for k,v in role.items():
        origin_roles[exp[k]].add(v)
    external_families=set(extfam.values())
    isolated={k for k in confirm if origin_roles[exp[k]]=={'confirm'} and exp[k] not in external_families}
    assert (len(confirm),len(clean),len(isolated))==(545,537,450)
    old=table(p/'blind30-followup-20261204/techgrip/splits.tsv')
    h=historical(old,base,model,family)
    strict=historical([r for r in old if exp[r['md5']] not in expanded_dev],base,model,exp)
    b=blind(p,base,model,family)
    result={'receipt':receipt,'confirm':labels_and_peak(d/'confirm',model,base,family,confirm,ruler),
            'confirm_expanded':labels_and_peak(d/'confirm',model,base,exp,clean,ruler),
            'confirm_isolated':labels_and_peak(d/'confirm',model,base,exp,isolated,ruler),
            'historical':h,'historical_expanded':strict,'blind30':b}
    assert result['historical']['all']['S']==audit['results']['S']['historical']['all']['S']
    for phase in ('external_confirm','example_eval'):
        keep={r['md5'] for r in external_groups if r['role']==phase}
        result[phase]=labels_and_peak(extdir/phase,extpred,extbase,extfam,keep,ruler)
    new_evidence=ex/'jackruns/sources/sealed-v3'
    fixed30={r['md5'] for r in table(d/'charts.tsv') if r['blind30']=='1'}
    result['length_evidence']={}
    result['length_source_sha256']={}
    groups={'confirm':('confirm',clean),'isolated_confirm':('confirm',isolated),
            'legacy':('legacy_eval',{k for k in role if role[k]=='legacy_eval'}),'blind30':('blind30',fixed30),
            'external':('new_external_confirm',{r['md5'] for r in external_groups if r['role']=='external_confirm'}),
            'nominated':('new_example_eval',{r['md5'] for r in external_groups if r['role']=='example_eval'})}
    for panel,(filename,scope) in groups.items():
        result['length_source_sha256'][filename]=sha(new_evidence/(filename+'.tsv'))
        is_ext=filename.startswith('new_')
        before,after,groups_map=(extbase,extpred,extfam) if is_ext else (base,model,exp)
        found=defaultdict(set)
        for r in table(new_evidence/(filename+'.tsv')):
            if r['md5'] in scope:
                found[r['kind']].add(r['md5'])
        summary={}
        for tag in ('short_explicit','counted_four_plus','anchor_rehit_explicit','long_explicit','alternating_short_explicit'):
            kk=sorted(found[tag])
            item={'charts':len(kk),'families':len({groups_map[k] for k in kk})}
            for label,values in [('S',before),('candidate',after)]:
                axes={}
                for axis_name in ('JACK','TECH'):
                    j=AXES.index(axis_name)
                    ranks=[1+int((values[k]>values[k][j]).sum()) for k in kk]
                    axes[axis_name]={'top1':sum(v==1 for v in ranks),'top3':sum(v<=3 for v in ranks)}
                item[label]=axes
            summary[tag]=item
        result['length_evidence'][panel]=summary
    result['changes']={'native_rows':len(base),'external_rows':len(extpred),'fixed_other_axis_cells':(len(base)+len(extpred))*7,
                       'new_top1_on_native':sum(not np.array_equal(v==v.max(),model[k]==model[k].max()) for k,v in base.items())}
    save_once(out/(track+'-heldout-v3.json'),result)
    print(sha(out/(track+'-heldout-v3.json')))


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('private',type=Path)
    private=a.parse_args().private.resolve()
    tracks=('model','alternation')
    for track in tracks:
        folder=private/'jackruns-20261204'/track
        for name in ('frozen.json','predictions.tsv','external-predictions.tsv'):
            if not (folder/name).is_file():
                raise FileNotFoundError(f'모든 계열 동결을 기다립니다 {track}/{name}')
    for track in tracks:
        evaluate_model(private,track)
