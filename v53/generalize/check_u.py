"""Reuse the decoder, gauge and layout controls without touching S/T result paths."""
import sys
from pathlib import Path
from install_u import HERE, cache_table

sys.path.insert(0, str(HERE.parent / 'rounds'))


def main(mode, args):
    if mode == 'catalog':
        from check_native import main as test_catalog
        test_catalog(*args, here=HERE, cache=cache_table, tag='U')
    else:
        import layout_controls
        import gauge_controls
        checks = {'layout': layout_controls, 'total': gauge_controls}
        module = checks[mode]
        module.HERE = HERE
        module.main(*args)


if __name__ == '__main__':
    main(sys.argv[1], [Path(s).resolve() for s in sys.argv[2:]])
