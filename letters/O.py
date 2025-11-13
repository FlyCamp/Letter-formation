import numpy as np
import time
import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.high_level_commander import HighLevelCommander
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie

# ===================== PATH GENERATION =====================

def bezier_curve(p0, p1, p2, p3, num_points=40):
    """Generates cubic Bézier curve points."""
    t_vals = np.linspace(0, 1, num_points)
    curve = (1 - t_vals)[:, None] ** 3 * p0 \
          + 3 * (1 - t_vals)[:, None] ** 2 * t_vals[:, None] * p1 \
          + 3 * (1 - t_vals)[:, None] * t_vals[:, None] ** 2 * p2 \
          + t_vals[:, None] ** 3 * p3
    return curve

def letter_O(width=0.4, height=0.8):
    """Generate a smooth O shape starting and ending at the bottom."""
    bottom = bezier_curve(
        np.array([ width, 0.0, -height/2 ]),
        np.array([ width, width, -height/2 ]),
        np.array([-width, width, -height/2 ]),
        np.array([-width, 0.0, -height/2 ]),
        num_points=40
    )
    left = bezier_curve(
        np.array([-width, 0.0, -height/2 ]),
        np.array([-width, -width, -height/4 ]),
        np.array([-width, -width,  height/4 ]),
        np.array([-width, 0.0,  height/2 ]),
        num_points=40
    )
    top = bezier_curve(
        np.array([-width, 0.0,  height/2 ]),
        np.array([-width, width, height/2 ]),
        np.array([ width, width, height/2 ]),
        np.array([ width, 0.0, height/2 ]),
        num_points=40
    )
    right = bezier_curve(
        np.array([ width, 0.0, height/2 ]),
        np.array([ width, -width,  height/4 ]),
        np.array([ width, -width, -height/4 ]),
        np.array([ width, 0.0, -height/2 ]),
        num_points=40
    )

    return np.vstack((bottom, left, top, right))

def rotate_points(points, yaw_deg):
    """Rotate points around Z-axis by yaw degrees."""
    yaw = np.deg2rad(yaw_deg)
    R = np.array([
        [np.cos(yaw), -np.sin(yaw), 0],
        [np.sin(yaw),  np.cos(yaw), 0],
        [0, 0, 1]
    ])
    return points @ R.T

# ===================== GEOFENCE =====================

GEOFENCE = {
    'x_min': -1.5, 'x_max': 1.5,
    'y_min': -1.5, 'y_max': 1.5,
    'z_min': -1.0,  'z_max': 1.5,  # keep z positive
}

def within_geofence(point):
    x, y, z = point
    return (GEOFENCE['x_min'] <= x <= GEOFENCE['x_max'] and
            GEOFENCE['y_min'] <= y <= GEOFENCE['y_max'] and
            GEOFENCE['z_min'] <= z <= GEOFENCE['z_max'])

# ===================== LANDING =====================

def smooth_land(commander: HighLevelCommander, current_pos, steps=20, duration=2.0):
    """Gradually descend to a safe landing."""
    x, y, z = current_pos
    z_vals = np.linspace(z, 0.0, steps)
    for z_val in z_vals:
        commander.go_to(x, y, z_val, 0, duration / steps)
        time.sleep(duration / steps)
    commander.land(0.0, 2.0)
    time.sleep(2.0)

# ===================== MAIN PATH GENERATOR =====================

def generate_letter_O_safe(width=0.4, height=0.8, yaw_deg=0, start_pos=(0, 0, 0.5), commander=None):
    path = letter_O(width, height)
    path_rot = rotate_points(path, yaw_deg)
    path_final = path_rot + np.array(start_pos)

    # Check geofence before flying
    for p in path_final:
        if not within_geofence(p):
            print(f"[WARNING] Geofence breach predicted at {p}, aborting mission.")
            if commander is not None:
                smooth_land(commander, start_pos)
            return None
    return path_final

# ===================== FLIGHT SCRIPT =====================

URI = 'radio://0/80/2M/E7E7E7E7E7'

if __name__ == '__main__':
    cflib.crtp.init_drivers()

    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        commander = scf.cf.high_level_commander
        commander.takeoff(0.5, 2.0)
        time.sleep(2.0)

        path = generate_letter_O_safe(
            width=0.4,
            height=0.8,
            yaw_deg=0,
            start_pos=(0, 0, 0.5),
            commander=commander
        )

        if path is not None:
            for pt in path:
                if not within_geofence(pt):
                    print(f"[ALERT] Geofence breach detected during flight at {pt}. Landing now...")
                    smooth_land(commander, pt)
                    break
                commander.go_to(pt[0], pt[1], pt[2], 0, 0.2)
                time.sleep(0.2)

            else:
                print("Letter O completed. Landing...")
                smooth_land(commander, path[0])  # land at start point
        else:
            print("Mission aborted before takeoff due to geofence violation.")
