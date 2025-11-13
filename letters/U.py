import numpy as np
import time
import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.high_level_commander import HighLevelCommander
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig

# ===================== PATH GENERATION =====================

def bezier_curve(p0, p1, p2, p3, num_points=50):
    t = np.linspace(0, 1, num_points)[:, None]
    return (1 - t)**3 * p0 + 3*(1 - t)**2 * t * p1 + 3*(1 - t) * t**2 * p2 + t**3 * p3

def letter_U(width=0.5, height=1.0, bottom_z=0.2, dip=0.0):
    """
    Generate a proper U shape:
    - left stem: from top to bottom
    - bottom curve: Bézier curve dipping slightly (dip) below bottom_z
    - right stem: from bottom to top
    """
    w = width
    h = height
    dip_z = max(bottom_z - dip, 0.05)  # keep above minimum safe altitude

    # Left stem
    left_stem = np.linspace([ -w/2, 0.0, h ], [ -w/2, 0.0, bottom_z ], 30)

    # Bottom curve (proper U dip)
    bottom_curve = bezier_curve(
        np.array([ -w/2, 0.0, bottom_z ]),
        np.array([ -w/4, 0.0, dip_z ]),
        np.array([  w/4, 0.0, dip_z ]),
        np.array([  w/2, 0.0, bottom_z ]),
        num_points=50
    )

    # Right stem
    right_stem = np.linspace([ w/2, 0.0, bottom_z ], [ w/2, 0.0, h ], 30)

    return np.vstack((left_stem, bottom_curve, right_stem))

def rotate_points(points, yaw_deg):
    yaw = np.deg2rad(yaw_deg)
    R = np.array([
        [ np.cos(yaw), -np.sin(yaw), 0 ],
        [ np.sin(yaw),  np.cos(yaw), 0 ],
        [ 0, 0, 1 ]
    ])
    return points @ R.T

# ===================== GEOFENCE =====================

GEOFENCE = {'x_min': -1.0, 'x_max': 1.0,
            'y_min': -1.0, 'y_max': 1.0,
            'z_min': -1.05, 'z_max': 1.5}

def within_geofence(point):
    x, y, z = point
    return (GEOFENCE['x_min'] <= x <= GEOFENCE['x_max'] and
            GEOFENCE['y_min'] <= y <= GEOFENCE['y_max'] and
            GEOFENCE['z_min'] <= z <= GEOFENCE['z_max'])

# ===================== LANDING =====================

def smooth_land(commander: HighLevelCommander, current_pos, steps=20, duration=2.0):
    x, y, z = current_pos
    z_vals = np.linspace(z, 0.0, steps)
    for z_val in z_vals:
        commander.go_to(x, y, z_val, 0, duration / steps)
        time.sleep(duration / steps)
    commander.land(0.0, 2.0)
    time.sleep(2.0)

# ===================== LIVE GEOFENCE MONITOR =====================

_abort_flag = {'abort': False}
_live_commander = {'cmd': None}

def start_position_monitor(cf, commander):
    _live_commander['cmd'] = commander
    log_conf = LogConfig(name='Position', period_in_ms=100)
    log_conf.add_variable('stateEstimate.x', 'float')
    log_conf.add_variable('stateEstimate.y', 'float')
    log_conf.add_variable('stateEstimate.z', 'float')

    def _pos_cb(ts, data, logconf):
        if _abort_flag['abort']:
            return
        x = float(data['stateEstimate.x'])
        y = float(data['stateEstimate.y'])
        z = float(data['stateEstimate.z'])
        if not within_geofence((x, y, z)):
            print(f"[!] Geofence violated: x={x:.2f}, y={y:.2f}, z={z:.2f}")
            _abort_flag['abort'] = True
            if _live_commander['cmd'] is not None:
                smooth_land(_live_commander['cmd'], (x, y, z))

    cf.log.add_config(log_conf)
    if log_conf.valid:
        log_conf.data_received_cb.add_callback(_pos_cb)
        log_conf.start()
        return log_conf
    else:
        print("[!] Position LogConfig invalid; geofence monitor disabled.")
        return None

# ===================== MAIN PATH GENERATOR =====================

def generate_letter_U(width=0.5, height=1.0, yaw_deg=0, start_pos=(0,0,0.3), commander=None):
    path = letter_U(width, height, bottom_z=0.2, dip=0.1)
    path_rot = rotate_points(path, yaw_deg)
    path_final = path_rot + np.array(start_pos)

    # Pre-flight geofence check
    for p in path_final:
        if not within_geofence(p):
            print(f"[!] Planned geofence breach at {p}, aborting before flight.")
            if commander is not None:
                smooth_land(commander, p)
            return None
    return path_final

# ===================== FLIGHT SCRIPT =====================

URI = 'radio://0/80/2M/E7E7E7E7E7'

if __name__ == '__main__':
    cflib.crtp.init_drivers()

    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        cf = scf.cf
        commander = cf.high_level_commander

        # Takeoff
        commander.takeoff(0.3, 2.0)
        time.sleep(2.0)

        # Start geofence monitoring
        pos_log = start_position_monitor(cf, commander)

        # Generate U path
        path = generate_letter_U(width=0.5, height=1.0, yaw_deg=0,
                                 start_pos=(0,0,0.3), commander=commander)

        # Execute path
        if path is not None and not _abort_flag['abort']:
            for pt in path:
                if _abort_flag['abort']:
                    print("[✘] Abort triggered. Stopping path execution.")
                    break
                commander.go_to(pt[0], pt[1], pt[2], 0, 0.2)
                time.sleep(0.2)

        # Land safely
        if not _abort_flag['abort'] and path is not None:
            print("Letter U completed. Hovering...")
            time.sleep(1.0)
            smooth_land(commander, path[-1])
        else:
            print("Mission aborted due to geofence violation.")

        if pos_log is not None:
            try:
                pos_log.stop()
            except Exception:
                pass
