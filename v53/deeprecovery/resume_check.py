"""마지막 회차 중간에서 멈춘 계산을 별도 복사본에서 복구해 이력을 대조한다."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile

from campaign import run
from movement_inputs import common


def main():
    root=Path(sys.argv[1]).resolve()
    model=json.loads((root/'model.json').read_text())
    cache=root/model['screen_sha256']
    lines=(cache/'screen.jsonl').read_bytes().splitlines(keepends=True)
    assert len(lines)==model['rounds']
    with tempfile.TemporaryDirectory(dir=root) as directory:
        private=Path(directory)
        subset=private/cache.name
        subset.mkdir()
        for k in range(5):
            (subset/f'base_0_{k}.npz').symlink_to(cache/f'base_0_{k}.npz')
        other=subset/'screen.jsonl'
        other.write_bytes(b''.join(lines[:-1])+lines[-1][:len(lines[-1])//2])
        run(private,root/'exposure.tsv',screen_only=True)
        original=(cache/'screen.jsonl').read_bytes()
        assert other.read_bytes()==original
        common.dump(root/'resume.json',{'completed_rounds':len(lines)-1,'partial_round_recomputed':len(lines),
                    'settings_recomputed':model['width'],'history_sha256':hashlib.sha256(original).hexdigest()})

if __name__=='__main__':
    main()
