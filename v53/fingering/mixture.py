"""Retain the validated share of the older gauge model."""
from fit_s import *
from select_s import criterion
def main():
    d=load();dev=d['dev'];y=d['Y'][dev];m=d['m']
    def cv(name,blend):
        with np.load('s_cv_'+name+'.npz') as raw:
            return predict([raw['e'][dev],raw['h'][dev]],m,*blend)
    a=cv('R',(.65,.5,.5));b=cv('robust1',BLEND)
    rows=[]
    for i in range(11):
        weight=i/10.
        pred=weight*a+(1.-weight)*b
        rows.append([weight,round(criterion(pred,y),6),*metric(pred,y)])
    write('mixture.tsv',['R_share','selection_loss',*METRICS],rows)
    assert min(rows,key=lambda v:v[1])[0]==.2
if __name__=='__main__':main()
