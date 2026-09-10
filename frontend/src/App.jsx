import React, { useEffect, useMemo, useState } from "react";
import TrainMap from "./TrainMap.jsx";
import TrainDetails from "./TrainDetails.jsx";
import StationDetails from "./StationDetails.jsx";
import { fetchGeometry, fetchTrains } from "./api.js";
import { LINE_COLORS } from "./format.js";
import { url } from "./config.js";

// The backend refreshes its snapshot every 5s; polling at the same rate keeps
// the browser in step without adding load on MARTA.
const REFRESH_MS = 5000;

export default function App() {
  const [geometry, setGeometry] = useState(null);
  const [feed, setFeed] = useState(null);
  const [error, setError] = useState(null);
  // { type: "train", id } | { type: "station", name } | null
  const [selection, setSelection] = useState(null);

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
  const selectedTrain = useMemo(
    () => (selection?.type === "train" ? trains.find((t) => t.id === selection.id) ?? null : null),
    [trains, selection]
  );
  // Station display names live with the map geometry, so the panel and the
  // map labels always agree.
  const stations = useMemo(() => {
    const out = {};
    for (const [line, info] of Object.entries(geometry?.lines ?? {})) {
      for (const st of info.stations) {
        out[st.name] = out[st.name] ?? { name: st.name, label: st.label, lines: [] };
        out[st.name].lines.push(line);
      }
    }
    return out;
  }, [geometry]);
  const stationNames = useMemo(
    () => Object.fromEntries(Object.values(stations).map((s) => [s.name, s.label])),
    [stations]
  );

  // Every train reporting a stop at the selected station, soonest first.
  const arrivals = useMemo(() => {
    if (selection?.type !== "station") return [];
    const out = [];
    for (const train of trains) {
      const stop = [train.next_stop, ...train.upcoming].find(
        (s) => s.station === selection.name
      );
      if (stop) out.push({ train, eta_seconds: stop.eta_seconds });
    }
    return out.sort((a, b) => a.eta_seconds - b.eta_seconds);
  }, [trains, selection]);
  // On narrow screens the panel is a bottom sheet over the map, so it only
  // slides up once there is something to show.
  const panelOpen = !!(
    selection?.type === "station" ? stations[selection.name] : selectedTrain
  );
  const counts = useMemo(() => {
    const out = {};
    for (const t of trains) out[t.line] = (out[t.line] || 0) + 1;
    return out;
  }, [trains]);

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <img className="brand-mark" src={url("/logo.png")} alt="" aria-hidden="true" />
          <h1>MARTA Live Trains</h1>
        </div>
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
              {trains.length} trains · <span className="feed-verb">updated </span>
              {new Date(feed.updated_at).toLocaleTimeString()}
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
            selection={selection}
            onSelect={setSelection}
          />
        ) : (
          <div className="map loading">loading map…</div>
        )}
        <aside className={panelOpen ? "open" : ""}>
          {selection?.type === "station" ? (
            <StationDetails
              station={stations[selection.name]}
              arrivals={arrivals}
              onSelectTrain={(id) => setSelection({ type: "train", id })}
              onClose={() => setSelection(null)}
            />
          ) : (
            <TrainDetails
              train={selectedTrain}
              stationNames={stationNames}
              onClose={() => setSelection(null)}
            />
          )}
        </aside>
      </main>
    </div>
  );
}
