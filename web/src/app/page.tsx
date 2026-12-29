import Link from "next/link";
import { DemoButton } from "@/components/DemoButton";

const STEPS = [
  ["Choose a clip", "Start on a preloaded drive. See the five closest clips from other sessions, each with a date and a preview."],
  ["Compare two swings", "Scrub both together, synced at the front-foot landing. Switch to real time to see whether the tempo changed."],
  ["Close the loop", "Mark a match as irrelevant, pin a note to a frame, then open the read-only review link as a teammate."],
];

export default function Home() {
  return (
    <main>
      <p className="kicker">Product concept / computer vision</p>
      <h1 className="display">ShotRecall</h1>
      <h2 style={{ fontSize: 28, margin: "8px 0 0" }}>Pick a shot. Find your five closest swings.</h2>
      <p className="lede">
        A search engine for cricket practice videos. Pick one clip, find the most similar movements from
        earlier sessions, and send a synchronised comparison to your coach.
      </p>
      <div className="btn-row" style={{ marginTop: 28 }}>
        <DemoButton />
        <DemoButton role="coach" label="Try it as a coach" ghost />
        <Link href="/login" className="btn ghost">Sign in or create an account</Link>
        <Link href="/evaluation" className="btn ghost">See the evaluation</Link>
      </div>

      <section className="section">
        <p className="kicker">The 45-second demo</p>
        <div className="grid cols-3" style={{ marginTop: 12 }}>
          {STEPS.map(([title, body], i) => (
            <div className="card" key={title}>
              <div className="rank" style={{ color: "var(--green)" }}>0{i + 1}</div>
              <h3 style={{ marginTop: 8 }}>{title}</h3>
              <p className="muted" style={{ margin: 0 }}>{body}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="section callout">
        <strong>How it searches.</strong> MediaPipe finds 13 body joints in every frame. ShotRecall
        normalises them (the camera side, the batting hand and the batter&apos;s size don&apos;t matter), then compares the paths of the
        wrists, knees, ankles and shoulders with dynamic time warping, so the same movement played faster or slower
        still matches. The bat isn&apos;t tracked: the wrist path stands in for it.
      </section>
    </main>
  );
}
