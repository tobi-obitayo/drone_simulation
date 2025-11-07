# Lawnmower Drone Dashboard

Real-time web dashboard for visualizing drone missions with fire detection.

## Features

- **Live Map Tracking**: See drone position on OpenStreetMap
- **Lawnmower Pattern Visualization**: View planned waypoints and flight path
- **Real-time Telemetry**: Altitude, GPS, distance, status
- **Fire Detection Alerts**: Visual alerts when fire is detected
- **Mission Events Log**: Track all mission milestones

## File Structure

```
dashboard_demo/
├── lawnmower_with_dashboard.py   # Drone control script with telemetry
├── dashboard_server.py            # Flask web server
├── templates/
│   └── dashboard.html             # Web interface
└── README.md                      # This file
```

## How to Run

### Step 1: Start the SITL Simulator
Open Terminal 1:
```bash
python -m dronekit_sitl copter --home=33.810281,-84.361800,584,353
```

### Step 2: Start the Dashboard Server
Open Terminal 2:
```bash
cd C:\Users\train\Work\BPD\dashboard_demo
python dashboard_server.py
```

You should see:
```
DRONE DASHBOARD SERVER
Starting dashboard server...
Dashboard URL: http://127.0.0.1:5000
```

### Step 3: Open the Dashboard in Browser
Open your web browser and go to:
```
http://127.0.0.1:5000
```

You should see the dashboard with a map centered on the search area.

### Step 4: Run the Drone Mission
Open Terminal 3:
```bash
cd C:\Users\train\Work\BPD\dashboard_demo
python lawnmower_with_dashboard.py
```

Press ENTER when prompted to start the mission.

## What You'll See

1. **Map**:
   - Yellow dots = Planned waypoints
   - Green drone icon = Current position
   - Green path = Actual flight path taken
   - Red fire icon = Detected fire location
   - Blue rectangle = Search area boundary

2. **Telemetry Panel**:
   - Live GPS coordinates
   - Current altitude
   - Mission status
   - Current waypoint
   - Distance to target

3. **Events Log**:
   - Mission milestones
   - Fire detection alerts
   - Status changes

## Troubleshooting

**Dashboard not connecting?**
- Make sure dashboard_server.py is running
- Check that port 5000 is not blocked
- Verify the URL is http://127.0.0.1:5000

**No telemetry updating?**
- Ensure SITL is running on port 5760
- Check that lawnmower_with_dashboard.py is connected to the drone
- Look for error messages in the terminal

**Fire not showing on map?**
- Fire detection happens at waypoint #5
- Wait for the drone to reach that waypoint

## Dependencies

All required packages:
```bash
pip install pymavlink flask flask-socketio requests dronekit-sitl
```

## Customization

Edit these values in `lawnmower_with_dashboard.py`:

- `SEARCH_WIDTH_M` / `SEARCH_LENGTH_M`: Change search area size
- `ROW_SPACING_M`: Adjust spacing between search rows
- `ALTITUDE`: Change flight altitude
- `FIRE_WAYPOINT_INDEX`: Change when fire is detected
- `DASHBOARD_URL`: If running dashboard on different port

## Original Script

The original non-dashboard version is saved at:
```
C:\Users\train\Work\BPD\lawnmower_demo.py
C:\Users\train\Work\BPD\lawnmower_demo_backup.py
```

Both still work independently without the dashboard.
