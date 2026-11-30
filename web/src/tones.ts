import type { Tone } from "./types";
export const TONES: { id: Tone; label: string; sample: string }[] = [
  { id: "coach", label: "Coach", sample: "Nice start. Let's get your first automation running together." },
  { id: "direct", label: "Direct", sample: "Your first automation needs two things: a trigger and a destination." },
  { id: "teacher", label: "Teacher", sample: "A trigger is what starts an automation, and it matters because nothing runs without one." },
];
