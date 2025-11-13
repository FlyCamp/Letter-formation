import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers

URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')

# ===================== CUSTOM C SHAPE =====================
LETTER_C_OUTER = [
    (0.0, 0.25, 0.25),
    (0.0, 0.10, 0.25),
    (0.0, -0.10, 0.40),
    (0.0, -0.25, 0.60),
    (0.0, -0.25, 0.75),
    (0.0, -0.10, 0.90),
    (0.0, 0.10, 0.90),
    (0.0, 0.25, 0.75),
]

LETTER_C_INNER = [
    (0.0, 0.18, 0.40),
    (0.0, 0.05, 0.40),
    (0.0, -0.05, 0.50),
    (0.0, -0.18, 0.60),
    (0.0, -0.18, 0.70),
    (0.0, -0.05, 0.80),
    (0.0, 0.05, 0.80),
    (0.0, 0.18, 0.70),
]

# ===================== GEOFENCE =====================
GEOFENCE = {
    'x_min': -0.5, 'x_max': 0.5,
    'y_min': -0.35, 'y_max': 0.35,
    'z_min': -1.5, 'z_max': 1.5
}

abort_flight = False
last_position = (0.0, 0.0, 0.0)

# ===================== CALLBACKS =====================
def pos_callback(timestamp, data, logconf):
    global abort_flight, last_position
    x, y, z = data['stateEstimate.x'], data['stateEstimate.y'], data['stateEstimate.z']
    last_position = (x, y, z)
    print(f"[📡] Position update → x={x:.2f}, y={y:.2f}, z={z:.2f}")

    if not (GEOFENCE['x_min'] <= x <= GEOFENCE['x_max'] and
            GEOFENCE['y_min'] <= y <= GEOFENCE['y_max'] and
            GEOFENCE['z_min'] <= z <= GEOFENCE['z_max']):
        print(f" GEOFENCE VIOLATED at x={x:.2f}, y={y:.2f}, z={z:.2f}")
        abort_flight = True

def send_position(cf, x, y, z, yaw=0.0, duration=0.3):
    print(f"Target waypoint → ({x:.2f}, {y:.2f}, {z:.2f}) for {duration:.1f}s")
    start = time.time()
    while time.time() - start < duration:
        if abort_flight:
            print("[✘] Aborting waypoint due to geofence.")
            return
        cf.commander.send_position_setpoint(x, y, z, yaw)
        time.sleep(0.05)
    print("Reached waypoint.")

def smooth_land(cf, start_z=0.55, end_z=0.05, steps=40, hold_time=0.02):
    print("[🛬] Initiating soft landing...")
    for i in range(steps):
        if abort_flight:
            break
        z = start_z - (start_z - end_z) * (i / steps)
        cf.commander.send_position_setpoint(0.0, 0.0, z, 0.0)
        print(f"[Landing step {i+1}/{steps}, z={z:.2f}")
        time.sleep(hold_time)
    cf.commander.send_hover_setpoint(0.0, 0.0, 0.0, 0.0)
    time.sleep(0.5)
    cf.commander.send_stop_setpoint()
    print("Landed and stopped motors.")

# ===================== FLIGHT =====================
def fly_letter(cf: Crazyflie):
    global abort_flight

    log_conf = LogConfig(name='Position', period_in_ms=200)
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
        # Outer C
        print("[🚁] Takeoff and move to start of OUTER C...")
        send_position(cf, *LETTER_C_OUTER[0], duration=2.0)
        for point in LETTER_C_OUTER[1:]:
            if abort_flight: break
            send_position(cf, *point, duration=1.2)

        # Inner C
        if not abort_flight:
            print("[✈️] Moving to start of INNER C...")
            send_position(cf, *LETTER_C_INNER[0], duration=2.0)
            for point in LETTER_C_INNER[1:]:
                if abort_flight: break
                send_position(cf, *point, duration=1.0)

        # Landing
        print("Finished C pattern. Hovering before landing...")
        send_position(cf, *LETTER_C_INNER[-1], duration=2.0)
        smooth_land(cf, start_z=LETTER_C_INNER[-1][2])

    except KeyboardInterrupt:
        print("KeyboardInterrupt detected! Landing immediately...")
        smooth_land(cf, start_z=last_position[2])

    finally:
        log_conf.stop()
        print("Flight log stopped.")

# ===================== MAIN =====================
def main():
    init_drivers()
    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        fly_letter(scf.cf)

if __name__ == '__main__':
    main()
