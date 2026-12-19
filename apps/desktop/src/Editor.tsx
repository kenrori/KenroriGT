import { useEffect, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { BookText, CheckCheck, Undo2, Upload, Download } from "lucide-react";
import type { Entry, View } from "./App";

export type Dictionary = {
  terms: Record<string, string>;
  pronouns: Record<string, string>;
};
export type Issue = { errors: string[]; warnings: string[] };
type Changes = { rows: Entry[]; notices: Record<string, Issue> };
type Props = {
  id: string;
  entry: Entry;
  view: View;
  rows: Entry[];
  update: (view: View, e: Entry) => void;
  block: (locked: boolean) => void;
};

function apply(v: View, changes: Changes): View {
  const incoming = new Map(changes.rows.map((row) => [row.id, row]));
  const notices = { ...v.notices },
    issues = { ...v.issues },
    tree = { ...v.tree };
  function done(e: Entry) {
    return Number(!!e.translation.trim() && !e.needs_review);
  }
  const entries = v.entries.map((old) => {
    const row = incoming.get(old.id);
    if (!row) return old;
    const before = done(old),
      after = done(row);
    const delta = Number(!!changes.notices[row.id]) - Number(!!notices[row.id]);
    if (changes.notices[row.id]) notices[row.id] = changes.notices[row.id];
    else delete notices[row.id];
    const parts = row.file.replaceAll("\\", "/").split("/");
    for (let i = 0; i <= parts.length; i++) {
      const file = parts.slice(0, i).join("/");
      if (!Object.hasOwn(tree, file)) continue;
      const count = tree[file];
      tree[file] = {
        ...count,
        translated: count.translated + after - before,
        reviewed:
          count.reviewed +
          Number(row.reviewed) * after -
          Number(old.reviewed) * before,
      };
      issues[file] = (issues[file] || 0) + delta;
    }
    return row;
  });
  return { ...v, entries, notices, issues, tree };
}
const edit = (e: Entry, translation: string, reviewed = false) => ({
  id: e.id,
  revision: e.revision,
  translation,
  reviewed,
});
function decode(lines: string) {
  const pairs = lines
    .split("\n")
    .filter((s) => s.trim())
    .map((s) => {
      const [key, ...value] = s.split("=");
      if (!key.trim() || !value.join("=").trim())
        throw Error("Mỗi dòng cần có dạng tên = nghĩa");
      return [key.trim(), value.join("=").trim()];
    });
  if (new Set(pairs.map(([k]) => k)).size !== pairs.length)
    throw Error("Có tên bị trùng");
  return Object.fromEntries(pairs);
}
function encode(terms: Record<string, string>) {
  return Object.entries(terms)
    .map(([k, v]) => k + " = " + v)
    .join("\n");
}
export function Editor({ id, entry, view, rows, update, block }: Props) {
  const [draft, setDraft] = useState(entry.translation);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [tools, setTools] = useState("");
  const [needle, find] = useState("");
  const [replacement, replace] = useState("");
  const [terms, setTerms] = useState(encode(view.dictionary?.terms ?? {}));
  const [names, setNames] = useState(encode(view.dictionary?.pronouns ?? {}));
  const [memory, setMemory] = useState<string[]>([]);
  const dirty = draft !== entry.translation;
  const change = (s: string) => {
    setError("");
    setStatus("");
    setDraft(s);
    block(s !== entry.translation);
  };
  const notice = view.notices?.[entry.id];
  const preview = needle
    ? rows
        .filter((e) => !e.skip && e.translation.includes(needle))
        .map((e) =>
          edit(
            e,
            e.translation.replaceAll(needle, () => replacement),
          ),
        )
    : [];
  async function execute(fn: () => Promise<string>) {
    setError("");
    setStatus("");
    setBusy(true);
    block(true);
    let ok = false;
    try {
      setStatus(await fn());
      ok = true;
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
      block(!ok && dirty);
    }
  }
  function commit(changes: Changes) {
    const v = apply(view, changes);
    const e = v.entries.find((row) => row.id === entry.id)!;
    setDraft(e.translation);
    update(v, e);
    setTools("");
    find("");
    return "Đã lưu · " + changes.rows.length + " câu";
  }
  const command = <T,>(data: object) =>
    invoke<T>("editor", { id, command: data });
  function save(edits: ReturnType<typeof edit>[]) {
    return execute(async () =>
      commit(await command<Changes>({ action: "save", edits })),
    );
  }
  useEffect(() => {
    if (!dirty || busy || error) return;
    const timer = setTimeout(() => void save([edit(entry, draft)]), 450);
    return () => clearTimeout(timer);
  }, [dirty, draft, busy, error]);
  useEffect(() => {
    if (!dirty) return;
    const protect = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = true;
    };
    window.addEventListener("beforeunload", protect);
    return () => window.removeEventListener("beforeunload", protect);
  }, [dirty]);
  const hints = Object.entries(view.dictionary?.terms ?? {}).filter(([term]) =>
    entry.text.includes(term),
  );
  const who = view.dictionary?.pronouns[entry.speaker];
  return (
    <section className="editor">
      <div className="line">
        <b>
          {entry.speaker || "Bản dịch"} · {entry.id}
        </b>
        <small role="status">
          {busy
            ? "Đang xử lý…"
            : dirty
              ? "Chưa lưu"
              : status || "Phiên bản " + entry.revision}
        </small>
      </div>
      <div className="source">{entry.text}</div>
      {(who || hints.length > 0) && (
        <p>
          {who} {hints.map(([key, val]) => key + " → " + val).join(" · ")}
        </p>
      )}
      <textarea
        value={draft}
        rows={3}
        aria-label="Sửa bản dịch"
        disabled={busy || entry.skip}
        placeholder="Nhập bản dịch…"
        onChange={(e) => change(e.target.value)}
      />
      {error && <div role="alert">{error}</div>}
      {notice && <p>{[...notice.errors, ...notice.warnings].join(" ")}</p>}
      {dirty && (
        <button disabled={busy} onClick={() => change(entry.translation)}>
          Bỏ sửa
        </button>
      )}
      <fieldset disabled={busy || dirty}>
        <button
          className="primary"
          disabled={!entry.translation || entry.skip}
          onClick={() =>
            save([edit(entry, entry.translation, !entry.reviewed)])
          }
        >
          <CheckCheck />
          {entry.reviewed ? "Bỏ duyệt" : "Duyệt câu"}
        </button>
        <button
          onClick={() =>
            execute(async () =>
              commit(await command<Changes>({ action: "undo" })),
            )
          }
        >
          <Undo2 />
          Hoàn tác
        </button>
        <button onClick={() => setTools(tools === "replace" ? "" : "replace")}>
          Thay thế
        </button>
        <button
          onClick={() => setTools(tools === "dictionary" ? "" : "dictionary")}
        >
          <BookText />
          Từ điển
        </button>
        <button
          onClick={() =>
            execute(async () => {
              setMemory(
                await command<string[]>({
                  action: "memory",
                  segment: entry.id,
                }),
              );
              setTools("memory");
              return "";
            })
          }
        >
          Bộ nhớ
        </button>
        <button
          onClick={() =>
            execute(async () =>
              (await invoke("export_rows", { id })) ? "Đã xuất tệp" : "",
            )
          }
        >
          <Download />
          Xuất dịch
        </button>
        <button
          onClick={() =>
            execute(async () => {
              const result = await invoke<Changes | null>("import_rows", {
                id,
              });
              return result ? commit(result) : "";
            })
          }
        >
          <Upload />
          Nhập dịch
        </button>
      </fieldset>
      {tools === "dictionary" && (
        <div className="tray">
          <p>Mỗi dòng một cặp, ví dụ Save = Lưu hoặc Ken = tớ/cậu.</p>
          <label>
            Thuật ngữ
            <textarea
              aria-label="Thuật ngữ"
              value={terms}
              onChange={(e) => setTerms(e.target.value)}
            />
          </label>
          <label>
            Xưng hô
            <textarea
              aria-label="Xưng hô"
              value={names}
              onChange={(e) => setNames(e.target.value)}
            />
          </label>
          <button
            disabled={busy || dirty}
            onClick={() =>
              execute(async () => {
                const dictionary = await command<Dictionary>({
                  action: "dictionary",
                  dictionary: { terms: decode(terms), pronouns: decode(names) },
                });
                update({ ...view, dictionary }, entry);
                setTools("");
                return "Đã lưu từ điển";
              })
            }
          >
            Lưu từ điển
          </button>
        </div>
      )}
      {tools === "memory" && (
        <div className="tray">
          {memory.length
            ? memory.map((t) => (
                <button key={t} onClick={() => change(t)}>
                  {t}
                </button>
              ))
            : "Chưa có câu đã duyệt trùng ngữ cảnh."}
        </div>
      )}
      {tools === "replace" && (
        <div className="tray">
          <label>
            Tìm trong bản dịch
            <input
              aria-label="Từ cần thay"
              value={needle}
              onChange={(e) => find(e.target.value)}
            />
          </label>
          <label>
            Thay bằng
            <input
              aria-label="Thay bằng"
              value={replacement}
              onChange={(e) => replace(e.target.value)}
            />
          </label>
          <p>
            Xem trước trong tệp đã lọc · {preview.length} câu. Các câu thay đổi
            cần duyệt lại.
          </p>
          {preview.slice(0, 20).map((row) => (
            <p key={row.id}>
              {row.id} · {rows.find((e) => e.id === row.id)?.translation} →{" "}
              {row.translation}
            </p>
          ))}
          {preview.length > 20 && <small>Đang hiện 20 kết quả đầu.</small>}
          <button
            className="primary"
            disabled={
              dirty || busy || !preview.length || needle === replacement
            }
            onClick={() => save(preview)}
          >
            Áp dụng {preview.length} câu
          </button>
        </div>
      )}
    </section>
  );
}
