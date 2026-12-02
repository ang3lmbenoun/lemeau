import { Logo } from "../components/Logo";

const CONTACT = (import.meta.env.VITE_CONTACT_EMAIL as string | undefined) ?? "";

const PRIVACY: [string, string][] = [
  ["What Lemeau holds", "Your email address, a hashed password (never the password itself), the workflows you build, their run history, the messages you send to your companion, and notifications about failed runs. If you connect an app, its access token is stored encrypted. The demo holds only sample data."],
  ["What leaves Lemeau", "When your companion answers you, or an AI step reads an email, the text it needs is sent to the AI provider set up for this Lemeau (Google Gemini, Anthropic Claude or a model you connect yourself). Connected apps (Google, Slack) are called only for the steps you wrote. Nothing is sold, and nothing is used for advertising."],
  ["Your Google data", "If you connect Google, Lemeau reads only the messages your workflow asks for and writes only to the sheet you choose. Lemeau's use of information from Google follows the Google API Services User Data Policy, including its Limited Use requirements."],
  ["The demo", "A demo session uses sample emails, never reads real mail and sends nothing. Its data is deleted automatically after 24 hours."],
  ["Deleting your data", "Settings, then Your data, then Delete my data, removes your account and everything attached to it at once. Disconnecting an app from Connections removes its stored token."],
  ["Cookies", "One session cookie keeps you signed in. There are no tracking or advertising cookies."],
];
const TERMS: [string, string][] = [
  ["What this is", "Lemeau is an early, free tool that helps you build and rehearse automations. It is offered as is, with no guarantee that it is always available or that a workflow will always run."],
  ["Your responsibility", "You decide which apps to connect and which workflows to turn on. Rehearse first. Do not use Lemeau for anything where a missed or repeated action could cause serious harm."],
  ["Your content", "Your emails, sheets and messages stay yours. Lemeau uses them only to run what you asked for."],
  ["Fair use", "Do not try to break, overload or misuse Lemeau, or use it to send spam or to access accounts that are not yours. Accounts that do may be removed."],
  ["Changes and ending", "Lemeau may change or stop at any time while it is in this early stage. You can delete your data whenever you like."],
];

export function Legal({ which }: { which: "privacy" | "terms" }) {
  const rows = which === "privacy" ? PRIVACY : TERMS;
  return (
    <div className="lg-page"><div className="legal">
      <div className="lg-logo"><Logo small /></div>
      <h1>{which === "privacy" ? "Privacy" : "Terms"}</h1>
      <p className="muted">In plain words. Last updated 2026-12-01.</p>
      {rows.map(([h, t]) => <section key={h}><h2>{h}</h2><p>{t}</p></section>)}
      {CONTACT && <section><h2>Questions</h2><p>Write to <a href={`mailto:${CONTACT}`}>{CONTACT}</a>.</p></section>}
      <p><a href="#">Back to Lemeau</a> · <a href={which === "privacy" ? "#terms" : "#privacy"}>{which === "privacy" ? "Terms" : "Privacy"}</a></p>
    </div></div>
  );
}
