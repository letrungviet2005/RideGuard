import json
from pathlib import Path
import pytest
from rideguard_sim.ml.comparison import read_log,align,export_comparison,summarize
from rideguard_sim.ml.suite_report import report_suite


def test_report_export_is_read_only_and_does_not_fabricate_reference(tmp_path):
    log=tmp_path/'raw.jsonl'
    r=dict(session_id='one',type='RESULT',t_ms=1000,left={'level':'HIGH'},right={'level':'NONE'})
    a=dict(r,type='AI',left={'level':'NONE'})
    log.write_text('\n'.join(json.dumps(x) for x in [dict(direction='RX',message=r),dict(direction='AI',message=a)]))
    before=log.read_bytes();rules,ai,sid=read_log(log)
    rows=align(rules,ai,session_id=sid,end_ms=1100);s=export_comparison(rows,tmp_path/'report')
    assert log.read_bytes()==before
    assert s['scoring']['common_valid_cells']==0 and s['scoring']['predictors']['ai']['accuracy'] is None
    assert s['disagreement_cells']==1
    assert (tmp_path/'report/aligned.csv').exists() and (tmp_path/'report/disagreements.csv').exists()


def test_log_cannot_mix_sessions(tmp_path):
    p=tmp_path/'mixed.jsonl'
    p.write_text('\n'.join(json.dumps(dict(direction='RX',message=dict(type='RESULT',session_id=s))) for s in ['a','b']))
    with pytest.raises(ValueError,match='multiple sessions'):read_log(p)


def test_accuracy_uses_reference_not_agreement():
    r=dict(session_id='s',t_ms=1000,left={'level':'HIGH'},right={'level':'NONE'})
    rows=align([r],[r],{(1000,'left'):'NONE',(1000,'right'):'HIGH'},'s',end_ms=1050)
    summary=summarize(rows)
    assert summary['disagreement_cells']==0
    for m in summary['scoring']['predictors'].values():
        assert m['accuracy']==0 and m['high_false_cells']==1 and m['high_missed_cells']==1


def test_raw_old_board_heartbeat_is_scoped_by_session_start(tmp_path):
    path=tmp_path/'session.jsonl'
    rows=[dict(direction='RX',message=dict(type='RESULT',session_id='old',t_ms=0)),
          dict(direction='TX',message=dict(type='SESSION_START',session_id='new')),
          dict(direction='RX',message=dict(type='RESULT',session_id='new',t_ms=1000)),
          dict(direction='AI',message=dict(type='AI',session_id='new',t_ms=1000)),
          dict(direction='RX',message=dict(type='RESULT',session_id='old',t_ms=2000))]
    path.write_text('\n'.join(json.dumps(r) for r in rows))
    rules,ai,sid=read_log(path)
    assert sid=='new' and len(rules)==len(ai)==1


def test_twenty_session_report_requires_complete_frozen_evidence(tmp_path,monkeypatch):
    from rideguard_sim.ml import suite_report
    config=tmp_path/'config.json';config.write_text(json.dumps(dict(dataset='dataset')))
    dataset=tmp_path/'dataset';dataset.mkdir();manifest=[]
    for group in range(12):
        for scene in range(10):
            manifest.append(dict(session_id=f'RG{group:02d}_{scene:02d}',parameter_group=group,
                split='train' if group<8 else 'validation' if group<10 else 'test'))
    (dataset/'sessions.json').write_text(json.dumps(manifest))
    expected=[m['session_id'] for m in manifest if m['split']=='test']
    raw=tmp_path/'raw';raw.mkdir();frozen={'model':'1'*64}
    (raw/'plan.json').write_text(json.dumps(dict(sessions=expected,protected_before=frozen)))
    progress=dict(status='PASS',completed=expected[:-1],protected_after=frozen)
    (raw/'progress.json').write_text(json.dumps(progress))
    monkeypatch.setattr(suite_report,'protected_hashes',lambda *args:frozen)
    with pytest.raises(ValueError,match='incomplete'):report_suite(tmp_path,config,raw,tmp_path/'incomplete')
    assert not (tmp_path/'incomplete').exists()
    for sid in expected:
        folder=raw/sid;folder.mkdir();labels=dataset/'sessions'/sid;labels.mkdir(parents=True)
        (labels/'labels.csv').write_text('timestamp_ms,side,label\n1000,LEFT,HIGH\n1000,RIGHT,NONE\n')
        rule=dict(type='RESULT',session_id=sid,t_ms=1000,left={'level':'HIGH'},right={'level':'NONE'})
        ai=dict(rule,type='AI',left={'level':'NONE'})
        rows=[dict(direction='TX',message=dict(type='SESSION_START',session_id=sid)),dict(direction='RX',message=rule),dict(direction='AI',message=ai)]
        (folder/'2026-session.jsonl').write_text('\n'.join(json.dumps(r) for r in rows))
        (folder/'summary.json').write_text(json.dumps(dict(parser_errors_max=0,common_sensor_events=1,actual_sensor_writes=1,
            expected_sha256='1'*64,pc_sha256='1'*64,ai_sha256='1'*64,simulation_duration_s=1.05)))
    progress['completed']=expected;(raw/'progress.json').write_text(json.dumps(progress))
    report=report_suite(tmp_path,config,raw,tmp_path/'report')
    score=report['aggregate']['scoring']
    assert report['completed']==20 and score['common_valid_cells']==40
    assert score['predictors']['esp32']['high_missed_cells']==0
    assert score['predictors']['ai']['high_missed_cells']==20
    assert len((tmp_path/'report/session-summary.csv').read_text().splitlines())==81
    monkeypatch.setattr(suite_report,'protected_hashes',lambda *args:{'model':'different'})
    with pytest.raises(ValueError,match='hashes differ'):report_suite(tmp_path,config,raw,tmp_path/'changed')
