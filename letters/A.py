import time
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.utils import uri_helper
from cflib.crtp import init_drivers


# URI for your real drone
URI = uri_helper.uri_from_env(default='radio://0/80/2M/E7E7E7E7E7')


# Path for letter 'A' in X-Z (Y is constant)
LETTER_A_XZ = [
  (0.0, 0.0, 0.2),   # Takeoff point
  (0.0, -0.1, 0.5),  # Left leg
  (0.0,  0.0, 0.7),  # Apex
  (0.0,  0.1, 0.5),  # Right leg
  (0.0,  0.05, 0.6), # Mid-bar start
  (0.0, -0.05, 0.6), # Mid-bar end
]


# Geofence
GEOFENCE = {
   'x_min': -0.5, 'x_max': 0.5,
   'y_min': -0.2, 'y_max': 0.4,  # ← increased y_min tolerance
   'z_min': -0.1, 'z_max': 0.8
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


def send_position(cf, x, y, z, yaw=0.0, duration=0.2):
   """Sends position setpoint and holds for duration."""
   start = time.time()
   while time.time() - start < duration:
       cf.commander.send_position_setpoint(x, y, z, yaw)
       time.sleep(0.05)


def smooth_land(cf, start_z=0.6, end_z=0.05, steps=30, hold_time=0.02):
   """Smooth landing with many small Z steps."""
   print("Soft landing...")
   for i in range(steps):
       z = start_z - (start_z - end_z) * (i / steps)
       cf.commander.send_position_setpoint(0.0, 0.0, z, 0.0)
       time.sleep(hold_time)
   cf.commander.send_hover_setpoint(0.0, 0.0, 0.0, 0.0)
   time.sleep(0.5)
   cf.commander.send_stop_setpoint()


def fly_letter(cf: Crazyflie):
   global abort_flight


   # ✅ Setup logging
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


   # ✅ Takeoff
   print("Takeoff and go to start...")
   start = LETTER_A_XZ[0]
   send_position(cf, *start, duration=2.0)


   # ✅ Trace path
   for point in LETTER_A_XZ[1:]:
       if abort_flight:
           print("Aborting due to geofence.")
           break
       print(f"[→] Going to {point}")
       send_position(cf, *point, duration=1.2)


   # ✅ Final hover
   print("Finished. Hovering...")
   send_position(cf, *LETTER_A_XZ[-1], duration=2.0)


   # ✅ Smooth landing
   print("Landing...")
   smooth_land(cf, start_z=LETTER_A_XZ[-1][2])


   # ✅ Stop logging
   log_conf.stop()


def main():
   init_drivers()
   with SyncCrazyflie(URI, cf=Crazyflie(rw_cache='./cache')) as scf:
       fly_letter(scf.cf)


if __name__ == '__main__':
   main()
