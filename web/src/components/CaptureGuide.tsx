"use client";

/** How to film a clip the search can use. Shown before the first upload and on demand. */

const TIPS: [string, string][] = [
  ["Side-on", "Stand level with the batting crease, at right angles to the pitch. Either side works; the off side shows the hands best."],
  ["Whole batter in", "Head, feet and the top of the backlift stay in the picture all the way through. The batter fills about half the frame height: usually 5 to 8 m away."],
  ["Steady", "Hip height, propped on a bag or fence or held still. Don't follow the ball after the shot: the search needs the batter, and a moving phone looks like moving feet. Upright or sideways both work."],
  ["One stroke per clip", "Start just before the bowler lets go, stop after the follow-through: 2 to 6 seconds. Stop before turning the phone to the kit bags."],
  ["The batter stands out", "Good light, not into the sun or floodlights. Keep other people smaller in the frame than the batter. Filming through net mesh is fine if the phone is close to it."],
  ["Send the original", "WhatsApp drops frames, which distorts the swing's timing. Upload straight from the phone, or send it as a document."],
];

export function CaptureGuide({ onClose }: { onClose?: () => void }) {
  return (
    <div className="guide">
      <div className="guide-art" aria-hidden>
        <TopDown />
        <Framing />
      </div>
      <div>
        <p className="kicker" style={{ margin: 0 }}>Before you film</p>
        <h3 style={{ margin: "4px 0 12px" }}>Clips the search can read</h3>
        <ol className="guide-tips">
          {TIPS.map(([t, d]) => (
            <li key={t}><strong>{t}.</strong> {d}</li>
          ))}
        </ol>
        {onClose && <button className="btn small" onClick={onClose}>Got it</button>}
      </div>
    </div>
  );
}

/** Top-down: pitch, batter at the crease, camera square of the batter. */
function TopDown() {
  return (
    <svg viewBox="0 0 240 150" role="img" aria-label="Camera position seen from above">
      <rect x="0" y="0" width="240" height="150" rx="10" fill="#1a3d36" />
      <rect x="20" y="52" width="200" height="30" fill="#c9b27c" opacity=".85" />
      <line x1="44" y1="48" x2="44" y2="86" stroke="#fff" strokeWidth="1.5" />
      <line x1="196" y1="48" x2="196" y2="86" stroke="#fff" strokeWidth="1.5" />
      <circle cx="48" cy="67" r="6" fill="#c6f26b" />
      <text x="48" y="44" fill="#c6f26b" fontSize="9" textAnchor="middle" fontFamily="monospace">BATTER</text>
      <path d="M190 67 L 70 67" stroke="#fff" strokeWidth="1" strokeDasharray="3 3" markerEnd="url(#arr)" opacity=".7" />
      <text x="196" y="100" fill="#fff" fontSize="8" textAnchor="middle" fontFamily="monospace" opacity=".7">BOWLER</text>
      <defs>
        <marker id="arr" viewBox="0 0 6 6" refX="5" refY="3" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M0 0 L6 3 L0 6 z" fill="#fff" />
        </marker>
      </defs>
      <path d="M48 128 L 24 76 L 72 76 Z" fill="#c6f26b" opacity=".18" />
      <rect x="40" y="122" width="16" height="11" rx="2" fill="#6ee0c8" />
      <line x1="62" y1="76" x2="62" y2="126" stroke="#6ee0c8" strokeWidth="1" />
      <text x="66" y="104" fill="#6ee0c8" fontSize="9" fontFamily="monospace">5–8 m</text>
      <text x="48" y="146" fill="#6ee0c8" fontSize="8" textAnchor="middle" fontFamily="monospace">PHONE, SQUARE ON</text>
    </svg>
  );
}

/** The picture: batter about half the height, room above the backlift. */
function Framing() {
  return (
    <svg viewBox="0 0 240 150" role="img" aria-label="How the batter should fill the frame">
      <rect x="0" y="0" width="240" height="150" rx="10" fill="#12302a" />
      <rect x="20" y="15" width="200" height="112" rx="6" fill="none" stroke="#6ee0c8" strokeWidth="2" />
      <line x1="20" y1="112" x2="220" y2="112" stroke="#2b5048" />
      <g stroke="#c6f26b" strokeWidth="3" strokeLinecap="round" fill="none">
        <circle cx="112" cy="50" r="6" fill="#c6f26b" stroke="none" />
        <path d="M112 57 L 110 82" />
        <path d="M110 82 L 98 110 M110 82 L 126 108" />
        <path d="M111 63 L 122 58 L 128 44" />
        <path d="M128 44 L 134 28" stroke="#fff" strokeWidth="2.5" />
      </g>
      <line x1="208" y1="40" x2="208" y2="112" stroke="#fff" strokeDasharray="2 3" opacity=".6" />
      <text x="203" y="79" fill="#fff" fontSize="8" textAnchor="end" fontFamily="monospace" opacity=".8">HALF</text>
      <text x="203" y="89" fill="#fff" fontSize="8" textAnchor="end" fontFamily="monospace" opacity=".8">HEIGHT</text>
      <text x="120" y="143" fill="#6ee0c8" fontSize="8" textAnchor="middle" fontFamily="monospace">LANDSCAPE · ROOM ABOVE THE BAT</text>
    </svg>
  );
}
