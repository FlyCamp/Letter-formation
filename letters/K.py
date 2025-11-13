import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers

URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')

# Letter K in YZ plane
LETTER_K_YZ = [
    (0.0, 0.0, 0.2),     # Takeoff
    (0.0, 0.0, 0.8),     # Stem top
    (0.0, 0.0, 0.2),     # Stem bottom
    (0.0, 0.0, 0.5),     # Middle
    (0.0, 0.3, 0.8),     # Upper diagonal
    (0.0, 0.0, 0.5),     # Back to middle
    (0.0, 0.3, 0.2),     # Lower diagonal
]

# Expanded geofence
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

def check_battery_voltage(cf, min_voltage=3.5):
    log_conf = LogConfig(name='Battery', period_in_ms=100)
    log_conf.add_variable('pm.vbat', 'float')
    voltage_data = {"vbat": None}

    def battery_callback(timestamp, data, logconf):
        voltage_data["vbat"] = data['pm.vbat']

    cf.log.add_config(log_conf)
    log_conf.data_received_cb.add_callback(battery_callback)
    log_conf.start()
    time.sleep(1)  # Allow reading
    log_conf.stop()

    voltage = voltage_data["vbat"]
    if voltage is None:
        print("[!] Could not read battery voltage")
        return False
    print(f"[ℹ] Battery voltage: {voltage:.2f} V")
    if voltage < min_voltage:
        print("[✘] Battery too low for safe flight.")
        return False
    return True

def fly_letter(cf: Crazyflie):
    global abort_flight

    # Position tracking log
    log_conf = LogConfig(name='Position', period_in_ms=100)
    log_conf.add_variable('stateEstimate.x', 'float')
    log_conf.add_variable('stateEstimate.y', 'float')
    log_conf.add_variable('stateEstimate.z', 'float')

    cf.log.add_config(log_conf)
    if log_conf.valid:
        log_conf.data_received_cb.add_callback(pos_callback)
        log_conf.start()
    else:
        print("[!] LogConfig invalid.")
        return

    print("Takeoff...")
    send_position(cf, *LETTER_K_YZ[0], duration=2.0)

    for point in LETTER_K_YZ[1:]:
        if abort_flight:
            print("[✘] Aborting flight due to geofence.")
            smooth_land(cf, start_z=LETTER_K_YZ[-1][2])
            break
        print(f"[→] Moving to {point}")
        send_position(cf, *point, duration=1.2)

    if not abort_flight:
        print("Hovering...")
        send_position(cf, *LETTER_K_YZ[-1], duration=2.0)
        print("Landing...")
        smooth_land(cf, start_z=LETTER_K_YZ[-1][2])

    log_conf.stop()

def main():
    init_drivers()
    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        if check_battery_voltage(scf.cf):
            fly_letter(scf.cf)

if __name__ == '__main__':
    main()
