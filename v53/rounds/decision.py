"""Write one comparison after evaluation. Do not refit on excluded families."""
from common import *
def rows(name,out):
    with (out/name).open() as file:return list(csv.DictReader(file,delimiter='\t'))
def compare(out=OUT,tag='T'):
    comparisons=[]
    for r in rows('lamp_errors.tsv',out):
        if r['outside_group']=='all':
            comparisons.append((r['lamp']+'_mae',r['S_mae'],r[tag+'_mae']))
    for r in rows('players.tsv',out):
        if r['group']=='all':
            comparisons.append((r['lamp']+'_brier',r['S_brier'],r[tag+'_brier']))
    for r in rows('unrated.tsv',out):
        comparisons.append((r['lamp']+'_unrated_brier',r['S_brier'],r[tag+'_brier']))
    assert len(comparisons)==7
    regressions=[label for label,a,b in comparisons if float(b)>float(a)]
    return {'baseline':'S','candidate':json.loads((out/'frozen.json').read_text())['id'],
        'keep':'S' if regressions else tag,'larger_errors':regressions,
        'comparison':{k:[float(a),float(b)] for k,a,b in comparisons}}
def main():
    dump(OUT/'decision.json',compare())
    print((OUT/'decision.json').read_text())
if __name__=='__main__':main()
