import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { Auth } from "./screens/Auth";
import { Builder } from "./screens/Builder";
import { StatesPreview } from "./screens/StatesPreview";
import { Legal } from "./screens/Legal";
import { Shell } from "./shell/Shell";
import type { Companion, ProfileResponse } from "./types";

type Boot =
  | { s: "loading" }
  | { s: "anon" }
  | { s: "ready"; email: string; guest: boolean; expires: string | null; companion: Companion | null; profile: ProfileResponse };

export function App() {
  const [boot, setBoot] = useState<Boot>({ s: "loading" });
  const [editing, setEditing] = useState(false);
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => { const f = () => setHash(window.location.hash); window.addEventListener("hashchange", f); return () => window.removeEventListener("hashchange", f); }, []);

  const load = useCallback(async () => {
    try {
      const me = await api.me();
      const [companion, profile] = await Promise.all([api.getCompanion().catch(() => null), api.getProfile()]);
      setBoot({ s: "ready", email: me.email, guest: me.guest, expires: me.guest_expires_at, companion, profile });
    } catch { setBoot({ s: "anon" }); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  if (hash === "#states") return <StatesPreview />;
  if (hash === "#privacy" || hash === "#terms") return <Legal which={hash === "#privacy" ? "privacy" : "terms"} />;
  if (boot.s === "loading") return <div className="center-page" role="status">Loading…</div>;
  if (boot.s === "anon") return <Auth onDone={load} />;
  if (!boot.companion || editing) {
    return <Builder initial={boot.companion} onCancel={boot.companion ? () => setEditing(false) : undefined}
      onSaved={(c) => { setBoot({ ...boot, companion: c }); setEditing(false); }} />;
  }
  const companion = boot.companion;
  return <Shell email={boot.email} guest={boot.guest ? { expires: boot.expires } : null} companion={companion} profile={boot.profile} onEdit={() => setEditing(true)}
    onProfile={(profile) => setBoot({ ...boot, profile })}
    onLogout={async () => { await api.logout().catch(() => undefined); setBoot({ s: "anon" }); }} />;
}
