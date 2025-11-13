import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers

# ===================== CONNECTION =====================
URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')

# ===================== CUSTOM BLOCK "A" =====================

# Outer bold A outline (flat top + wide base)
LETTER_A_OUTER = [
    (0.0, -0.30, 0.25),  # bottom left
    (0.0, -0.15, 0.90),  # left slant up
    (0.0, 0.15, 0.90),   # right slant up
    (0.0, 0.30, 0.25),   # bottom right
    (0.0, 0.20, 0.25),   # move inwards (bottom step right)
    (0.0, 0.08, 0.65),   # inner right vertical
    (0.0, -0.08, 0.65),  # inner left vertical
    (0.0, -0.20, 0.25),  # bottom step left
    (0.0, -0.30, 0.25),  # back to bottom left (close)
]

# Inner triangle cutout (hole in A)
LETTER_A_INNER = [
    (0.0, -0.10, 0.55),  # left inner
    (0.0, 0.10, 0.55),   # right inner
    (0.0, 0.00, 0.70),   # top inner
    (0.0, -0.10, 0.55),  # back to left
]

# Middle bar (inside A, flat line)
LETTER_A_BAR = [
    (0.0, -0.12, 0.45),  # left bar
    (0.0, 0.12, 0.45),   # right bar
]

# ===================== GEOFENCE =====================
GEOFENCE = {
    'x_min': -1.5, 'x_max': 1.5,
    'y_min': -1.5, 'y_max': 1.5,
    'z_min': -1.5,  'z_max': 1.5
}

abort_flight = False
crazyflie_instance = None  # reference for emergency landing

# ===================== CALLBACK =====================
def pos_callback(timestamp, data, logconf):
    global abort_flight, crazyflie_instance
    x, y, z = data['stateEstimate.x'], data['stateEstimate.y'], data['stateEstimate.z']
    if not (GEOFENCE['x_min'] <= x <= GEOFENCE['x_max'] and
            GEOFENCE['y_min'] <= y <= GEOFENCE['y_max'] and
            GEOFENCE['z_min'] <= z <= GEOFENCE['z_max']):
        print(f"[!] Geofence violated: x={x:.2f}, y={y:.2f}, z={z:.2f}")
        abort_flight = True
        if crazyflie_instance:
            smooth_land(crazyflie_instance, start_z=z)

# ===================== FLIGHT HELPERS =====================
def send_position(cf, x, y, z, yaw=0.0, duration=0.4):
    """Hold position for given duration"""
    start = time.time()
    while time.time() - start < duration:
        cf.commander.send_position_setpoint(x, y, z, yaw)
        time.sleep(0.05)

def smooth_land(cf, start_z=0.5, end_z=0.05, steps=40, hold_time=0.02):
    """Gradual safe landing"""
    print("Soft landing...")
    for i in range(steps):
        z = start_z - (start_z - end_z) * (i / steps)
        cf.commander.send_position_setpoint(0.0, 0.0, z, 0.0)
        time.sleep(hold_time)
    cf.commander.send_hover_setpoint(0.0, 0.0, 0.0, 0.0)
    time.sleep(0.5)
    cf.commander.send_stop_setpoint()

# ===================== DRAW LETTER =====================
def fly_letter(cf: Crazyflie):
    global abort_flight, crazyflie_instance
    crazyflie_instance = cf

    # Setup logging for position feedback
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
    send_position(cf, *LETTER_A_OUTER[0], duration=2.0)

    # Trace outer path
    print("Tracing outer A...")
    for point in LETTER_A_OUTER[1:]:
        if abort_flight:
            print("[✘] Aborting flight.")
            break
        print(f"[→] Outer {point}")
        send_position(cf, *point, duration=1.0)

    # Draw middle bar
    if not abort_flight:
        print("Drawing middle bar...")
        for point in LETTER_A_BAR:
            if abort_flight: break
            print(f"[→] Bar {point}")
            send_position(cf, *point, duration=1.0)

    # Draw inner triangle
    if not abort_flight:
        print("Drawing inner triangle...")
        for point in LETTER_A_INNER:
            if abort_flight: break
            print(f"[→] Inner {point}")
            send_position(cf, *point, duration=1.0)

    # Hover and land
    if not abort_flight:
        print("Finished letter A. Hovering...")
        send_position(cf, *LETTER_A_OUTER[-1], duration=2.0)
        print("Landing...")
        smooth_land(cf, start_z=LETTER_A_OUTER[-1][2])

    log_conf.stop()

# ===================== MAIN =====================
def main():
    init_drivers()
    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        fly_letter(scf.cf)

if __name__ == '__main__':
    main()
