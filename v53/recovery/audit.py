#!/usr/bin/env python3
"""Audit v52 pattern rankings against recovered v53 specialist memberships.
No runtime score changes; TECH residual adjustment is sensitivity analysis only.
Run: python v53/recovery/audit.py /path/to/extracted/research
"""
import csv, json, sys
from pathlib import Path
from collections import defaultdict
import numpy as np
root=Path(sys.argv[1])
src=root/'radar-v53-source'
out=root/'audit'; out.mkdir(exist_ok=True)
axes=['NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOF-LAN']
primary=[0,1,2,3,4,6]
channels=['KeyHeads','BusyHand','Retaps','GripChanges','FreshKeys','HeldContacts','ScratchHeads','ScratchRepeats','KeyboardTogether','PlatterTogether','MixedHands','ScratchHold']
def load(path):
    d={}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        k,*v=line.split('\t'); assert k not in d,(path,k); d[k]=v
    return d
cat=load(src/'v52/charts-v52.tsv'); motion=load(root/'motions.tsv'); titles=load(root/'original-titles.tsv')
assert len(cat)==6238 and cat.keys()==motion.keys()==titles.keys()
keys=sorted(cat); a=np.array([list(map(float,cat[k])) for k in keys]); m=np.array([list(map(float,motion[k])) for k in keys])
assert a.shape==(6238,13) and m.shape==(6238,365) and np.isfinite(m).all()
labels=defaultdict(set)
for line in (root/'v53-primary-membership/primary.tsv').read_text().splitlines():
    k,axis,*_=line.split('\t'); labels[k].add(axis.upper())
for k in load(root/'v53-primary-membership/scramble.tsv'): labels[k].add('SCRATCH')
for k in load(src/'v51/screens.tsv'): labels[k].add('CHORD')
score=a[:,:8]; bare=m[:,:8]; residual=m[:,105]
assert np.all((residual>=0)&(residual<=1.00000001))
trial=score.copy(); trial[:,1]*=np.sqrt(np.clip(residual,0,1))
def rank(x,i,j): return 1+sum(x[i,p]>x[i,j] for p in primary)
def top(x,i): return max(primary,key=lambda p:x[i,p])
summary={'charts':len(keys),'features_per_chart':m.shape[1],'labelled_unique':sum(bool(labels[k]) for k in keys),'multiple_positive_labels':sum(len(labels[k])>1 for k in keys),'specialist':{},'tech_dominant_before':sum(top(score,i)==1 for i in range(len(keys))),'tech_dominant_trial':sum(top(trial,i)==1 for i in range(len(keys))),'trial_changed_primary_winner':sum(top(score,i)!=top(trial,i) for i in range(len(keys)))}
summary={k:int(v) if isinstance(v,np.integer) else v for k,v in summary.items()}
for name in ['NOTES','DELAY','JACK','CHORD','SCRATCH']:
    j=axes.index(name); sel=[i for i,k in enumerate(keys) if name in labels[k]]
    summary['specialist'][name]={'n':len(sel),'top1':int(sum(rank(score,i,j)==1 for i in sel)),'top2':int(sum(rank(score,i,j)<=2 for i in sel)),'trial_top1':int(sum(rank(trial,i,j)==1 for i in sel)),'trial_top2':int(sum(rank(trial,i,j)<=2 for i in sel))}
summary['warning']='Membership is a weak positive label, not exclusive ground truth. CHORD uses only the 8 prior controls. No independent TECH labels. Trial only suppresses TECH, not a calibrated model or release. No title, grade or score record used as inference feature.'
with (out/'all_6238.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f); w.writerow(['md5','title','positive_labels',*axes,'est_hard','est_easy','primary_winner','trial_winner','tech_residual','trial_tech',*[f'no_scratch_{x}' for x in axes],*[f'{c}_{q}' for c in channels for q in ['max1','max4','max12','top10','dose','q95']]])
    for i,k in enumerate(keys): w.writerow([k,'\t'.join(titles[k]),';'.join(sorted(labels[k])),*score[i],*a[i,11:13],axes[top(score,i)],axes[top(trial,i)],residual[i],round(trial[i,1],2),*bare[i],*m[i,21:93]])
with (out/'specialist_misses.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f); w.writerow(['md5','title','positive_axis','rank_v52','rank_trial','primary_winner','score_ratio',*axes,'tech_residual'])
    rows=[]
    for i,k in enumerate(keys):
        for name in sorted(labels[k]):
            j=axes.index(name)
            if rank(score,i,j)>2: rows.append([k,'\t'.join(titles[k]),name,rank(score,i,j),rank(trial,i,j),axes[top(score,i)],score[i,j]/max(1,max(score[i,p] for p in primary)),*score[i],residual[i]])
    w.writerows(sorted(rows,key=lambda row:(row[2],row[6],row[0])))
summary['missed_positive_memberships']=len(rows)
(out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False,indent=2))
