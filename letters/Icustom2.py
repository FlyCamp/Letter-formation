import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers

URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')

# ===================== CUSTOM "I" SHAPE =====================
# Outer block "I"
LETTER_I_OUTER = [
    # Bottom bar
    (0.0, -0.25, 0.25),
    (0.0, 0.25, 0.25),
    (0.0, 0.25, 0.40),
    (0.0, -0.25, 0.40),
    (0.0, -0.25, 0.25),

    # Left vertical spine
    (0.0, -0.10, 0.40),
    (0.0, -0.10, 0.75),
    (0.0, 0.10, 0.75),
    (0.0, 0.10, 0.40),
    (0.0, -0.10, 0.40),

    # Top bar
    (0.0, -0.25, 0.75),
    (0.0, 0.25, 0.75),
    (0.0, 0.25, 0.90),
    (0.0, -0.25, 0.90),
    (0.0, -0.25, 0.75)
]

# ===================== GEOFENCE =====================
GEOFENCE = {
    'x_min': -1.9, 'x_max': 1.9,
    'y_min': -1.9, 'y_max': 1.9,
    'z_min': -2.0,  'z_max': 2.5
}

abort_flight = False
last_position = (0.0, 0.0, 0.0)


# ===================== CALLBACKS =====================
def pos_callback(timestamp, data, logconf):
    global abort_flight, last_position
    x, y, z = data['stateEstimate.x'], data['stateEstimate.y'], data['stateEstimate.z']
    last_position = (x, y, z)

    if not (GEOFENCE['x_min'] <= x <= GEOFENCE['x_max'] and
            GEOFENCE['y_min'] <= y <= GEOFENCE['y_max'] and
            GEOFENCE['z_min'] <= z <= GEOFENCE['z_max']):
        print(f"[!] Geofence violated: x={x:.2f}, y={y:.2f}, z={z:.2f}")
        abort_flight = True


def send_position(cf, x, y, z, yaw=0.0, duration=0.5):
    start = time.time()
    while time.time() - start < duration:
        cf.commander.send_position_setpoint(x, y, z, yaw)
        time.sleep(0.05)


def smooth_land(cf, start_z=0.55, end_z=0.05, steps=120, hold_time=0.05):
    print("Soft landing...")
    for i in range(steps):
        z = start_z - (start_z - end_z) * (i / steps)
        cf.commander.send_position_setpoint(0.0, 0.0, z, 0.0)
        time.sleep(hold_time)
    cf.commander.send_hover_setpoint(0.0, 0.0, 0.0, 0.0)
    time.sleep(0.5)
    cf.commander.send_stop_setpoint()
    print("[✓] Landed safely.")


# ===================== FLIGHT =====================
def fly_letter(cf: Crazyflie):
    global abort_flight, last_position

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

    try:
        # Outer I
        print("Takeoff and go to OUTER I start...")
        send_position(cf, *LETTER_I_OUTER[0], duration=2.0)
        for point in LETTER_I_OUTER[1:]:
            if abort_flight:
                break
            print(f"[→] Going to {point}")
            send_position(cf, *point, duration=1.2)

        if not abort_flight:
            # Completed the letter normally → land
            _, _, current_z = last_position
            smooth_land(cf, start_z=current_z)

    finally:
        if abort_flight:
            print("[✘] Aborting flight! Emergency soft landing...")
            _, _, current_z = last_position
            smooth_land(cf, start_z=current_z)

        log_conf.stop()


# ===================== MAIN =====================
def main():
    init_drivers()
    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        fly_letter(scf.cf)


if __name__ == '__main__':
    main()
