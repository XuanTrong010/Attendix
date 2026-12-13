"""Protocol/math tests only: these numbers are not recognition accuracy results."""
import json
import pytest
from ai_engine.security_evaluate import load_protocol, metrics


def test_metrics_have_explicit_denominators_and_count_multiface_attacks():
    rows=[]
    for expected,predicted,attack,accepted in ((1,1,'bona_fide',True),(1,2,'bona_fide',True),
            (None,1,'bona_fide',True),(None,None,'bona_fide',False),
            (1,None,'print',True),(1,None,'screen',False)):
        rows.append(dict(expected=expected,predicted=predicted,attack=attack,accepted=accepted,trial=str(len(rows)),ms=10))
    result=metrics(rows)
    assert result['false_accept_rate']==.5
    assert result['false_reject_rate']==.5
    assert result['spoof_accept_rate']==.5
    assert metrics([])['false_accept_rate'] is None


def test_protocol_requires_rights_before_reading_photos(tmp_path):
    manifest=tmp_path/'protocol.json'
    manifest.write_text(json.dumps({'rights_confirmed':False}))
    with pytest.raises(ValueError):load_protocol(manifest)


def test_protocol_refuses_enrollment_probe_overlap(tmp_path):
    for index in range(6):(tmp_path/f'{index}.jpg').write_bytes(f'synthetic non-photo {index}'.encode())
    data={'rights_confirmed':True,'identities':[{'id':'p1','enroll':['0.jpg','1.jpg','2.jpg']},
          {'id':'p2','enroll':['3.jpg','4.jpg','5.jpg']}],
          'probes':[{'path':'0.jpg','attack':'bona_fide','condition':'normal','trial_id':'t1','expected_id':'p1'}]}
    manifest=tmp_path/'protocol.json';manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError):load_protocol(manifest)


def test_protocol_refuses_paths_outside_dataset(tmp_path):
    manifest=tmp_path/'protocol.json'
    manifest.write_text(json.dumps({'rights_confirmed':True,'identities':[{'id':'p1','enroll':['../private.jpg','a.jpg','b.jpg']}]}))
    with pytest.raises(ValueError):load_protocol(manifest)


def test_only_same_labelled_attack_trial_may_repeat_probe_bytes(tmp_path):
    for index in range(7):(tmp_path/f'{index}.jpg').write_bytes(f'owned synthetic test {index}'.encode())
    data={'rights_confirmed':True,'identities':[{'id':'p1','enroll':['0.jpg','1.jpg','2.jpg']},
          {'id':'p2','enroll':['3.jpg','4.jpg','5.jpg']}],
          'probes':[{'path':'6.jpg','attack':'video','condition':'normal','trial_id':'t1','expected_id':'p1'}]*2}
    manifest=tmp_path/'protocol.json';manifest.write_text(json.dumps(data))
    assert len(load_protocol(manifest)[1])==2
    data['probes']=[dict(data['probes'][0],path='0.jpg')]
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError):load_protocol(manifest)
