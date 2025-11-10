from pymavlink import mavutil
import time
import math
import random
import sys
import os
import requests
import json
from threading import Thread

# Fix Windows console encoding for emojis
if sys.platform == 'win32':
    os.system('chcp 65001 > nul')
    sys.stdout.reconfigure(encoding='utf-8')

#############################################
# CONFIGURATION
#############################################

ALTITUDE = 10  # meters
ADDRESS = "tcp:127.0.0.1:5760"
DASHBOARD_URL = "http://127.0.0.1:5000"  # Dashboard server URL

# Search area configuration
SEARCH_START_LAT = 33.810281
SEARCH_START_LON = -84.361800
SEARCH_WIDTH_M = 100   # 100 meters wide
SEARCH_LENGTH_M = 100  # 100 meters long
ROW_SPACING_M = 10     # 10 meters between rows

# Simulated fire location (for demo)
FIRE_WAYPOINT_INDEX = 5  # Detect fire at 5th waypoint

#############################################
# DASHBOARD TELEMETRY
#############################################

# Create a persistent session for connection pooling
_session = requests.Session()

def send_telemetry(data):
    """Send telemetry data to dashboard server"""
    try:
        _session.post(f"{DASHBOARD_URL}/telemetry", json=data, timeout=0.1)
    except:
        pass  # Silently fail if dashboard not running

def send_waypoints(waypoints):
    """Send planned waypoints to dashboard"""
    try:
        waypoint_data = [{"lat": lat, "lon": lon, "alt": alt} for lat, lon, alt in waypoints]
        _session.post(f"{DASHBOARD_URL}/waypoints", json={"waypoints": waypoint_data}, timeout=0.5)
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

