import { useEffect, useState } from "react";

export function useList<T>(load: () => Promise<T[]>) {
  const [rows, setRows] = useState<T[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { load().then(setRows).catch(() => { setRows([]); setError("Couldn't load this list. Pages that read Phase 1 data may need you to be signed in to the API."); }); /* eslint-disable-next-line */ }, []);
  return { rows, error };
}
