"""Rebuild player supervision on alternative family partitions. No individual outputs leave the workspace."""
from common import *
from players_fit import joined,ability,borrowed,official_entries

def main():
    d=load();Y=d['Y'];dev=d['dev'];md=d['md']
    ref=official_entries(Path('entries.json'))
    discr=np.array([ref[k]['chartDiscrimination'] if k in ref else 0. for k in md])
    u,i,v=joined(d);rows=[]
    for repeat in [1,2,3]:
        fold=folds(d,repeat)
        for f in range(5):
            use=dev&(fold!=f)
            assert not set(d['family'][use])&set(d['family'][~use])
            result={}
            for j,lamp in enumerate(['easy','hard']):
                b=np.array([ref[k]['clearDifficulty'][lamp] if use[a] and np.isfinite(Y[a,j]) else 0. for a,k in enumerate(md)])
                anchors=use&np.isfinite(Y[:,j]);passed=v>=(2+2*j)
                x,n=ability(u,i,passed,discr,b,anchors)
                who=use&~np.isfinite(Y[:,j])
                label,c,ok,slope,info=borrowed(d,u,i,passed,who,x,n)
                assert not np.isfinite(label[~who]).any()
                result[lamp]=np.c_[label,c,info,slope]
                rows.append([repeat,f,lamp,anchors.sum(),np.isfinite(label).sum(),(n>=8).sum(),sum(dev&~use&np.isfinite(Y[:,j]))])
            buf=io.BytesIO()
            np.savez(buf,**result,fold=fold)
            atomic(auxpath(repeat,f),buf.getvalue())
            print(*rows[-1],flush=True)
    save('partitions.tsv',['repeat','fold','lamp','anchors','borrowed','players','validation'],rows)
if __name__=='__main__':main()
