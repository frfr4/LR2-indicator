"""Write one comparison after evaluation. Do not refit on excluded families."""
from common import *
def rows(name):
    with (OUT/name).open() as file:return list(csv.DictReader(file,delimiter='\t'))
def main():
    comparisons=[]
    for r in rows('lamp_errors.tsv'):
        if r['outside_group']=='all':
            comparisons.append((r['lamp']+'_mae',r['S_mae'],r['T_mae']))
    for r in rows('players.tsv'):
        if r['group']=='all':
            comparisons.append((r['lamp']+'_brier',r['S_brier'],r['T_brier']))
    for r in rows('unrated.tsv'):
        comparisons.append((r['lamp']+'_unrated_brier',r['S_brier'],r['T_brier']))
    assert len(comparisons)==7
    regressions=[label for label,a,b in comparisons if float(b)>float(a)]
    dump(OUT/'decision.json',{'baseline':'S','candidate':json.loads((OUT/'frozen.json').read_text())['id'],
        'keep':'S' if regressions else 'T','larger_errors':regressions,
        'comparison':{k:[float(a),float(b)] for k,a,b in comparisons}})
    print((OUT/'decision.json').read_text())
if __name__=='__main__':main()
