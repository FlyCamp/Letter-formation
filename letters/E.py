import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers

URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')

# Updated letter E path (three horizontal bars)
LETTER_E_YZ = [
    (0.0, 0.0, 0.2),
    (0.0, 0.0, 0.7),
    (0.0, 0.35, 0.7),
    (0.0, 0.0, 0.7),
    (0.0, 0.0, 0.55),
    (0.0, 0.35, 0.55),
    (0.0, 0.0, 0.55),
    (0.0, 0.0, 0.4),
    (0.0, 0.35, 0.4),
    (0.0, 0.0, 0.4),
]

# Extended geofence with larger limits
GEOFENCE = {
    'x_min': -1.0, 'x_max': 1.0,
    'y_min': -1.0, 'y_max': 1.0,
    'z_min': -0.1, 'z_max': 1.2
}

abort_flight = False

def pos_callback(timestamp, data, logconf):
    global abort_flight
    x, y, z = data['stateEstimate.x'], data['stateEstimate.y'], data['stateEstimate.z']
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

def smooth_land(cf, start_z=0.55, end_z=0.05, steps=40, hold_time=0.02):
    print("Soft landing...")
    for i in range(steps):
        z = start_z - (start_z - end_z) * (i / steps)
        cf.commander.send_position_setpoint(0.0, 0.0, z, 0.0)
        time.sleep(hold_time)
    cf.commander.send_hover_setpoint(0.0, 0.0, 0.0, 0.0)
    time.sleep(0.5)
    cf.commander.send_stop_setpoint()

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
        time.sleep(0.3)  # Wait for a few samples
        log_conf.stop()

    if battery_voltage['vbat'] is not None:
        print(f"[ℹ] Battery Voltage: {battery_voltage['vbat']:.2f} V")
    else:
        print("[!] Failed to read battery voltage.")

def fly_letter(cf: Crazyflie):
    global abort_flight

    # Print battery before flight
    print_battery_voltage(cf)

    # Logging for position tracking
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
    send_position(cf, *LETTER_E_YZ[0], duration=2.0)

    for point in LETTER_E_YZ[1:]:
        if abort_flight:
            print("[✘] Aborting due to geofence violation.")
            smooth_land(cf, start_z=LETTER_E_YZ[-1][2])
            break
        print(f"[→] Going to {point}")
        send_position(cf, *point, duration=1.2)

    if not abort_flight:
        print("Finished. Hovering...")
        send_position(cf, *LETTER_E_YZ[-1], duration=2.0)
        print("Landing...")
        smooth_land(cf, start_z=LETTER_E_YZ[-1][2])

    log_conf.stop()

def main():
    init_drivers()
    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        fly_letter(scf.cf)

if __name__ == '__main__':
    main()
