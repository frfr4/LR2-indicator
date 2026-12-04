"""Development-only family folds. Compare recovery contrast and endpoint fit."""
from fit_gauge import *
def main():
    c,md,pop,Y,train,fold,m,L,rich,timed=inputs()
    X,summary,F=features(L,rich)
    out=[]
    for j,name in enumerate(['easy','hard']):
        eligible=train&np.isfinite(Y[:,j])
        for weight in ([0.,.5,1.,1.5,2.,3.] if j==0 else [0.,1.]):
            B=contrasts(X) if weight else X
            for setting in [(.014,.09,.6),(.06,.24,.75),(.15,.40,.65),(.12,.10,.7),(.24,.24,.75)]:
                y=np.zeros((len(md),2))
                for k in range(5):
                    tr=eligible&(fold!=k);te=eligible&~tr
                    mu,s,A,a,price=fit(B,F[j],pop,Y[:,j],tr,m,setting,weight)
                    y[te]=kernel((B[te]-mu)*s,A,*setting[1:])@a+F[j][te]@price
                y[:,1]=stars(y[:,1],m)
                for mix in (0.,.35,.65,1.):
                    r=Y[eligible,j];pred=y[eligible]@np.array([1.-mix,mix])
                    err=np.abs(r-pred);tol=np.where(r<25,30,20)
                    strict=np.abs(np.rint(100*r)-np.rint(100*pred))<tol
                    out.append([name,len(r),weight,*setting,mix,*np.round([err.mean(),np.median(err),np.quantile(err,.90)],5),
                                sum(strict&(r<=28)),sum(r<=28)])
    with (OUT/'folds.tsv').open('w') as dst:
        w=csv.writer(dst,delimiter='\t',lineterminator='\n')
        w.writerow(['gauge','charts','contrast_weight','ridge','gamma','linear','ability_mix','MAE','MedAE','p90','strict','eligible'])
        w.writerows(out)
if __name__=='__main__':main()
