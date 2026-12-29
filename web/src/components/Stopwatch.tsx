"use client";

import { useEffect, useRef, useState } from "react";

/** Start when the player starts looking; stop when they have three comparable clips. */
export function Stopwatch({ label, onStop }: { label: string; onStop: (seconds: number) => void }) {
  const [start, setStart] = useState<number | null>(null);
  const [now, setNow] = useState(0);
  const raf = useRef(0);

  useEffect(() => {
    if (start === null) return;
    const tick = () => { setNow(performance.now()); raf.current = requestAnimationFrame(tick); };
    raf.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf.current);
  }, [start]);

  const elapsed = start === null ? 0 : (now - start) / 1000;
  if (start === null) {
    return <button className="btn ghost small" onClick={() => { const t = performance.now(); setStart(t); setNow(t); }}>▶ {label}</button>;
  }
  return (
    <span className="btn-row">
      <span className="mono" style={{ minWidth: 64 }}>{elapsed.toFixed(1)} s</span>
      <button className="btn small" onClick={() => { onStop(elapsed); setStart(null); }}>Found three ■</button>
      <button className="btn ghost small" onClick={() => setStart(null)}>Cancel</button>
    </span>
  );
}
