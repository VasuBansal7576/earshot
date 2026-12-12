"""Read only the latest generation of a rotating guest trace."""
import json


def current(rows):
    # Restarting Earshot resets IDs, but may leave the previous rotation on disk.
    # Walk backward from the last tick. A valid rotation has adjacent IDs.
    start=len(rows)
    while start:
        if start<len(rows) and rows[start-1]['id']+1!=rows[start]['id']:
            break
        start-=1
    return rows[start:]


def source_rows(lines,before,after,expected):
    records=current([json.loads(x) for x in lines])
    chosen=[x for x in records if before < x['id'] <= after and not x['host_repeat']]
    if [x['seq'] for x in chosen]!=list(range(expected)):
        raise ValueError(f'Incomplete or mixed source trace: {len(chosen)} ticks, expected {expected}')
    return chosen


def last_session(rows, expected):
    """Extract the latest full source connection, including its held ticks."""
    generation=current(rows)
    if not generation or not generation[-1].get('session'):
        raise ValueError('No session stamp')
    session=generation[-1]['session']
    start=len(generation)
    while start and generation[start-1].get('session')==session:
        start-=1
    result=generation[start:]
    if [r['seq'] for r in result if not r['host_repeat']]!=list(range(expected)):
        raise ValueError('Partial or mixed source connection')
    return result
