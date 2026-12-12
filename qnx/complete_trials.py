"""Bounded recovery inside the original, still-running audio capture."""
import json
import random
import time


def confirmed(row):
    if row.get("rc") != 0 or row.get("after", 0) <= 1 or row.get("pid", 0) <= 1:
        return False
    if row["action"] == "kill":
        return row["pid"] != row["after"]
    if row["action"] == "hang":
        return (row["pid"] == row["after"] and
                row.get("resume_ns", 0) - row.get("guest_ns", 0) >=
                round(row["requested_s"] * 1_000_000) * 1000)
    return True


def finish(folder, attempts, stats, control, stream, base):
    # The seeded sequence is immutable. Only retry attempts lacking an
    # acknowledgement. Every retry keeps the original index and duration.
    pending = [row for row in attempts if not confirmed(row)]
    rng = random.Random(55502)
    rng.shuffle(pending)
    with (folder / "retries.jsonl").open("x") as sink:
        for index, prior in enumerate(pending):
            if stream.poll() is not None or index >= 200:
                break
            time.sleep(rng.uniform(.18,.6))
            before = stats()
            if before["source_blocks"] > 998000:
                break
            if before["ai_pid"] != before["ai_ready_pid"] or before["ai_pid"] <= 1:
                pending.append(prior)
                continue
            started = time.monotonic()
            row = control.request(prior["action"], prior["requested_s"], before)
            row.update(i=index+len(attempts), retry_of=prior["i"], host_s=started-base)
            print(json.dumps(row), file=sink, flush=True)
            if not confirmed(row):
                pending.append(prior)
