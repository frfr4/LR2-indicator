"""Family folds for the change to the ruler and device sensitivity of estimates."""
from axis_r import *
from scipy.stats import spearmanr
from report_r import emit,rows
def main():
    c,md,pop,Y,train,fold,m,L,rich,timed=inputs()
    d,_,ids,_,_,_=radar_inputs()
    dev=development_set(d)[ids];goal=reference(d.hard[ids])
    p,w=evidence(traces(md,timed),L[timed])
    x=np.array([r[1:9] for r in parent()],float)[ids]
    rep=[]
    for name,settings in [('Q',None),('independent_rhythm',((.94,.03,.02,.01),.03,1.)),
                          ('full',((.96,.01,.02,.01),.02,1.)),('R',((.96,.01,.02,.01),.02,.75))]:
        y=x.copy()
        if settings:
            for k in range(5):
                tr=dev&(fold[ids]!=k);te=dev&(fold[ids]==k)
                assert not set(c.family[ids][tr])&set(c.family[ids][te])
                y[te]=transform(x[te],p[te],w[te],*fit(x,p,w,tr,goal,*settings))
        for label,sel in [('all',dev),('low',dev&(d.hard[ids]<6)),('upper',dev&(d.hard[ids]>=24))]:
            e=abs(y[sel].max(1)-goal[sel])
            rep.append([name,label,len(e),*np.round([e.mean(),np.median(e),np.quantile(e,.9)],4),sum(e>100)])
    emit('axis_folds.tsv',['model','dev_group','n','MAE','MedAE','p90','gt100'],rep)
    # These are paired mechanical simulations. They are not device labels
    # on human players, nor inputs to either model.
    layouts=rows(HERE.parent/'risk/results/hand-layouts.tsv.gz')
    assert len(layouts)==2600
    catalog={r['md5']:r for r in rows(OUT/'lamps.tsv.gz')}
    report=[]
    for device in ('keyboard','platter'):
        for center in '01':
            for hand in '01':
                sample=[r for r in layouts if (r['device'],r['center_hand'],r['scratch_hand'])==(device,center,hand)]
                assert len({r['md5'] for r in sample})==len(sample)==325
                for lamp in ['easy','hard']:
                    capacity=[float(r[lamp+'_capacity']) for r in sample]
                    corr=[spearmanr(capacity,[float(catalog[r['md5']][v+'_'+lamp]) for r in sample]).statistic for v in 'QR']
                    report.append([device,center,hand,lamp,len(sample),*np.round(corr,5)])
    emit('layouts.tsv',['device','center_hand','scratch_hand','lamp','charts','Q_spearman','R_spearman'],report)
if __name__=='__main__':main()
