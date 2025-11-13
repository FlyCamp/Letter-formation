import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers

URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')

# ===================== CUSTOM B SHAPE =====================
# Outer B (big outline)
LETTER_B_OUTER = [
    (0.0, -0.25, 0.25),  # bottom start
    (0.0, -0.25, 0.90),  # up left spine
    (0.0, 0.15, 0.90),   # top right
    (0.0, 0.25, 0.75),
    (0.0, 0.15, 0.60),
    (0.0, -0.25, 0.60),  # middle left
    (0.0, 0.15, 0.60),
    (0.0, 0.25, 0.45),
    (0.0, 0.15, 0.25),
    (0.0, -0.25, 0.25),  # close loop bottom
]

# Upper inner loop
LETTER_B_UPPER = [
    (0.0, -0.10, 0.75),
    (0.0, 0.05, 0.75),
    (0.0, 0.12, 0.70),
    (0.0, 0.05, 0.65),
    (0.0, -0.10, 0.65),
    (0.0, -0.10, 0.75),
]

# Lower inner loop
LETTER_B_LOWER = [
    (0.0, -0.10, 0.40),
    (0.0, 0.05, 0.40),
    (0.0, 0.12, 0.35),
    (0.0, 0.05, 0.30),
    (0.0, -0.10, 0.30),
    (0.0, -0.10, 0.40),
]

# ===================== GEOFENCE =====================
GEOFENCE = {
    'x_min': -1.5, 'x_max': 1.6,
    'y_min': -1.35, 'y_max': 1.35,
    'z_min': -2.5, 'z_max': 2.5
}

abort_flight = False
last_position = (0.0, 0.0, 0.0)  # store last safe position


# ===================== CALLBACKS =====================
def pos_callback(timestamp, data, logconf):
    global abort_flight, last_position
    x, y, z = data['stateEstimate.x'], data['stateEstimate.y'], data['stateEstimate.z']
    last_position = (x, y, z)  # update current position
    if not (GEOFENCE['x_min'] <= x <= GEOFENCE['x_max'] and
            GEOFENCE['y_min'] <= y <= GEOFENCE['y_max'] and
            GEOFENCE['z_min'] <= z <= GEOFENCE['z_max']):
        print(f"[!] Geofence violated: x={x:.2f}, y={y:.2f}, z={z:.2f}")
        abort_flight = True


def send_position(cf, x, y, z, yaw=0.0, duration=0.3):
    start = time.time()
    while time.time() - start < duration:
        cf.commander.send_position_setpoint(x, y, z, yaw)
        time.sleep(0.05)


def smooth_land(cf, start_z=0.55, end_z=0.05, steps=60, hold_time=0.05):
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
        # Outer B
        print("Takeoff and go to OUTER B start...")
        send_position(cf, *LETTER_B_OUTER[0], duration=2.0)
        for point in LETTER_B_OUTER[1:]:
            if abort_flight:
                break
            print(f"[→] Going to {point}")
            send_position(cf, *point, duration=1.2)

        # Upper loop
        if not abort_flight:
            print("Drawing UPPER LOOP...")
            send_position(cf, *LETTER_B_UPPER[0], duration=2.0)
            for point in LETTER_B_UPPER[1:]:
                if abort_flight:
                    break
                print(f"[→] Going to {point}")
                send_position(cf, *point, duration=1.0)

        # Lower loop
        if not abort_flight:
            print("Drawing LOWER LOOP...")
            send_position(cf, *LETTER_B_LOWER[0], duration=2.0)
            for point in LETTER_B_LOWER[1:]:
                if abort_flight:
                    break
                print(f"[→] Going to {point}")
                send_position(cf, *point, duration=1.0)

        # Normal landing if no abort
        if not abort_flight:
            print("Finished. Hovering...")
            send_position(cf, *LETTER_B_LOWER[-1], duration=2.0)
            print("Landing...")
            smooth_land(cf, start_z=LETTER_B_LOWER[-1][2])

    finally:
        # If aborted mid-flight → emergency soft landing
        if abort_flight:
            print("[✘] Aborting flight! Performing emergency soft landing...")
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
