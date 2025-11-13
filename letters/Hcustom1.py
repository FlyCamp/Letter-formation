import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers

URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')

# ===================== CUSTOM H SHAPE =====================
# Outer "H" (big block outline)
LETTER_H_OUTER = [
    # Left vertical bar
    (0.0, -0.30, 0.25),  # bottom left
    (0.0, -0.30, 0.90),  # top left
    # Top bridge
    (0.0, -0.05, 0.90),
    (0.0, -0.05, 0.70),
    # Middle cross bar
    (0.0, -0.30, 0.70),
    (0.0, -0.30, 0.50),
    (0.0, -0.05, 0.50),
    (0.0, -0.05, 0.30),
    # Bottom bridge to right vertical
    (0.0, -0.30, 0.30),
    (0.0, -0.30, 0.25),
    # Right vertical bar
    (0.0, 0.30, 0.25),
    (0.0, 0.30, 0.90),
    (0.0, 0.05, 0.90),
    (0.0, 0.05, 0.70),
    (0.0, 0.30, 0.70),
    (0.0, 0.30, 0.50),
    (0.0, 0.05, 0.50),
    (0.0, 0.05, 0.30),
    (0.0, 0.30, 0.30),
    (0.0, 0.30, 0.25),
]

# Inner hollow (middle bar clearance inside H)
LETTER_H_INNER = [
    (0.0, -0.15, 0.60),  # left inner
    (0.0, 0.15, 0.60),   # across middle
    (0.0, 0.15, 0.45),   # down right inner
    (0.0, -0.15, 0.45),  # across back
    (0.0, -0.15, 0.60),  # close loop
]

# ===================== GEOFENCE =====================
GEOFENCE = {
    'x_min': -1.8, 'x_max': 1.9,
    'y_min': -1.9, 'y_max': 1.9,
    'z_min': -2.5, 'z_max': 2.5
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


def send_position(cf, x, y, z, yaw=0.0, duration=0.4):
    start = time.time()
    while time.time() - start < duration:
        cf.commander.send_position_setpoint(x, y, z, yaw)
        time.sleep(0.05)


def smooth_land(cf, start_z=0.55, end_z=0.05, steps=100, hold_time=0.05):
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
        # Outer "H"
        print("Takeoff and go to OUTER H start...")
        send_position(cf, *LETTER_H_OUTER[0], duration=2.0)
        for point in LETTER_H_OUTER[1:]:
            if abort_flight:
                break
            print(f"[→] Going to {point}")
            send_position(cf, *point, duration=1.2)

        # Inner hollow of H
        if not abort_flight:
            print("Drawing INNER hollow...")
            send_position(cf, *LETTER_H_INNER[0], duration=2.0)
            for point in LETTER_H_INNER[1:]:
                if abort_flight:
                    break
                print(f"[→] Going to {point}")
                send_position(cf, *point, duration=1.0)

        # Normal landing if no abort
        if not abort_flight:
            print("Finished graffiti H. Hovering...")
            send_position(cf, *LETTER_H_INNER[-1], duration=2.0)
            print("Landing softly...")
            smooth_land(cf, start_z=LETTER_H_INNER[-1][2])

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
