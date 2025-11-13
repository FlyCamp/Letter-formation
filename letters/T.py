import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers
import numpy as np

URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')

# ===================== LETTER T (Y–Z plane) =====================
LETTER_T_YZ = [
    (0.0, 0.0, 0.2),   # Takeoff/start
    (0.0, 0.0, 0.7),   # Vertical stem top
    (0.0, 0.35, 0.7),  # Right end of top bar
    (0.0, -0.35, 0.7), # Left end of top bar
    (0.0, 0.0, 0.7),   # Back to center of bar
    (0.0, 0.0, 0.2)    # Down vertical stem
]

# ===================== GEOFENCE =====================
GEOFENCE = {
    'x_min': -1.0, 'x_max': 1.0,
    'y_min': -1.0, 'y_max': 1.0,
    'z_min': -1.0,  'z_max': 1.2,
}

abort_flight = False

# ===================== CALLBACK =====================
def pos_callback(timestamp, data, logconf):
    global abort_flight
    x, y, z = data['stateEstimate.x'], data['stateEstimate.y'], data['stateEstimate.z']
    if not (GEOFENCE['x_min'] <= x <= GEOFENCE['x_max'] and
            GEOFENCE['y_min'] <= y <= GEOFENCE['y_max'] and
            GEOFENCE['z_min'] <= z <= GEOFENCE['z_max']):
        if not abort_flight:
            print(f"[!] Geofence violated: x={x:.2f}, y={y:.2f}, z={z:.2f}")
        abort_flight = True

# ===================== MOVEMENT HELPERS =====================
def send_position(cf, x, y, z, yaw=0.0, duration=0.3):
    start = time.time()
    while time.time() - start < duration:
        cf.commander.send_position_setpoint(x, y, z, yaw)
        time.sleep(0.05)

def smooth_land(cf, start_z=0.7, end_z=0.05, steps=40, hold_time=0.02):
    print("[↓] Soft landing...")
    for i in range(steps):
        z = start_z - (start_z - end_z) * (i / steps)
        cf.commander.send_position_setpoint(0.0, 0.0, z, 0.0)
        time.sleep(hold_time)
    cf.commander.send_hover_setpoint(0.0, 0.0, 0.0, 0.0)
    time.sleep(0.5)
    cf.commander.send_stop_setpoint()

def interpolate_points(start, end, num=5):
    return [tuple(np.linspace(s, e, num)) for s, e in zip(start, end)]

# ===================== FLIGHT SEQUENCE =====================
def fly_letter(cf: Crazyflie):
    global abort_flight

    # Logging for geofence monitoring
    log_conf = LogConfig(name='Position', period_in_ms=100)
    log_conf.add_variable('stateEstimate.x', 'float')
    log_conf.add_variable('stateEstimate.y', 'float')
    log_conf.add_variable('stateEstimate.z', 'float')
    cf.log.add_config(log_conf)
    if log_conf.valid:
        log_conf.data_received_cb.add_callback(pos_callback)
        log_conf.start()
    else:
        print("[!] LogConfig invalid.")
        return

    print("[↑] Takeoff to start...")
    send_position(cf, *LETTER_T_YZ[0], duration=2.0)

    for i in range(1, len(LETTER_T_YZ)):
        start = LETTER_T_YZ[i-1]
        end = LETTER_T_YZ[i]
        # Interpolate for smooth motion
        num_steps = max(int(np.linalg.norm(np.array(end) - np.array(start)) / 0.05), 1)
        for t in range(1, num_steps + 1):
            if abort_flight:
                print("[✘] Aborting due to geofence violation.")
                smooth_land(cf, start_z=start[2])
                return
            x = start[0] + (end[0] - start[0]) * t / num_steps
            y = start[1] + (end[1] - start[1]) * t / num_steps
            z = start[2] + (end[2] - start[2]) * t / num_steps
            send_position(cf, x, y, z, duration=0.15)

    print("[→] Hovering at last point...")
    send_position(cf, *LETTER_T_YZ[-1], duration=1.0)
    print("[↓] Landing...")
    smooth_land(cf, start_z=LETTER_T_YZ[-1][2])

    log_conf.stop()

# ===================== MAIN =====================
def main():
    init_drivers()
    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        fly_letter(scf.cf)

if __name__ == '__main__':
    main()
