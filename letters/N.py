import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers

URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')

# ================== SAFE N PATH (YZ-plane) ==================
LETTER_N_YZ = [
    (0.0, 0.0, 0.2),      # Takeoff / bottom-left
    (0.0, 0.0, 0.7),      # Top-left
    (0.0, 0.25, 0.2),     # Bottom-right (diagonal)
    (0.0, 0.25, 0.7),     # Top-right
]

# ================== GEOFENCE ==================
GEOFENCE = {
    'x_min': -0.5, 'x_max': 0.5,
    'y_min': -0.3, 'y_max': 0.3,
    'z_min': -1.0, 'z_max': 0.9
}

# Flags for geofence violation
abort_flight = False
violation_z = 0.5  # store last Z height

# ================== CALLBACK ==================
def pos_callback(timestamp, data, logconf):
    """Check if drone is out of bounds; set abort flag if so."""
    global abort_flight, violation_z
    x, y, z = data['stateEstimate.x'], data['stateEstimate.y'], data['stateEstimate.z']
    if not (GEOFENCE['x_min'] <= x <= GEOFENCE['x_max'] and
            GEOFENCE['y_min'] <= y <= GEOFENCE['y_max'] and
            GEOFENCE['z_min'] <= z <= GEOFENCE['z_max']):
        if not abort_flight:  # first time detection
            print(f"[!] Geofence violation: x={x:.2f}, y={y:.2f}, z={z:.2f}")
            violation_z = z
            abort_flight = True

# ================== CONTROL ==================
def send_position(cf, x, y, z, yaw=0.0, duration=0.3):
    """Send a position setpoint for a given duration."""
    start = time.time()
    while time.time() - start < duration and not abort_flight:
        cf.commander.send_position_setpoint(x, y, z, yaw)
        time.sleep(0.05)

def smooth_land(cf, start_z=0.55, end_z=0.05, steps=40, hold_time=0.02):
    """Smooth landing sequence."""
    print("Soft landing initiated...")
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
        battery_voltage['vbat'] = data.get('pm.vbat', None)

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

# ================== FLIGHT ==================
def fly_letter(cf: Crazyflie):
    global abort_flight, violation_z
    print_battery_voltage(cf)

    # Start logging position for geofence check
    log_conf = LogConfig(name='Position', period_in_ms=100)
    log_conf.add_variable('stateEstimate.x', 'float')
    log_conf.add_variable('stateEstimate.y', 'float')
    log_conf.add_variable('stateEstimate.z', 'float')

    cf.log.add_config(log_conf)
    if log_conf.valid:
        log_conf.data_received_cb.add_callback(pos_callback)
        log_conf.start()
    else:
        print("[!] Position log invalid.")
        return

    print("Takeoff...")
    send_position(cf, *LETTER_N_YZ[0], duration=2.0)

    for point in LETTER_N_YZ[1:]:
        if abort_flight:
            break
        print(f"[→] Going to {point}")
        send_position(cf, *point, duration=1.2)

    if abort_flight:
        print("[⚠] Aborting flight due to geofence violation.")
        smooth_land(cf, start_z=violation_z)
    else:
        print("Path completed. Landing...")
        smooth_land(cf, start_z=LETTER_N_YZ[-1][2])

    try:
        log_conf.stop()
    except Exception:
        pass

# ================== MAIN ==================
def main():
    init_drivers()
    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        fly_letter(scf.cf)

if __name__ == '__main__':
    main()
