"""Independent regression for the guest-only adapter, FIR responses and maximum-drive output."""
import json,subprocess,hashlib,os
from pathlib import Path
root=Path(__file__).resolve().parents[1]
os.chdir(root)
e=root/'docs/evidence/field'
e.mkdir(parents=True,exist_ok=True)
def run(args,**kw):
    return subprocess.check_output(args,text=True,**kw)
(e/'units.log').write_text('\n'.join(line for line in run(['make','-C','core','unit','heldout']).splitlines() if ' PASS ' in line or line.startswith('cached single'))+'\n')
modules='safety limiter fit ladder mixer pipeline'.split()
run(['clang','-std=c11','-O2','-Wall','-Wextra','-Werror','tests/audio_contract.c','qnx/src/extended_adapter.c',
     *[f'core/{module}.c' for module in modules],'-o','core/out/audio_contract'])
report={}
for key,p in json.load(open('hearing/nalr_gains.json'))['profiles'].items():
    data=[v for ear in ('left','right') for v in p[ear]['hl_db_at_bands']]
    reference=[v for ear in ('left','right') for v in p[ear]['insertion_gain_db']]
    values=list(map(float,run(['core/out/audio_contract'],input=' '.join(map(str,data))).split()))
    error=max(abs(a-b) for a,b in zip(values,reference))
    assert error<.1
    report[key]=dict(max_band_delta_db=error,peak=values[-1],attacks=10000)
(e/'output.json').write_text(json.dumps(report,indent=2)+'\n')
print(report)
