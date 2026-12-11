"""Compact, reproducible data for the static measurement page. No raw audio or local paths."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
E=ROOT/'docs/evidence/full'
read=lambda name:json.loads((E/name).read_text())
def main():
    rows=read('load.json')
    assert len(rows)==6
    fields=('ladder','received','name','trace_records','drops','target_si_snr_db','max_rtt_ms','elapsed_over_12ms')
    stats={'load':[{name:r[name] for name in fields} for r in rows]}
    stats['speech']=[read(file)[model]['speech']['mean_db'] for file,model in [('separation.json','big'),('guided.json','big5'),('mlp.json','mlp5')]]
    stats['paired']={}
    for name in ['balanced','balanced_live']:
        for label,item in read(name+'.json').items():
            stats['paired'].setdefault(label,[]).append([item['n'],*item['mean_db']])
    for name in ['endurance','voice_rooms']:
        if not (E/(name+'.json')).exists():continue
        data=read(name+'.json')
        if name=='endurance':
            if 'trace_rows' not in data:continue
            data={key:data[key] for key in ['blocks','kills','hangs','zero_pcm','seq_errors','finish_interval_ms_p50_p99_max','kill_windows_over_12ms','retries']}
        stats[name]=data
    stats['gate']=[{k:r[k] for k in ('id','title','result','detail')} for x in (E/'gate.jsonl').read_text().splitlines() for r in [json.loads(x)]]
    (ROOT/'site/listen/measurements.js').write_text('window.measurements='+json.dumps(stats,separators=(',',':'),allow_nan=False)+';\n')
if __name__=='__main__':main()
