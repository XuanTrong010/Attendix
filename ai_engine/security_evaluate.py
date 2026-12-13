"""Consent-gated, disjoint enrollment/probe evaluation. No faces or vectors logged."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from .pipeline import FaceEngine
from .schemas import FaceEngineError

CONDITIONS = {'normal', 'low_light', 'bright', 'angle', 'blur'}
ATTACKS = {'bona_fide', 'print', 'screen', 'video'}


def metrics(rows):
    known = [r for r in rows if r['attack'] == 'bona_fide' and r['expected'] is not None]
    unknown = [r for r in rows if r['attack'] == 'bona_fide' and r['expected'] is None]
    attacks = [r for r in rows if r['attack'] != 'bona_fide']
    trial = defaultdict(list)
    for row in rows:
        trial[row['trial']].append(row['predicted'])
    times = sorted(r['ms'] for r in rows)
    return {'known_probes':len(known), 'unknown_probes':len(unknown), 'attack_probes':len(attacks),
            'false_accept_rate':sum(r.get('accepted',r['predicted'] is not None) for r in unknown)/len(unknown) if unknown else None,
            'false_reject_rate':sum(r['predicted'] != r['expected'] for r in known)/len(known) if known else None,
            'spoof_accept_rate':sum(r.get('accepted',r['predicted'] is not None) for r in attacks)/len(attacks) if attacks else None,
            'median_ms':median(times) if times else None,
            'p95_ms':times[min(len(times)-1, int(len(times)*.95))] if times else None,
            'trials':len(trial), 'unstable_trials':sum(len(set(values))>1 for values in trial.values())}


def load_protocol(manifest):
    data=json.loads(manifest.read_text(encoding='utf-8'))
    if data.get('rights_confirmed') is not True:
        raise ValueError('Rights/consent confirmation is required.')
    base=manifest.parent.resolve()
    seen={}
    def photo(name, repeat_key=None):
        path=base/name
        if path.is_symlink() or not path.resolve().is_relative_to(base) or path.suffix.lower() not in ('.jpg','.jpeg','.png'):
            raise ValueError('Invalid dataset path.')
        content=path.read_bytes()
        if not 0<len(content)<=10*1024*1024:
            raise ValueError('Invalid dataset image size.')
        fingerprint=hashlib.sha256(content).digest()
        if fingerprint in seen and (repeat_key is None or seen[fingerprint] != repeat_key):
            raise ValueError('Dataset overlap/replayed identical enrollment or probe file.')
        seen[fingerprint]=repeat_key
        return {'data':content,'mime_type':'image/png' if path.suffix.lower()=='.png' else 'image/jpeg'}
    identities={}
    for row in data.get('identities',[]):
        if row['id'] in identities or not 3<=len(row['enroll'])<=5:
            raise ValueError('Need unique pseudonyms with 3–5 enrollment captures.')
        identities[row['id']]=[photo(name) for name in row['enroll']]
    if len(identities)<2:
        raise ValueError('At least two consented identities are required.')
    probes=[];trials={}
    for row in data.get('probes',[]):
        if row.get('attack') not in ATTACKS or row.get('condition') not in CONDITIONS or not row.get('trial_id'):
            raise ValueError('Each probe needs attack, condition and trial_id labels.')
        if row.get('expected_id') is not None and row['expected_id'] not in identities:
            raise ValueError('Unknown expected identity label.')
        labels=(row.get('expected_id'),row['attack'],row['condition'])
        if row['trial_id'] in trials and trials[row['trial_id']] != labels:
            raise ValueError('A trial must retain the same identity/attack/condition labels.')
        trials[row['trial_id']]=labels
        repeat_key=(row['attack'],row['trial_id'],row['condition']) if row['attack']!='bona_fide' else None
        probes.append((row,photo(row['path'],repeat_key)))
    if not probes:
        raise ValueError('Independent held-out probes are required.')
    return identities,probes


def main(argv=None):
    parser=argparse.ArgumentParser(description='Evaluate matching/PAD exposure; NOT EVALUATED without authorized data.')
    parser.add_argument('--manifest',type=Path,required=True)
    args=parser.parse_args(argv)
    try:
        identities,probes=load_protocol(args.manifest)
    except (OSError,ValueError,KeyError,TypeError):
        print(json.dumps({'status':'NOT EVALUATED','reason':'Missing/invalid authorized and disjoint dataset.','metrics':None}))
        return 2
    engine=None
    try:
        from backend.app.config import settings
        from backend.app.services.ai_runtime import model_path,DETECTOR,RECOGNIZER
        threshold=float(settings.face_threshold)
        if not -1<=threshold<=1:
            raise ValueError('Invalid configured threshold.')
        import cv2,os
        cv2.setNumThreads(max(1,min(4,int(os.getenv('AI_CPU_THREADS','1')))))
        engine=FaceEngine(detector_path=str(model_path(settings.face_detector_path,DETECTOR)),
                          recognizer_path=str(model_path(settings.face_recognizer_path,RECOGNIZER)))
        candidates=[];ids={name:i+1 for i,name in enumerate(identities)}
        for name,images in identities.items():
            profile=engine.register_profile(images)
            candidates.append({'student_id':ids[name],'model_version':profile['model_version'],'embedding':profile['embedding']})
        rows=[]
        for frame_id,(labels,image) in enumerate(probes,1):
            start=perf_counter()
            try:
                result=engine.recognize_frame({'frame_id':frame_id,**image},candidates,threshold=threshold)
                matches=[f['student_id'] for f in result['faces'] if f['status']=='matched']
            except FaceEngineError:
                matches=[]
            rows.append({'expected':ids.get(labels.get('expected_id')),'predicted':matches[0] if len(matches)==1 else None,
                         'accepted':bool(matches),
                         'attack':labels['attack'],'condition':labels['condition'],'trial':labels['trial_id'],'ms':(perf_counter()-start)*1000})
        print(json.dumps({'status':'MEASURED_ON_SUPPLIED_DATASET','threshold':threshold,'liveness_implemented':False,
              'coverage':{'missing_attack_types':sorted(ATTACKS-{r['attack'] for r in rows}),
                          'missing_conditions':sorted(CONDITIONS-{r['condition'] for r in rows})},
              'definitions':{'false_accept_rate':'Unknown bona-fide probes matched to any gallery ID / unknown probes.',
                             'false_reject_rate':'Known probes not correctly identified, including wrong-ID/quality failures / known probes.',
                             'spoof_accept_rate':'Attack probes matched to any gallery ID / attack probes. This does not implement PAD.'},
              'metrics':metrics(rows),'by_condition':{c:metrics([r for r in rows if r['condition']==c]) for c in sorted({r['condition'] for r in rows})},
              }, indent=2))
        return 0
    except (FaceEngineError,OSError,ValueError):
        print(json.dumps({'status':'NOT EVALUATED','reason':'Engine or dataset quality validation failed.','metrics':None}))
        return 2
    finally:
        if engine:engine.close()


if __name__=='__main__':
    raise SystemExit(main())
