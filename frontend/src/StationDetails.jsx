import React from "react";
import { LINE_COLORS, delayBadge, direction, duration } from "./format.js";

/**
 * Arrivals board for one station: every train reporting a stop here, soonest
 * first.  Picking a train hands the selection over to the map, exactly as if
 * its marker had been clicked.
 */
export default function StationDetails({ station, arrivals, onSelectTrain, onClose }) {
  return (
    <div className="details">
      <header>
        <div>
          <h2>{station.label}</h2>
          <p className="sub">
            {station.lines.map((line) => (
              <span key={line} className="line-dot" style={{ background: LINE_COLORS[line] }} />
            ))}
            {arrivals.length} {arrivals.length === 1 ? "train" : "trains"} inbound
          </p>
        </div>
        <button className="close" onClick={onClose} aria-label="Close">
          ×
        </button>
      </header>

      {arrivals.length === 0 ? (
        <p className="muted">No trains are reporting an arrival here right now.</p>
      ) : (
        <ul className="arrivals">
          {arrivals.map(({ train, eta_seconds }) => {
            const badge = delayBadge(train.delay_seconds);
            return (
              <li key={train.id}>
                <button onClick={() => onSelectTrain(train.id)}>
                  <span className="line-chip" style={{ background: LINE_COLORS[train.line] }}>
                    {train.line}
                  </span>
                  <span className="arrival-where">
                    <span className="arrival-dest">{train.destination}</span>
                    <span className="arrival-train">
                      {direction(train.direction)} · Train {train.id}
                    </span>
                  </span>
                  <span className="arrival-when">
                    <b className="arrival-eta">{duration(eta_seconds)}</b>
                    {badge && <span className={`arrival-delay ${badge.tone}`}>{badge.label}</span>}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
