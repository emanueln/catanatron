/**
 * Small table sounds, synthesized with Web Audio (no files to load): dice,
 * a piece set down, the robber, a trade offer, your turn, the end. Quiet by
 * design, and off with one click (remembered in this browser).
 */
import type { Color, GameActionRecord, GameState } from "./api.types";

export type Cue =
  | "dice"
  | "road"
  | "settlement"
  | "city"
  | "card"
  | "robber"
  | "offer"
  | "trade"
  | "yourTurn"
  | "win"
  | "lose";

const STORAGE_KEY = "catanatron.sound";
const VOLUME = 0.35;

let context: AudioContext | null = null;
let master: GainNode | null = null;

export function soundOn(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) !== "off";
  } catch {
    return true;
  }
}

export function setSoundOn(on: boolean) {
  try {
    localStorage.setItem(STORAGE_KEY, on ? "on" : "off");
  } catch {
    // private mode: just this page
  }
  if (on) audio(); // a click: the moment a browser lets audio start
}

function audio(): { ctx: AudioContext; out: GainNode } | null {
  if (typeof window === "undefined" || !("AudioContext" in window)) return null;
  if (!context) {
    context = new AudioContext();
    master = context.createGain();
    master.gain.value = VOLUME;
    master.connect(context.destination);
  }
  if (context.state === "suspended") void context.resume();
  return { ctx: context, out: master as GainNode };
}

/** A pitched blip: a tone that falls from `from` to `to` Hz and fades. */
function tone(
  at: number,
  from: number,
  to: number,
  length: number,
  type: OscillatorType = "triangle",
  level = 0.6,
) {
  const a = audio();
  if (!a) return;
  const { ctx, out } = a;
  const t = ctx.currentTime + at;
  const osc = ctx.createOscillator();
  const env = ctx.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(from, t);
  osc.frequency.exponentialRampToValueAtTime(to, t + length);
  env.gain.setValueAtTime(0.0001, t);
  env.gain.exponentialRampToValueAtTime(level, t + 0.008);
  env.gain.exponentialRampToValueAtTime(0.0001, t + length);
  osc.connect(env).connect(out);
  osc.start(t);
  osc.stop(t + length + 0.02);
}

/** A short burst of filtered noise: a die hitting wood. */
function click(at: number, pitch: number, level = 0.5) {
  const a = audio();
  if (!a) return;
  const { ctx, out } = a;
  const t = ctx.currentTime + at;
  const length = 0.035;
  const buffer = ctx.createBuffer(1, Math.ceil(ctx.sampleRate * length), ctx.sampleRate);
  const data = buffer.getChannelData(0);
  for (let i = 0; i < data.length; i++) {
    data[i] = (Math.random() * 2 - 1) * (1 - i / data.length) ** 2;
  }
  const src = ctx.createBufferSource();
  src.buffer = buffer;
  const filter = ctx.createBiquadFilter();
  filter.type = "bandpass";
  filter.frequency.value = pitch;
  filter.Q.value = 3;
  const env = ctx.createGain();
  env.gain.value = level;
  src.connect(filter).connect(env).connect(out);
  src.start(t);
}

const NOTES = { C5: 523.25, E5: 659.25, G5: 783.99, C6: 1046.5, A4: 440, F4: 349.23, D4: 293.66 };

export function play(cue: Cue) {
  if (!soundOn()) return;
  switch (cue) {
    case "dice":
      [0, 0.07, 0.13, 0.2, 0.3, 0.37].forEach((at, i) =>
        click(at, 1800 + ((i * 523) % 1400), 0.55 - i * 0.05),
      );
      break;
    case "road":
      tone(0, 260, 180, 0.09, "triangle", 0.45);
      break;
    case "settlement":
      tone(0, 330, 200, 0.12, "triangle", 0.6);
      tone(0.09, 440, 300, 0.1, "triangle", 0.35);
      break;
    case "city":
      tone(0, 300, 180, 0.13, "triangle", 0.6);
      tone(0.1, 400, 240, 0.13, "triangle", 0.55);
      tone(0.2, 520, 520, 0.18, "sine", 0.3);
      break;
    case "card":
      click(0, 3200, 0.35);
      click(0.05, 2600, 0.3);
      break;
    case "robber":
      tone(0, 140, 70, 0.35, "sine", 0.8);
      tone(0.05, 95, 55, 0.3, "triangle", 0.4);
      break;
    case "offer":
      tone(0, NOTES.A4, NOTES.A4, 0.18, "sine", 0.35);
      tone(0.12, NOTES.E5, NOTES.E5, 0.22, "sine", 0.3);
      break;
    case "trade":
      click(0, 3000, 0.3);
      tone(0.04, NOTES.E5, NOTES.E5, 0.12, "sine", 0.25);
      break;
    case "yourTurn":
      tone(0, NOTES.C5, NOTES.C5, 0.22, "sine", 0.4);
      tone(0.14, NOTES.G5, NOTES.G5, 0.35, "sine", 0.4);
      break;
    case "win":
      [NOTES.C5, NOTES.E5, NOTES.G5, NOTES.C6].forEach((f, i) =>
        tone(i * 0.13, f, f, 0.4, "triangle", 0.45),
      );
      break;
    case "lose":
      [NOTES.A4, NOTES.F4, NOTES.D4].forEach((f, i) =>
        tone(i * 0.2, f, f * 0.98, 0.45, "sine", 0.4),
      );
      break;
  }
}

const BY_ACTION: Partial<Record<string, Cue>> = {
  ROLL: "dice",
  BUILD_ROAD: "road",
  BUILD_SETTLEMENT: "settlement",
  BUILD_CITY: "city",
  BUY_DEVELOPMENT_CARD: "card",
  PLAY_KNIGHT_CARD: "card",
  PLAY_MONOPOLY: "card",
  PLAY_YEAR_OF_PLENTY: "card",
  PLAY_ROAD_BUILDING: "card",
  MOVE_ROBBER: "robber",
  OFFER_TRADE: "offer",
  CONFIRM_TRADE: "trade",
  MARITIME_TRADE: "trade",
};
// When several actions arrive at once, the one worth hearing.
const RANK: Cue[] = ["win", "lose", "robber", "city", "settlement", "dice", "road", "offer", "trade", "card", "yourTurn"];

/**
 * The cue for moving from `prev` to `next` (one or more actions on), or
 * null. Only for the game being played, and only forward.
 */
export function cueFor(prev: GameState | null, next: GameState, human: Color | undefined): Cue | null {
  if (!prev || prev.game?.id !== next.game?.id) return null;
  const before = prev.action_records.length;
  const fresh: GameActionRecord[] = next.action_records.slice(before);
  if (fresh.length === 0 || fresh.length > 12) return null;
  const cues: Cue[] = [];
  if (next.winning_color && !prev.winning_color) {
    cues.push(!human || next.winning_color === human ? "win" : "lose");
  }
  for (const [action] of fresh) {
    const cue = BY_ACTION[action[1]];
    if (cue) cues.push(cue);
  }
  // A real turn change, not the table handing back after replying to an
  // offer: someone ended their turn, or (setup) placed their road.
  const turnPassed = fresh.some(
    ([action]) =>
      action[1] === "END_TURN" ||
      (next.is_initial_build_phase && action[1] === "BUILD_ROAD" && action[0] !== human),
  );
  if (
    human &&
    turnPassed &&
    next.current_color === human &&
    prev.current_color !== human &&
    !next.winning_color
  ) {
    cues.push("yourTurn");
  }
  if (!cues.length) return null;
  return cues.sort((a, b) => RANK.indexOf(a) - RANK.indexOf(b))[0];
}
