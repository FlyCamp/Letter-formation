import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers

URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')

# ====== Letter X Path in Y–Z Plane ======
LETTER_X_YZ = [
    (-0.35, 0.7),   # Top-left
    (0.35, 0.2),    # Bottom-right
    (0.0, 0.45),    # Middle
    (-0.35, 0.2),   # Bottom-left
    (0.35, 0.7)     # Top-right
]

# ====== Geofence Settings ======
GEOFENCE = {
    'x_min': -1.65, 'x_max': 1.65,
    'y_min': -1.55, 'y_max': 1.55,
    'z_min': -1.05, 'z_max': 2.05
}

abort_flight = False
cf_instance = None  # Will hold Crazyflie instance for emergency landing


# ====== Geofence Position Callback ======
def pos_callback(timestamp, data, logconf):
    global abort_flight, cf_instance
    x, y, z = data['stateEstimate.x'], data['stateEstimate.y'], data['stateEstimate.z']
    if not (GEOFENCE['x_min'] <= x <= GEOFENCE['x_max'] and
            GEOFENCE['y_min'] <= y <= GEOFENCE['y_max'] and
            GEOFENCE['z_min'] <= z <= GEOFENCE['z_max']):
        print(f"[!] Geofence violated: x={x:.2f}, y={y:.2f}, z={z:.2f}")
        abort_flight = True
        if cf_instance:
            smooth_land(cf_instance, start_z=z)  # Immediate emergency landing


# ====== Flight Helper Functions ======
def send_position(cf, x, y, z, yaw=0.0, duration=0.3):
    start = time.time()
    while time.time() - start < duration and not abort_flight:
        cf.commander.send_position_setpoint(x, y, z, yaw)
        time.sleep(0.05)


def smooth_land(cf, start_z=0.4, end_z=0.05, steps=40, hold_time=0.02):
    print("Soft landing...")
    for i in range(steps):
        z = start_z - (start_z - end_z) * (i / steps)
        cf.commander.send_position_setpoint(0.0, 0.0, z, 0.0)
        time.sleep(hold_time)
    cf.commander.send_hover_setpoint(0.0, 0.0, 0.0, 0.0)
    time.sleep(0.5)
    cf.commander.send_stop_setpoint()


# ====== Flight Routine ======
def fly_letter(cf: Crazyflie):
    global abort_flight, cf_instance
    cf_instance = cf  # Store for emergency landing

    # Position logging for geofence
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
    send_position(cf, 0.0, LETTER_X_YZ[0][0], LETTER_X_YZ[0][1], duration=2.0)

    for point in LETTER_X_YZ[1:]:
        if abort_flight:
            print("[✘] Aborting due to geofence violation.")
            return  # smooth_land already called inside callback
        print(f"[→] Going to {point}")
        send_position(cf, 0.0, point[0], point[1], duration=1.2)

    if not abort_flight:
        print("Finished. Hovering...")
        send_position(cf, 0.0, LETTER_X_YZ[-1][0], LETTER_X_YZ[-1][1], duration=2.0)
        print("Landing...")
        smooth_land(cf, start_z=LETTER_X_YZ[-1][1])

    log_conf.stop()


# ====== Main Entry ======
def main():
    init_drivers()
    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        fly_letter(scf.cf)


if __name__ == '__main__':
    main()
