"""An ordered decomposition. Only the first and last columns are shipped scores."""
import csv,sys,gzip
from pathlib import Path
OUT=Path(__file__).resolve().parent/'results'
def main(prior,current):
    with gzip.open(OUT/'all.tsv.gz','rt') as f:
        rows=list(csv.DictReader(f,delimiter='\t'))
    with open(prior) as a,open(current) as b,(OUT/'contributions.tsv').open('w') as dst:
        w=csv.writer(dst,delimiter='\t',lineterminator='\n')
        w.writerow(['md5','title','O_unit','P_unit',*[axis+'_'+state for axis in ('JACK','CHORD')
            for state in ('O','P_actions_O_unit','P_actions_P_unit','P')]])
        for r,s,t in zip(rows,a,b,strict=True):
            md,unit=s.split()
            k,n,j0,j,c0,c=t.split()
            assert k==md==r['md5'] and float(j)==float(r['P_JACK']) and float(c)==float(r['P_CHORD'])
            ratio=float(unit)/float(n)
            w.writerow([k,r['title'],round(float(unit),6),round(float(n),6),
                        r['O_JACK'],round(ratio*float(j0),2),j0,j,r['O_CHORD'],round(ratio*float(c0),2),c0,c])
if __name__=='__main__':main(*sys.argv[1:])
