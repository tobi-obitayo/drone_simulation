from pymavlink import mavutil
import time
import math
import sys
import os
import requests
from threading import Thread, Event
import json

# Fix Windows console encoding
if sys.platform == 'win32':
    os.system('chcp 65001 > nul')
    sys.stdout.reconfigure(encoding='utf-8')

#############################################
# CONFIGURATION
#############################################

ALTITUDE = 10  # meters
ADDRESS = "tcp:127.0.0.1:5760"
DASHBOARD_URL = "http://127.0.0.1:5000"

# Safety zone (100m x 100m square)
SAFETY_ZONE_CENTER_LAT = 33.810281
SAFETY_ZONE_CENTER_LON = -84.361800
SAFETY_ZONE_RADIUS_M = 50  # 50m radius = 100m x 100m square

#############################################
# UTILITY FUNCTIONS
#############################################

def meters_to_lat_offset(meters):
    """Convert meters north/south to latitude degrees"""
    return meters / 111111.0

def meters_to_lon_offset(meters, latitude):
    """Convert meters east/west to longitude degrees"""
    return meters / (111111.0 * math.cos(math.radians(latitude)))

def get_distance(lat1, lon1, lat2, lon2):
    """Calculate distance between two GPS points in meters"""
    dlat = (lat1 - lat2) * 111111.0
    dlon = (lon1 - lon2) * 111111.0 * math.cos(math.radians(lat1))
    return math.sqrt(dlat**2 + dlon**2)

def is_within_safety_zone(lat, lon):
    """Check if coordinates are within the 100m x 100m safety zone"""
    distance = get_distance(lat, lon, SAFETY_ZONE_CENTER_LAT, SAFETY_ZONE_CENTER_LON)
    return distance <= SAFETY_ZONE_RADIUS_M

#############################################
# DASHBOARD COMMUNICATION
#############################################

_session = requests.Session()

def send_telemetry(data):
    """Send telemetry data to dashboard server"""
    try:
        _session.post(f"{DASHBOARD_URL}/telemetry", json=data, timeout=0.1)
    except:
        pass

def send_event(event_type, message, data=None):
    """Send mission event to dashboard"""
    try:
        event_data = {
            "type": event_type,
            "message": message,
            "data": data or {},
            "timestamp": time.time()
        }
        _session.post(f"{DASHBOARD_URL}/event", json=event_data, timeout=0.1)
    except:
        pass

def check_for_command():
    """Check if there's a new waypoint command from the dashboard"""
    try:
        response = _session.get(f"{DASHBOARD_URL}/api/get_command", timeout=0.5)
        if response.status_code == 200:
            data = response.json()
            if data.get("has_command"):
                return data.get("command")
    except:
        pass
    return None

#############################################
# DRONE CONTROL FUNCTIONS
#############################################

def connect_drone():
    """Connect to the drone and wait for heartbeat"""
    print(f"🔗 Connecting to drone at {ADDRESS}...")
    send_event("connection", "Connecting to drone...")

    master = mavutil.mavlink_connection(ADDRESS)
    master.wait_heartbeat()
    print(f"✓ Connected! System {master.target_system}, Component {master.target_component}")
    send_event("connection", "Connected to drone", {"system": master.target_system})

    # Request data streams at 4Hz
    print("📡 Requesting data streams...")
    master.mav.request_data_stream_send(
        master.target_system,
        master.target_component,
        mavutil.mavlink.MAV_DATA_STREAM_ALL,
        4,  # Hz
        1   # Start
    )
    time.sleep(1)

    return master

def set_mode(master, mode):
    """Set vehicle flight mode"""
    mode_id = master.mode_mapping()[mode]
    master.mav.set_mode_send(
        master.target_system,
        mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,
        mode_id
    )
    send_event("mode", f"Mode changed to {mode}")
    time.sleep(1)

