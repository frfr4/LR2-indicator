"""공개용 출처별 개수와 마디 경계 실측 집계만 생성한다."""
import argparse
import json
from pathlib import Path
from scan import digest

def report(root):
    s=json.loads((root/"scan.json").read_bytes())
    w=json.loads((root/"wiki.json").read_bytes())
    m=json.loads((root/"matched.json").read_bytes())
    actual=[r for r in m if r["convention"]=="number_is_bms_measure"]
    alternative=[r for r in m if r["convention"]=="first_bar_is_one"]
    lengths=[x['adjacent_heads'] for r in actual for x in r['physical']['boundary_direct']]
    if len(set(r["chart_sha256"] for r in m))!=1:
        raise ValueError("검토한 원본의 수 변경")
    def d(name):
        return digest((root/name).read_bytes())
    def snapshot(k):
        return digest(json.dumps(w[k],sort_keys=True).encode())
    result=dict(train_charts=s['train_charts'],train_families=s['train_families'],
                distinct_table_charts=s['charts_in_any_table'],distinct_charts_with_table_fields=s['charts_with_table_text'],
                table_and_original=s['sources'],table_snapshots=s['snapshots'],
                wiki={k:w[k] for k in ("wiki_index","eligible_insane_charts","matched_index","retrieved","wiki_exact_md5",
                     "ambiguous_or_unverified_md5","noren_exact_level_full_title","bar_candidates","also_mentions_motion","plan_sha256")},
                wiki_snapshot_sha256={k:snapshot(k) for k in ("index_hashes","chart_page_hashes")},
                localizations=dict(single_lane_mentioned=len(actual),short_two_three_handoffs=0,shared_multikey_rehits=0,
                                   explicit_four_or_more=0,charts=1,families=1,
                                   directly_repeated_strokes_each=lengths,
                                   pairs_at_boundary=sum(bool(r['physical']['boundary_keys']) for r in actual),
                                   pairs_within_last_beat=sum(r['physical']['within_last_beat_direct_pairs'] for r in actual),
                                   pairs_within_one_based_alternative=sum(bool(r['physical']['boundary_keys']) for r in alternative),
                                   matched_controls_with_boundary_rehit=sum(bool(r['comparison']['boundary_keys']) for r in actual),
                                   physical_notes_each=[r['physical']['key_heads'] for r in actual],
                                   control_notes_each=[r['comparison']['key_heads'] for r in actual],
                                   intervals_ms=[x['interval_ms'] for r in actual for x in r['physical']['boundary_direct']],
                                   duration_s=[r['physical']['duration_s'] for r in actual],
                                   full_nonempty_bars=actual[0]['nonempty_chart_bars'],
                                   all_bars_with_boundary_rehit=actual[0]['chart_bars_with_boundary_rehit'],
                                   clock=actual[0]["clock"]),
                private_results_sha256={n:d(n) for n in ("candidates.json","wiki-candidates.json","matched.json")},
                fits=0)
    return result
if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("private",type=Path)
    ap.add_argument("--verify",type=Path)
    opt=ap.parse_args()
    result=report(opt.private/"jackroles-sections-20261204")
    if opt.verify:
        if json.loads(opt.verify.read_bytes())!=result:raise ValueError('고정 공개 집계 불일치')
        print('검토 마디·원본 시계·출처 지문 일치')
    else: print(json.dumps(result,ensure_ascii=False,indent=2))
