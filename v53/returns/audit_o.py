"""Secondary checks. No individual player data, chart files or classification inputs to scoring."""
from baseline_o import *
from report_l import panel
from probe import read

def main():
    d,tab,ids,m,n,solo=inputs()
    after=table(OUT/'charts-v53o.tsv.gz')
    timed=np.zeros(len(tab),bool);timed[ids]=True
    n,o=[np.array([r[1:9] for r in t.values()],float) for t in (tab,after)]
    review=d.p.any(1)&timed
    jack=np.zeros_like(d.p);jack[:,3]=True
    chord=np.zeros_like(d.p);chord[:,4]=True
    arm,mention=panels(d)
    final=blind(d)&select(d)
    groups=[
        ('single_table',solo,d.tags),('single_JACK',solo&d.tags[:,3],jack),
        ('single_NOTES',solo&d.tags[:,0],d.tags),('single_DELAY',solo&d.tags[:,2],d.tags),
        ('single_SCRATCH',solo&d.tags[:,5],d.tags),
        ('single_with_comment',solo&(d.tags&mention).any(1),d.tags),
        ('arm_only',final&arm&~d.tags.any(1),chord|jack),
        ('comment_only',final&~arm&~d.tags.any(1)&mention.any(1),mention),
        ('all_timed_arm',arm&timed,chord|jack),
        ('all_timed_table_JACK',timed&d.tags[:,3],jack),
        ('all_timed_table_CHORD',timed&d.tags[:,4],chord),
        ('user_single_JACK',review&d.p[:,3]&(d.p.sum(1)==1),jack),
        ('user_single_CHORD',review&d.p[:,4]&(d.p.sum(1)==1),chord),
        ('user_including_JACK',review&d.p[:,3],jack),('user_including_CHORD',review&d.p[:,4],chord)]
    rows=[]
    for label,sel,allowed in groups:
        assert np.all(timed[sel])
        rows.append(panel(d,n[:,PRIMARY],o[:,PRIMARY],label,sel,allowed))
    write(OUT/'panels.tsv',['cohort','charts','families',*[v+'_'+s for v in ('N','O') for s in ('top1','top2','within80','tie')],'gains','losses','change_pp','resample_low','resample_high'],rows)
    # A joint list does not state that both actions must tie for first.
    # Track margins as well as winners for the single-action user reviews.
    for j in (3,4):
        sel=review&d.p[:,j]&(d.p.sum(1)==1)
        for name,z in [('N',n),('O',o)]:
            gap=z[sel,j]-z[sel,7-j]
            print(name,NAMES[j],len(gap),'margin min/median',min(gap),np.median(gap))
    rows=[]
    for r in read(ROOT.parent/'risk/results/matched-players.tsv.gz'):
        if r['lamp']!='hard' or r['population']!='1000_players_each' or float(r['cost_factor'])!=1.5:continue
        i,j=[d.index[r[k]] for k in ('costly','comparison')]
        assert timed[i] and timed[j]
        observed=int(r['comparison_only_clear'])-int(r['costly_only_clear'])
        gaps=[round(z[i].max()-z[j].max(),2) for z in (n,o)]
        active=any(z[k].argmax() in (3,4) for z in (n,o) for k in (i,j))
        rows.append([d.keys[i],d.keys[j],int(r['shared_players']),observed,*gaps,int(active)])
    write(OUT/'player-pairs.tsv',['costly','comparison','shared_players','clear_difference','N_peak_gap','O_peak_gap','return_axis_led_either'],rows)
    for sel in (rows,[r for r in rows if r[-1]]):
        print('player pairs',len(sel),sum(r[3]!=0 for r in sel),*[sum(r[3]*r[j]>0 for r in sel) for j in (4,5)])
    old=np.array([r[1:9] for r in tab.values()],float)
    old[ids]=m
    winners=[z[:,PRIMARY].argmax(1) for z in (old,n,o)]
    sel=timed&(winners[0]==3)&(winners[1]==4)
    print('M JACK > N CHORD > O',np.bincount(winners[2][sel],minlength=6))
    trace=[]
    for i in np.where(timed)[0]:
        if not ((winners[1][i]!=winners[2][i]) or np.max(abs(o[i,3:5]-n[i,3:5]))>=100):continue
        trace.append([d.keys[i],d.c.titles[i],d.stats[i]['walkure_hard'],int(d.players[i]),
           *[NAMES[a[i]] for a in winners],*n[i,3:5],*o[i,3:5],*np.round(o[i,3:5]-n[i,3:5],2)])
    write(OUT/'large-changes.tsv',['md5','title','HARD','players','M','N','O','N_JACK','N_CHORD','O_JACK','O_CHORD','delta_JACK','delta_CHORD'],sorted(trace,key=lambda r:-max(map(abs,r[-2:]))))
if __name__=='__main__': main()
