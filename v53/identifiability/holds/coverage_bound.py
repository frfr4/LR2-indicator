"""새 입력이 영향을 주는 행만 고칠 수 있을 때 실제 S 오차의 가능한 감소량."""
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
study=json.loads((HERE.parent/'holdstudy/result.json').read_text())
for split,data in study['partitions'].items():
    for lamp,regions in data['metrics'].items():
        total=regions['all']
        possible=regions['hold_active']
        base=total['models']['S']
        active=possible['models']['S']
        n=total['n']
        left=(base['sum_abs_cents']-active['sum_abs_cents'])/(100*n)
        best=base.get('strict_hits',0)+possible.get('strict_eligible',0)-active.get('strict_hits',0)
        upper=f", 엄격 적중은 최대 {best}/{total['strict_eligible']}" if lamp!='gap' else ''
        print(f"{split} {lamp}, 영향 가능 {possible['n']}/{n}, 이 구간 오차가 0일 때 전체 MAE {left:.5f}{upper}")
