import React, { useRef, useCallback, useEffect, useState } from "react";

/**
 * Dual-handle timeline slider for video trimming.
 * - Two draggable handles (start/end) on a timeline track
 * - Tick marks every N seconds
 * - Selected range highlighted in teal
 * - Bidirectionally synced with external start/end values
 */
export default function TimelineSlider({ duration, start, end, onStartChange, onEndChange }) {
  const trackRef = useRef(null);
  const [dragging, setDragging] = useState(null); // 'start' | 'end' | null

  const dur = duration || 1;

  const getPositionFromEvent = useCallback((e) => {
    if (!trackRef.current) return 0;
    const rect = trackRef.current.getBoundingClientRect();
    const clientX = e.touches ? e.touches[0].clientX : e.clientX;
    const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
    return Math.round(ratio * dur * 10) / 10; // 0.1s precision
  }, [dur]);

  const handleMouseDown = useCallback((handle, e) => {
    e.preventDefault();
    setDragging(handle);
  }, []);

  useEffect(() => {
    if (!dragging) return;

    const handleMove = (e) => {
      const pos = getPositionFromEvent(e);
      if (dragging === "start") {
        if (pos < end - 0.5 && pos >= 0) onStartChange(pos);
      } else {
        if (pos > start + 0.5 && pos <= dur) onEndChange(pos);
      }
    };

    const handleUp = () => setDragging(null);

    window.addEventListener("mousemove", handleMove);
    window.addEventListener("mouseup", handleUp);
    window.addEventListener("touchmove", handleMove, { passive: false });
    window.addEventListener("touchend", handleUp);

    return () => {
      window.removeEventListener("mousemove", handleMove);
      window.removeEventListener("mouseup", handleUp);
      window.removeEventListener("touchmove", handleMove);
      window.removeEventListener("touchend", handleUp);
    };
  }, [dragging, start, end, dur, onStartChange, onEndChange, getPositionFromEvent]);

  const startPct = (start / dur) * 100;
  const endPct = (end / dur) * 100;
  const rangePct = endPct - startPct;

  // Generate tick marks
  const tickInterval = dur <= 30 ? 1 : dur <= 120 ? 5 : dur <= 600 ? 10 : 30;
  const majorInterval = tickInterval * 5;
  const ticks = [];
  for (let t = 0; t <= dur; t += tickInterval) {
    ticks.push({ time: t, major: t % majorInterval === 0 });
  }

  return (
    <div className="select-none" data-testid="timeline-slider">
      {/* Track */}
      <div ref={trackRef} className="relative h-10 cursor-pointer" style={{ touchAction: "none" }}>
        {/* Background track */}
        <div className="absolute top-3 left-0 right-0 h-4 bg-[#111] rounded-lg border border-[#1E2424]" />

        {/* Selected range */}
        <div className="absolute top-3 h-4 bg-teal-500/25 rounded-sm"
          style={{ left: `${startPct}%`, width: `${rangePct}%` }}>
          <div className="absolute left-0 top-0 bottom-0 w-[2px] bg-teal-400" />
          <div className="absolute right-0 top-0 bottom-0 w-[2px] bg-teal-400" />
        </div>

        {/* Start Handle */}
        <div
          data-testid="handle-start"
          className={`absolute top-0 w-4 h-10 cursor-grab active:cursor-grabbing z-20 flex items-center justify-center group
            ${dragging === "start" ? "scale-110" : ""}`}
          style={{ left: `calc(${startPct}% - 8px)` }}
          onMouseDown={(e) => handleMouseDown("start", e)}
          onTouchStart={(e) => handleMouseDown("start", e)}
        >
          <div className={`w-[6px] h-7 rounded-full shadow-lg transition-all
            ${dragging === "start" ? "bg-teal-300 shadow-teal-400/40" : "bg-teal-400 shadow-teal-500/30 group-hover:bg-teal-300"}`} />
        </div>

        {/* End Handle */}
        <div
          data-testid="handle-end"
          className={`absolute top-0 w-4 h-10 cursor-grab active:cursor-grabbing z-20 flex items-center justify-center group
            ${dragging === "end" ? "scale-110" : ""}`}
          style={{ left: `calc(${endPct}% - 8px)` }}
          onMouseDown={(e) => handleMouseDown("end", e)}
          onTouchStart={(e) => handleMouseDown("end", e)}
        >
          <div className={`w-[6px] h-7 rounded-full shadow-lg transition-all
            ${dragging === "end" ? "bg-teal-300 shadow-teal-400/40" : "bg-teal-400 shadow-teal-500/30 group-hover:bg-teal-300"}`} />
        </div>
      </div>

      {/* Tick marks + time labels */}
      <div className="relative h-6 mt-0.5">
        {ticks.map(({ time, major }) => {
          const pct = (time / dur) * 100;
          return (
            <div key={time} className="absolute" style={{ left: `${pct}%`, transform: "translateX(-50%)" }}>
              <div className={`mx-auto ${major ? "w-px h-3 bg-slate-500" : "w-px h-2 bg-slate-700"}`} />
              {major && (
                <span className="block text-[8px] font-mono text-slate-500 mt-0.5 text-center whitespace-nowrap">
                  {time >= 60 ? `${Math.floor(time / 60)}:${String(Math.floor(time % 60)).padStart(2, "0")}` : `${time}s`}
                </span>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
