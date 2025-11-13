import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers

URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')

# Letter L path (YZ plane)
LETTER_L_YZ = [
    (0.0, 0.0, 0.2),     # Takeoff point (stem bottom)
    (0.0, 0.0, 0.7),     # Stem top
    (0.0, 0.0, 0.2),     # Back down to bottom
    (0.0, 0.35, 0.2),    # Base horizontal
]

# Extended geofence (similar to F)
GEOFENCE = {
    'x_min': -0.55, 'x_max': 0.55,
    'y_min': -0.45, 'y_max': 0.45,
    'z_min': -0.05, 'z_max': 0.85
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
    """Send position setpoint repeatedly for a duration."""
    start = time.time()
    while time.time() - start < duration:
        cf.commander.send_position_setpoint(x, y, z, yaw)
        time.sleep(0.05)

def smooth_land(cf, start_z=0.3, end_z=0.05, steps=40, hold_time=0.02):
    """Smooth descent to avoid bounce or sudden drops."""
    print("Soft landing...")
    for i in range(steps):
        z = start_z - (start_z - end_z) * (i / steps)
        cf.commander.send_position_setpoint(0.0, 0.0, z, 0.0)
        time.sleep(hold_time)
    cf.commander.send_hover_setpoint(0.0, 0.0, 0.0, 0.0)
    time.sleep(0.5)
    cf.commander.send_stop_setpoint()

def check_battery_voltage(scf):
    """Read and display battery voltage before takeoff."""
    log_conf = LogConfig(name='Battery', period_in_ms=200)
    log_conf.add_variable('pm.vbat', 'float')
    battery_voltage = [None]

    def battery_callback(timestamp, data, logconf):
        battery_voltage[0] = data['pm.vbat']

    scf.cf.log.add_config(log_conf)
    log_conf.data_received_cb.add_callback(battery_callback)
    log_conf.start()
    time.sleep(1)  # Allow reading
    log_conf.stop()

    if battery_voltage[0] is not None:
        print(f"[Battery] Voltage: {battery_voltage[0]:.2f} V")
        if battery_voltage[0] < 3.5:
            print("[!] Warning: Low battery. Consider aborting flight.")
    else:
        print("[!] Could not read battery voltage.")

def fly_letter(cf: Crazyflie):
    global abort_flight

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
    send_position(cf, *LETTER_L_YZ[0], duration=2.0)

    for point in LETTER_L_YZ[1:]:
        if abort_flight:
            print("[✘] Aborting due to geofence violation.")
            break
        print(f"[→] Going to {point}")
        send_position(cf, *point, duration=1.2)

    print("Finished. Hovering...")
    send_position(cf, *LETTER_L_YZ[-1], duration=2.0)

    print("Landing...")
    smooth_land(cf, start_z=LETTER_L_YZ[-1][2])

    log_conf.stop()

def main():
    init_drivers()
    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        check_battery_voltage(scf)
        fly_letter(scf.cf)

if __name__ == '__main__':
    main()