def arm_and_takeoff(master, altitude):
    """Arm motors and takeoff to specified altitude"""
    print("\n🚁 ARM AND TAKEOFF SEQUENCE")
    print("="*50)
    send_event("takeoff", "Starting arm and takeoff sequence")

    # Wait for EKF to initialize
    print("⏳ Waiting for EKF to initialize...")
    while True:
        msg = master.recv_match(type='EKF_STATUS_REPORT', blocking=True, timeout=5)
        if msg:
            if msg.flags & 0x01:  # EKF_ATTITUDE flag
                print("✓ EKF ready!")
                break
        time.sleep(1)

    # Wait for GPS fix
    print("📡 Waiting for GPS fix...")
    while True:
        msg = master.recv_match(type='GPS_RAW_INT', blocking=True, timeout=5)
        if msg and msg.fix_type >= 3:  # 3D fix or better
            print(f"✓ GPS fix acquired (type: {msg.fix_type})")
            break
        time.sleep(1)

    # Disable arming checks for SITL
    print("⚙️  Disabling arming checks...")
    master.mav.param_set_send(
        master.target_system, master.target_component,
        b'ARMING_CHECK', 0, mavutil.mavlink.MAV_PARAM_TYPE_INT8
    )
    time.sleep(1)

    # Set additional parameters for SITL arming
    print("⚙️  Setting SITL parameters...")
    master.mav.param_set_send(
        master.target_system, master.target_component,
        b'FS_EKF_ACTION', 0, mavutil.mavlink.MAV_PARAM_TYPE_INT8
    )
    time.sleep(0.5)
    master.mav.param_set_send(
        master.target_system, master.target_component,
        b'FS_THR_ENABLE', 0, mavutil.mavlink.MAV_PARAM_TYPE_INT8
    )
    time.sleep(0.5)

    # Set GUIDED mode
    print("🎯 Setting GUIDED mode...")
    set_mode(master, 'GUIDED')

    # Arm
    print("🔓 Arming motors...")
    send_event("arm", "Arming motors...")
    master.mav.command_long_send(
        master.target_system, master.target_component,
        mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM,
        0, 1, 21196, 0, 0, 0, 0, 0
    )

    # Wait for arming and check for ACK
    armed = False
    for i in range(15):
        # Check for COMMAND_ACK
        ack = master.recv_match(type='COMMAND_ACK', blocking=False)
        if ack and ack.command == mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM:
            if ack.result == mavutil.mavlink.MAV_RESULT_ACCEPTED:
                print(f"   Arm command ACCEPTED")
            else:
                print(f"   Arm command result: {ack.result}")

        # Check HEARTBEAT for armed status
        msg = master.recv_match(type='HEARTBEAT', blocking=True, timeout=1)
        if msg:
            is_armed = msg.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED
            if i < 3 or is_armed:  # Only print first 3 attempts and when armed
                print(f"   Attempt {i+1}: Armed={bool(is_armed)}, base_mode={msg.base_mode}")
            if is_armed:
                print("✓ ARMED!")
                send_event("arm", "Motors armed!")
                armed = True
                break

        # Retry arming every 3 seconds
        if i % 3 == 2 and not armed:
            print(f"   Re-sending arm command...")
            master.mav.command_long_send(
                master.target_system, master.target_component,
                mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM,
                0, 1, 21196, 0, 0, 0, 0, 0
            )

        time.sleep(1)

    if not armed:
        print("⚠️  WARNING: Failed to confirm arming after 15 attempts")
        print("   The drone may not arm due to pre-arm checks")
        print("   Check SITL output for error messages")
        raise Exception("Failed to arm drone")

    # Takeoff
    print(f"🚀 Taking off to {altitude}m...")
    send_event("takeoff", f"Taking off to {altitude}m")

    # Use traditional takeoff command (works best with dronekit-sitl)
    master.mav.command_long_send(
        master.target_system, master.target_component,
        mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,
        0, 0, 0, 0, 0, 0, 0, altitude
    )

    # Monitor altitude
    timeout_count = 0
    zero_alt_count = 0
    while True:
        msg = master.recv_match(type='GLOBAL_POSITION_INT', blocking=True, timeout=2)
        if msg:
            alt = msg.relative_alt / 1000.0
            current_lat = msg.lat / 1e7
            current_lon = msg.lon / 1e7

            send_telemetry({
                "lat": current_lat,
                "lon": current_lon,
                "alt": alt,
                "status": "taking_off"
            })

            print(f"   Altitude: {alt:.1f}m / {altitude}m", end='\r')
            sys.stdout.flush()
            timeout_count = 0

            # Check if stuck at zero
            if alt < 0.1:
                zero_alt_count += 1
                if zero_alt_count > 5:
                    print(f"\n[DEBUG] Altitude stuck at {alt:.1f}m. Re-sending takeoff command...")
                    master.mav.command_long_send(
                        master.target_system, master.target_component,
                        mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,
                        0, 0, 0, 0, 0, 0, 0, altitude
                    )
                    zero_alt_count = 0
            else:
                zero_alt_count = 0

            if alt >= altitude * 0.95:
                print(f"\n✓ Target altitude reached!")
                send_event("takeoff", "Target altitude reached!")
                break
        else:
            timeout_count += 1
            print(f"   [DEBUG] No GLOBAL_POSITION_INT message received (timeout #{timeout_count})")
            sys.stdout.flush()
            if timeout_count > 30:
                print(f"\n⚠️  Warning: Takeoff timeout after 60 seconds")
                break

    print("="*50)

