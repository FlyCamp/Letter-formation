import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers

URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')

# ====== Letter W path in Y-Z plane (keep drone higher) ======
LETTER_W_YZ = [
    (0.0, -0.35, 0.8),  # Left top
    (0.0, -0.2, 0.5),   # Left bottom (higher than before)
    (0.0, 0.0, 0.75),   # Middle top
    (0.0, 0.2, 0.5),    # Right bottom
    (0.0, 0.35, 0.8)    # Right top
]

# ====== Geofence ======
GEOFENCE = {
    'x_min': -1.5, 'x_max': 1.5,
    'y_min': -1.4, 'y_max': 1.4,
    'z_min': -1.5, 'z_max': 1.5  # allow higher top
}

abort_flight = False

# ====== Geofence callback ======
def pos_callback(timestamp, data, logconf):
    global abort_flight
    x, y, z = data['stateEstimate.x'], data['stateEstimate.y'], data['stateEstimate.z']
    if not (GEOFENCE['x_min'] <= x <= GEOFENCE['x_max'] and
            GEOFENCE['y_min'] <= y <= GEOFENCE['y_max'] and
            GEOFENCE['z_min'] <= z <= GEOFENCE['z_max']):
        print(f"[!] Geofence violated: x={x:.2f}, y={y:.2f}, z={z:.2f}")
        abort_flight = True

# ====== Send position command with slow motion ======
def send_position(cf, x, y, z, yaw=0.0, duration=3.0):  # slower for smooth W
    start = time.time()
    while time.time() - start < duration:
        cf.commander.send_position_setpoint(x, y, z, yaw)
        time.sleep(0.05)

# ====== Smooth landing ======
def smooth_land(cf, start_z=0.8, end_z=0.05, steps=50, hold_time=0.03):
    print("Soft landing...")
    for i in range(steps):
        z = start_z - (start_z - end_z) * (i / steps)
        cf.commander.send_position_setpoint(0.0, 0.0, z, 0.0)
        time.sleep(hold_time)
    cf.commander.send_hover_setpoint(0.0, 0.0, 0.0, 0.0)
    time.sleep(0.5)
    cf.commander.send_stop_setpoint()

# ====== Fly letter W ======
def fly_letter_W(cf: Crazyflie):
    global abort_flight

    # Position logging
    log_conf = LogConfig(name='Position', period_in_ms=100)
    log_conf.add_variable('stateEstimate.x', 'float')
    log_conf.add_variable('stateEstimate.y', 'float')
    log_conf.add_variable('stateEstimate.z', 'float')
    cf.log.add_config(log_conf)

    if log_conf.valid:
        log_conf.data_received_cb.add_callback(pos_callback)
        log_conf.start()
    else:
        print("[!] LogConfig invalid. Flight skipped.")
        return

    print("Takeoff to start height...")
    send_position(cf, *LETTER_W_YZ[0], duration=3.0)

    # Fly each waypoint
    for point in LETTER_W_YZ[1:]:
        if abort_flight:
            print("[✘] Geofence hit! Landing immediately.")
            smooth_land(cf, start_z=point[2])
            log_conf.stop()
            return
        print(f"[→] Moving to {point}")
        send_position(cf, *point, duration=3.0)  # slow & safe

    # Finished W, hover, then land
    print("Finished W. Hovering before landing...")
    send_position(cf, *LETTER_W_YZ[-1], duration=2.5)
    print("Landing now...")
    smooth_land(cf, start_z=LETTER_W_YZ[-1][2])

    log_conf.stop()

# ====== Main Entry ======
def main():
    init_drivers()
    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        fly_letter_W(scf.cf)

if __name__ == '__main__':
    main()
