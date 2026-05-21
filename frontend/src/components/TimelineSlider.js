import React, { useRef, useCallback, useEffect, useState } from "react";

/**
 * Dual-handle timeline slider for video trimming.
 * Two draggable oval handles. Bidirectional sync with parent state.
 */
export default function TimelineSlider({ duration, start, end, onStartChange, onEndChange }) {
  const trackRef = useRef(null);
  const [dragging, setDragging] = useState(null); // 'start' | 'end' | null
  const draggingRef = useRef(null);

  const dur = duration || 1;
  const minGap = 1; // minimum 1 second between handles

  const posFromEvent = useCallback((e) => {
    if (!trackRef.current) return 0;
    const rect = trackRef.current.getBoundingClientRect();
    const x = (e.touches ? e.touches[0].clientX : e.clientX);
    const ratio = Math.max(0, Math.min(1, (x - rect.left) / rect.width));
    return Math.round(ratio * dur * 10) / 10;
  }, [dur]);

  const onDown = useCallback((handle, e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragging(handle);
    draggingRef.current = handle;
  }, []);

  // Track click — move nearest handle
  const onTrackClick = useCallback((e) => {
    if (draggingRef.current) return;
    const pos = posFromEvent(e);
    const distStart = Math.abs(pos - start);
    const distEnd = Math.abs(pos - end);
    if (distStart < distEnd) {
      if (pos < end - minGap && pos >= 0) onStartChange(pos);
    } else {
      if (pos > start + minGap && pos <= dur) onEndChange(pos);
    }
  }, [start, end, dur, onStartChange, onEndChange, posFromEvent]);

  useEffect(() => {
    if (!dragging) return;

    const onMove = (e) => {
      e.preventDefault();
      const pos = posFromEvent(e);
      if (dragging === "start") {
        if (pos >= 0 && pos < end - minGap) onStartChange(pos);
      } else if (dragging === "end") {
        if (pos > start + minGap && pos <= dur) onEndChange(pos);
      }
    };

    const onUp = () => {
      setDragging(null);
      draggingRef.current = null;
    };

    document.addEventListener("mousemove", onMove);
    document.addEventListener("mouseup", onUp);
    document.addEventListener("touchmove", onMove, { passive: false });
    document.addEventListener("touchend", onUp);
    return () => {
      document.removeEventListener("mousemove", onMove);
      document.removeEventListener("mouseup", onUp);
      document.removeEventListener("touchmove", onMove);
      document.removeEventListener("touchend", onUp);
    };
  }, [dragging, start, end, dur, onStartChange, onEndChange, posFromEvent]);

  const startPct = (start / dur) * 100;
  const endPct = (end / dur) * 100;

  // Tick marks
  const tickInterval = dur <= 30 ? 1 : dur <= 120 ? 5 : dur <= 600 ? 10 : 30;
  const labelInterval = dur <= 30 ? 5 : dur <= 120 ? 30 : dur <= 600 ? 60 : 150;
  const ticks = [];
  for (let t = 0; t <= dur; t += tickInterval) {
    ticks.push({ time: t, major: t % labelInterval === 0 });
  }

  const fmtTime = (s) => {
    if (s >= 60) return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
    return `${s}s`;
  };

  return (
    <div className="select-none" data-testid="timeline-slider">
      {/* Clickable track area */}
      <div
        ref={trackRef}
        className="relative h-10 cursor-pointer"
        style={{ touchAction: "none" }}
        onMouseDown={onTrackClick}
      >
        {/* Track background */}
        <div className="absolute top-3 left-0 right-0 h-4 bg-[#111] rounded-lg border border-[#1E2424]" />

        {/* Selected range */}
        <div
          className="absolute top-3 h-4 bg-teal-500/25"
          style={{ left: `${startPct}%`, width: `${endPct - startPct}%` }}
        >
          <div className="absolute left-0 top-0 bottom-0 w-[2px] bg-teal-400" />
          <div className="absolute right-0 top-0 bottom-0 w-[2px] bg-teal-400" />
        </div>

        {/* Start Handle */}
        <div
          data-testid="handle-start"
          className="absolute top-0 z-30 flex items-center justify-center"
          style={{ left: `${startPct}%`, transform: "translateX(-50%)", width: 20, height: 40 }}
          onMouseDown={(e) => onDown("start", e)}
          onTouchStart={(e) => onDown("start", e)}
        >
          <div className={`w-[8px] h-[28px] rounded-full cursor-grab active:cursor-grabbing transition-transform
            ${dragging === "start" ? "bg-teal-300 scale-125 shadow-xl shadow-teal-400/50" : "bg-teal-400 hover:bg-teal-300 shadow-lg shadow-teal-500/30"}`} />
        </div>

        {/* End Handle */}
        <div
          data-testid="handle-end"
          className="absolute top-0 z-30 flex items-center justify-center"
          style={{ left: `${endPct}%`, transform: "translateX(-50%)", width: 20, height: 40 }}
          onMouseDown={(e) => onDown("end", e)}
          onTouchStart={(e) => onDown("end", e)}
        >
          <div className={`w-[8px] h-[28px] rounded-full cursor-grab active:cursor-grabbing transition-transform
            ${dragging === "end" ? "bg-teal-300 scale-125 shadow-xl shadow-teal-400/50" : "bg-teal-400 hover:bg-teal-300 shadow-lg shadow-teal-500/30"}`} />
        </div>
      </div>

      {/* Tick marks + time labels */}
      <div className="relative h-7 mt-0.5 pointer-events-none">
        {ticks.map(({ time, major }) => {
          const pct = (time / dur) * 100;
          return (
            <div key={time} className="absolute" style={{ left: `${pct}%`, transform: "translateX(-50%)" }}>
              <div className={`mx-auto ${major ? "w-px h-3 bg-slate-500" : "w-px h-2 bg-slate-700"}`} />
              {major && (
                <span className="block text-[8px] font-mono text-slate-500 mt-0.5 text-center whitespace-nowrap">
                  {fmtTime(time)}
                </span>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
