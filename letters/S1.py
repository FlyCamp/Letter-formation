import numpy as np
import time
import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.high_level_commander import HighLevelCommander
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie

# ===================== PATH GENERATION =====================
def bezier_curve(p0, p1, p2, p3, num_points=50):
    t_vals = np.linspace(0, 1, num_points)
    curve = (1 - t_vals)[:, None] ** 3 * p0 \
          + 3 * (1 - t_vals)[:, None] ** 2 * t_vals[:, None] * p1 \
          + 3 * (1 - t_vals)[:, None] * t_vals[:, None] ** 2 * p2 \
          + t_vals[:, None] ** 3 * p3
    return curve

def letter_S(width=0.4, height=0.9):
    """Generate a 3D path for letter S in X-Z plane (Y fixed at 0)."""
    w = width
    h = height

    # Top arc: right-top to middle-left
    top_arc = bezier_curve(
        np.array([ w/2, 0, h]),          # start top-right
        np.array([ w/2, 0, h*0.9]),      # control 1
        np.array([-w/2, 0, h*0.65]),     # control 2
        np.array([-w/2, 0, h*0.45]),     # middle-left
        num_points=50
    )

    # Bottom arc: middle-left to bottom-right
    bottom_arc = bezier_curve(
        np.array([-w/2, 0, h*0.45]),     # start middle-left
        np.array([-w/2, 0, h*0.2]),      # control 1
        np.array([ w/2, 0, h*0.05]),     # control 2
        np.array([ w/2, 0, 0.05]),       # bottom-right
        num_points=50
    )

    # Lead-in from hover to S start
    lead_in = np.linspace(
        np.array([0.0, 0.0, 0.3]),
        top_arc[0],
        5
    )

    return np.vstack((lead_in, top_arc, bottom_arc[1:]))

def rotate_points(points, yaw_deg):
    yaw = np.deg2rad(yaw_deg)
    R = np.array([
        [np.cos(yaw), -np.sin(yaw), 0],
        [np.sin(yaw),  np.cos(yaw), 0],
        [0, 0, 1]
    ])
    return points @ R.T

# ===================== GEOFENCE =====================
GEOFENCE = {
    'x_min': -2.5, 'x_max': 2.5,    
    'y_min': -2.5, 'y_max': 2.5,
    'z_min': -1.05, 'z_max': 2.0
}

def within_geofence(point):
    x, y, z = point
    return (GEOFENCE['x_min'] <= x <= GEOFENCE['x_max'] and
            GEOFENCE['y_min'] <= y <= GEOFENCE['y_max'] and
            GEOFENCE['z_min'] <= z <= GEOFENCE['z_max'])

# ===================== LANDING =====================
def smooth_land(commander: HighLevelCommander, current_pos, steps=30, duration=3.0):
    x, y, z = current_pos
    z_vals = np.linspace(z, 0.05, steps)
    for z_val in z_vals:
        commander.go_to(x, y, z_val, 0, duration / steps)
        time.sleep(duration / steps)
    commander.land(0.05, 2.0)
    time.sleep(2.0)

# ===================== PATH GENERATOR =====================
def generate_letter_S_path(width=0.4, height=0.9, yaw_deg=0, start_pos=(0,0,0.3), commander=None):
    path = letter_S(width, height)
    path_rot = rotate_points(path, yaw_deg)
    path_final = path_rot + np.array(start_pos)

    # Pre-flight geofence check
    for p in path_final:
        if not within_geofence(p):
            print(f"[!] Geofence breach at {p}, aborting.")
            if commander is not None:
                smooth_land(commander, p)
            return None
    return path_final

# ===================== FLIGHT SCRIPT =====================
URI = 'radio://0/80/2M/E7E7E7E7E7'

if __name__ == '__main__':
    cflib.crtp.init_drivers()

    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        commander = scf.cf.high_level_commander
        commander.takeoff(0.3, 2.0)
        time.sleep(2.0)

        path = generate_letter_S_path(width=0.4, height=0.9, yaw_deg=0, start_pos=(0,0,0.3), commander=commander)
        if path is not None:
            for pt in path:
                commander.go_to(pt[0], pt[1], pt[2], 0, 0.3)
                time.sleep(0.3)
            print("Letter S completed. Landing...")
            smooth_land(commander, path[-1])
        else:
            print("Mission aborted due to geofence breach.")
