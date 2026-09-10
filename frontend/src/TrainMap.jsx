import React, { useLayoutEffect, useMemo, useRef, useState } from "react";
import { TransformComponent, TransformWrapper } from "react-zoom-pan-pinch";
import { LINE_COLORS } from "./format.js";
import { url } from "./config.js";

/**
 * The map is the Wikipedia MARTA SVG with its baked-in text stripped out, so
 * station names are drawn here instead and stay the same size at every zoom
 * level.  Trains are drawn in an SVG overlay sharing the map's coordinate
 * system, so a train's (x, y) from the backend lands exactly on the drawn line.
 *
 * Nothing in here re-renders while you zoom.  Labels and markers live inside
 * the zoomed layer, so the browser moves them with the map for free, and the
 * only thing that changes is the CSS variable --k (= 1 / scale), written
 * straight to the DOM in the same frame the zoom library writes its transform.
 * Sizes are expressed as calc(var(--k) * Npx), which cancels the zoom out and
 * leaves text and markers at a constant size on screen.
 */
// A pan ends in a click on whatever was under the cursor, which would other-
// wise clear or change the selection.  Anything past this many pixels from the
// press counts as a drag, not a click.
const DRAG_SLOP = 5;

// Station labels hold a constant size on screen, so the further the fit scale
// is below 1 the larger they draw relative to the map under them.  A desktop
// fits at around 0.6 and reads fine; a phone fits at half that and the downtown
// names become one illegible pile.  Below this fit scale, then, the map opens
// zoomed in rather than fitted -- the whole system is still a pinch away, since
// the fit scale stays the minimum either way.
const CRAMPED_FIT = 0.45;
const OPENING_SCALE = 0.72;

// match --ink and --marta-yellow in the stylesheet; SVG presentation attributes
// can't read CSS custom properties on every browser
const INK = "#0c1524";
const SELECTED = "#f7cd30";

