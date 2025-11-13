import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers

URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')

# Letter H in Y–Z plane (raised by +0.3m)
LETTER_H_YZ = [
    # Left stem
    (0.0, 0.0, 0.5),     # Left stem bottom
    (0.0, 0.0, 1.0),     # Left stem top
    (0.0, 0.0, 0.5),     # Left stem bottom again

    # Right stem
    (0.0, 0.35, 0.5),    # Right stem bottom
    (0.0, 0.35, 1.0),    # Right stem top
    (0.0, 0.35, 0.5),    # Back to right stem bottom

    # Horizontal bar
    (0.0, 0.0, 0.75),    # Mid connector left
    (0.0, 0.35, 0.75),   # Mid connector right
]

# Expanded geofence (match new flight range)
GEOFENCE = {
    'x_min': -1.5, 'x_max': 1.5,
    'y_min': -1.5, 'y_max': 1.5,
    'z_min': -1.5, 'z_max': 1.5   # keep safe margin
}

abort_flight = False
crazyflie_instance = None  # store reference for emergency landing


def pos_callback(timestamp, data, logconf):
    global abort_flight, crazyflie_instance
    x, y, z = data['stateEstimate.x'], data['stateEstimate.y'], data['stateEstimate.z']
    if not (GEOFENCE['x_min'] <= x <= GEOFENCE['x_max'] and
            GEOFENCE['y_min'] <= y <= GEOFENCE['y_max'] and
            GEOFENCE['z_min'] <= z <= GEOFENCE['z_max']):
        print(f"[!] Geofence violated: x={x:.2f}, y={y:.2f}, z={z:.2f}")
        abort_flight = True
        if crazyflie_instance:
            smooth_land(crazyflie_instance, start_z=z)  # emergency landing


def send_position(cf, x, y, z, yaw=0.0, duration=0.3):
    start = time.time()
    while time.time() - start < duration:
        cf.commander.send_position_setpoint(x, y, z, yaw)
        time.sleep(0.05)


def smooth_land(cf, start_z=0.5, end_z=0.05, steps=40, hold_time=0.02):
    print("Soft landing...")
    for i in range(steps):
        z = start_z - (start_z - end_z) * (i / steps)
        cf.commander.send_position_setpoint(0.0, 0.0, z, 0.0)
        time.sleep(hold_time)
    cf.commander.send_hover_setpoint(0.0, 0.0, 0.0, 0.0)
    time.sleep(0.5)
    cf.commander.send_stop_setpoint()


def fly_letter(cf: Crazyflie):
    global abort_flight, crazyflie_instance
    crazyflie_instance = cf

    log_conf = LogConfig(name='Position', period_in_ms=100)
    log_conf.add_variable('stateEstimate.x', 'float')
    log_conf.add_variable('stateEstimate.y', 'float')
    log_conf.add_variable('stateEstimate.z', 'float')

    cf.log.add_config(log_conf)
    if log_conf.valid:
        log_conf.data_received_cb.add_callback(pos_callback)
        log_conf.start()
    else:
        print("[!] LogConfig invalid, skipping logging.")
        return

    print("Takeoff and go to start...")
    send_position(cf, *LETTER_H_YZ[0], duration=2.0)

    for point in LETTER_H_YZ[1:]:
        if abort_flight:
            print("[✘] Aborting due to geofence violation.")
            break
        print(f"[→] Going to {point}")
        send_position(cf, *point, duration=1.2)

    if not abort_flight:
        print("Finished. Hovering...")
        send_position(cf, *LETTER_H_YZ[-1], duration=2.0)
        print("Landing...")
        smooth_land(cf, start_z=LETTER_H_YZ[-1][2])

    log_conf.stop()


def main():
    init_drivers()
    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        fly_letter(scf.cf)


if __name__ == '__main__':
    main()
