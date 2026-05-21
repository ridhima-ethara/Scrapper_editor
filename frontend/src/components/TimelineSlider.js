import React, { useRef, useCallback, useEffect, useState, useMemo } from "react";
import { MagnifyingGlassPlus, MagnifyingGlassMinus, ArrowsOutSimple } from "@phosphor-icons/react";

/**
 * Dual-handle timeline slider with zoom for long videos.
 * Shows a zoomable viewport — when a video is long, the slider auto-zooms
 * to a ±30s window around the current trim range.
 * User can zoom in/out and pan the visible window.
 */
export default function TimelineSlider({ duration, start, end, onStartChange, onEndChange }) {
  const trackRef = useRef(null);
  const [dragging, setDragging] = useState(null);
  const draggingRef = useRef(null);

  const dur = duration || 1;
  const minGap = 1;

  // Zoom state: viewStart..viewEnd defines the visible time window
  const needsZoom = dur > 60;
  const [viewStart, setViewStart] = useState(0);
  const [viewEnd, setViewEnd] = useState(Math.min(dur, 60));
  const [isFullView, setIsFullView] = useState(!needsZoom);

  // Auto-zoom to trim range on first load or when trim changes significantly
  useEffect(() => {
    if (!needsZoom || isFullView) return;
    const mid = (start + end) / 2;
    const pad = Math.max(30, (end - start) * 3);
    const newStart = Math.max(0, mid - pad);
    const newEnd = Math.min(dur, mid + pad);
    setViewStart(newStart);
    setViewEnd(newEnd);
  }, [needsZoom]); // Only on mount

  const vStart = isFullView ? 0 : viewStart;
  const vEnd = isFullView ? dur : viewEnd;
  const vDur = vEnd - vStart;

  const posFromEvent = useCallback((e) => {
    if (!trackRef.current) return 0;
    const rect = trackRef.current.getBoundingClientRect();
    const x = e.touches ? e.touches[0].clientX : e.clientX;
    const ratio = Math.max(0, Math.min(1, (x - rect.left) / rect.width));
    return Math.round((vStart + ratio * vDur) * 10) / 10;
  }, [vStart, vDur]);

  const onDown = useCallback((handle, e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragging(handle);
    draggingRef.current = handle;
  }, []);

  const onTrackClick = useCallback((e) => {
    if (draggingRef.current) return;
    const pos = posFromEvent(e);
    const distS = Math.abs(pos - start);
    const distE = Math.abs(pos - end);
    if (distS < distE) {
      if (pos >= 0 && pos < end - minGap) onStartChange(pos);
    } else {
      if (pos > start + minGap && pos <= dur) onEndChange(pos);
    }
  }, [start, end, dur, posFromEvent, onStartChange, onEndChange]);

  useEffect(() => {
    if (!dragging) return;
    const onMove = (e) => {
      e.preventDefault();
      const pos = posFromEvent(e);
      if (dragging === "start" && pos >= 0 && pos < end - minGap) onStartChange(pos);
      if (dragging === "end" && pos > start + minGap && pos <= dur) onEndChange(pos);
    };
    const onUp = () => { setDragging(null); draggingRef.current = null; };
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
  }, [dragging, start, end, dur, posFromEvent, onStartChange, onEndChange]);

  // Convert time to percentage within the visible window
  const toPct = (t) => ((t - vStart) / vDur) * 100;

  const startPct = Math.max(0, Math.min(100, toPct(start)));
  const endPct = Math.max(0, Math.min(100, toPct(end)));

  // Zoom controls
  const zoomIn = () => {
    const mid = (start + end) / 2;
    const halfRange = Math.max(10, vDur * 0.3);
    setViewStart(Math.max(0, mid - halfRange));
    setViewEnd(Math.min(dur, mid + halfRange));
    setIsFullView(false);
  };

  const zoomOut = () => {
    const mid = (vStart + vEnd) / 2;
    const halfRange = Math.min(dur / 2, vDur * 1.5);
    setViewStart(Math.max(0, mid - halfRange));
    setViewEnd(Math.min(dur, mid + halfRange));
    setIsFullView(false);
  };

  const zoomFit = () => {
    const mid = (start + end) / 2;
    const pad = Math.max(20, (end - start) * 2.5);
    setViewStart(Math.max(0, mid - pad));
    setViewEnd(Math.min(dur, mid + pad));
    setIsFullView(false);
  };

  const zoomAll = () => {
    setIsFullView(true);
  };

  // Tick marks for visible window
  const ticks = useMemo(() => {
    const range = vDur;
    let interval, labelEvery;
    if (range <= 20) { interval = 1; labelEvery = 5; }
    else if (range <= 60) { interval = 2; labelEvery = 10; }
    else if (range <= 180) { interval = 5; labelEvery = 30; }
    else if (range <= 600) { interval = 10; labelEvery = 60; }
    else { interval = 30; labelEvery = 150; }

    const result = [];
    const first = Math.ceil(vStart / interval) * interval;
    for (let t = first; t <= vEnd; t += interval) {
      result.push({ time: t, major: Math.abs(t % labelEvery) < 0.01 || t === 0 });
    }
    return result;
  }, [vStart, vEnd, vDur]);

  const fmtTime = (s) => {
    const m = Math.floor(s / 60);
    const sec = Math.floor(s % 60);
    if (m > 0) return `${m}:${String(sec).padStart(2, "0")}`;
    return `${s}s`;
  };

  return (
    <div className="select-none space-y-1" data-testid="timeline-slider">
      {/* Zoom controls */}
      {needsZoom && (
        <div className="flex items-center gap-1.5 mb-1">
          <button onClick={zoomIn} title="Zoom In" className="p-1.5 rounded-md bg-[#111] border border-[#1E2424] text-slate-400 hover:text-teal-400 hover:border-teal-500/30 transition-all">
            <MagnifyingGlassPlus size={14} />
          </button>
          <button onClick={zoomOut} title="Zoom Out" className="p-1.5 rounded-md bg-[#111] border border-[#1E2424] text-slate-400 hover:text-teal-400 hover:border-teal-500/30 transition-all">
            <MagnifyingGlassMinus size={14} />
          </button>
          <button onClick={zoomFit} title="Fit to Selection" className="p-1.5 rounded-md bg-[#111] border border-[#1E2424] text-slate-400 hover:text-teal-400 hover:border-teal-500/30 transition-all text-[9px] font-mono font-bold px-2">
            FIT
          </button>
          <button onClick={zoomAll} title="Show Full Timeline" className="p-1.5 rounded-md bg-[#111] border border-[#1E2424] text-slate-400 hover:text-teal-400 hover:border-teal-500/30 transition-all">
            <ArrowsOutSimple size={14} />
          </button>
          <span className="text-[9px] text-slate-600 font-mono ml-2">
            Viewing {fmtTime(vStart)} — {fmtTime(vEnd)} of {fmtTime(dur)}
          </span>
        </div>
      )}

      {/* Track */}
      <div ref={trackRef} className="relative h-10 cursor-pointer" style={{ touchAction: "none" }} onMouseDown={onTrackClick}>
        <div className="absolute top-3 left-0 right-0 h-4 bg-[#111] rounded-lg border border-[#1E2424]" />

        {/* Selected range */}
        {startPct <= 100 && endPct >= 0 && (
          <div className="absolute top-3 h-4 bg-teal-500/25"
            style={{ left: `${Math.max(0, startPct)}%`, width: `${Math.min(100, endPct) - Math.max(0, startPct)}%` }}>
            <div className="absolute left-0 top-0 bottom-0 w-[2px] bg-teal-400" />
            <div className="absolute right-0 top-0 bottom-0 w-[2px] bg-teal-400" />
          </div>
        )}

        {/* Start Handle */}
        {startPct >= -2 && startPct <= 102 && (
          <div data-testid="handle-start"
            className="absolute top-0 z-30 flex items-center justify-center"
            style={{ left: `${startPct}%`, transform: "translateX(-50%)", width: 24, height: 40 }}
            onMouseDown={(e) => onDown("start", e)} onTouchStart={(e) => onDown("start", e)}>
            <div className={`w-[8px] h-[28px] rounded-full cursor-grab active:cursor-grabbing transition-all
              ${dragging === "start" ? "bg-teal-300 scale-125 shadow-xl shadow-teal-400/50" : "bg-teal-400 hover:bg-teal-300 shadow-lg shadow-teal-500/30"}`} />
          </div>
        )}

        {/* End Handle */}
        {endPct >= -2 && endPct <= 102 && (
          <div data-testid="handle-end"
            className="absolute top-0 z-30 flex items-center justify-center"
            style={{ left: `${endPct}%`, transform: "translateX(-50%)", width: 24, height: 40 }}
            onMouseDown={(e) => onDown("end", e)} onTouchStart={(e) => onDown("end", e)}>
            <div className={`w-[8px] h-[28px] rounded-full cursor-grab active:cursor-grabbing transition-all
              ${dragging === "end" ? "bg-teal-300 scale-125 shadow-xl shadow-teal-400/50" : "bg-teal-400 hover:bg-teal-300 shadow-lg shadow-teal-500/30"}`} />
          </div>
        )}
      </div>

      {/* Ticks */}
      <div className="relative h-7 pointer-events-none">
        {ticks.map(({ time, major }) => {
          const pct = toPct(time);
          if (pct < -1 || pct > 101) return null;
          return (
            <div key={time} className="absolute" style={{ left: `${pct}%`, transform: "translateX(-50%)" }}>
              <div className={`mx-auto ${major ? "w-px h-3 bg-slate-500" : "w-px h-2 bg-slate-700"}`} />
              {major && <span className="block text-[8px] font-mono text-slate-500 mt-0.5 text-center whitespace-nowrap">{fmtTime(time)}</span>}
            </div>
          );
        })}
      </div>
    </div>
  );
}
