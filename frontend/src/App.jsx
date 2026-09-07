import React, { useEffect, useMemo, useState } from "react";
import TrainMap from "./TrainMap.jsx";
import TrainDetails from "./TrainDetails.jsx";
import { fetchGeometry, fetchTrains } from "./api.js";
import { LINE_COLORS } from "./format.js";

// The backend refreshes its snapshot every 5s; polling at the same rate keeps
// the browser in step without adding load on MARTA.
const REFRESH_MS = 5000;

export default function App() {
  const [geometry, setGeometry] = useState(null);
  const [feed, setFeed] = useState(null);
  const [error, setError] = useState(null);
  const [selectedId, setSelectedId] = useState(null);

  useEffect(() => {
    fetchGeometry().then(setGeometry).catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    let cancelled = false;
    const load = () =>
      fetchTrains()
        .then((data) => {
          if (cancelled) return;
          setFeed(data);
          setError(data.error || null);
        })
        .catch((e) => !cancelled && setError(e.message));
    load();
    const id = setInterval(load, REFRESH_MS);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, []);

  const trains = feed?.trains ?? [];
  const selected = useMemo(
    () => trains.find((t) => t.id === selectedId) ?? null,
    [trains, selectedId]
  );
  // Station display names live with the map geometry, so the panel and the
  // map labels always agree.
  const stationNames = useMemo(() => {
    const out = {};
    for (const line of Object.values(geometry?.lines ?? {})) {
      for (const st of line.stations) out[st.name] = st.label;
    }
    return out;
  }, [geometry]);
  const counts = useMemo(() => {
    const out = {};
    for (const t of trains) out[t.line] = (out[t.line] || 0) + 1;
    return out;
  }, [trains]);

  return (
    <div className="app">
      <header className="topbar">
        <h1>MARTA Live Trains</h1>
        <div className="legend">
          {Object.keys(LINE_COLORS).map((line) => (
            <span key={line} className="legend-item">
              <i style={{ background: LINE_COLORS[line] }} />
              {line.charAt(0) + line.slice(1).toLowerCase()}
              <b>{counts[line] || 0}</b>
            </span>
          ))}
        </div>
        <div className="feed-status">
          {error ? (
            <span className="bad">feed error: {error}</span>
          ) : feed?.updated_at ? (
            <span>
              {trains.length} trains · updated {new Date(feed.updated_at).toLocaleTimeString()}
            </span>
          ) : (
            <span>connecting…</span>
          )}
        </div>
      </header>

      <main>
        {geometry ? (
          <TrainMap
            geometry={geometry}
            trains={trains}
            selectedId={selectedId}
            onSelect={setSelectedId}
          />
        ) : (
          <div className="map loading">loading map…</div>
        )}
        <aside>
          <TrainDetails
            train={selected}
            stationNames={stationNames}
            onClose={() => setSelectedId(null)}
          />
        </aside>
      </main>
    </div>
  );
}
