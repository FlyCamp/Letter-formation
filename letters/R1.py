import numpy as np
import time
import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.high_level_commander import HighLevelCommander
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie

# ===================== PATH GENERATION =====================
def bezier_curve(p0, p1, p2, p3, num_points=60):
    """Generates cubic Bézier curve points."""
    t_vals = np.linspace(0, 1, num_points)
    curve = (1 - t_vals)[:, None] ** 3 * p0 \
          + 3 * (1 - t_vals)[:, None] ** 2 * t_vals[:, None] * p1 \
          + 3 * (1 - t_vals)[:, None] * t_vals[:, None] ** 2 * p2 \
          + t_vals[:, None] ** 3 * p3
    return curve

def letter_R(width=0.5, height=1.0):
    """Generates a 3D path for letter R in X-Z plane (Y fixed at 0)."""
    vertical_stem = np.linspace(
        np.array([-width/2, 0.0, 0.0]),
        np.array([-width/2, 0.0, height]),
        40
    )
    top_stroke = np.linspace(
        np.array([-width/2, 0.0, height]),
        np.array([width/2, 0.0, height]),
        30
    )
    top_loop = bezier_curve(
        np.array([width/2, 0.0, height]),
        np.array([width/2, 0.0, height * 0.75]),
        np.array([0.0, 0.0, height * 0.75]),
        np.array([-width/2, 0.0, height * 0.5]),
        num_points=30
    )
    diagonal_leg = np.linspace(
        np.array([-width/2, 0.0, height * 0.5]),
        np.array([width/2, 0.0, 0.0]),
        40
    )
    return np.vstack((vertical_stem, top_stroke, top_loop, diagonal_leg))

def rotate_points(points, yaw_deg):
    """Rotates a set of points around Z-axis."""
    yaw = np.deg2rad(yaw_deg)
    R = np.array([
        [np.cos(yaw), -np.sin(yaw), 0],
        [np.sin(yaw),  np.cos(yaw), 0],
        [0, 0, 1]
    ])
    return points @ R.T

# ===================== GEOFENCE =====================
GEOFENCE = {
    'x_min': -1.0, 'x_max': 1.0,
    'y_min': -1.0, 'y_max': 1.0,
    'z_min': 0.05, 'z_max': 1.5  # Lifted floor to avoid scraping
}

def within_geofence(point):
    x, y, z = point
    return (GEOFENCE['x_min'] <= x <= GEOFENCE['x_max'] and
            GEOFENCE['y_min'] <= y <= GEOFENCE['y_max'] and
            GEOFENCE['z_min'] <= z <= GEOFENCE['z_max'])

# ===================== LANDING =====================
def smooth_land(commander: HighLevelCommander, current_pos, steps=25, duration=2.0):
    """Smoothly lowers the drone to the ground."""
    x, y, z = current_pos
    z_vals = np.linspace(z, 0.05, steps)
    for z_val in z_vals:
        commander.go_to(x, y, z_val, 0, duration / steps)
        time.sleep(duration / steps)
    commander.land(0.05, 2.0)
    time.sleep(2.0)

# ===================== MAIN PATH GENERATOR =====================
def generate_letter_R(width=0.5, height=1.0, yaw_deg=0, start_pos=(0, 0, 0.4)):
    path = letter_R(width, height)
    path_rot = rotate_points(path, yaw_deg)
    return path_rot + np.array(start_pos)

# ===================== FLIGHT SCRIPT =====================
URI = 'radio://0/80/2M/E7E7E7E7E7'

if __name__ == '__main__':
    cflib.crtp.init_drivers()

    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        commander = scf.cf.high_level_commander
        commander.takeoff(0.4, 2.0)
        time.sleep(2.0)

        path = generate_letter_R(width=0.5, height=1.0, yaw_deg=0, start_pos=(0, 0, 0.4))

        for pt in path:
            if not within_geofence(pt):
                print(f"[!] Geofence breach at {pt}, performing soft landing...")
                smooth_land(commander, (pt[0], pt[1], max(pt[2], 0.1)))
                break
            commander.go_to(pt[0], pt[1], pt[2], 0, 0.35)
            time.sleep(0.35)
        else:
            print("[✔] Letter R completed. Landing...")
            smooth_land(commander, path[-1])
