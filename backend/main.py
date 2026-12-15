from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from datetime import datetime

app = FastAPI(title="AGROCORE Backend")

# --------------------------------------------------
# CORS
# --------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --------------------------------------------------
# TELEMETRY MODEL
# --------------------------------------------------

class Telemetry(BaseModel):
    zone1_moisture: float
    zone2_moisture: float
    rain: float
    temperature: float
    humidity: float
    tank_level: float
    tank_distance: float
    pump: bool


# --------------------------------------------------
# LATEST TELEMETRY
# --------------------------------------------------

latest_data = {
    "zone1_moisture": 0,
    "zone2_moisture": 0,
    "rain": 0,
    "temperature": 0,
    "humidity": 0,
    "tank_level": 0,
    "tank_distance": 0,
    "pump": False,
    "timestamp": None
}


# --------------------------------------------------
# TELEMETRY HISTORY
# --------------------------------------------------

telemetry_history = []

MAX_HISTORY = 120


# --------------------------------------------------
# PUMP EVENTS
# --------------------------------------------------

pump_events = []

MAX_EVENTS = 50

last_pump_state = None

# Prevent duplicate "pump active" events
active_event_recorded = False


# --------------------------------------------------
# DECISION REASON
# --------------------------------------------------

def determine_reason(data):

    if data.tank_level < 0:
        return "Tank sensor unavailable"

    if data.tank_level < 20:
        return "Reservoir level critically low"

    if data.rain > 20:
        return "Rain detected — irrigation paused"

    if data.pump:
        return "Soil moisture below irrigation threshold"

    if data.zone1_moisture > 50 and data.zone2_moisture > 50:
        return "Both zones reached moisture target"

    return "System monitoring conditions"


# --------------------------------------------------
# ROOT
# --------------------------------------------------

@app.get("/")
def root():

    return {
        "system": "AGROCORE",
        "status": "ONLINE"
    }


# --------------------------------------------------
# RECEIVE TELEMETRY
# --------------------------------------------------

@app.post("/api/telemetry")
def receive_telemetry(data: Telemetry):

    global latest_data
    global last_pump_state
    global active_event_recorded

    timestamp = datetime.now().isoformat()

    # ----------------------------------------------
    # Save latest telemetry
    # ----------------------------------------------

    latest_data = {
        **data.model_dump(),
        "timestamp": timestamp
    }


    # ----------------------------------------------
    # Save telemetry history
    # ----------------------------------------------

    telemetry_history.append(
        latest_data.copy()
    )

    if len(telemetry_history) > MAX_HISTORY:

        telemetry_history.pop(0)


    # ----------------------------------------------
    # EVENT DETECTION
    # ----------------------------------------------

    # FIRST TELEMETRY AFTER BACKEND START
    if last_pump_state is None:

        if data.pump:

            event_type = "IRRIGATION ACTIVE"

            reason = determine_reason(data)

            event = {
                "type": event_type,
                "pump": True,
                "reason": reason,
                "zone1_moisture": data.zone1_moisture,
                "zone2_moisture": data.zone2_moisture,
                "tank_level": data.tank_level,
                "timestamp": timestamp
            }

            pump_events.append(event)

            active_event_recorded = True

            print("")
            print("🚨 INITIAL IRRIGATION EVENT")
            print(event)
            print("")


        else:

            event_type = "SYSTEM INITIALIZED"

            event = {
                "type": event_type,
                "pump": False,
                "reason": "AGROCORE monitoring agricultural conditions",
                "zone1_moisture": data.zone1_moisture,
                "zone2_moisture": data.zone2_moisture,
                "tank_level": data.tank_level,
                "timestamp": timestamp
            }

            pump_events.append(event)

            print("")
            print("🚨 SYSTEM INITIALIZED")
            print(event)
            print("")


    # ----------------------------------------------
    # PUMP STATE CHANGED
    # ----------------------------------------------

    elif data.pump != last_pump_state:

        if data.pump:

            event_type = "IRRIGATION STARTED"

            active_event_recorded = True

        else:

            event_type = "IRRIGATION STOPPED"

            active_event_recorded = False


        event = {
            "type": event_type,
            "pump": data.pump,
            "reason": determine_reason(data),
            "zone1_moisture": data.zone1_moisture,
            "zone2_moisture": data.zone2_moisture,
            "tank_level": data.tank_level,
            "timestamp": timestamp
        }

        pump_events.append(event)

        if len(pump_events) > MAX_EVENTS:

            pump_events.pop(0)


        print("")
        print("🚨 PUMP EVENT")
        print(event)
        print("")


    # ----------------------------------------------
    # SAFETY NET
    # ----------------------------------------------

    # If backend receives pump=true but somehow
    # no active event exists, create one.

    elif data.pump and not active_event_recorded:

        event = {
            "type": "IRRIGATION ACTIVE",
            "pump": True,
            "reason": determine_reason(data),
            "zone1_moisture": data.zone1_moisture,
            "zone2_moisture": data.zone2_moisture,
            "tank_level": data.tank_level,
            "timestamp": timestamp
        }

        pump_events.append(event)

        active_event_recorded = True

        print("")
        print("🚨 IRRIGATION ACTIVE")
        print(event)
        print("")


    # ----------------------------------------------
    # UPDATE PUMP STATE
    # ----------------------------------------------

    last_pump_state = data.pump


    # ----------------------------------------------
    # TERMINAL LOG
    # ----------------------------------------------

    print("📡 TELEMETRY RECEIVED")

    print(latest_data)


    return {
        "status": "received",
        "data": latest_data
    }


# --------------------------------------------------
# GET CURRENT TELEMETRY
# --------------------------------------------------

@app.get("/api/telemetry")
def get_telemetry():

    return latest_data


# --------------------------------------------------
# GET TELEMETRY HISTORY
# --------------------------------------------------

@app.get("/api/history")
def get_history():

    return {
        "count": len(telemetry_history),
        "data": telemetry_history
    }


# --------------------------------------------------
# GET PUMP EVENTS
# --------------------------------------------------

@app.get("/api/events")
def get_events():

    return {
        "count": len(pump_events),
        "events": pump_events
    }