#############################################
# MAVLINK CONNECTION FUNCTIONS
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

    # Wait for arming
    for _ in range(10):
        msg = master.recv_match(type='HEARTBEAT', blocking=True, timeout=1)
        if msg and (msg.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED):
            print("✓ ARMED!")
            send_event("arm", "Motors armed!")
            break
        time.sleep(1)

    # Takeoff
    print(f"🚀 Taking off to {altitude}m...")
    send_event("takeoff", f"Taking off to {altitude}m")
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
            lat = msg.lat / 1e7
            lon = msg.lon / 1e7

            # Send telemetry to dashboard
            send_telemetry({
                "lat": lat,
                "lon": lon,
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

def goto_waypoint(master, lat, lon, alt, waypoint_num, total_waypoints):
    """Navigate to a GPS waypoint"""
    print(f"\n📍 Waypoint {waypoint_num}/{total_waypoints}: ({lat:.6f}, {lon:.6f})")
    send_event("waypoint", f"Navigating to waypoint {waypoint_num}/{total_waypoints}",
               {"lat": lat, "lon": lon, "waypoint": waypoint_num})

    # Use SET_POSITION_TARGET_GLOBAL_INT for faster response in GUIDED mode
    master.mav.set_position_target_global_int_send(
        0,  # time_boot_ms (not used)
        master.target_system, master.target_component,
        mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
        0b0000111111111000,  # type_mask (only positions enabled)
        int(lat * 1e7),  # lat_int
        int(lon * 1e7),  # lon_int
        alt,  # alt
        0, 0, 0,  # vx, vy, vz
        0, 0, 0,  # afx, afy, afz
        0, 0  # yaw, yaw_rate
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
                "distance_remaining": distance,
                "waypoint": waypoint_num
            })

            print(f"   Distance remaining: {distance:.1f}m", end='\r')

            if distance < 3:  # Within 3 meters
                print(f"\n   ✓ Waypoint reached!")
                send_event("waypoint", f"Waypoint {waypoint_num} reached!")
                return current_lat, current_lon
        time.sleep(0.5)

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
# LAWNMOWER PATTERN FUNCTIONS
#############################################

def calculate_lawnmower_waypoints(start_lat, start_lon, width_m, length_m, spacing_m, altitude):
    """
    Calculate waypoints for a lawnmower search pattern

    Returns: List of (lat, lon, alt) tuples
    """
    waypoints = []
    num_rows = int(length_m / spacing_m) + 1

    print("\n🗺️  CALCULATING LAWNMOWER PATTERN")
    print("="*50)
    print(f"Search area: {width_m}m × {length_m}m")
    print(f"Row spacing: {spacing_m}m")
    print(f"Number of rows: {num_rows}")
    print(f"Altitude: {altitude}m")

    for row in range(num_rows):
        # Calculate north offset
        north_offset = row * spacing_m
        lat_offset = meters_to_lat_offset(north_offset)
        row_lat = start_lat + lat_offset

        # Alternate direction each row (lawnmower pattern)
        if row % 2 == 0:
            # Even row: go east (left to right)
            start_lon_offset = 0
            end_lon_offset = width_m
        else:
            # Odd row: go west (right to left)
            start_lon_offset = width_m
            end_lon_offset = 0

        # Start of row
        wp_start_lon = start_lon + meters_to_lon_offset(start_lon_offset, start_lat)
        waypoints.append((row_lat, wp_start_lon, altitude))

        # End of row
        wp_end_lon = start_lon + meters_to_lon_offset(end_lon_offset, start_lat)
        waypoints.append((row_lat, wp_end_lon, altitude))

    print(f"✓ Generated {len(waypoints)} waypoints")
    print("="*50)

    return waypoints

def simulate_fire_detection(waypoint_index, current_lat, current_lon):
    """
    Simulate fire detection from ML model
    Returns: (fire_detected, estimated_lat, estimated_lon)
    """
    if waypoint_index == FIRE_WAYPOINT_INDEX:
        # Simulate detection with some offset
        offset_m = random.uniform(-5, 5)  # Random offset within 5 meters
        fire_lat = current_lat + meters_to_lat_offset(offset_m)
        fire_lon = current_lon + meters_to_lon_offset(offset_m, current_lat)

        return True, fire_lat, fire_lon

    return False, None, None

def center_over_fire(master, estimated_lat, estimated_lon, altitude):
    """
    Iterative refinement: center drone directly over fire
    Simulates the See-Think-Act loop
    """
    print("\n🔥 FIRE CENTERING SEQUENCE")
    print("="*50)
    send_event("fire_center", "Starting fire centering sequence")

    for iteration in range(3):  # 3 refinement iterations
        print(f"\n🔄 Iteration {iteration + 1}/3")

        # Go to current estimate using SET_POSITION_TARGET for faster response
        master.mav.set_position_target_global_int_send(
            0,  # time_boot_ms
            master.target_system, master.target_component,
            mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
            0b0000111111111000,  # type_mask
            int(estimated_lat * 1e7),
            int(estimated_lon * 1e7),
            altitude,
            0, 0, 0, 0, 0, 0, 0, 0
        )

        time.sleep(2)

        # Simulate refined detection (better accuracy each time)
        refinement = random.uniform(-1, 1) / (iteration + 1)
        estimated_lat += meters_to_lat_offset(refinement)
        estimated_lon += meters_to_lon_offset(refinement, estimated_lat)

        # Send telemetry with fire location
        send_telemetry({
            "lat": estimated_lat,
            "lon": estimated_lon,
            "alt": altitude,
            "status": "centering_on_fire",
            "fire_lat": estimated_lat,
            "fire_lon": estimated_lon,
            "iteration": iteration + 1
        })

        print(f"   Refined position: ({estimated_lat:.6f}, {estimated_lon:.6f})")
        print(f"   Estimated error: ±{abs(refinement):.2f}m")

    print("\n✓ Centered over fire with <1m accuracy!")
    print("="*50)
    send_event("fire_center", "Centered over fire with <1m accuracy!")

#############################################
# MAIN DEMO PROGRAM
#############################################

def run_lawnmower_demo():
    """
    Complete lawnmower pattern demo with fire detection
    """
    print("\n")
    print("="*60)
    print("    🚁 LAWNMOWER PATTERN FIRE DETECTION DEMO 🔥")
    print("="*60)
    print("\nThis demo will:")
    print("  1. Calculate lawnmower search pattern")
    print("  2. Take off and fly systematic search")
    print("  3. Detect simulated fire at waypoint #5")
    print("  4. Break pattern and fly to fire location")
    print("  5. Iteratively center over fire")
    print("  6. Drop payload and return home")
    print("\n" + "="*60)
    print(f"\n📊 Dashboard: Open {DASHBOARD_URL} in your browser")
    print("="*60)

    input("\nPress ENTER to start demo...")

    # Connect
    master = connect_drone()

    # Calculate waypoints
    waypoints = calculate_lawnmower_waypoints(
        SEARCH_START_LAT, SEARCH_START_LON,
        SEARCH_WIDTH_M, SEARCH_LENGTH_M,
        ROW_SPACING_M, ALTITUDE
    )

    # Send waypoints to dashboard
    send_waypoints(waypoints)
    send_event("mission", "Mission planned", {"waypoints": len(waypoints)})

    # Takeoff
    arm_and_takeoff(master, ALTITUDE)

    # Fly lawnmower pattern
    print("\n🔍 STARTING SEARCH PATTERN")
    print("="*50)
    send_event("search", "Starting search pattern")

    # Mark first waypoint as reached (drone is already there after takeoff)
    print(f"\n📍 Waypoint 1/{len(waypoints)}: Already at starting position")
    send_event("waypoint", "At starting waypoint 1")

    fire_detected = False
    fire_lat = None
    fire_lon = None

    # Start from waypoint index 1 (skip first waypoint since we're already there)
    for i in range(1, len(waypoints)):
        if fire_detected:
            break

        lat, lon, alt = waypoints[i]
        current_lat, current_lon = goto_waypoint(master, lat, lon, alt, i+1, len(waypoints))

        # Check for fire (waypoint number is i+1 since we display starting from 1)
        detected, est_lat, est_lon = simulate_fire_detection(i+1, current_lat, current_lon)

        if detected:
            fire_detected = True
            fire_lat = est_lat
            fire_lon = est_lon
            print("\n" + "🔥"*25)
            print("     🔥 FIRE DETECTED! 🔥")
            print("🔥"*25)
            print(f"\n📍 Estimated fire location:")
            print(f"   Latitude:  {fire_lat:.6f}")
            print(f"   Longitude: {fire_lon:.6f}")
            print(f"\n🚨 Breaking search pattern to investigate!")

            send_event("fire_detected", "FIRE DETECTED!", {
                "lat": fire_lat,
                "lon": fire_lon,
                "waypoint": i+1
            })
            time.sleep(2)

    if fire_detected:
        # Navigate to fire
        print("\n🎯 NAVIGATING TO FIRE LOCATION")
        print("="*50)
        goto_waypoint(master, fire_lat, fire_lon, ALTITUDE, "FIRE", "FIRE")

        # Center over fire
        center_over_fire(master, fire_lat, fire_lon, ALTITUDE)

        # Drop payload
        print("\n💧 DROPPING PAYLOAD")
        print("="*50)
        print("   Payload released!")
        print("   Fire suppression in progress...")
        send_event("payload", "Payload deployed!")
        time.sleep(3)
        print("✓ Payload deployment complete!")

    # Return home
    land_drone(master)

    # Summary
    print("\n" + "="*60)
    print("           ✓ DEMO COMPLETE ✓")
    print("="*60)
    if fire_detected:
        print(f"\n📊 Mission Summary:")
        print(f"   • Waypoints searched: {i+1}/{len(waypoints)}")
        print(f"   • Fire detected: YES")
        print(f"   • Fire location: ({fire_lat:.6f}, {fire_lon:.6f})")
        print(f"   • Centering accuracy: <1m")
        print(f"   • Payload: DEPLOYED")

        send_event("mission_complete", "Mission completed successfully!", {
            "waypoints_searched": i+1,
            "fire_detected": True,
            "fire_location": {"lat": fire_lat, "lon": fire_lon}
        })
    print("\n" + "="*60)

if __name__ == "__main__":
    try:
        run_lawnmower_demo()
    except KeyboardInterrupt:
        print("\n\n⚠️  Demo interrupted by user")
        send_event("error", "Demo interrupted by user")
    except Exception as e:
        print(f"\n\n❌ Error: {e}")
        send_event("error", f"Error: {str(e)}")
