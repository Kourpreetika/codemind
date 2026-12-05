const STORAGE_KEY = "codemind-sound";
const CHORD_SECONDS = 7.5;

const CHORDS = [
  [146.83, 174.61, 220, 293.66],
  [116.54, 146.83, 174.61, 233.08],
  [98, 146.83, 196, 246.94],
  [130.81, 164.81, 196, 261.63],
] as const;

const NOTES = [440, 523.25, 587.33, 659.25, 783.99];

let context: AudioContext | null = null;
let master: GainNode | null = null;
let warmth: BiquadFilterNode | null = null;
let started = false;
let playing = false;
let chordIndex = 0;
let nextChordAt = 0;
let timer = 0;

export function soundIsOn(): boolean {
  return localStorage.getItem(STORAGE_KEY) !== "off";
}

export function setSoundOn(on: boolean): void {
  localStorage.setItem(STORAGE_KEY, on ? "on" : "off");
  if (on) {
    void startBackgroundSound();
    return;
  }
  stopBackgroundSound();
}

export async function startBackgroundSound(): Promise<void> {
  const ctx = context ?? new AudioContext();
  context = ctx;
  if (ctx.state === "suspended") {
    await ctx.resume();
  }
  if (!started) {
    buildBed(ctx);
    started = true;
  }
  playing = true;
  master?.gain.setTargetAtTime(0.22, ctx.currentTime, 0.5);
  nextChordAt = ctx.currentTime + 0.05;
  window.clearInterval(timer);
  scheduleAhead();
  timer = window.setInterval(scheduleAhead, 900);
}

export function stopBackgroundSound(): void {
  playing = false;
  window.clearInterval(timer);
  timer = 0;
  if (!context || !master) {
    return;
  }
  master.gain.cancelScheduledValues(context.currentTime);
  master.gain.setValueAtTime(0, context.currentTime);
}

function buildBed(ctx: AudioContext): void {
  const filter = ctx.createBiquadFilter();
  filter.type = "lowpass";
  filter.frequency.value = 1800;
  filter.Q.value = 0.4;
  warmth = filter;

  const output = ctx.createGain();
  output.gain.value = 0;
  master = output;

  const delay = ctx.createDelay();
  delay.delayTime.value = 0.36;
  const echo = ctx.createGain();
  echo.gain.value = 0.22;
  const send = ctx.createGain();
  send.gain.value = 0.35;
  filter.connect(output);
  filter.connect(send);
  send.connect(delay);
  delay.connect(echo);
  echo.connect(delay);
  echo.connect(output);
  output.connect(ctx.destination);

  const length = ctx.sampleRate * 2;
  const buffer = ctx.createBuffer(1, length, ctx.sampleRate);
  const data = buffer.getChannelData(0);
  let last = 0;
  for (let index = 0; index < length; index += 1) {
    const white = Math.random() * 2 - 1;
    last = last * 0.98 + white * 0.02;
    data[index] = last * 2.4;
  }
  const air = ctx.createBufferSource();
  air.buffer = buffer;
  air.loop = true;
  const airLevel = ctx.createGain();
  airLevel.gain.value = 0.04;
  air.connect(airLevel);
  airLevel.connect(filter);
  air.start();
}

function scheduleAhead(): void {
  const ctx = context;
  const filter = warmth;
  if (!ctx || !filter || !playing) {
    return;
  }
  const horizon = ctx.currentTime + 1.2;
  while (nextChordAt < horizon) {
    const chord = CHORDS[chordIndex % CHORDS.length];
    voiceChord(ctx, filter, chord, nextChordAt, CHORD_SECONDS + 2.2);
    pluck(ctx, filter, NOTES[chordIndex % NOTES.length], nextChordAt + 2.2);
    pluck(ctx, filter, NOTES[(chordIndex + 2) % NOTES.length], nextChordAt + 5.1);
    chordIndex += 1;
    nextChordAt += CHORD_SECONDS;
  }
}

function voiceChord(
  ctx: AudioContext,
  filter: BiquadFilterNode,
  frequencies: readonly number[],
  when: number,
  duration: number,
): void {
  const bus = ctx.createGain();
  bus.gain.setValueAtTime(0, when);
  bus.gain.linearRampToValueAtTime(1, when + 1.5);
  bus.gain.setValueAtTime(1, when + duration - 2.1);
  bus.gain.linearRampToValueAtTime(0, when + duration);
  bus.connect(filter);
  for (const frequency of frequencies) {
    const tone = ctx.createOscillator();
    tone.type = "sine";
    tone.frequency.setValueAtTime(frequency, when);
    const level = ctx.createGain();
    level.gain.value = 0.11;
    tone.connect(level);
    level.connect(bus);
    tone.start(when);
    tone.stop(when + duration + 0.05);
  }
}

function pluck(ctx: AudioContext, filter: BiquadFilterNode, frequency: number, when: number): void {
  const tone = ctx.createOscillator();
  tone.type = "triangle";
  tone.frequency.setValueAtTime(frequency, when);
  const level = ctx.createGain();
  level.gain.setValueAtTime(0.0001, when);
  level.gain.exponentialRampToValueAtTime(0.07, when + 0.03);
  level.gain.exponentialRampToValueAtTime(0.0001, when + 2.6);
  tone.connect(level);
  level.connect(filter);
  tone.start(when);
  tone.stop(when + 2.7);
}
