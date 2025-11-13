import numpy as np
import time
import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.high_level_commander import HighLevelCommander
from cflib.crazyflie.log import LogConfig
from cflib.crazyflie.syncLogger import SyncLogger
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie


# ===================== PATH GENERATION =====================


def ellipse_arc(center, a, b, start_angle_deg, end_angle_deg, num_points=20):
    angles = np.linspace(np.deg2rad(start_angle_deg), np.deg2rad(end_angle_deg), num_points)
    x = center[0] + a * np.cos(angles)
    z = center[1] + b * np.sin(angles)
    return np.column_stack((x, np.zeros_like(x), z))  # y = 0 for flat plane


def letter_B_elliptical(size=1.0):
    spine_height = size
    loop_a = size * 0.5
    loop_b = size * 0.25
    spine_x = 0


    # Spine (vertical line)
    spine_points = np.column_stack((
        np.full(20, spine_x),
        np.zeros(20),
        np.linspace(0, spine_height, 20)
    ))


    # Upper loop (ellipse arc)
    upper_center = (0, 0.75 * size)
    upper_arc = ellipse_arc(upper_center, loop_a, loop_b, -90, 270, num_points=40)


    # Lower loop (ellipse arc)
    lower_center = (0, 0.25 * size)
    lower_arc = ellipse_arc(lower_center, loop_a, loop_b, -90, 270, num_points=40)


    return np.vstack((spine_points, upper_arc, lower_arc))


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
    'x_min': -2.0, 'x_max': 2.0,
    'y_min': -2.0, 'y_max': 2.0,
    'z_min': 0.0, 'z_max': 2.0,
}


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
    commander.land(0.0, 2.0)  # Final land
    time.sleep(2.0)


# ===================== MAIN PATH GENERATOR =====================


def generate_letter_B(size=1.0, yaw_deg=0, start_pos=(0, 0, 0.3), commander=None):
    path = letter_B_elliptical(size)
    path_rot = rotate_points(path, yaw_deg)
    path_final = path_rot + np.array(start_pos)


    for p in path_final:
        if not within_geofence(p):
            print(f"Geofence breach at {p}, aborting.")
            if commander is not None:
                smooth_land(commander, p)
            return None
    return path_final


# ===================== FLIGHT SCRIPT =====================


URI = 'radio://0/80/2M/E7E7E7E7E7'  # Change to your Crazyflie URI


if __name__ == '__main__':
    cflib.crtp.init_drivers()


    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        commander = scf.cf.high_level_commander
        commander.takeoff(0.3, 2.0)
        time.sleep(2.0)


        path = generate_letter_B(size=1.0, yaw_deg=45, start_pos=(0, 0, 0.3), commander=commander)
        if path is not None:
            for pt in path:
                commander.go_to(pt[0], pt[1], pt[2], 0, 0.2)
                time.sleep(0.2)
            print("Letter completed. Landing...")
            smooth_land(commander, path[-1])
        else:
            print("Mission aborted due to geofence breach.")