def goto_waypoint(master, lat, lon, alt):
    """Navigate to a GPS waypoint"""
    print(f"\n📍 Going to: ({lat:.6f}, {lon:.6f})")
    send_event("waypoint", f"Navigating to waypoint",
               {"lat": lat, "lon": lon})

    # Use SET_POSITION_TARGET_GLOBAL_INT for GUIDED mode
    master.mav.set_position_target_global_int_send(
        0,  # time_boot_ms
        master.target_system, master.target_component,
        mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
        0b0000111111111000,  # type_mask (only positions enabled)
        int(lat * 1e7),
        int(lon * 1e7),
        alt,
        0, 0, 0, 0, 0, 0, 0, 0
    )

    # Monitor progress
    while True:
        msg = master.recv_match(type='GLOBAL_POSITION_INT', blocking=True, timeout=2)
        if msg:
            current_lat = msg.lat / 1e7
            current_lon = msg.lon / 1e7
            current_alt = msg.relative_alt / 1000.0
            distance = get_distance(current_lat, current_lon, lat, lon)

            # Send telemetry
            send_telemetry({
                "lat": current_lat,
                "lon": current_lon,
                "alt": current_alt,
                "status": "navigating",
                "target_lat": lat,
                "target_lon": lon,
                "distance_remaining": distance
            })

            print(f"   Distance remaining: {distance:.1f}m", end='\r')

            if distance < 3:  # Within 3 meters
                print(f"\n   ✓ Waypoint reached!")
                send_event("waypoint", "Waypoint reached!")
                return True
        time.sleep(0.5)

def hover_and_send_telemetry(master, duration=1):
    """Hover in place and send telemetry"""
    msg = master.recv_match(type='GLOBAL_POSITION_INT', blocking=True, timeout=2)
    if msg:
        lat = msg.lat / 1e7
        lon = msg.lon / 1e7
        alt = msg.relative_alt / 1000.0

        send_telemetry({
            "lat": lat,
            "lon": lon,
            "alt": alt,
            "status": "hovering_awaiting_command"
        })
    time.sleep(duration)

def land_drone(master):
    """Return to launch and land"""
    print("\n🏠 RETURNING TO LAUNCH...")
    send_event("rtl", "Returning to launch...")

    master.mav.command_long_send(
        master.target_system, master.target_component,
        mavutil.mavlink.MAV_CMD_NAV_RETURN_TO_LAUNCH,
        0, 0, 0, 0, 0, 0, 0, 0
    )

    time.sleep(2)

    while True:
        msg = master.recv_match(type='GLOBAL_POSITION_INT', blocking=True, timeout=2)
        if msg:
            alt = msg.relative_alt / 1000.0
            lat = msg.lat / 1e7
            lon = msg.lon / 1e7

            send_telemetry({
                "lat": lat,
                "lon": lon,
                "alt": alt,
                "status": "landing"
            })

            print(f"   Altitude: {alt:.1f}m", end='\r')
            if alt < 0.5:
                print("\n✓ Landed!")
                send_event("land", "Drone landed successfully!")
                break
        time.sleep(1)

