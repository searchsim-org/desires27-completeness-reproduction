"""Print the recorded calls and both judgments for a perspective."""
import argparse,json
from records import records

def find(track,prefix):
    found=[d for d in records(track) if d['id'].startswith(prefix)]
    if len(found)!=1:raise ValueError('Use a unique question ID prefix')
    return found[0]

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--track',default='balanced')
    p.add_argument('--id',default='6a4221038f76')
    p.add_argument('--position',default='0')
    p.add_argument('--answer',default='')
    p.add_argument('--additional',action='store_true')
    a=p.parse_args()
    d=find(a.track,a.id)
    if a.additional:
        print(json.dumps(d['additional'],indent=2))
    else:
        if a.position not in d['references']:p.error('Unknown reference ID')
        for k,c in d['calls'].items():
            key=c['answer']
            if key not in d['judgments']['gemma'] or not key.startswith(a.answer):continue
            votes={j:v[key].get(a.position,[0]) for j,v in d['judgments'].items()}
            print(json.dumps(dict(call=k,answer=key,votes=votes)))
