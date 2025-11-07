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
