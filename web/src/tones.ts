import type { Emoji, Generation, Tone } from "./types";

export const TONES: { id: Tone; label: string; hint: string }[] = [
  { id: "plain", label: "Plain", hint: "Neutral and clear" },
  { id: "bestie", label: "Friendly bestie", hint: "Warm and casual" },
  { id: "funny", label: "Funny + analogies", hint: "Jokes, simple comparisons" },
  { id: "teacher", label: "Calm teacher", hint: "Patient, explains why" },
  { id: "direct", label: "Straight to the point", hint: "Short, no filler" },
];
export const GENERATIONS: { id: Generation; label: string }[] = [
  { id: "plain", label: "Plain" }, { id: "genz", label: "Gen Z" }, { id: "millennial", label: "Millennial" }, { id: "genx", label: "Gen X" },
];
export const EMOJIS: { id: Emoji; label: string }[] = [
  { id: "none", label: "None" }, { id: "rare", label: "Rare" }, { id: "subtle", label: "Subtle" }, { id: "lots", label: "Lots" },
];

const BLURB: Record<Tone, string> = {
  plain: "", bestie: "your sidekick for automations", funny: "the friend who reads the boring manual so you do not have to",
  teacher: "here to explain each step in plain words", direct: "",
};
const FACES: Record<Tone, string[]> = {
  plain: ["🙂", "✨", "✅", "👍"], bestie: ["😊", "✨", "💜", "🚀"], funny: ["😄", "🤓", "📖", "⚡"], teacher: ["🙂", "📘", "✅", "🌱"], direct: ["🙂", "⚡", "🎯", "👍"],
};
const OPEN: Record<Generation, string> = { plain: "Hello!", genz: "Heyyy!", millennial: "Hey there!", genx: "Hi." };
const CLOSE: Record<Generation, string> = {
  plain: "What would you like to automate?", genz: "What are we cooking today?", millennial: "What is on the to-do list?", genx: "What needs doing?",
};

/** What a first greeting would sound like with these settings. Shown live in the builder. */
export function sample(name: string, tone: Tone, generation: Generation, emoji: Emoji): string {
  const x = FACES[tone], b = BLURB[tone];
  let open = OPEN[generation], mid = ` I am ${name || "your companion"}${b ? `, ${b}` : ""}.`, close = CLOSE[generation];
  if (emoji === "rare") close += ` ${x[0]}`;
  if (emoji === "subtle") open += ` ${x[0]}`;
  if (emoji === "lots") { open += ` ${x[0]}${x[1]}`; mid = ` I am ${name || "your companion"} ${x[2]}${b ? `, ${b} ${x[3]}` : ""}.`; close += ` ${x[3]}`; }
  return `${open}${mid} ${close}`;
}
