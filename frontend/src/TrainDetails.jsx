import React from "react";
import { LINE_COLORS, delayStatus, direction, distance, duration } from "./format.js";

export default function TrainDetails({ train, stationNames, onClose }) {
  const name = (station) => stationNames[station] || station;
  if (!train) {
    return (
      <div className="details empty">
        <p>
          Click a train to see where it is and whether it is running late, or a station
          for its next arrivals.
        </p>
      </div>
    );
  }

  const status = delayStatus(train.delay_seconds);
  const next = train.next_stop;

  return (
    <div className="details">
      <header>
        <span className="line-chip" style={{ background: LINE_COLORS[train.line] }}>
          {train.line}
        </span>
        <div>
          <h2>Train {train.id}</h2>
          <p className="sub">
            {direction(train.direction)} to {train.destination}
          </p>
        </div>
        <button className="close" onClick={onClose} aria-label="Close">
          ×
        </button>
      </header>

      <div className={`status ${status.tone}`}>{status.label}</div>

      <section>
        <h3>Next stop</h3>
        <div className="next-stop">{name(next.station)}</div>
        <dl>
          <div>
            <dt>Arrives in</dt>
            <dd>{duration(next.eta_seconds)}</dd>
          </div>
          <div>
            <dt>Distance away</dt>
            <dd>{distance(next.distance_m)}</dd>
          </div>
          <div>
            <dt>Scheduled</dt>
            <dd>{next.arrival_time}</dd>
          </div>
        </dl>
      </section>

      {train.upcoming.length > 0 && (
        <section>
          <h3>Then</h3>
          <ul className="upcoming">
            {train.upcoming.map((s) => (
              <li key={s.station}>
                <span>{name(s.station)}</span>
                <span className="eta">{duration(s.eta_seconds)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="meta">
        <h3>Position</h3>
        <dl>
          <div>
            <dt>GPS</dt>
            <dd>
              {train.lat.toFixed(5)}, {train.lon.toFixed(5)}
            </dd>
          </div>
          <div>
            <dt>Off track</dt>
            <dd>{train.off_track_m} m</dd>
          </div>
          <div>
            <dt>Reported</dt>
            <dd>{train.event_time ? train.event_time.slice(11, 19) : "--"}</dd>
          </div>
        </dl>
      </section>
    </div>
  );
}
