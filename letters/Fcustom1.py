import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers

# ===================== CONNECTION =====================
URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')

# ===================== LETTER F PATH =====================
# Outer frame of graffiti "F" (like the blocky one in the image)
LETTER_F_OUTER = [
    (0.0, -0.25, 0.25),  # bottom left
    (0.0, -0.25, 0.90),  # up left spine
    (0.0, 0.25, 0.90),   # top right
    (0.0, 0.25, 0.75),
    (0.0, -0.05, 0.75),  # inward cut
    (0.0, -0.05, 0.60),
    (0.0, 0.20, 0.60),   # middle bar right
    (0.0, 0.20, 0.45),
    (0.0, -0.05, 0.45),  # back to spine
    (0.0, -0.05, 0.25),
    (0.0, -0.25, 0.25),  # close loop
]

# Horizontal bars of F
LETTER_F_BARS = [
    # Top bar
    [(0.0, -0.05, 0.90), (0.0, 0.25, 0.90)],

    # Middle bar
    [(0.0, -0.05, 0.60), (0.0, 0.20, 0.60)]
]

# ===================== GEOFENCE =====================
GEOFENCE = {
    'x_min': -1.8, 'x_max': 1.8,
    'y_min': -1.5, 'y_max': 1.5,
    'z_min': -2.0, 'z_max': 2.5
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

def send_position(cf, x, y, z, yaw=0.0, duration=0.3):
    start = time.time()
    while time.time() - start < duration:
        cf.commander.send_position_setpoint(x, y, z, yaw)
        time.sleep(0.05)

def smooth_land(cf, start_z=0.55, end_z=0.05, steps=80, hold_time=0.07):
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
        # Outer F
        print("Takeoff and go to OUTER F start...")
        send_position(cf, *LETTER_F_OUTER[0], duration=2.0)
        for point in LETTER_F_OUTER[1:]:
            if abort_flight:
                break
            print(f"[→] Going to {point}")
            send_position(cf, *point, duration=1.2)

        # Bars
        for bar in LETTER_F_BARS:
            if abort_flight:
                break
            print("Drawing bar...")
            send_position(cf, *bar[0], duration=1.0)
            send_position(cf, *bar[1], duration=1.0)

    finally:
        # Emergency landing if aborted
        if abort_flight:
            print("[✘] Aborting flight! Performing emergency soft landing...")
            _, _, current_z = last_position
            smooth_land(cf, start_z=current_z)
        else:
            # Normal landing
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
