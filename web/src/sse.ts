export interface SSEEvent { event: string; data: any }

/** Turns arbitrary text chunks from a fetch stream into whole server-sent events. */
export class SSEParser {
  private buf = "";
  push(chunk: string): SSEEvent[] {
    this.buf += chunk.replace(/\r\n/g, "\n");
    const out: SSEEvent[] = [];
    let i: number;
    while ((i = this.buf.indexOf("\n\n")) >= 0) {
      const block = this.buf.slice(0, i);
      this.buf = this.buf.slice(i + 2);
      let event = "message";
      const data: string[] = [];
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
      }
      if (!data.length) continue;
      try { out.push({ event, data: JSON.parse(data.join("\n")) }); } catch { /* ignore a broken block */ }
    }
    return out;
  }
}
