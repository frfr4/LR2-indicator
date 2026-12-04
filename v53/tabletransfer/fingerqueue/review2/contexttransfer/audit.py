"""보존 계수로만 원곡 경계·훈련부 스케일·보류 확률·가중 AUC를 재검산한다."""
import argparse
import json
from pathlib import Path

from run import HERE,equal,expit,fold,logits,np,once,table


def ranks(z,y,w):
    # 점수가 같은 블록은 그 블록 안의 양·음성 쌍에 반점을 준다.
    order=np.argsort(z,kind="stable")
    scores,truth,wt=z[order],y[order],w[order]
    acc=0.;below=0.
    for val in np.unique(scores):
        mask=scores==val
        yes=wt[mask & (truth==1)].sum();no=wt[mask & (truth==0)].sum()
        acc+=yes*(below+.5*no);below+=no
    return acc/(w[y==1].sum()*w[y==0].sum())


def audit(private,out):
    p=private/"passage-blind-20261204"
    tab={r["md5"]:[float(r["speed"]),float(r["context"])] for r in table(p/"contextfeature/features.tsv")}
    work=p/"contexttransfer"
    public=json.loads((work/"result.json").read_bytes())["labels"]
    max_grad=max_logit=max_metric=0.;checked=0
    for label,score in public.items():
        a=json.loads((work/(label+"-fits.json")).read_bytes())
        f=np.array(a["family"]);y=np.array(a["class_indicator"]);training=np.array(a["is_train"])
        cv=np.array([fold(k) for k in f]);assert np.array_equal(cv,a["fold"])
        saved=np.array(a["predicted_log_odds"]);replay=np.full_like(saved,np.nan)
        counts=np.zeros_like(saved,dtype=int)
        x=np.log1p(np.array([tab[k] for k in a["keys"]]))
        for r in a["fits"]:
            j=r["fold"];n=r["inputs"]
            use=training&(cv!=j) if j<4 else training
            val=training&(cv==j) if j<4 else ~training
            assert not set(f[use])&set(f[val])
            w=equal(f[use]);center=w@x[use,:n];sd=np.sqrt(w@(x[use,:n]-center)**2)
            assert np.allclose(center,r["center"],atol=1e-14,rtol=0.)
            assert np.allclose(np.where(sd>0,sd,1.),r["scale"],atol=1e-14,rtol=0.)
            z=logits(r,x[use,:n]);e=w*(expit(z)-y[use])
            grad=np.r_[e.sum(),((x[use,:n]-center)/r["scale"]).T@e+.1*np.array(r["coefficient"][1:])]
            max_grad=max(max_grad,float(np.abs(grad).max()))
            replay[val,n-1]=logits(r,x[val,:n]);counts[val,n-1]+=1
            checked+=1
        assert (counts==1).all()
        max_logit=max(max_logit,float(np.abs(replay-saved).max()))
        for key,mask in (("development_oof",training),("prior_selection",~training)):
            for j,nm in enumerate(("speed_only","speed_and_context")):
                w=equal(f[mask]);z=replay[mask,j];prob=expit(z);truth=y[mask]
                calc=(ranks(z,truth,w), np.average((prob-truth)**2,weights=w),
                      np.average(-np.log(np.where(truth,prob,1.-prob)),weights=w))
                vals=[score[key][nm][u] for u in ("auc","brier","log_loss")]
                max_metric=max(max_metric,float(np.max(np.abs(np.array(calc)-vals))))
    assert checked==20 and max_grad<1e-10 and max_metric<1e-12 and max_logit<1e-13
    report=dict(checked_fits=checked,new_fits=0,max_gradient=max_grad,max_prediction_diff=max_logit,
                max_metric_diff=max_metric,family_overlap=0)
    once(work/"audit.json",report)
    if out:once(out,report)
    print("20개 보존 적합의 원곡 격리·스케일·정상조건·가중 순위 검산")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("private",type=Path);p.add_argument("--public",type=Path)
    a=p.parse_args();audit(a.private.resolve(),a.public)