#############################################
# INTERACTIVE CONTROL LOOP
#############################################

def run_interactive_mode():
    """
    Interactive mode: Drone hovers and waits for user waypoint commands
    """
    print("\n")
    print("="*60)
    print("    🎮 INTERACTIVE WAYPOINT CONTROL MODE")
    print("="*60)
    print("\nThis mode allows you to:")
    print("  1. Send the drone to any GPS coordinate")
    print("  2. Coordinates must be within 100m x 100m safety zone")
    print("  3. Enter coordinates via dashboard or API")
    print("  4. Type 'land' to return home and land")
    print("\n" + "="*60)
    print(f"\n📊 Dashboard: {DASHBOARD_URL}")
    print(f"📍 Safety zone center: ({SAFETY_ZONE_CENTER_LAT:.6f}, {SAFETY_ZONE_CENTER_LON:.6f})")
    print(f"🛡️  Safety radius: {SAFETY_ZONE_RADIUS_M}m")
    print("="*60)

    input("\nPress ENTER to start...")

    # Connect and takeoff
    master = connect_drone()
    arm_and_takeoff(master, ALTITUDE)

    print("\n🎮 INTERACTIVE MODE ACTIVE")
    print("="*60)
    print("Waiting for commands from dashboard...")
    print("You can also type coordinates here: <latitude> <longitude>")
    print("Or type 'land' to return home")
    print("="*60 + "\n")

    send_event("interactive", "Interactive mode active - awaiting commands")

    # Main command loop
    while True:
        # Check for dashboard command
        command = check_for_command()

        if command:
            cmd_type = command.get("type")

            if cmd_type == "goto":
                target_lat = command.get("lat")
                target_lon = command.get("lon")

                # Validate coordinates
                if is_within_safety_zone(target_lat, target_lon):
                    distance = get_distance(
                        SAFETY_ZONE_CENTER_LAT, SAFETY_ZONE_CENTER_LON,
                        target_lat, target_lon
                    )
                    print(f"\n✅ Command accepted: Go to ({target_lat:.6f}, {target_lon:.6f})")
                    print(f"   Distance from center: {distance:.1f}m")
                    send_event("command", f"Accepted waypoint command",
                             {"lat": target_lat, "lon": target_lon, "distance": distance})

                    goto_waypoint(master, target_lat, target_lon, ALTITUDE)

                    print("\n✓ Waypoint reached! Hovering and awaiting next command...")
                else:
                    distance = get_distance(
                        SAFETY_ZONE_CENTER_LAT, SAFETY_ZONE_CENTER_LON,
                        target_lat, target_lon
                    )
                    print(f"\n❌ REJECTED: Waypoint outside safety zone!")
                    print(f"   Requested: ({target_lat:.6f}, {target_lon:.6f})")
                    print(f"   Distance from center: {distance:.1f}m (max: {SAFETY_ZONE_RADIUS_M}m)")
                    send_event("error", "Waypoint rejected - outside safety zone",
                             {"lat": target_lat, "lon": target_lon, "distance": distance})

            elif cmd_type == "land":
                print("\n📥 Land command received")
                break

        # Hover and send telemetry
        hover_and_send_telemetry(master, duration=0.5)

    # Land
    land_drone(master)

    # Summary
    print("\n" + "="*60)
    print("           ✓ INTERACTIVE MODE COMPLETE ✓")
    print("="*60)
    send_event("mission_complete", "Interactive mode session ended")

if __name__ == "__main__":
    try:
        run_interactive_mode()
    except KeyboardInterrupt:
        print("\n\n⚠️  Interactive mode interrupted by user")
        send_event("error", "Interactive mode interrupted")
    except Exception as e:
        print(f"\n\n❌ Error: {e}")
        send_event("error", f"Error: {str(e)}")
        import traceback
        traceback.print_exc()
