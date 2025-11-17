# Interactive Waypoint Control Mode

## What You'll Learn

This interactive mode teaches you:
- **Real-time drone control** - Send waypoints while the drone is flying
- **Two-way communication** - Dashboard ↔ Drone communication
- **Safety validation** - Geofencing and coordinate validation
- **Human-in-the-loop** - Interactive decision making
- **API design** - RESTful endpoints for command and control

## How It Works

```
┌─────────────┐                  ┌──────────────┐                  ┌──────────────┐
│             │   Send Command   │              │  Poll for Cmds   │              │
│    User     │ ───────────────> │  Dashboard   │ <─────────────── │    Drone     │
│  (You!)     │                  │   Server     │                  │  (SITL)      │
│             │ <─────────────── │              │ ───────────────> │              │
└─────────────┘   View Status    └──────────────┘  Send Telemetry  └──────────────┘
```

1. Drone takes off and hovers
2. You send GPS coordinates (via command-line or API)
3. Dashboard server queues the command
4. Drone polls for commands every 0.5 seconds
5. Drone validates coordinates are within safety zone
6. Drone flies to the waypoint
7. Drone hovers and waits for next command
8. Repeat!

## Setup & Running

### Step 1: Start SITL Simulator
```bash
# Terminal 1
cd c:\Users\train\Work\BPD\dashboard_demo
python -m dronekit_sitl copter --home=33.810281,-84.361800,584,353
```

**What this does:**
- `dronekit_sitl` - Starts the Software-In-The-Loop simulator
- `copter` - Simulates a quadcopter/multirotor
- `--home` - Sets starting GPS location (lat, lon, altitude_meters, heading)
- This creates a virtual drone on port `tcp:127.0.0.1:5760`

### Step 2: Start Dashboard Server
```bash
# Terminal 2
cd c:\Users\train\Work\BPD\dashboard_demo
python dashboard_server.py
```

### Step 3: Start Interactive Mode
```bash
# Terminal 3
cd c:\Users\train\Work\BPD\dashboard_demo
python interactive_mode.py
```

The drone will:
- Connect to SITL
- Wait for EKF and GPS to initialize
- Arm and takeoff to 10m
- Hover and wait for commands

### Step 4: Send Waypoint Commands
```bash
# Terminal 4 - Send waypoints while drone is flying!
cd c:\Users\train\Work\BPD\dashboard_demo

# Send drone to a nearby location
python send_waypoint.py 33.810300 -84.361800

# Send to another location
python send_waypoint.py 33.810250 -84.361750

# Command drone to land
python send_waypoint.py land
```

## Safety Zone

All waypoints must be within a **100m x 100m safety zone**:

- **Center:** (33.810281, -84.361800)
- **Radius:** 50 meters
- **Area:** 100m x 100m square

Commands outside this zone will be **rejected** automatically.

## Example Mission

Try this sequence:

```bash
# Waypoint 1: Northeast corner
python send_waypoint.py 33.810731 -84.361350

# Waypoint 2: Southeast corner
python send_waypoint.py 33.810731 -84.362250

# Waypoint 3: Southwest corner
python send_waypoint.py 33.809831 -84.362250

# Waypoint 4: Northwest corner
python send_waypoint.py 33.809831 -84.361350

# Waypoint 5: Back to center
python send_waypoint.py 33.810281 -84.361800

# Land
python send_waypoint.py land
```

This creates a square pattern around the safety zone!

## Advanced: Using the API Directly

You can also send commands programmatically:

```python
import requests

# Send waypoint command
response = requests.post(
    "http://127.0.0.1:5000/api/send_command",
    json={"type": "goto", "lat": 33.810300, "lon": -84.361800}
)

# Send land command
response = requests.post(
    "http://127.0.0.1:5000/api/send_command",
    json={"type": "land"}
)
```

## What's Happening Under the Hood

### Drone Side (interactive_mode.py)
```python
# Every 0.5 seconds, drone polls for commands
command = check_for_command()  # GET /api/get_command

if command:
    if command["type"] == "goto":
        # Validate safety zone
        if is_within_safety_zone(lat, lon):
            goto_waypoint(master, lat, lon, altitude)
        else:
            # Reject unsafe waypoint

# Continue hovering and sending telemetry
```

### Server Side (dashboard_server.py)
```python
pending_command = None  # Stores one command at a time

@app.route('/api/send_command', methods=['POST'])
def send_command():
    # User sends command here
    pending_command = {"type": "goto", "lat": lat, "lon": lon}

@app.route('/api/get_command', methods=['GET'])
def get_command():
    # Drone polls this endpoint
    if pending_command:
        return pending_command  # Send to drone
    else:
        return {"has_command": False}
```

## Key Concepts You're Learning

1. **Polling vs Push** - Drone actively polls for commands (pull model)
2. **Command Queue** - Server stores one pending command at a time
3. **Safety Validation** - Multiple layers: client-side and drone-side checks
4. **Geofencing** - Mathematical distance calculations for safety zones
5. **State Management** - Drone states: hovering, navigating, landing
6. **MAVLink GUIDED Mode** - Real-time position control

## Troubleshooting

**Drone not accepting commands:**
- Make sure `interactive_mode.py` is running and has taken off
- Check that `dashboard_server.py` is running on port 5000
- Verify coordinates are within safety zone

**Coordinates rejected:**
- Use `send_waypoint.py` which validates before sending
- Check distance from center: (33.810281, -84.361800)
- Must be within 50 meters

**Drone stuck at 0m altitude:**
- **IMPORTANT**: Make sure you see these messages BEFORE takeoff:
  - `✓ EKF ready!`
  - `✓ GPS fix acquired (type: 3)`
- If these don't appear, the SITL may not have initialized properly
- Try restarting the SITL simulator
- The script now uses `set_position_target_global_int` which is more reliable than `MAV_CMD_NAV_TAKEOFF`
- If still stuck after 30 seconds, press Ctrl+C and restart

## Next Steps

Now that you understand interactive control, you could:

1. **Add waypoint history** - Track all visited locations
2. **Create mission planner** - Queue multiple waypoints
3. **Add camera control** - Simulate taking photos at waypoints
4. **Build web UI** - Click on map to send waypoints
5. **Add obstacles** - No-fly zones within the safety area
6. **Multi-drone** - Control multiple drones simultaneously

## Files Created

- `interactive_mode.py` - Main interactive control script
- `send_waypoint.py` - Command-line tool to send waypoints
- `dashboard_server.py` - Updated with command endpoints
- `INTERACTIVE_MODE.md` - This documentation

Enjoy your interactive drone control system!
