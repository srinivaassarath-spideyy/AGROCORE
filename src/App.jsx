import { useEffect, useState } from "react";

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";

import "./App.css";


function App() {

  // =====================================================
  // LIVE TELEMETRY
  // =====================================================

  const [data, setData] = useState(null);
  const [connected, setConnected] = useState(false);


  // =====================================================
  // TELEMETRY HISTORY
  // =====================================================

  const [history, setHistory] = useState([]);


  // =====================================================
  // PUMP EVENTS
  // =====================================================

  const [events, setEvents] = useState([]);


  // =====================================================
  // FETCH CURRENT TELEMETRY
  // =====================================================

  useEffect(() => {

    const fetchTelemetry = async () => {

      try {

        const response =
          await fetch("http://localhost:8000/api/telemetry");

        if (!response.ok) {
          throw new Error("Backend unavailable");
        }

        const telemetry = await response.json();

        setData(telemetry);
        setConnected(true);

      } catch (error) {

        console.error("Telemetry error:", error);
        setConnected(false);

      }

    };


    fetchTelemetry();

    const interval =
      setInterval(fetchTelemetry, 1000);


    return () => clearInterval(interval);

  }, []);
  // =====================================================
// FETCH PUMP EVENTS
// =====================================================

useEffect(() => {

  const fetchEvents = async () => {

    try {

      const response =
        await fetch("http://localhost:8000/api/events");

      if (!response.ok) {
        throw new Error("Events unavailable");
      }

      const result =
        await response.json();

      setEvents(result.events || []);

    } catch (error) {

      console.error(
        "Events error:",
        error
      );

    }

  };


  // Load immediately
  fetchEvents();


  // Refresh every 3 seconds
  const interval =
    setInterval(fetchEvents, 3000);


  return () =>
    clearInterval(interval);

}, []);


  // =====================================================
  // FETCH TELEMETRY HISTORY
  // =====================================================

  useEffect(() => {

    const fetchHistory = async () => {

      try {

        const response =
          await fetch("http://localhost:8000/api/history");

        if (!response.ok) {
          throw new Error("History unavailable");
        }

        const result = await response.json();

        const formattedHistory =
          result.data.map((item) => ({

            time: new Date(
              item.timestamp
            ).toLocaleTimeString([], {
              minute: "2-digit",
              second: "2-digit",
            }),

            zone1: item.zone1_moisture,

            zone2: item.zone2_moisture,

            tank: item.tank_level,

            temperature: item.temperature,

          }));


        setHistory(formattedHistory);

      } catch (error) {

        console.error(
          "History error:",
          error
        );

      }

    };


    fetchHistory();

    const interval =
      setInterval(fetchHistory, 3000);


    return () => clearInterval(interval);

  }, []);


  // =====================================================
  // FETCH PUMP EVENTS
  // =====================================================

  useEffect(() => {

    const fetchEvents = async () => {

      try {

        const response =
          await fetch("http://localhost:8000/api/events");

        if (!response.ok) {
          throw new Error("Events unavailable");
        }

        const result = await response.json();

        setEvents(result.events || []);

      } catch (error) {

        console.error(
          "Event error:",
          error
        );

      }

    };


    fetchEvents();

    const interval =
      setInterval(fetchEvents, 3000);


    return () => clearInterval(interval);

  }, []);


  // =====================================================
  // CURRENT VALUES
  // =====================================================

  const zone1 =
    data?.zone1_moisture ?? 0;

  const zone2 =
    data?.zone2_moisture ?? 0;

  const rain =
    data?.rain ?? 0;

  const temperature =
    data?.temperature ?? 0;

  const humidity =
    data?.humidity ?? 0;

  const tank =
    data?.tank_level ?? 0;

  const pump =
    data?.pump ?? false;


  // =====================================================
  // INTELLIGENCE ENGINE
  // =====================================================

  let intelligenceMessage =
    "SYSTEM MONITORING";

  let intelligenceDetail =
    "Sensor-fusion engine is continuously evaluating agricultural conditions.";

  let intelligenceClass =
    "normal";


  if (tank < 0) {

    intelligenceMessage =
      "IRRIGATION BLOCKED";

    intelligenceDetail =
      "Tank-level sensor is unavailable. AGROCORE has blocked irrigation as a safety measure.";

    intelligenceClass =
      "danger";

  }

  else if (tank < 20) {

    intelligenceMessage =
      "IRRIGATION LOCKED";

    intelligenceDetail =
      `Reservoir level is critically low at ${tank.toFixed(
        1
      )}%. Pump operation is blocked to protect the water system.`;

    intelligenceClass =
      "warning";

  }

  else if (rain > 20) {

    intelligenceMessage =
      "IRRIGATION PAUSED";

    intelligenceDetail =
      `Rain activity detected at ${rain.toFixed(
        1
      )}%. AGROCORE is conserving water by suspending irrigation.`;

    intelligenceClass =
      "rain";

  }

  else if (pump) {

    intelligenceMessage =
      "IRRIGATION ACTIVE";

    intelligenceDetail =
      `Zone 01 is at ${zone1.toFixed(
        1
      )}% and Zone 02 is at ${zone2.toFixed(
        1
      )}%. Both zones require water and the reservoir is at ${tank.toFixed(
        1
      )}%.`;

    intelligenceClass =
      "active";

  }

  else if (
    zone1 > 50 &&
    zone2 > 50
  ) {

    intelligenceMessage =
      "MOISTURE OPTIMAL";

    intelligenceDetail =
      `Both zones are sufficiently hydrated at ${zone1.toFixed(
        1
      )}% and ${zone2.toFixed(
        1
      )}%. Irrigation remains off to conserve water.`;

    intelligenceClass =
      "optimal";

  }


  // =====================================================
  // EVENT HELPERS
  // =====================================================

  const formatEventTime = (timestamp) => {

    if (!timestamp) {
      return "--:--:--";
    }

    return new Date(timestamp).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });

  };


  const getEventClass = (type) => {

    if (type?.includes("STOPPED")) {
      return "event-stopped";
    }

    if (
      type?.includes("STARTED") ||
      type?.includes("ACTIVE")
    ) {
      return "event-active";
    }

    return "event-normal";

  };


  const getEventIcon = (type) => {

    if (type?.includes("STOPPED")) {
      return "■";
    }

    if (
      type?.includes("STARTED") ||
      type?.includes("ACTIVE")
    ) {
      return "●";
    }

    return "○";

  };


  // =====================================================
  // UI
  // =====================================================

  return (

    <div className="app">


      {/* =================================================
          HEADER
      ================================================= */}

      <header className="topbar">

        <div>

          <h1>
            AGROCORE
          </h1>

          <p>
            AUTONOMOUS AGRICULTURAL INTELLIGENCE
          </p>

        </div>


        <div className="connection">

          <span
            className={
              connected
                ? "status-dot online"
                : "status-dot"
            }
          />

          {connected
            ? "SYSTEM ONLINE"
            : "CONNECTING..."}

        </div>

      </header>


      {/* =================================================
          LIVE TELEMETRY
      ================================================= */}

      <section>

        <div className="section-title">

          <span>
            LIVE TELEMETRY
          </span>

          <span className="live-label">
            ● LIVE
          </span>

        </div>


        <div className="telemetry-grid">


          <div className="telemetry-card">

            <span className="card-label">
              ZONE 01
            </span>

            <strong>
              {zone1.toFixed(1)}%
            </strong>

            <small>
              SOIL MOISTURE
            </small>

          </div>


          <div className="telemetry-card">

            <span className="card-label">
              ZONE 02
            </span>

            <strong>
              {zone2.toFixed(1)}%
            </strong>

            <small>
              SOIL MOISTURE
            </small>

          </div>


          <div className="telemetry-card">

            <span className="card-label">
              WATER
            </span>

            <strong>
              {tank >= 0
                ? `${tank.toFixed(1)}%`
                : "ERROR"}
            </strong>

            <small>
              RESERVOIR LEVEL
            </small>

          </div>


          <div className="telemetry-card">

            <span className="card-label">
              RAIN
            </span>

            <strong>
              {rain.toFixed(1)}%
            </strong>

            <small>
              PRECIPITATION
            </small>

          </div>


        </div>

      </section>


      {/* =================================================
          MAIN GRID
      ================================================= */}

      <div className="main-grid">


        {/* =================================================
            INTELLIGENCE CENTER
        ================================================= */}

        <section className="panel intelligence">


          <div className="panel-header">

            <span>
              INTELLIGENCE CENTER
            </span>

            <span className="live-label">
              AUTONOMOUS
            </span>

          </div>


          <div
            className={
              `decision ${intelligenceClass}`
            }
          >

            <div className="decision-icon">

              {pump
                ? "💧"
                : "◉"}

            </div>


            <div>

              <h2>
                {intelligenceMessage}
              </h2>

              <p>
                {intelligenceDetail}
              </p>

            </div>

          </div>


          <div className="logic-flow">

            <div>

              <span>
                01
              </span>

              SENSE

            </div>


            <div className="arrow">
              →
            </div>


            <div>

              <span>
                02
              </span>

              ANALYZE

            </div>


            <div className="arrow">
              →
            </div>


            <div>

              <span>
                03
              </span>

              DECIDE

            </div>


            <div className="arrow">
              →
            </div>


            <div>

              <span>
                04
              </span>

              ACT

            </div>

          </div>


        </section>


        {/* =================================================
            OPERATIONAL STATUS
        ================================================= */}

        <section className="panel">


          <div className="panel-header">

            <span>
              OPERATIONAL STATUS
            </span>

          </div>


          <div className="status-row">

            <span>
              PUMP
            </span>

            <strong
              className={
                pump ? "active" : ""
              }
            >

              {pump
                ? "ACTIVE"
                : "STANDBY"}

            </strong>

          </div>


          <div className="status-row">

            <span>
              TEMPERATURE
            </span>

            <strong>

              {temperature.toFixed(1)}
              {" "}°C

            </strong>

          </div>


          <div className="status-row">

            <span>
              HUMIDITY
            </span>

            <strong>

              {humidity.toFixed(1)}
              %

            </strong>

          </div>


          <div className="status-row">

            <span>
              TANK DISTANCE
            </span>

            <strong>

              {data?.tank_distance >= 0
                ? `${data.tank_distance.toFixed(1)} cm`
                : "SENSOR ERROR"}

            </strong>

          </div>


          <div className="status-row">

            <span>
              CONTROL MODE
            </span>

            <strong>
              AUTONOMOUS
            </strong>

          </div>


        </section>


      </div>


      {/* =================================================
          LIVE MOISTURE GRAPH
      ================================================= */}

      <section className="panel graph-panel">


        <div className="panel-header">

          <span>
            LIVE MOISTURE INTELLIGENCE
          </span>

          <span className="live-label">
            HISTORY
          </span>

        </div>


        <div className="graph-container">


          {history.length > 0 ? (

            <ResponsiveContainer
              width="100%"
              height={320}
            >

              <LineChart
                data={history}
                margin={{
                  top: 15,
                  right: 20,
                  left: 0,
                  bottom: 5,
                }}
              >

                <CartesianGrid
                  strokeDasharray="3 3"
                  stroke="rgba(255,255,255,0.07)"
                />


                <XAxis
                  dataKey="time"
                  stroke="rgba(255,255,255,0.45)"
                  tick={{
                    fontSize: 10,
                  }}
                />


                <YAxis
                  domain={[0, 100]}
                  stroke="rgba(255,255,255,0.45)"
                  tick={{
                    fontSize: 10,
                  }}
                />


                <Tooltip
                  contentStyle={{
                    background:
                      "#07140f",
                    border:
                      "1px solid rgba(255,255,255,0.12)",
                    borderRadius:
                      "10px",
                    color:
                      "#ffffff",
                  }}
                />


                <Line
                  type="monotone"
                  dataKey="zone1"
                  name="ZONE 01"
                  stroke="#55e878"
                  strokeWidth={3}
                  dot={false}
                  activeDot={{
                    r: 5,
                  }}
                />


                <Line
                  type="monotone"
                  dataKey="zone2"
                  name="ZONE 02"
                  stroke="#67b7ff"
                  strokeWidth={3}
                  dot={false}
                  activeDot={{
                    r: 5,
                  }}
                />


              </LineChart>

            </ResponsiveContainer>

          ) : (

            <div className="graph-loading">

              WAITING FOR TELEMETRY HISTORY...

            </div>

          )}


        </div>


        <div className="graph-legend">

          <span>

            <i className="legend-zone1"></i>

            ZONE 01

          </span>


          <span>

            <i className="legend-zone2"></i>

            ZONE 02

          </span>

        </div>


      </section>


      {/* =================================================
          PUMP EVENT INTELLIGENCE
      ================================================= */}

      <section className="panel event-panel">


        <div className="panel-header">

          <span>
            PUMP EVENT INTELLIGENCE
          </span>

          <span className="live-label">
            {events.length > 0
              ? `${events.length} EVENTS`
              : "MONITORING"}
          </span>

        </div>


        {events.length === 0 ? (

          <div className="event-empty">

            <div className="event-empty-icon">
              ◌
            </div>

            <div>
              WAITING FOR IRRIGATION EVENTS...
            </div>

          </div>

        ) : (

          <div className="event-list">

            {[...events]
              .reverse()
              .map((event, index) => (

                <div
                  className={`event-item ${getEventClass(event.type)}`}
                  key={`${event.timestamp}-${index}`}
                >


                  <div className="event-indicator">

                    <span>
                      {getEventIcon(event.type)}
                    </span>

                  </div>


                  <div className="event-main">


                    <div className="event-top">

                      <strong>
                        {event.type}
                      </strong>

                      <span className="event-time">
                        {formatEventTime(
                          event.timestamp
                        )}
                      </span>

                    </div>


                    <div className="event-reason">

                      {event.reason}

                    </div>


                    <div className="event-metrics">

                      <span>
                        ZONE 01
                        <b>
                          {event.zone1_moisture?.toFixed(1)}%
                        </b>
                      </span>


                      <span>
                        ZONE 02
                        <b>
                          {event.zone2_moisture?.toFixed(1)}%
                        </b>
                      </span>


                      <span>
                        TANK
                        <b>
                          {event.tank_level >= 0
                            ? `${event.tank_level.toFixed(1)}%`
                            : "SENSOR ERROR"}
                        </b>
                      </span>


                      <span>
                        PUMP
                        <b>
                          {event.pump
                            ? "ON"
                            : "OFF"}
                        </b>
                      </span>

                    </div>


                  </div>


                </div>

              ))}

          </div>

        )}


      </section>


      {/* =================================================
          ALERT CENTER
      ================================================= */}

      <section className="panel alert-panel">


        <div className="panel-header">

          <span>
            ALERT CENTER
          </span>

        </div>


        {tank < 0 ? (

          <div className="alert danger">

            ⚠ TANK SENSOR ERROR — IRRIGATION BLOCKED

          </div>

        ) : tank < 20 ? (

          <div className="alert warning">

            ⚠ LOW WATER LEVEL — IRRIGATION LOCKED

          </div>

        ) : rain > 20 ? (

          <div className="alert">

            🌧 RAIN DETECTED — IRRIGATION PAUSED

          </div>

        ) : pump ? (

          <div className="alert success">

            ✓ IRRIGATION ACTIVE — ZONES REQUIRE WATER

          </div>

        ) : (

          <div className="alert success">

            ✓ SYSTEM OPERATING NORMALLY

          </div>

        )}


      </section>


      {/* =================================================
          FOOTER
      ================================================= */}

      <footer>

        <span>
          AGROCORE v1.0
        </span>

        <span>

          {connected
            ? "LIVE TELEMETRY CONNECTED"
            : "WAITING FOR TELEMETRY"}

        </span>

      </footer>


    </div>

  );

}


export default App;
