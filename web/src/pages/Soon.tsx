export function Soon({ title, text }: { title: string; text: string }) {
  return <div><div className="page-h"><h1>{title}</h1><span className="tag soon">Coming later</span></div><div className="panel muted">{text}</div></div>;
}
