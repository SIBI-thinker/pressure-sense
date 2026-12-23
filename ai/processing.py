import numpy as np

def calculate_threshold(body_weight_kg, permitted_percent):
    return body_weight_kg * permitted_percent / 100.0 * 9.81

def emg_rms(values):
    x = np.asarray(values, dtype=float)
    return float(np.sqrt(np.mean(x*x)))

def gait_metrics(t, force):
    t=np.asarray(t); force=np.asarray(force)
    if len(force)<3: return {"steps":0,"step_time_s":0.0,"gait_cycle_s":0.0}
    th=force.mean()+0.35*force.std()
    peaks=[]
    for i in range(1,len(force)-1):
        if force[i]>th and force[i]>=force[i-1] and force[i]>=force[i+1]:
            if not peaks or t[i]-t[peaks[-1]]>0.35: peaks.append(i)
    step=float(np.mean(np.diff(t[peaks]))) if len(peaks)>=2 else 0.0
    return {"steps":len(peaks),"step_time_s":step,"gait_cycle_s":step*2}

def status(mean_force, threshold, rms, step_time):
    if mean_force < .75*threshold: return "UNDER-LOADING"
    if mean_force > 1.10*threshold: return "OVERLOADING"
    if rms > .75: return "ABNORMAL MUSCLE ACTIVITY"
    if step_time and step_time < .35: return "ABNORMAL GAIT"
    return "WITHIN TARGET"
