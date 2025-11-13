import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers

# ---------------------------------------------------------------------
# Connection
# ---------------------------------------------------------------------
URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')

# ---------------------------------------------------------------------
# Letter "G" geometry (drawn in the Y–Z plane at fixed X = 0.0)
# Coordinates are (x, y, z). Units are meters. z is altitude.
# This is a blocky graffiti "G": big rectangular ring + inner cut with
# a horizontal bar so it reads clearly as G.
# ---------------------------------------------------------------------

X_PLANE = 0.0          # keep the whole letter in one vertical plane
SCALE = 1.0            # global scale if you want the letter bigger/smaller
Z_SHIFT = 0.00         # move the whole letter up/down if needed

# Helper to build a point with the global scale/shift applied
def P(y, z):
    return (X_PLANE,
            SCALE * y,
            SCALE * z + Z_SHIFT)

# Outer ring (closed path)
# Bottom at z≈0.20, top at z≈1.00. Width ~0.8 m (y from -0.40 to +0.40).
LETTER_G_OUTER = [
    P(-0.40, 0.20),   # bottom left
    P(-0.40, 1.00),   # up left side
    P( 0.40, 1.00),   # across top
    P( 0.40, 0.65),   # down right side
    P( 0.10, 0.65),   # go left to start the "notch"
    P( 0.10, 0.50),   # down a bit
    P( 0.40, 0.50),   # bar to the right (defines the "G" mouth)
    P( 0.40, 0.20),   # down to bottom right
    P(-0.40, 0.20),   # back to bottom left (closes outer path)
]

# Inner cut (closed path) – this creates the hollow and the inner bar
LETTER_G_INNER = [
    P(-0.20, 0.40),   # inner bottom-left
    P(-0.20, 0.80),   # up
    P( 0.20, 0.80),   # top across
    P( 0.20, 0.60),   # down right side
    P(-0.05, 0.60),   # left (inner notch start)
    P(-0.05, 0.40),   # down
    P( 0.20, 0.40),   # right to form the bar
    P( 0.20, 0.40),   # (hold) keeps the corner crisp
    P(-0.20, 0.40),   # back to start (closes inner loop)
]

# ---------------------------------------------------------------------
# Geofence (meters). If violated -> abort & very soft land.
# Tune to your space. These bounds safely contain the letter above.
# ---------------------------------------------------------------------
GEOFENCE = {
    'x_min': -1.9, 'x_max': 1.9,   # we're flying at x = 0.0, keep a margin
    'y_min': -1.9, 'y_max': 1.9,   # letter spans y ≈ [-0.4, +0.4]
    'z_min':  -2.5, 'z_max': 2.5   # letter spans z ≈ [0.20, 1.00]
}

# Flags/state
abort_flight = False
last_position = (0.0, 0.0, 0.0)

# ---------------------------------------------------------------------
# Telemetry / safety callbacks
# ---------------------------------------------------------------------
def pos_callback(timestamp, data, logconf):
    """Track position and trip geofence if the drone leaves the safe box."""
    global abort_flight, last_position
    x = data['stateEstimate.x']
    y = data['stateEstimate.y']
    z = data['stateEstimate.z']
    last_position = (x, y, z)

    if not (GEOFENCE['x_min'] <= x <= GEOFENCE['x_max'] and
            GEOFENCE['y_min'] <= y <= GEOFENCE['y_max'] and
            GEOFENCE['z_min'] <= z <= GEOFENCE['z_max']):
        print(f"[!] Geofence violated: x={x:.2f} y={y:.2f} z={z:.2f}")
        abort_flight = True

# ---------------------------------------------------------------------
# Flight helpers
# ---------------------------------------------------------------------
def send_position(cf, x, y, z, yaw=0.0, duration=0.50):
    """Hold a position setpoint for `duration` seconds."""
    start = time.time()
    while time.time() - start < duration:
        cf.commander.send_position_setpoint(x, y, z, yaw)
        time.sleep(0.05)

def fly_path(cf, path, dwell_first=1.6, dwell=0.9):
    """Fly a polyline path (list of (x,y,z) points)."""
    # Move gently to the first point (acts like takeoff/translate to start)
    send_position(cf, *path[0], duration=dwell_first)
    for p in path[1:]:
        if abort_flight:
            break
        send_position(cf, *p, duration=dwell)

def very_soft_land(cf, start_z=None, end_z=0.05, steps=180, hold=0.05):
    """Feather down slowly for a gentle landing."""
    print("[↓] Very soft landing...")
    # Use last known Z if not provided
    z0 = start_z if start_z is not None else last_position[2]
    for i in range(steps + 1):
        z = z0 - (z0 - end_z) * (i / steps)
        cf.commander.send_position_setpoint(X_PLANE, 0.0, z, 0.0)
        time.sleep(hold)
    cf.commander.send_hover_setpoint(0.0, 0.0, 0.0, 0.0)
    time.sleep(0.4)
    cf.commander.send_stop_setpoint()
    print("[✓] Landed safely.")

# ---------------------------------------------------------------------
# Mission
# ---------------------------------------------------------------------
def fly_letter_g(cf: Crazyflie):
    global abort_flight, last_position

    # Subscribe to position for geofencing
    log_conf = LogConfig(name='Position', period_in_ms=100)
    log_conf.add_variable('stateEstimate.x', 'float')
    log_conf.add_variable('stateEstimate.y', 'float')
    log_conf.add_variable('stateEstimate.z', 'float')

    cf.log.add_config(log_conf)
    if not log_conf.valid:
        print("[!] LogConfig invalid, cannot start logging.")
        return

    log_conf.data_received_cb.add_callback(pos_callback)
    log_conf.start()

    try:
        print("[→] Going to start of OUTER G...")
        fly_path(cf, LETTER_G_OUTER, dwell_first=2.0, dwell=1.0)

        if not abort_flight:
            print("[→] Drawing INNER cut (hollow) ...")
            fly_path(cf, LETTER_G_INNER, dwell_first=1.6, dwell=0.9)

    finally:
        # Land either on abort or normal completion
        if abort_flight:
            print("[✘] Abort triggered. Executing emergency soft landing.")
            very_soft_land(cf, start_z=last_position[2])
        else:
            print("[✓] Letter 'G' complete. Executing very soft landing.")
            very_soft_land(cf, start_z=last_position[2])

        log_conf.stop()

# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------
def main():
    init_drivers()
    with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
        fly_letter_g(scf.cf)

if __name__ == '__main__':
    main()
