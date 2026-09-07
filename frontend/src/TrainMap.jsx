import React, { useLayoutEffect, useMemo, useRef, useState } from "react";
import { TransformComponent, TransformWrapper } from "react-zoom-pan-pinch";
import { LINE_COLORS } from "./format.js";

// Labels are hidden until you zoom past these multiples of the fit-to-window
// scale: tier 1 is always on, tier 3 is the crowded downtown knot.
const TIER_ZOOM = { 1: 0, 2: 1.5, 3: 2.2 };

/**
 * The map is the Wikipedia MARTA SVG with its baked-in text stripped out, so
 * station names are drawn here instead and stay the same size at every zoom
 * level.  Trains are drawn in an SVG overlay sharing the map's coordinate
 * system, so a train's (x, y) from the backend lands exactly on the drawn line.
 */
export default function TrainMap({ geometry, trains, selectedId, onSelect }) {
  const { width, height } = geometry.map;
  const containerRef = useRef(null);
  const [initialScale, setInitialScale] = useState(null);
  const [scale, setScale] = useState(1);

  useLayoutEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const fit = () => {
      const s = Math.min(el.clientWidth / width, el.clientHeight / height) * 0.98;
      setInitialScale(s > 0 ? s : 1);
    };
    fit();
    window.addEventListener("resize", fit, { once: true });
    return () => window.removeEventListener("resize", fit);
  }, [width, height]);

  // One entry per station, even where several lines share it.
  const stations = useMemo(() => {
    const seen = new Map();
    for (const line of Object.values(geometry.lines)) {
      for (const st of line.stations) if (!seen.has(st.name)) seen.set(st.name, st);
    }
    return [...seen.values()];
  }, [geometry]);

  // Everything drawn in the overlay is counter-scaled by k, so it keeps a
  // constant on-screen size however far you zoom in.
  const k = 1 / scale;
  const zoom = initialScale ? scale / initialScale : 1;

  return (
    <div className="map" ref={containerRef}>
      {initialScale && (
        <TransformWrapper
          initialScale={initialScale}
          minScale={initialScale * 0.8}
          maxScale={initialScale * 14}
          centerOnInit
          limitToBounds={false}
          doubleClick={{ mode: "zoomIn", step: 0.7 }}
          wheel={{ step: 0.12 }}
          onTransformed={(_, state) => setScale(state.scale)}
        >
          <TransformComponent wrapperClass="map-viewport" contentClass="map-content">
            <div style={{ width, height, position: "relative" }}>
              <img
                src="/marta_map.svg"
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
                onClick={() => onSelect(null)}
              >
                {stations
                  .filter((s) => zoom >= TIER_ZOOM[s.label_tier])
                  .map((s) => (
                    <text
                      key={s.name}
                      className="station-label"
                      x={s.x + s.label_dx * k}
                      y={s.y + s.label_dy * k}
                      textAnchor={s.label_anchor}
                      fontSize={13 * k}
                      strokeWidth={3.5 * k}
                    >
                      {s.label}
                    </text>
                  ))}

                {trains.map((t) => {
                  const selected = t.id === selectedId;
                  return (
                    <g
                      key={t.id}
                      className="train"
                      style={{ transform: `translate(${t.x}px, ${t.y}px)` }}
                      onClick={(e) => {
                        e.stopPropagation();
                        onSelect(selected ? null : t.id);
                      }}
                    >
                      {selected && (
                        <>
                          <circle className="halo" r={20 * k} fill={LINE_COLORS[t.line]} />
                          <circle
                            r={14 * k}
                            fill="none"
                            stroke="#11161c"
                            strokeWidth={2.5 * k}
                          />
                        </>
                      )}
                      <circle
                        r={8 * k}
                        fill={LINE_COLORS[t.line] || "#333"}
                        stroke="#fff"
                        strokeWidth={2.5 * k}
                      />
                      <text className="train-id" y={3.5 * k} fontSize={9 * k} fill="#fff">
                        {t.id}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>
          </TransformComponent>
        </TransformWrapper>
      )}
      <div className="map-hint">scroll to zoom · drag to pan · click a train</div>
    </div>
  );
}
