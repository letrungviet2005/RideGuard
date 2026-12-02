import dataclasses
import hashlib
import json
from pathlib import Path
import shutil
import time
import pytest
from rideguard_sim.ml.stream import sensor_events,check_split,Event,stream_digest
from rideguard_sim.ml.features import FEATURES,snapshots
from rideguard_sim.ml.inference import load_trusted,Engine
from rideguard_sim.ml.bridge import Bridge,match_result
from rideguard_sim.ml.evaluation import metrics
from rideguard_sim.ml.dataset_replay import DatasetReplay
from rideguard_sim.session import Session

ROOT=Path(__file__).resolve().parents[2]
CONFIG=ROOT/'ai/configs/sensor-lab.json'
DATA=ROOT/'data/RideGuard_Synthetic_v1'
HAS_DATA=DATA.exists()


@pytest.fixture
def bundle():
    if not (ROOT/'.local/ai/synthetic-v1/model.joblib').exists():pytest.skip('Local trained artifact required')
    return load_trusted(ROOT,CONFIG)


@pytest.mark.skipif(not HAS_DATA,reason='Local ignored dataset required')
def test_manifest_groups_are_disjoint_and_children_cannot_cross():
    manifest=json.loads((DATA/'sessions.json').read_text())
    assert check_split(manifest)==dict(train=80,validation=20,test=20)
    manifest[0]['parameter_group']=10
    with pytest.raises(ValueError,match='crosses'):check_split(manifest)


@pytest.mark.skipif(not HAS_DATA,reason='Local ignored dataset required')
def test_inference_never_opens_label_or_oracle_and_keeps_empty_drop_distinction(monkeypatch):
    original=Path.open;opened=[]
    def guarded(path,*args,**kwargs):
        assert 'oracle' not in path.name and 'labels' not in path.name
        opened.append(path.name);return original(path,*args,**kwargs)
    monkeypatch.setattr(Path,'open',guarded)
    events=sensor_events(DATA/'sessions/RG00_00')
    frames=[e for e in events if e.kind=='RADAR_FRAME']
    assert frames and all(not e.wire_fields()['targets'] for e in frames)
    assert len(frames)<740  # real dropped frames omitted, not fabricated OK/0
    assert set(opened)=={'imu.csv','radar_frames.csv','radar_targets.csv'}
    with pytest.raises(dataclasses.FrozenInstanceError):events[0].timestamp_us=123
    imu=next(e for e in events if e.kind=='IMU')
    assert imu.wire_fields()['timestamp_ms']==imu.timestamp_us//1000


@pytest.mark.skipif(not HAS_DATA,reason='Local ignored dataset required')
def test_batch_incremental_feature_prediction_parity_and_future_causality(bundle):
    events=sensor_events(DATA/'sessions/RG10_03');events=tuple(dataclasses.replace(e,session_id='test') for e in events)
    engine=Engine(bundle,'test');online=[];index=0
    stamps=list(range(0,2200000,50000))
    for stamp in stamps:
        batch=[]
        while index<len(events) and events[index].timestamp_us<=stamp:batch.append(events[index]);index+=1
        online.extend(engine.advance(batch,stamp))
    all_batch=list(snapshots(events,stamps,bundle['config']))
    prefix=list(snapshots(events[:index],stamps,bundle['config']))
    assert all_batch==prefix  # appending the future does not change past features
    assert len(FEATURES)==32
    for result,(_,sides) in zip(online,all_batch):
        for lower,upper in [('left','LEFT'),('right','RIGHT')]:
            x,reason=sides[upper]
            expected=str(bundle['model'].predict([x])[0]) if reason=='READY' else 'UNKNOWN'
            assert result[lower]['level']==expected and result[lower]['reason_code']==reason
    assert engine.count==index


def test_time_matching_rejects_wrong_session_old_timestamp_unknown():
    rule=dict(session_id='new',t_ms=1000,left={'level':'HIGH'},right={'level':'NONE'})
    ai=dict(rule,t_ms=1100)
    assert match_result(rule,[ai],'new') is None
    assert match_result(rule,[dict(ai,t_ms=1000,session_id='old')],'new') is None
    assert match_result(dict(rule,paused=True),[rule],'new') is None
    assert match_result(rule,[dict(rule,left={'level':'UNKNOWN'})],'new') is None
    assert match_result(rule,[dict(rule,t_ms=1025)],'new')['delta_ms']==25


def test_model_missing_corrupt_or_wrong_schema_has_no_none_fallback(tmp_path):
    out=tmp_path/'.local/ai/model';out.mkdir(parents=True)
    config=json.loads(CONFIG.read_text());config['artifacts']='.local/ai/model'
    cfg=tmp_path/'config.json';cfg.write_text(json.dumps(config))
    with pytest.raises(FileNotFoundError):load_trusted(tmp_path,cfg)
    (out/'model.joblib').write_bytes(b'not a pickle')
    (out/'trusted-model.json').write_text(json.dumps({'sha256':'0'*64}))
    with pytest.raises(ValueError,match='MODEL_HASH'):load_trusted(tmp_path,cfg)
    import joblib
    joblib.dump(dict(schema='wrong',features=[],config=config),out/'model.joblib')
    (out/'trusted-model.json').write_text(json.dumps({'sha256':hashlib.sha256((out/'model.joblib').read_bytes()).hexdigest()}))
    with pytest.raises(ValueError,match='MODEL_SCHEMA'):load_trusted(tmp_path,cfg)


