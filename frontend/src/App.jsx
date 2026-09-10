import React, { useEffect, useMemo, useRef, useState } from "react";
import TrainMap from "./TrainMap.jsx";
import TrainDetails from "./TrainDetails.jsx";
import StationDetails from "./StationDetails.jsx";
import { fetchGeometry, fetchTrains } from "./api.js";
import { LINE_COLORS } from "./format.js";
import { url } from "./config.js";

// The backend refreshes its snapshot every 5s; polling at the same rate keeps
// the browser in step without adding load on MARTA.
const REFRESH_MS = 5000;

// How far the bottom sheet can be dragged, as a share of the area it covers.
// The floor keeps the header reachable; the ceiling keeps some map in view.
const SHEET_MIN = 0.2;
const SHEET_MAX = 0.85;
// how much one arrow key press moves the sheet edge
const SHEET_STEP = 40;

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

  // Dragging the sheet's grip resizes it.  Height is held as a pixel value and
  // handed to the stylesheet as --sheet-h; only the narrow-screen rules read
  // it, so the desktop panel is unaffected by whatever was dragged on a phone.
  const asideRef = useRef(null);
  const dragFrom = useRef(null);
  const [sheetHeight, setSheetHeight] = useState(null);

  const clampSheet = (px) => {
    const area = asideRef.current?.parentElement?.clientHeight ?? 0;
    return Math.round(Math.min(Math.max(px, area * SHEET_MIN), area * SHEET_MAX));
  };
  const sheetNow = () => asideRef.current?.getBoundingClientRect().height ?? 0;

  const startResize = (e) => {
    e.currentTarget.setPointerCapture(e.pointerId);
    dragFrom.current = { y: e.clientY, height: sheetNow() };
  };
  const onResize = (e) => {
    const from = dragFrom.current;
    if (!from) return;
    // dragging up is a smaller clientY, and makes the sheet taller
    setSheetHeight(clampSheet(from.height + (from.y - e.clientY)));
  };
  const endResize = (e) => {
    dragFrom.current = null;
    e.currentTarget.releasePointerCapture?.(e.pointerId);
  };
  const nudgeResize = (e) => {
    const step = e.key === "ArrowUp" ? SHEET_STEP : e.key === "ArrowDown" ? -SHEET_STEP : 0;
    if (!step) return;
    e.preventDefault();
    setSheetHeight(clampSheet(sheetNow() + step));
  };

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
        <aside
          ref={asideRef}
          className={panelOpen ? "open" : ""}
          style={sheetHeight ? { "--sheet-h": `${sheetHeight}px` } : undefined}
        >
          <div
            className="sheet-grip"
            role="separator"
            aria-orientation="horizontal"
            aria-label="Resize panel"
            tabIndex={0}
            onPointerDown={startResize}
            onPointerMove={onResize}
            onPointerUp={endResize}
            onPointerCancel={endResize}
            onKeyDown={nudgeResize}
          />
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
