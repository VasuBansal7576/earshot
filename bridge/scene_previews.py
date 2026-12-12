"""Generate the input overview used while the live guest is idle."""
import json
import numpy as np
import live

previews = {}
for name in (*live.SCENES, *live.MEETING, *live.spatial.DEMOS, "readers"):
    data = np.frombuffer(live.Stream(name).room, "<f4")
    previews[name] = [round(float(np.max(abs(part)))*1000) for part in np.array_split(data,144)]
(live.ROOT / "site/listen/scene-previews.js").write_text(
    "window.scenePreviews=" + json.dumps(previews,separators=(",",":")) + ";\n")
