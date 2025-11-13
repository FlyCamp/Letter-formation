import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers

URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')

# ===================== LETTER V PATH (Y–Z plane) =====================
LETTER_V_YZ = [
    (0.0, -0.35, 0.7),  # Top left
    (0.0,  0.00, 0.2),  # Bottom point
    (0.0,  0.35, 0.7)   # Top right
]

# ===================== GEOFENCE LIMITS =====================
GEOFENCE = {
    'x_min': -1.65, 'x_max': 1.65,
    'y_min': -1.55, 'y_max': 1.55,
    'z_min': -1.05, 'z_max': 1.95
}

abort_flight = False
crazyflie_instance = None  # For emergency landing inside callback

# ===================== GEOFENCE MONITOR =====================
def pos_callback(timestamp, data, logconf):
    global abort_flight, crazyflie_instance
    x, y, z = data['stateEstimate.x'], data['stateEstimate.y'], data['stateEstimate.z']
    if not (GEOFENCE['x_min'] <= x <= GEOFENCE['x_max'] and
            GEOFENCE['y_min'] <= y <= GEOFENCE['y_max'] and
            GEOFENCE['z_min'] <= z <= GEOFENCE['z_max']):
        if not abort_flight:
            print(f"[!] Geofence violated: x={x:.2f}, y={y:.2f}, z={z:.2f}")
            abort_flight = True
            if crazyflie_instance:
                smooth_land(crazyflie_instance, start_z=z)

# ===================== FLIGHT CONTROL =====================
def send_position(cf, x, y, z, yaw=0.0, duration=0.3):
    """Send position setpoint repeatedly for a given duration."""
    start = time.time()
    while time.time() - start < duration:
        cf.commander.send_position_setpoint(x, y, z, yaw)
        time.sleep(0.05)

def smooth_land(cf, start_z=0.4, end_z=0.05, steps=40, hold_time=0.02):
    """Smooth landing to avoid sudden drop."""
    print("[↓] Soft landing...")
    for i in range(steps):
        z = start_z - (start_z - end_z) * (i / steps)
        cf.commander.send_position_setpoint(0.0, 0.0, z, 0.0)
        time.sleep(hold_time)
    cf.commander.send_hover_setpoint(0.0, 0.0, 0.0, 0.0)
    time.sleep(0.5)
    cf.commander.send_stop_setpoint()

# ===================== FLIGHT SEQUENCE =====================
def fly_letter(cf: Crazyflie):
    global abort_flight, crazyflie_instance
    crazyflie_instance = cf

    # Start logging position for geofence monitoring
    log_conf = LogConfig(name='Position', period_in_ms=100)
    log_conf.add_variable('stateEstimate.x', 'float')
    log_conf.add_variable('stateEstimate.y', 'float')
    log_conf.add_variable('stateEstimate.z', 'float')
    cf.log.add_config(log_conf)
    log_conf.data_received_cb.add_callback(pos_callback)
    log_conf.start()

    print("[✈] Takeoff to starting point...")
    send_position(cf, *LETTER_V_YZ[0], duration=2.0)

    for point in LETTER_V_YZ[1:]:
        if abort_flight:
            print("[✘] Aborting due to geofence violation.")
            break
        print(f"[→] Moving to {point}")
        send_position(cf, *point, duration=1.5)

    if not abort_flight:
        print("[✓] Finished letter V. Hovering...")
        send_position(cf, *LETTER_V_YZ[-1], duration=2.0)
        print("[⏬] Landing...")
        smooth_land(cf, start_z=LETTER_V_YZ[-1][2])

    log_conf.stop()

# ===================== MAIN =====================
def main():
    init_drivers()
    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        fly_letter(scf.cf)

if __name__ == '__main__':
    main()
