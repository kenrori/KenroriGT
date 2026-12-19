// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { invoke } from "@tauri-apps/api/core";
import App from "./App";
vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn() }));
const call = vi.mocked(invoke);
afterEach(() => {
  cleanup();
  call.mockReset();
  localStorage.clear();
});
it("shows empty library and handles import errors", async () => {
  call.mockImplementation(async (cmd) => {
    if (cmd === "choose_project") throw Error("JSON lỗi");
    return [];
  });
  render(<App />);
  await screen.findByText("Chưa có dự án");
  fireEvent.click(screen.getByText("Nhập JSON"));
  await screen.findByText(/JSON lỗi/);
});
it("searches, opens the correct project and resumes the right bilingual row", async () => {
  const p = {
    name: "Game",
    engine: "tyrano",
    total: 2,
    translated: 1,
    reviewed: 0,
    last_file: "b.ks",
    last_id: "2",
    archived: false,
    root: "A",
  };
  call.mockImplementation(async (cmd) => {
    if (cmd === "list_projects")
      return [
        { ...p, id: "A" },
        { ...p, id: "B", root: "B/Game" },
      ];
    if (cmd === "open_project")
      return {
        tree: { "a.ks": p, "b.ks": p },
        issues: {},
        entries: [
          { file: "a.ks", id: "1", text: "A" },
          { file: "b.ks", id: "2", text: "Exit", translation: "Thoát" },
        ],
      };
  });
  render(<App />);
  const input = await screen.findByRole("searchbox");
  fireEvent.change(input, { target: { value: "B/Game" } });
  fireEvent.click(await screen.findByText("Game"));
  expect((await screen.findAllByText("Thoát")).length).toBe(2);
  expect(call).toHaveBeenCalledWith("open_project", { id: "B" });
  expect(screen.queryByText("A")).toBeNull();
});
it("switches theme, shows scan evidence and marks unsupported writes", async () => {
  call.mockImplementation(async (cmd) =>
    cmd === "scan_folder"
      ? [
          {
            engine: "rpgmaker_mv",
            root: "www",
            evidence: ["js/rpg_core.js"],
            capabilities: { detect: true, write: false },
          },
        ]
      : [],
  );
  render(<App />);
  await screen.findByText("Chưa có dự án");
  fireEvent.click(screen.getByTitle("Chế độ sáng"));
  expect(localStorage.getItem("theme")).toBe("light");
  fireEvent.click(screen.getByText("Quét game"));
  await screen.findByText("js/rpg_core.js");
  expect(screen.getByText("Ghi · Chưa hỗ trợ")).toBeTruthy();
});
