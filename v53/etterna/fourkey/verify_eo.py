"""공식 곡·차트·팩 연결과 배속 1.0 등록을 재확인한다.

python -S v53/etterna/fourkey/verify_eo.py
python -S v53/etterna/fourkey/verify_eo.py --online --cache /tmp/eo-check
"""

import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
API = 'https://api.etternaonline.com/api'


def read_tsv(path):
    with path.open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream, delimiter='\t'))


def fetch(path, cache):
    filename = re.sub(r'[^A-Za-z0-9.-]', '_', path) + '.json'
    target = cache / filename if cache else None
    if target and target.is_file():
        return json.loads(target.read_bytes())
    request = Request(f'{API}/{path}', headers={
        'Accept': 'application/json', 'User-Agent': 'Mozilla/5.0 (OpenLR2 chart audit)',
    })
    for attempt in range(3):
        time.sleep(1.2)
        try:
            with urlopen(request, timeout=25) as response:
                data = json.load(response)
            if target:
                temporary = target.with_suffix('.tmp')
                temporary.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
                temporary.replace(target)
            return data
        except HTTPError as error:
            if error.code != 429 or attempt == 2:
                raise
            time.sleep(int(error.headers.get('Retry-After') or 60))
    raise RuntimeError(path)


def verify(online, cache):
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
    rows = read_tsv(HERE / 'eo.tsv')
    assert rows, '빈 EO 대조표'
    rating_sources = {(r['pack_id'], r['chartkey']) for r in read_tsv(HERE / 'ratings.tsv')}
    pack_songs = {}
    song_charts = {}
    seen = set()
    for row in rows:
        ck = row['chartkey']
        source_type, source_id = row['source_pack'].split(':')
        pid, sid, cid = (int(row[k]) for k in ('eo_pack', 'song_id', 'chart_id'))
        identity = (row['source_pack'], pid, sid, cid)
        assert re.fullmatch(r'X[0-9a-f]{40}', ck) and identity not in seen, identity
        seen.add(identity)
        assert row['url'] == f'https://etternaonline.com/songs/{sid}/{cid}/1', identity
        assert row['keys'] == '4' and Decimal(row['rate']) == 1 and Decimal(row['eo_overall']).is_finite(), identity
        if source_type == 'smo':
            assert (source_id, ck) in rating_sources, identity
        else:
            assert source_type == 'eo' and int(source_id) == pid, identity
        if not online:
            continue
        if pid not in pack_songs:
            members = set()
            page = 1
            while True:
                data = fetch(f'packs/{pid}/songs?limit=100&page={page}', cache)
                for song in data['data']:
                    for chart in song['difficulties']:
                        members.add((song['id'], chart['id'], chart['keys']))
                if page >= data['meta']['last_page']:
                    break
                page += 1
            pack_songs[pid] = members
        assert (sid, cid, 4) in pack_songs[pid], identity
        if sid not in song_charts:
            song_charts[sid] = {c['id']: c for c in fetch(f'songs/{sid}/charts', cache)['data']}
        chart = song_charts[sid][cid]
        assert chart['key'] == ck and chart['keys'] == 4, identity
        assert Decimal(chart['overall']) == Decimal(row['eo_overall']), identity
        assert any(Decimal(str(r['rate'])) == 1 for r in chart['rates']), identity
    print(f'{len(rows)}행, {len({r["chartkey"] for r in rows})}개 차트키 검산. '
          + ('공식 API 응답 포함.' if online else '로컬 표 및 미러 차트키 대조.'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--online', action='store_true', help='공식 API 응답까지 확인')
    parser.add_argument('--cache', type=Path, help='공식 응답을 보존할 선택 경로')
    args = parser.parse_args()
    verify(args.online, args.cache)
