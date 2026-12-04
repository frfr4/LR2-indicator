"""두 번의 동결 검산에서 개인 답변과 차분별 값 없이 집계만 발행한다."""
import argparse
import json
from pathlib import Path
import sqlite3


def load(path):
    return json.loads(path.read_bytes())


def fitting(root):
    models={k:load(root/k/'frozen.json') for k in ('multiaxis','phrases','returns','delta')}
    m,p,r,d=[models[k] for k in ('multiaxis','phrases','returns','delta')]
    ids=list((root/'multiaxis/fits'/m['run_digest']).glob('[0-9][0-9][0-9][0-9].json'))
    assert len(ids)==m['unique_train_oof']==len({load(f)['fp'] for f in ids})==512
    dbpath=root/'phrases'/('fit-'+p['version']+'.sqlite')
    with sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute('select count(*),count(distinct id) from fits').fetchone()==(1728,1728)
    ledger=[json.loads(x) for x in (root/'returns/fits'/r['version']/'trials.jsonl').read_text().splitlines()]
    pairs={(x['grid'],x['replicate']) for x in ledger}
    assert len(pairs)==len(ledger)==len({tuple(x['b']) for x in ledger})==480
    assert d['oof_fingerprints']==d['configs']
    return {'multiaxis':{'specifications':m['configs'],'fits':sum(m[k] for k in ('fold_axis_fits','select_axis_fits','final_axis_fits'))},
            'phrases':{'specifications':p['settings'],'fits':p['real_fits']},
            'returns':{'specifications':len({g for g,i in pairs}),'fits':r['search_fits']+r['full_fit']+r['oof_fits']},
            'delta':{'specifications':d['configs'],'fits':d['ridge_fits']}}


def headline(panel):
    result={}
    for kind,axes in panel['by_evidence_and_axis'].items():
        group=axes['all']
        if 'any_named_first' not in group:
            result[kind]={'charts':0}
            continue
        measure=group['any_named_first']
        result[kind]={'charts':measure['charts'],'families':measure['families'],
                      'named_first':round(measure['candidate_chart_mean']*measure['charts']),
                      'named_top3_mean':group['fraction_named_top3']['candidate_chart_mean'],
                      'reciprocal_rank_family_delta':group['mean_reciprocal_named_rank']['family_delta'],
                      'reciprocal_rank_family_delta_95':group['mean_reciprocal_named_rank']['family_delta_bootstrap_95']}
        result[kind]['per_axis']={}
        for name,measure in axes.items():
            if name=='all' or 'any_named_first' not in measure:
                continue
            n=measure['any_named_first']['charts']
            result[kind]['per_axis'][name]=[n,round(measure['any_named_first']['candidate_chart_mean']*n),
                                             round(measure['fraction_named_top3']['candidate_chart_mean']*n)]
    return result


def publish(root,destination):
    v=root/'validation'
    cat=load(v/'comparison.json')['results']
    ext=load(v/'external-comparison.json')
    out={'audit':load(v/'baseline-audit.json'),'fit_counts':fitting(root),'models':{}}
    for name,x in cat.items():
        h=x['historical']['all']
        e=ext['results'][name]
        first=x['blind30']['candidate']['initial']
        revised=x['blind30']['candidate']['revised_explicit']
        out['models'][name]={
            'changed_leaders':x['top1_changed'],'confirm_labels':headline(x['confirm']['labels']),
            'confirm_peak':x['confirm']['train_only_ruler_peak']['candidate'],
            'expanded_confirm':headline(x['confirm_expanded_families']['labels']),
            'historical_peak':h['peak']['candidate'],
            'expanded_historical_peak':x['historical_expanded_families']['all']['peak']['candidate'],
            'outside_blind_families_peak':x['historical']['outside_blind_families']['peak']['candidate'],
            'historical_six_axes':h['candidate'],
            'blind30_initial':first['hits_and_denominators'],'blind30_single_axes':first['single_axis'],
            'blind30_initial_primary_top3':first['named_primary_in_top3'],
            'blind30_revised':revised['hits_and_denominators'],
            'identical_display_permission':x['blind30']['candidate']['with_permission_on_identical_display'],
            'new_family_labels':headline(e['external_confirm']),
            'nominated_mentions':headline(e['example_eval']),
            'nominated_technical_descriptions':e['named_tech_observations']}
    out['external_rows_and_families']={k:[n,ext['families_by_role'][k]] for k,n in ext['charts_by_role'].items()}
    out['validation_inputs']=load(v/'sealed.json')['input_sha256']
    out['submissions']={k:load(v/'receipts'/(k+'.json')) for k in cat if k!='S'}
    out['external_submissions']=load(v/'external-sealed.json')['roster']
    destination.write_text(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('experiment',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    publish(a.experiment.resolve(),a.output)
