from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit
import json
from datetime import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'drone-dashboard-secret-2024'
socketio = SocketIO(app, cors_allowed_origins="*")

# Store latest telemetry data
latest_telemetry = {}
waypoints = []
events = []
fire_location = None
pending_command = None  # Store command from user to drone

@app.route('/')
def index():
    """Serve the dashboard HTML page"""
    return render_template('dashboard.html')

@app.route('/telemetry', methods=['POST'])
def receive_telemetry():
    """Receive telemetry data from drone script"""
    global latest_telemetry, fire_location
    data = request.json
    latest_telemetry = data

    # Check if fire detected
    if 'fire_lat' in data and 'fire_lon' in data:
        fire_location = {
            'lat': data['fire_lat'],
            'lon': data['fire_lon']
        }

    # Broadcast to all connected clients
    socketio.emit('telemetry_update', data)
    return jsonify({"status": "ok"})

@app.route('/waypoints', methods=['POST'])
def receive_waypoints():
    """Receive planned waypoints from drone script"""
    global waypoints
    data = request.json
    waypoints = data.get('waypoints', [])

    # Broadcast to all connected clients
    socketio.emit('waypoints_update', {"waypoints": waypoints})
    return jsonify({"status": "ok", "count": len(waypoints)})

@app.route('/event', methods=['POST'])
def receive_event():
    """Receive mission events from drone script"""
    global events
    data = request.json

    # Add timestamp if not present
    if 'timestamp' not in data:
        data['timestamp'] = datetime.now().isoformat()

    events.append(data)

    # Keep only last 50 events
    if len(events) > 50:
        events = events[-50:]

    # Broadcast to all connected clients
    socketio.emit('event_update', data)
    return jsonify({"status": "ok"})

@app.route('/api/status', methods=['GET'])
def get_status():
    """Get current status (for initial page load)"""
    return jsonify({
        "telemetry": latest_telemetry,
        "waypoints": waypoints,
        "events": events[-10:],  # Last 10 events
        "fire_location": fire_location
    })

@app.route('/api/send_command', methods=['POST'])
def send_command():
    """Receive waypoint command from user (dashboard or API)"""
    global pending_command
    data = request.json

    command_type = data.get("type")
    if command_type == "goto":
        lat = data.get("lat")
        lon = data.get("lon")

        if lat is None or lon is None:
            return jsonify({"status": "error", "message": "Missing lat/lon"}), 400

        pending_command = {
            "type": "goto",
            "lat": lat,
            "lon": lon
        }
        print(f"📥 New waypoint command: ({lat:.6f}, {lon:.6f})")
        return jsonify({"status": "ok", "message": "Command queued"})

    elif command_type == "land":
        pending_command = {"type": "land"}
        print(f"📥 Land command received")
        return jsonify({"status": "ok", "message": "Land command queued"})

    return jsonify({"status": "error", "message": "Unknown command type"}), 400

@app.route('/api/get_command', methods=['GET'])
def get_command():
    """Drone polls this endpoint to check for new commands"""
    global pending_command

    if pending_command:
        command = pending_command
        pending_command = None  # Clear after sending
        return jsonify({"has_command": True, "command": command})
    else:
        return jsonify({"has_command": False})

@socketio.on('connect')
def handle_connect():
    """Handle client connection"""
    print(f"Client connected")
    # Send current state to newly connected client
    emit('initial_state', {
        "telemetry": latest_telemetry,
        "waypoints": waypoints,
        "events": events[-10:],
        "fire_location": fire_location
    })

@socketio.on('disconnect')
def handle_disconnect():
    """Handle client disconnection"""
    print(f"Client disconnected")

if __name__ == '__main__':
    print("\n" + "="*60)
    print("    DRONE DASHBOARD SERVER")
    print("="*60)
    print("\nStarting dashboard server...")
    print("Dashboard URL: http://127.0.0.1:5000")
    print("\nWaiting for connections...")
    print("="*60 + "\n")

    socketio.run(app, host='0.0.0.0', port=5000, debug=False, allow_unsafe_werkzeug=True)
