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

def letter_P(width=0.5, height=1.0):
    """Generate letter P in X-Z plane (Y fixed at 0)."""
    # Vertical main stroke
    vertical_stroke = np.linspace(
        np.array([-width, 0.0, 0.0]),
        np.array([-width, 0.0, height]),
        30
    )

    # Top semicircle for loop of P
    top_arc = bezier_curve(
        np.array([-width, 0.0, height]),
        np.array([0.0,   0.0, height]),
        np.array([width, 0.0, height - height/2]),
        np.array([-width, 0.0, height - height/2]),
        num_points=40
    )

    return np.vstack((vertical_stroke, top_arc))

def rotate_points(points, yaw_deg):
    """Rotate path around Z-axis."""
    yaw = np.deg2rad(yaw_deg)
    R = np.array([
        [np.cos(yaw), -np.sin(yaw), 0],
        [np.sin(yaw),  np.cos(yaw), 0],
        [0, 0, 1]
    ])
    return points @ R.T

# ===================== GEOFENCE =====================
# Set according to the size of P path
GEOFENCE = {
    'x_min': -1.0, 'x_max': 1.0,
    'y_min': -1.0, 'y_max': 1.0,
    'z_min': -1.0,  'z_max': 1.5,
}

def within_geofence(point):
    x, y, z = point
    return (GEOFENCE['x_min'] <= x <= GEOFENCE['x_max'] and
            GEOFENCE['y_min'] <= y <= GEOFENCE['y_max'] and
            GEOFENCE['z_min'] <= z <= GEOFENCE['z_max'])

# ===================== LANDING =====================

def smooth_land(commander: HighLevelCommander, current_pos, steps=20, duration=2.0):
    """Smoothly descend and land."""
    x, y, z = current_pos
    z_vals = np.linspace(z, 0.0, steps)
    for z_val in z_vals:
        commander.go_to(x, y, z_val, 0, duration / steps)
        time.sleep(duration / steps)
    commander.land(0.0, 2.0)
    time.sleep(2.0)

# ===================== PATH GENERATOR =====================

def generate_letter_P(width=0.5, height=1.0, yaw_deg=0, start_pos=(0, 0, 0.3), commander=None):
    """Generate and check geofence for P path."""
    path = letter_P(width, height)
    path_rot = rotate_points(path, yaw_deg)
    path_final = path_rot + np.array(start_pos)

    # Pre-flight geofence check
    for p in path_final:
        if not within_geofence(p):
            print(f"[WARNING] Geofence breach predicted at {p}, aborting before flight.")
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
        commander.takeoff(0.3, 2.0)
        time.sleep(2.0)

        path = generate_letter_P(width=0.5, height=1.0, yaw_deg=0, start_pos=(0, 0, 0.3), commander=commander)
        if path is not None:
            for pt in path:
                # Mid-flight geofence check
                if not within_geofence(pt):
                    print(f"[ALERT] Geofence breach detected mid-flight at {pt}, performing smooth landing.")
                    smooth_land(commander, pt)
                    break
                commander.go_to(pt[0], pt[1], pt[2], 0, 0.2)
                time.sleep(0.2)
            else:
                print("Letter P completed. Landing...")
                smooth_land(commander, path[-1])
        else:
            print("Mission aborted due to geofence breach.")
