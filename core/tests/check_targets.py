"""Report acceptance separately from runtime/unit correctness. No threshold tuning."""
import json
from pathlib import Path
CORE=Path(__file__).resolve().parents[1]
OUT=CORE/'out'
STUDY=CORE/'validation/safety90'
current_study=(STUDY/'outcome.json').exists() and json.loads((STUDY/'outcome.json').read_text())['promoted']
checks=[]
for name in ['development','heldout']:
    record=(STUDY/('development.json' if name=='development' else 'final_heldout.json')) if current_study else OUT/(name+'_safety_events.json')
    s=json.loads(record.read_text())['summary']
    print(f'criteria evaluated against saved {record}; no audio rescore')
    def check(label,value,limit,upper=True):
        passed=value is not None and (value<=limit if upper else value>=limit)
        checks.append({'set':name,'criterion':label,'value':value,'limit':limit,'passed':passed})
        print(f'{name} {label} value={value} limit={limit}: {"PASS" if passed else "FAIL"}')
    check('detection_rate',s['detection_rate'],.99,False)
    check('false_alarms_per_hour',s['false_alarms_per_hour'],10)
    for kind in ['wail','yelp','hilo']:
        check(kind+'_p50_s',s['classes'][kind]['p50_latency_s'],1)
        check(kind+'_p99_s',s['classes'][kind]['p99_latency_s'],2)
    check('T3_p50_s',s['classes']['T3']['p50_latency_s'],1.6)
(OUT/'latency_acceptance.json').write_text(json.dumps(checks,indent=2)+'\n')
raise SystemExit(0 if all(c['passed'] for c in checks) else 1)
