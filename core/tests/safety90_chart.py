"""Self-contained chart from saved evidence only; no signal evaluation."""
from pathlib import Path
import json
CORE=Path(__file__).resolve().parents[1];V=CORE/'validation/safety90'
d=json.loads((V/'development.json').read_text())['summary'];b=json.loads((V/'baseline_expanded_development.json').read_text());x=json.loads((V/'expanded_development.json').read_text());h=json.loads((V/'final_heldout.json').read_text())['summary']
rows=[('DEV: original',9,d['false_alarms_per_hour']),('DEV: expanded',b['false_alarms_per_hour'],x['false_alarms_per_hour']),('Held-out',19,h['false_alarms_per_hour'])]
body=''
for name,old,new in rows:
 body+=f'<div class="row"><span>{name}</span><div class="track"><i class="goal"></i><div class="bar old" style="width:{old/40*85}%"><span>{old}</span></div><div class="bar new" style="width:{new/40*85}%"><span>{new}</span></div></div></div>'
html='''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>
html,body{margin:0;background:transparent}body{color:var(--foreground);font-family:var(--font-sans)}.legend{display:flex;gap:18px;flex-wrap:wrap;color:var(--muted-foreground);font-size:12px;margin:14px 0 20px}.dot{display:inline-block;width:8px;height:8px;margin-right:5px;border-radius:50%}.old{background:var(--chart-1)}.new{background:var(--chart-2)}.row{display:grid;grid-template-columns:110px minmax(0,1fr);gap:12px;align-items:center;font-size:13px;margin-bottom:20px}.track{position:relative;height:36px}.bar{height:13px;border-radius:3px;min-width:1px;margin:3px 0;position:relative}.bar span{position:absolute;left:calc(100% + 5px);top:-1px;font:12px var(--font-mono)}.goal{position:absolute;top:0;bottom:0;left:21.25%;border-left:1px dashed var(--destructive)}.note{font-size:12px;color:var(--muted-foreground);line-height:1.5;border-top:1px solid var(--border);padding-top:12px}strong{font-size:14px}
</style></head><body><strong>Observed false alert episodes per hour</strong><div class="legend"><span><i class="dot old"></i>Saved starting detector</span><span><i class="dot new"></i>Frozen candidate</span><span>Dashed: limit10/hour</span></div>BODY<p class="note">Development and held-out data are separate. Each finite source pool is repeated/cropped to one hour. The held-out set was scored exactly once after freezing; this is an observed playback count, not a guaranteed future alert rate.</p></body></html>'''.replace('BODY',body)
(V/'comparison.html').write_text(html)
