import * as React from "react";

/** Minimal markdown -> React render — analiz raporu için (tablo, başlık, liste,
 *  kalın/italik, yatay çizgi). Harici kütüphane yok. */

function inline(text: string, keyPrefix: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  const regex = /(\*\*(.+?)\*\*|_(.+?)_|\[(.+?)\]\((.+?)\))/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let i = 0;
  while ((m = regex.exec(text))) {
    if (m.index > last) nodes.push(text.slice(last, m.index));
    if (m[2] !== undefined) {
      nodes.push(<strong key={`${keyPrefix}-b-${i}`}>{m[2]}</strong>);
    } else if (m[3] !== undefined) {
      nodes.push(<em key={`${keyPrefix}-i-${i}`}>{m[3]}</em>);
    } else if (m[4] !== undefined) {
      nodes.push(
        <a
          key={`${keyPrefix}-a-${i}`}
          href={m[5]}
          target="_blank"
          rel="noopener noreferrer"
          className="text-primary underline"
        >
          {m[4]}
        </a>,
      );
    }
    last = m.index + m[0].length;
    i++;
  }
  if (last < text.length) nodes.push(text.slice(last));
  return nodes;
}

export function MarkdownReport({ markdown }: { markdown: string }) {
  const lines = markdown.split("\n");
  const out: React.ReactNode[] = [];
  let tableRows: string[] = [];
  let key = 0;

  const flushTable = () => {
    if (tableRows.length < 2) {
      tableRows = [];
      return;
    }
    const parseRow = (r: string) =>
      r
        .split("|")
        .map((s) => s.trim())
        .filter((_, idx, arr) => !(idx === 0 && arr[idx] === "") && !(idx === arr.length - 1 && arr[idx] === ""));
    const headers = parseRow(tableRows[0]);
    const body = tableRows.slice(2).map(parseRow);
    out.push(
      <div key={`tbl-${key++}`} className="my-3 overflow-x-auto rounded-lg border border-border">
        <table className="w-full text-sm">
          <thead className="bg-muted/40">
            <tr>
              {headers.map((h, i) => (
                <th key={i} className="px-3 py-2 text-left text-xs uppercase text-muted-foreground">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {body.map((row, ri) => (
              <tr key={ri} className="border-t border-border">
                {row.map((c, ci) => (
                  <td key={ci} className="px-3 py-2">
                    {inline(c, `t${key}-${ri}-${ci}`)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>,
    );
    tableRows = [];
  };

  for (const raw of lines) {
    const line = raw.trimEnd();
    if (line.startsWith("|")) {
      tableRows.push(line);
      continue;
    }
    if (tableRows.length) flushTable();

    const k = `md-${key++}`;
    if (line.startsWith("#### ")) out.push(<h4 key={k} className="mt-4 mb-1 font-semibold">{inline(line.slice(5), k)}</h4>);
    else if (line.startsWith("### ")) out.push(<h3 key={k} className="mt-5 mb-2 text-base font-semibold">{inline(line.slice(4), k)}</h3>);
    else if (line.startsWith("## ")) out.push(<h2 key={k} className="mt-6 mb-2 text-lg font-semibold border-b border-border pb-1">{inline(line.slice(3), k)}</h2>);
    else if (line.startsWith("# ")) out.push(<h1 key={k} className="mt-2 mb-3 text-xl font-semibold">{inline(line.slice(2), k)}</h1>);
    else if (line === "---") out.push(<hr key={k} className="my-4 border-border" />);
    else if (line.startsWith("  - ")) out.push(<div key={k} className="ml-8 text-sm text-muted-foreground">{inline(line.slice(4), k)}</div>);
    else if (line.startsWith("- ")) out.push(<div key={k} className="ml-3 my-0.5">• {inline(line.slice(2), k)}</div>);
    else if (line.trim() === "") out.push(<div key={k} className="h-2" />);
    else out.push(<p key={k} className="my-1.5 leading-relaxed">{inline(line, k)}</p>);
  }
  if (tableRows.length) flushTable();

  return <div className="animate-fade-in text-sm">{out}</div>;
}
