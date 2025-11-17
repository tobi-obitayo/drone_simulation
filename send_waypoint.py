import requests
import sys
import math

DASHBOARD_URL = "http://127.0.0.1:5000"

# Safety zone (same as interactive_mode.py)
SAFETY_ZONE_CENTER_LAT = 33.810281
SAFETY_ZONE_CENTER_LON = -84.361800
SAFETY_ZONE_RADIUS_M = 50  # 50m radius

def get_distance(lat1, lon1, lat2, lon2):
    """Calculate distance between two GPS points in meters"""
    dlat = (lat1 - lat2) * 111111.0
    dlon = (lon1 - lon2) * 111111.0 * math.cos(math.radians(lat1))
    return math.sqrt(dlat**2 + dlon**2)

def is_within_safety_zone(lat, lon):
    """Check if coordinates are within the 100m x 100m safety zone"""
    distance = get_distance(lat, lon, SAFETY_ZONE_CENTER_LAT, SAFETY_ZONE_CENTER_LON)
    return distance <= SAFETY_ZONE_RADIUS_M, distance

def send_goto_command(lat, lon):
    """Send a goto waypoint command to the drone"""
    # Validate safety zone
    is_safe, distance = is_within_safety_zone(lat, lon)

    if not is_safe:
        print(f"\n❌ ERROR: Waypoint outside safety zone!")
        print(f"   Requested: ({lat:.6f}, {lon:.6f})")
        print(f"   Distance from center: {distance:.1f}m")
        print(f"   Maximum allowed: {SAFETY_ZONE_RADIUS_M}m")
        print(f"\n   Safety zone center: ({SAFETY_ZONE_CENTER_LAT:.6f}, {SAFETY_ZONE_CENTER_LON:.6f})")
        return False

    # Send command
    try:
        response = requests.post(
            f"{DASHBOARD_URL}/api/send_command",
            json={"type": "goto", "lat": lat, "lon": lon},
            timeout=2
        )

        if response.status_code == 200:
            print(f"\n✅ Command sent successfully!")
            print(f"   Target: ({lat:.6f}, {lon:.6f})")
            print(f"   Distance from center: {distance:.1f}m")
            return True
        else:
            print(f"\n❌ Server error: {response.json().get('message')}")
            return False

    except requests.exceptions.ConnectionError:
        print(f"\n❌ ERROR: Cannot connect to dashboard server at {DASHBOARD_URL}")
        print("   Make sure dashboard_server.py is running!")
        return False
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        return False

def send_land_command():
    """Send a land command to the drone"""
    try:
        response = requests.post(
            f"{DASHBOARD_URL}/api/send_command",
            json={"type": "land"},
            timeout=2
        )

        if response.status_code == 200:
            print(f"\n✅ Land command sent successfully!")
            return True
        else:
            print(f"\n❌ Server error: {response.json().get('message')}")
            return False

    except requests.exceptions.ConnectionError:
        print(f"\n❌ ERROR: Cannot connect to dashboard server at {DASHBOARD_URL}")
        print("   Make sure dashboard_server.py is running!")
        return False
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        return False

def show_help():
    """Show usage instructions"""
    print("\n" + "="*70)
    print("    WAYPOINT COMMAND TOOL")
    print("="*70)
    print("\nUsage:")
    print("  python send_waypoint.py <latitude> <longitude>  - Send drone to GPS coordinates")
    print("  python send_waypoint.py land                    - Command drone to land")
    print("  python send_waypoint.py help                    - Show this help")
    print("\nExamples:")
    print("  python send_waypoint.py 33.810281 -84.361800")
    print("  python send_waypoint.py 33.810350 -84.361750")
    print("  python send_waypoint.py land")
    print("\nSafety Zone:")
    print(f"  Center: ({SAFETY_ZONE_CENTER_LAT:.6f}, {SAFETY_ZONE_CENTER_LON:.6f})")
    print(f"  Radius: {SAFETY_ZONE_RADIUS_M}m (100m x 100m area)")
    print("\nNote: interactive_mode.py must be running for commands to work")
    print("="*70 + "\n")

if __name__ == "__main__":
    if len(sys.argv) == 1 or sys.argv[1] == "help":
        show_help()
        sys.exit(0)

    if sys.argv[1] == "land":
        send_land_command()
        sys.exit(0)

    if len(sys.argv) != 3:
        print("\n❌ ERROR: Invalid arguments")
        show_help()
        sys.exit(1)

    try:
        lat = float(sys.argv[1])
        lon = float(sys.argv[2])

        print("\n" + "="*70)
        print("    SENDING WAYPOINT COMMAND")
        print("="*70)

        send_goto_command(lat, lon)

        print("="*70 + "\n")

    except ValueError:
        print("\n❌ ERROR: Latitude and longitude must be valid numbers")
        show_help()
        sys.exit(1)
