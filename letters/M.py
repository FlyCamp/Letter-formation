import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers

URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')

# Letter M path in Y-Z plane (same scale & orientation as E)
LETTER_M_YZ = [
    (0.0, 0.0, 0.2),   # Takeoff point
    (0.0, 0.0, 0.7),   # Bottom left to top left
    (0.0, 0.175, 0.4), # Left mid slope down
    (0.0, 0.35, 0.7),  # Mid up slope to top right mid
    (0.0, 0.35, 0.2),  # Down to bottom right
]

# Geofence (slightly bigger than path)
GEOFENCE = {
    'x_min': -0.5, 'x_max': 0.5,
    'y_min': -0.1, 'y_max': 0.45,
    'z_min': -1.0, 'z_max': 0.85
}

abort_flight = False

# Position callback for geofence monitoring
def pos_callback(timestamp, data, logconf):
    global abort_flight
    x, y, z = data['stateEstimate.x'], data['stateEstimate.y'], data['stateEstimate.z']
    if not (GEOFENCE['x_min'] <= x <= GEOFENCE['x_max'] and
            GEOFENCE['y_min'] <= y <= GEOFENCE['y_max'] and
            GEOFENCE['z_min'] <= z <= GEOFENCE['z_max']):
        print(f"[!] Geofence violated: x={x:.2f}, y={y:.2f}, z={z:.2f}")
        abort_flight = True

# Send position command
def send_position(cf, x, y, z, yaw=0.0, duration=0.3):
    start = time.time()
    while time.time() - start < duration:
        cf.commander.send_position_setpoint(x, y, z, yaw)
        time.sleep(0.05)

# Smooth landing
def smooth_land(cf, start_z=0.55, end_z=0.05, steps=40, hold_time=0.02):
    print("Soft landing...")
    for i in range(steps):
        z = start_z - (start_z - end_z) * (i / steps)
        cf.commander.send_position_setpoint(0.0, 0.0, z, 0.0)
        time.sleep(hold_time)
    cf.commander.send_hover_setpoint(0.0, 0.0, 0.0, 0.0)
    time.sleep(0.5)
    cf.commander.send_stop_setpoint()

# Battery voltage check
def print_battery_voltage(cf):
    log_conf = LogConfig(name='Battery', period_in_ms=100)
    log_conf.add_variable('pm.vbat', 'float')
    battery_voltage = {'vbat': None}

    def battery_callback(timestamp, data, logconf):
        battery_voltage['vbat'] = data['pm.vbat']

    cf.log.add_config(log_conf)
    if log_conf.valid:
        log_conf.data_received_cb.add_callback(battery_callback)
        log_conf.start()
        time.sleep(0.3)
        log_conf.stop()

    if battery_voltage['vbat'] is not None:
        print(f"[ℹ] Battery Voltage: {battery_voltage['vbat']:.2f} V")
    else:
        print("[!] Failed to read battery voltage.")

# Fly letter M
def fly_letter(cf: Crazyflie):
    global abort_flight

    # Battery check
    print_battery_voltage(cf)

    # Logging for position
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

    print("Takeoff...")
    send_position(cf, *LETTER_M_YZ[0], duration=2.0)

    for point in LETTER_M_YZ[1:]:
        if abort_flight:
            print("[✘] Aborting flight due to geofence violation.")
            smooth_land(cf, start_z=LETTER_M_YZ[-1][2])
            break
        print(f"[→] Going to {point}")
        send_position(cf, *point, duration=1.5)

    if not abort_flight:
        print("Finished path. Hovering...")
        send_position(cf, *LETTER_M_YZ[-1], duration=2.0)
        print("Landing...")
        smooth_land(cf, start_z=LETTER_M_YZ[-1][2])

    log_conf.stop()

def main():
    init_drivers()
    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        fly_letter(scf.cf)

if __name__ == '__main__':
    main()
