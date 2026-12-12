"""Exercise the isolated sound card and export the verified recording series."""
import argparse
from datetime import datetime, timezone
from pathlib import Path

from analyze import SERIES, collate
from trial import FIELD, ROOT, run


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--folder',type=Path,help='New folder for raw QEMU recordings and logs')
    args=parser.parse_args()
    base=args.folder or ROOT/'bridge/out/sound'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    base.mkdir(parents=True,exist_ok=False)
    for name in SERIES:
        run(base/name,name[:-1],True,int(name[-1]))
    collate(base,FIELD/'sound.json')
    print('Reconciled all seven transfers. Raw recordings stored in',base)
    import sys
    sys.path.insert(0,str(ROOT/'web'))
    from sound_card import export
    export(base)


if __name__=='__main__':
    main()