def test_quality_unknown_after_stale_and_warm_up(bundle):
    event=Event.from_message(dict(type='IMU',session_id='q',seq=1,t_ms=0,
        ax_mps2=0,ay_mps2=0,az_mps2=9.80665,gx_dps=0,gy_dps=0,gz_dps=0))
    engine=Engine(bundle,'q');results=engine.advance([event],1100000)
    assert results[0]['left']['reason_code']=='WARM_UP'
    assert results[-1]['left']['level']=='UNKNOWN' and results[-1]['left']['reason_code']=='IMU_STALE'


@pytest.mark.skipif(not HAS_DATA,reason='Local ignored dataset required')
def test_same_stream_sent_once_pause_reset_and_hash(tmp_path):
    class Link:
        baud=921600
        def __init__(self):self.messages=[]
        def send(self,message):self.messages.append(message)
        def close(self):pass
    session=Session(tmp_path);session.dataset=DatasetReplay(DATA,'RG10_03')
    session.playback_speed=.5;session.radar.config.max_targets=3;link=Link();session.link=link
    received=[];session.sensor_observer=lambda events,t:received.extend(events)
    try:
        session.start();session.pending=None;session.state='RUNNING'
        for _ in range(50):session.step(.005)
        count=len(received);position=session.dataset.index
        session.state='PAUSED';session.step(.5)
        assert len(received)==count and session.dataset.index==position
        session.state='RUNNING'
        while not session.replay_finished:session.step(.005)
        actual=[Event.from_message(m) for m in link.messages if m['type'] in ('IMU','RADAR_FRAME')]
        assert actual==received
        assert stream_digest(actual)==stream_digest(session.dataset.events)
        old=session.envelope.session;session.pending=None;session.start()
        assert old!=session.envelope.session and session.dataset.index==0
    finally:session.close()


def test_event_metrics_count_episodes_not_rows_and_keep_early_warning():
    rows=[dict(session_id='a',side='LEFT',timestamp_ms=t,label='HIGH' if 100<=t<=250 else 'NONE',
               prediction='HIGH' if 50<=t<=300 else 'NONE',oracle_time_to_overlap_s=str((1000-t)/1000)) for t in range(0,500,50)]
    m=metrics(rows)['events']
    assert m['high_episodes']==m['hit_episodes']==m['predicted_high_episodes']==1
    assert m['false_high_episodes']==0
    assert m['alert_minus_oracle_high_s']==[-.05]
    assert m['alert_minus_overlap_s']==[-.95]


def test_real_subprocess_bridge_uses_frozen_model_without_ui_thread(bundle):
    bridge=Bridge(ROOT,'bridge-test')
    try:
        bridge.submit([],0);deadline=time.monotonic()+10
        while not bridge.latest and not bridge.error and time.monotonic()<deadline:
            bridge.poll();time.sleep(.02)
        assert bridge.error is None and bridge.ready and bridge.latest['session_id']=='bridge-test'
        assert bridge.latest['left']['level']=='UNKNOWN'
        assert bridge.tx.maxsize==256 and bridge.rx.maxsize==512
        bridge.latest_wall=time.monotonic()-2
        assert bridge.visible(0,'RUNNING') is None
        assert bridge.visible(0,'PAUSED') is None
    finally:bridge.close()
    assert bridge.process.poll() is not None


def test_numeric_track_ids_do_not_predict_and_radars_never_merge_history():
    from rideguard_sim.ml.features import Features
    config=json.loads(CONFIG.read_text())
    def calculate(track):
        f=Features(config)
        for stamp in (0,65):
            for radar,y in [('LEFT',10-stamp/65),('RIGHT',30)]:
                e=Event.from_message(dict(type='RADAR_FRAME',session_id='tracks',seq=stamp+1,t_ms=stamp,radar_id=radar,
                    targets=[dict(track_id=track,y_m=y,angle_deg=-5,associated=1)]))
                f.ingest(e)
        return f.at(65000,'LEFT')[0]
    a=calculate(1);b=calculate(253)
    assert a==b
    assert a[0]==2 and a[4]==pytest.approx(1/.065)
    assert a[5]==2  # two samples of the LEFT track, never four merged samples


def test_ai_queue_overflow_is_an_explicit_failure_not_silent_drop():
    import queue
    bridge=Bridge.__new__(Bridge)
    bridge.error=None;bridge.session_id='bounded';bridge.tx=queue.Queue(maxsize=1);bridge.peak_queue=0
    bridge.tx.put({'already':'queued'})
    with pytest.raises(RuntimeError,match='AI_BACKLOG'):bridge.submit([],0)
    assert bridge.tx.qsize()==1 and bridge.error


def test_fresh_imu_but_missing_radar_is_unknown(bundle):
    def imu(t,seq):return Event.from_message(dict(type='IMU',session_id='r',seq=seq,t_ms=t,
        ax_mps2=0,ay_mps2=0,az_mps2=9.80665,gx_dps=0,gy_dps=0,gz_dps=0))
    engine=Engine(bundle,'r');result=engine.advance([imu(0,1),imu(1000,2)],1000000)[-1]
    assert result['left']['reason_code']=='RADAR_STALE' and result['left']['level']=='UNKNOWN'
