import Editor, { type OnMount } from "@monaco-editor/react";
import { useEffect, useRef } from "react";

import type { FileContent } from "../types/repository";
import { STRATEGY_LABEL } from "../types/repository";

const LANGUAGES: Record<string, string> = {
  python: "python",
  javascript: "javascript",
  typescript: "typescript",
  tsx: "typescript",
  jsx: "javascript",
  java: "java",
  c: "c",
  cpp: "cpp",
  go: "go",
  rust: "rust",
  sql: "sql",
  html: "html",
  css: "css",
  json: "json",
  yaml: "yaml",
  markdown: "markdown",
};

type MonacoEditor = Parameters<OnMount>[0];
type MonacoApi = Parameters<OnMount>[1];

export function SourceEditor({
  file,
  highlight,
}: {
  file: FileContent;
  highlight?: { start: number; end: number } | null;
}) {
  const editorRef = useRef<MonacoEditor | null>(null);
  const monacoRef = useRef<MonacoApi | null>(null);
  const decorationsRef = useRef<{ clear: () => void } | null>(null);
  const strategy = STRATEGY_LABEL[file.parse_strategy] ?? file.parse_strategy;

  function showCitedLines(editor: MonacoEditor, monaco: MonacoApi) {
    decorationsRef.current?.clear();
    decorationsRef.current = null;
    if (!highlight) {
      return;
    }
    const model = editor.getModel();
    const lineCount = model?.getLineCount() ?? highlight.end;
    const start = Math.min(Math.max(highlight.start, 1), lineCount);
    const end = Math.min(Math.max(highlight.end, start), lineCount);
    const endColumn = model?.getLineMaxColumn(end) ?? 1;
    decorationsRef.current = editor.createDecorationsCollection([
      {
        range: new monaco.Range(start, 1, end, endColumn),
        options: {
          isWholeLine: true,
          className: "cm-cited-line",
        },
      },
    ]);
    editor.revealLineInCenter(start);
    editor.setPosition({ lineNumber: start, column: 1 });
  }

  useEffect(() => {
    if (editorRef.current && monacoRef.current) {
      showCitedLines(editorRef.current, monacoRef.current);
    }
  }, [file.file_path, file.content, highlight?.start, highlight?.end]);

  return (
    <section className="overflow-hidden border border-line bg-ink" aria-label="Source">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-panel px-4 py-3">
        <h2 className="truncate font-mono text-sm text-ivory">{file.file_path}</h2>
        <p className="shrink-0 font-mono text-[0.68rem] uppercase tracking-[0.14em] text-mute">
          {file.language} · {strategy} · {file.total_lines} {file.total_lines === 1 ? "line" : "lines"} ·{" "}
          <span className="text-copper">read-only</span>
        </p>
      </header>
      <Editor
        height="28rem"
        theme="vs-dark"
        language={LANGUAGES[file.language] ?? "plaintext"}
        value={file.content}
        path={file.file_path}
        options={{
          readOnly: true,
          domReadOnly: true,
          minimap: { enabled: false },
          scrollBeyondLastLine: false,
          fontSize: 13,
          fontFamily: "IBM Plex Mono, ui-monospace, monospace",
          wordWrap: "on",
          renderLineHighlight: "none",
        }}
        onMount={(editor, monaco) => {
          editorRef.current = editor;
          monacoRef.current = monaco;
          showCitedLines(editor, monaco);
        }}
      />
    </section>
  );
}
