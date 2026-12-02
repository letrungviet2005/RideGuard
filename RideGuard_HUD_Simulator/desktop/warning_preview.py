"""PC diagnostic only; leaves EGO/target rendering and Serial navigation untouched."""
import math
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/rideguard-simulator'))
from rideguard_sim.rules import WarningV2,DEFAULTS

class WarningPreview:
    def __init__(self):
        self.reset()
    def reset(self):
        self.engine=WarningV2();self.imu=None;self.heading=0.;self.latest=None;self.previous=-1
    def feed(self,event):
        t=event.timestamp_us//1000
        if t<self.previous:self.reset()
        self.previous=t
        if event.kind=='IMU' and event.imu_sample:
            sample=event.imu_sample
            if self.imu and 0<=t-self.imu[0]<=200:self.heading+=sample.gz_dps*(t-self.imu[0])/1000
            self.imu=(t,sample);return
        if event.kind!='RADAR':return
        valid=self.imu is not None and 0<=t-self.imu[0]<=DEFAULTS['imu_stale_ms']
        ay=self.imu[1].ay_g*9.80665 if valid else 0.
        targets=[]
        for v in event.radar_targets:
            angle=math.radians(v.angle_deg)
            targets.append(dict(track_id=v.target_id,y_m=v.y_m*math.cos(angle),lateral_m=-v.y_m*math.sin(angle),angle_deg=v.angle_deg))
        self.engine.feed('HUD_CSV',event.frame_id if event.frame_id is not None else event.timestamp_us,t,targets,
            turn_left=self.heading>=self.engine.config['turn_heading_deg'] and ay>=self.engine.config['turn_accel_mps2'],
            turn_right=self.heading<=-self.engine.config['turn_heading_deg'] and ay<=-self.engine.config['turn_accel_mps2'],imu_valid=valid)
        self.latest=self.engine.result(t,('HUD_CSV',))

def open_debug(app):
    import tkinter as tk
    from tkinter import ttk
    dialog=tk.Toplevel(app.root);dialog.title('Warning V2 · PC diagnostic, không phải RESULT ESP32');dialog.geometry('1150x400')
    ttk.Label(dialog,text='Radar/HUD tracking không phụ thuộc LED. AI từng target chưa có inference độc lập; cột AI không lấy nhãn CSV.').pack()
    cols=('id','y','lat','angle','closing','ttc','blind','conflict','imu_turn','rule','ai','hybrid','reason')
    table=ttk.Treeview(dialog,columns=cols,show='headings')
    for name in cols:table.heading(name,text=name);table.column(name,width=88,stretch=True)
    table.pack(fill='both',expand=True)
    def refresh():
        if not dialog.winfo_exists():return
        table.delete(*table.get_children())
        result=app.warning_preview.latest or {}
        for v in result.get('targets',[]):
            values=[v['track_id'],round(v['y_m'],2),round(v['lateral_m'],2),v.get('angle_deg','-'),round(v['closing_mps']*3.6,2),v['ttc_s'],v['blind'],v['conflict'],v.get('imu_turn','UNKNOWN'),v['rule_prediction'],'NOT TESTED',v['rule_prediction'],v['reason_code']]
            table.insert('',tk.END,values=values)
        dialog.after(150,refresh)
    refresh()