export default function TrainMap({ geometry, trains, selection, onSelect }) {
  const selectedTrain = selection?.type === "train" ? selection.id : null;
  const selectedStation = selection?.type === "station" ? selection.name : null;
  const { width, height } = geometry.map;
  const containerRef = useRef(null);
  // { min, initial }: the same number on a wide screen, and on a narrow one an
  // opening zoom above the floor.  null until the container has been measured.
  const [zoom, setZoom] = useState(null);

  const pressedAt = useRef(null);
  const wasDrag = (e) => {
    const from = pressedAt.current;
    return !!from && Math.hypot(e.clientX - from.x, e.clientY - from.y) > DRAG_SLOP;
  };

  const measured = useRef(false);
  const setZoomScale = (scale) => {
    containerRef.current?.style.setProperty("--k", String(1 / scale));
  };

  useLayoutEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const fit = () => {
      // exactly fills the viewport in its tighter dimension, so at the minimum
      // zoom the map's edges sit flush with the screen rather than inside it
      const s = Math.min(el.clientWidth / width, el.clientHeight / height);
      const min = s > 0 ? s : 1;
      const initial = min < CRAMPED_FIT ? OPENING_SCALE : min;
      setZoom({ min, initial });
      // Only the first measurement seeds --k.  After that the wrapper holds
      // whatever zoom the reader is on -- a resize must not stamp the opening
      // scale over it -- and onTransformed keeps --k in step.
      if (!measured.current) {
        measured.current = true;
        setZoomScale(initial);
      }
    };
    fit();
    // the fit scale is also the minimum zoom, so it has to track the window
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, [width, height]);

  // One entry per station, carrying every line that serves it.
  const stations = useMemo(() => {
    const seen = new Map();
    for (const [name, line] of Object.entries(geometry.lines)) {
      for (const st of line.stations) {
        if (!seen.has(st.name)) seen.set(st.name, { ...st, lines: [] });
        seen.get(st.name).lines.push(name);
      }
    }
    return [...seen.values()];
  }, [geometry]);

  const offset = (dx, dy) => `translate(calc(var(--k) * ${dx}px), calc(var(--k) * ${dy}px))`;

  const pickStation = (name) => (e) => {
    e.stopPropagation();
    if (wasDrag(e)) return;
    onSelect(selectedStation === name ? null : { type: "station", name });
  };

  return (
    <div className="map" ref={containerRef}>
      {zoom && (
        <TransformWrapper
          initialScale={zoom.initial}
          minScale={zoom.min}
          maxScale={zoom.min * 14}
          centerOnInit
          // Keep the map covering the viewport: its edges can't be dragged
          // inside.  disablePadding drops the library's 100px of overshoot, and
          // leaving centerZoomedOut off pins the map centred whenever it is
          // smaller than the viewport.
          limitToBounds
          disablePadding
          doubleClick={{ mode: "zoomIn", step: 0.7 }}
          wheel={{ step: 0.12 }}
          onTransformed={(_, state) => setZoomScale(state.scale)}
        >
          <TransformComponent wrapperClass="map-viewport" contentClass="map-content">
            <div style={{ width, height, position: "relative" }}>
              <img
                src={url("/marta_map.svg")}
                width={width}
                height={height}
                alt="MARTA rail map"
                draggable={false}
              />
              <svg
                className="overlay"
                viewBox={`0 0 ${width} ${height}`}
                width={width}
                height={height}
                onPointerDown={(e) => (pressedAt.current = { x: e.clientX, y: e.clientY })}
                onClick={(e) => !wasDrag(e) && onSelect(null)}
              >
                {stations.map((s) => (
                  <g
                    key={s.name}
                    className="station"
                    style={{ transform: `translate(${s.x}px, ${s.y}px)` }}
                    onClick={pickStation(s.name)}
                  >
                    <g className="station-marker">
                      {selectedStation === s.name && (
                        <>
                          <circle className="halo" r="17" fill={INK} />
                          <circle r="12" fill="none" stroke={SELECTED} strokeWidth="3" />
                        </>
                      )}
                      {/* a bigger transparent disc so the dot is easy to hit */}
                      <circle r="11" fill="transparent" />
                      <circle
                        r="7"
                        fill="#fff"
                        stroke={s.lines.length > 1 ? "#1f2933" : LINE_COLORS[s.lines[0]]}
                        strokeWidth="3"
                      />
                    </g>
                  </g>
                ))}

                {stations.map((s) => (
                  <text
                    key={s.name}
                    className="station-label"
                    x={s.x}
                    y={s.y}
                    textAnchor={s.label_anchor}
                    style={{ transform: offset(s.label_dx, s.label_dy) }}
                    onClick={pickStation(s.name)}
                  >
                    {s.label}
                  </text>
                ))}

                {trains.map((t) => {
                  const selected = t.id === selectedTrain;
                  return (
                    <g
                      key={t.id}
                      className="train"
                      style={{ transform: `translate(${t.x}px, ${t.y}px)` }}
                      onClick={(e) => {
                        e.stopPropagation();
                        if (wasDrag(e)) return;
                        onSelect(selected ? null : { type: "train", id: t.id });
                      }}
                    >
                      {/* inner group carries the zoom cancellation, so the
                          outer one is free to animate between positions */}
                      <g className="train-marker">
                        {selected && (
                          <>
                            <circle className="halo" r="22" fill={LINE_COLORS[t.line]} />
                            <circle r="16" fill="none" stroke={SELECTED} strokeWidth="3" />
                          </>
                        )}
                        {/* nub pointing the way the train is going along the
                            line; its base tucks under the disc */}
                        <path
                          d="M 6 -6 L 19 0 L 6 6 Z"
                          fill={INK}
                          stroke="#fff"
                          strokeWidth="1"
                          strokeLinejoin="round"
                          style={{ transform: `rotate(${t.heading}deg)` }}
                        />
                        {/* r leaves the id clear of the ring: the text is 15
                            units wide, so it needs ~8.75 inside the stroke */}
                        <circle
                          r="10"
                          fill={LINE_COLORS[t.line] || "#333"}
                          stroke="#fff"
                          strokeWidth="2.5"
                        />
                        <text className="train-id" dominantBaseline="central">
                          {t.id}
                        </text>
                      </g>
                    </g>
                  );
                })}
              </svg>
            </div>
          </TransformComponent>
        </TransformWrapper>
      )}
      <div className="map-hint">pinch or scroll to zoom · drag to pan · tap a train or station</div>
    </div>
  );
}
