"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function api(path, body) {
  const opt = { headers: { "X-Token": window.GT_TOKEN } };
  if (body !== undefined) {
    opt.method = "POST";
    opt.headers["Content-Type"] = "application/json";
    opt.body = JSON.stringify(body);
  }
  const r = await fetch(path, opt);
  const data = await r.json().catch(() => ({ error: `Lỗi máy chủ (${r.status})` }));
  if (!r.ok) throw new Error(data.error || `Lỗi ${r.status}`);
  return data;
}

let toastTimer;
function toast(msg, isErr = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.toggle("err", isErr);
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.hidden = true), isErr ? 7000 : 3500);
}

/* ---------------- điều hướng ---------------- */
function show(view) {
  $$(".view").forEach((v) => (v.hidden = v.id !== `view-${view}`));
  $$(".step").forEach((b) => (b.dataset.view === view ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current")));
  if (view === "translate") loadProjects();
  if (view === "play") refreshScreen();
  history.replaceState(null, "", `#${view}`);
  window.scrollTo(0, 0);
}
$$(".step").forEach((b) => b.addEventListener("click", () => show(b.dataset.view)));
document.addEventListener("click", (e) => {
  const g = e.target.closest("[data-goto]");
  if (g) show(g.dataset.goto);
});

/* ---------------- 1. nhận diện ---------------- */
const METHOD = {
  file: "Dịch qua file dữ liệu của game",
  plugin: "Cài plugin dịch chạy bên trong game",
  hook: "Hook chữ hoặc đọc màn hình khi chơi",
  ocr: "Đọc màn hình khi chơi",
};
const CONF = { "cao": 3, "trung bình": 2, "thấp": 1 };

$("#scan-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const target = $("#scan-input").value.trim();
  const out = $("#scan-result");
  if (!target) { $("#scan-input").focus(); return; }
  $("#scan-btn").disabled = true;
  out.innerHTML = `<div class="loading">Đang kiểm tra…</div>`;
  try {
    const r = await api("/api/scan", { target });
    out.innerHTML = r.kind === "folder" ? renderFolder(r) : renderLookup(r);
    lastScan = r.kind === "folder" ? { path: r.path, name: r.name } : null;
  } catch (err) {
    out.innerHTML = `<div class="error">${esc(err.message)}</div>`;
  } finally {
    $("#scan-btn").disabled = false;
  }
});
$$("[data-example]").forEach((a) => a.addEventListener("click", (e) => {
  e.preventDefault();
  $("#scan-input").value = a.dataset.example;
  $("#scan-form").requestSubmit();
}));

let ENGINE_LIST = [];
api("/api/engines").then((r) => { ENGINE_LIST = r.engines; }).catch(() => {});

function manualPick(folder, current = "") {
  const opts = ENGINE_LIST.filter((e) => e.extractor)
    .map((e) => `<option value="${esc(e.id)}" ${e.id === current ? "selected" : ""}>${esc(e.name)}</option>`).join("");
  return `<div class="manual-pick">
    <label for="pick-engine"><b>Nhận diện sai hoặc không nhận ra?</b> Tự chọn engine rồi trích xuất. Kenrori Localize tự tìm thư mục game bên trong.</label>
    <div class="pick-row"><select id="pick-engine"><option value="">Chọn engine…</option>${opts}</select>
    <button class="secondary" data-extract="${esc(folder)}" data-pick="#pick-engine">Trích xuất</button></div></div>`;
}

function nextSteps(eng, folder) {
  const items = [];
  if (eng.extractor && folder) {
    items.push(`<div class="next-item lead"><h3>Tạo bản dịch cho game</h3>
      <p>${eng.id === "unity"
        ? "Lấy chữ trong asset của game và chữ hiện ra khi chơi, dịch rồi sửa, soát từng câu, sau đó chèn vào game dạng patch qua XUnity.AutoTranslator. Gỡ được bất cứ lúc nào."
        : "Lấy toàn bộ lời thoại ra để dịch và sửa từng câu, rồi chèn vào game dưới dạng patch, có thể gỡ bất cứ lúc nào."}</p>
      <button class="primary" data-extract="${esc(folder)}" data-engine="${esc(eng.id)}">Trích xuất lời thoại</button></div>`);
  }
  if (eng.is_vn || !eng.extractor) {
    items.push(`<div class="next-item ${items.length ? "" : "lead"}"><h3>Vừa chơi vừa dịch</h3>
      <p>Mở cửa sổ dịch nổi trên game. Không cần sửa file nào.</p>
      <button class="${items.length ? "secondary" : "primary"}" data-goto="play">Mở cửa sổ dịch</button></div>`);
  }
  if (eng.tools.length) {
    items.push(`<div class="next-item"><h3>Công cụ hợp với engine này</h3><ul class="tools">${eng.tools.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>`);
  }
  return `<div class="next">${items.join("")}</div>`;
}

function verdict(eng, extra = "") {
  const tags = [
    eng.is_vn ? `<span class="tag vn">Visual Novel</span>` : "",
    eng.extractor ? `<span class="tag ok">Kenrori Localize trích xuất được</span>` : "",
    `<span class="tag">${esc(METHOD[eng.method])}</span>`,
  ].join("");
  return `<div class="verdict"><span class="label">Engine</span>
    <div class="engine">${esc(eng.name)}</div>${extra}<div class="tags">${tags}</div></div>`;
}

function renderFolder(r) {
  if (!r.detections.length) {
    return `<div class="result"><div class="error">Không nhận ra engine của <b>${esc(r.name)}</b>. Bạn vẫn có thể vừa chơi vừa dịch bằng cách đọc màn hình.</div>
      <div class="next"><div class="next-item lead"><h3>Vừa chơi vừa dịch</h3><p>Không cần biết engine.</p><button class="primary" data-goto="play">Mở cửa sổ dịch</button></div></div>
      ${manualPick(r.path)}
      ${structureHtml(r)}</div>`;
  }
  // Ưu tiên engine Kenrori Localize trích xuất được nếu điểm gần bằng engine bọc ngoài (NW.js, Electron…).
  let dets = r.detections;
  const ext = dets.find((d) => d.extractor);
  if (ext && !dets[0].extractor && ext.score >= dets[0].score / 2) dets = [ext, ...dets.filter((d) => d !== ext)];
  const [top, ...rest] = dets;
  const bars = [1, 2, 3].map((i) => `<i class="${i <= CONF[top.confidence] ? "on" : ""}"></i>`).join("");
  const meter = `<div class="meter" title="Độ tin cậy">${bars}<span>Độ tin cậy ${esc(top.confidence)}</span></div>`;
  const others = rest.filter((d) => d.score >= 4);
  return `<div class="result">
    ${verdict(top, meter)}
    ${top.subdir ? `<p class="note ok">Game nằm trong thư mục con <code>${esc(top.subdir)}</code>. Kenrori Localize sẽ làm việc với thư mục đó.</p>` : ""}
    ${top.notes ? `<p class="note">${esc(top.notes)}</p>` : ""}
    ${nextSteps(top, r.path)}
    ${manualPick(r.path, top.extractor ? top.id : "")}
    <details><summary>Vì sao là ${esc(top.name)}?</summary>
      <ul class="evidence">${top.evidence.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>
      ${others.length ? `<p class="others">Cũng có dấu hiệu của: ${others.map((d) => esc(d.name)).join(", ")}</p>` : ""}
    </details>
    ${structureHtml(r)}
  </div>`;
}

function structureHtml(r) {
  const max = Math.max(1, ...r.stats.by_ext.map((x) => x.size));
  const bars = r.stats.by_ext.map((x) => `<li><span>${esc(x.ext)}</span>
      <span class="b"><i style="width:${Math.max(2, (x.size / max) * 100)}%"></i></span>
      <span class="s">${esc(x.size_h)}</span></li>`).join("");
  const scripts = r.stats.scripts.length
    ? `<h2 style="margin-top:20px">File có thể chứa lời thoại</h2><ul class="tools">${r.stats.scripts.map((s) => `<li>${esc(s.path)} <span class="others">${esc(s.size)}</span></li>`).join("")}</ul>` : "";
  return `<div class="details">
    <div><h2>Cấu trúc thư mục</h2><pre class="tree">${esc(r.tree)}</pre></div>
    <div><h2>${r.stats.total_files} file, ${esc(r.stats.total_size)}</h2><ul class="ext-bars">${bars}</ul>${scripts}</div>
  </div>`;
}

function renderLookup(r) {
  if (!r.results.length) {
    return `<div class="error">Không tìm thấy “${esc(r.query)}” trên VNDB hay PCGamingWiki. Thử tên tiếng Anh hoặc tiếng Nhật, hoặc chọn thẳng thư mục game.</div>`;
  }
  const best = r.results.find((x) => x.engine);
  const head = best ? verdict(best.engine) + (best.engine.notes ? `<p class="note">${esc(best.engine.notes)}</p>` : "") + nextSteps(best.engine, null) : "";
  const cards = r.results.map((x) => `<div class="lookup-card">
      <span class="src">Theo ${esc(x.source)}</span>
      <span class="title">${esc(x.title)}</span>
      <span>Engine ghi nhận: <b>${x.engines.length ? x.engines.map(esc).join(", ") : "chưa có dữ liệu"}</b></span>
      ${x.is_vn && !x.engine ? `<span>Đây là Visual Novel, có thể dùng <a href="#" data-goto="play">cửa sổ dịch</a>.</span>` : ""}
    </div>`).join("");
  const tip = best && best.engine.extractor
    ? `<p class="hint">Muốn dịch thẳng vào file? Chọn thư mục cài đặt của game ở ô phía trên.</p>` : "";
  return `<div class="result">${head}${tip}<div>${cards}</div></div>`;
}

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-extract]");
  if (!b) return;
  const engine = b.dataset.pick ? $(b.dataset.pick).value : b.dataset.engine;
  if (!engine && b.dataset.pick) { toast("Chọn engine trước.", true); return; }
  const label = b.textContent;
  b.disabled = true;
  b.textContent = "Đang trích xuất…";
  try {
    const p = await api("/api/extract", { path: b.dataset.extract, engine });
    toast(`Đã lấy ${p.total} dòng chữ từ ${p.name}.`);
    currentProject = p.name;
    show("translate");
  } catch (err) {
    toast(err.message, true);
  } finally {
    b.disabled = false;
    b.textContent = label;
  }
});

/* ---------------- chọn thư mục ---------------- */
let browsePath = "";
async function browse(path) {
  try {
    const r = await api(`/api/browse?path=${encodeURIComponent(path)}`);
    browsePath = r.path;
    $("#browser-path").textContent = r.path || "Ổ đĩa";
    $("#browser-ok").disabled = !r.path;
    const up = r.parent !== null && r.parent !== undefined ? `<li><button type="button" class="up" data-p="${esc(r.parent)}">↑ Thư mục cha</button></li>` : "";
    $("#browser-list").innerHTML = up + (r.dirs.length
      ? r.dirs.map((d) => `<li><button type="button" data-p="${esc(d.path)}">${esc(d.name)}</button></li>`).join("")
      : `<li><p style="padding:12px 14px">Không có thư mục con.</p></li>`);
  } catch (err) { toast(err.message, true); }
}
$("#browser-list").addEventListener("click", (e) => {
  const b = e.target.closest("[data-p]");
  if (b) browse(b.dataset.p);
});
$("#browse-btn").addEventListener("click", () => {
  const cur = $("#scan-input").value.trim();
  browse(/[\\/]/.test(cur) ? cur : "");
  $("#browser").showModal();
});
$("#browser").addEventListener("close", () => {
  if ($("#browser").returnValue === "ok" && browsePath) {
    $("#scan-input").value = browsePath;
    $("#scan-form").requestSubmit();
  }
});

/* ---------------- 2. dịch file ---------------- */
let currentProject = null;
let lastScan = null;
let projects = [];
let page = 0;
const PAGE = 60;
let jobTimer = null;
let linesRequest = 0;
let optionsProject = null;

async function loadProjects() {
  const r = await api("/api/projects");
  projects = r.projects;
  $("#tr-empty").hidden = projects.length > 0;
  $("#tr-body").hidden = projects.length === 0;
  $(".head-actions").hidden = projects.length === 0;
  if (!projects.length) return;
  // Game vừa kiểm tra đã có dự án thì mở luôn; chưa có thì báo, tránh nhầm với game cũ.
  const norm = (x) => (x || "").replace(/\\/g, "/").replace(/\/+$/, "").toLowerCase();
  const scanned = lastScan && projects.find((p) => norm(p.root) === norm(lastScan.path) || norm(p.root).startsWith(norm(lastScan.path) + "/"));
  if (scanned && !projects.some((p) => p.name === currentProject)) currentProject = scanned.name;
  const notice = $("#tr-notice");
  notice.hidden = !lastScan || !!scanned;
  if (lastScan && !scanned) notice.innerHTML = `Game vừa kiểm tra <b>${esc(lastScan.name)}</b> chưa được trích xuất, nên danh sách dưới đây là game khác.
    <button class="link-btn" data-goto="scan">Quay lại bước Nhận diện</button>`;
  if (!projects.some((p) => p.name === currentProject)) currentProject = projects[0].name;
  $("#project-select").innerHTML = projects.map((p) => `<option value="${esc(p.name)}" ${p.name === currentProject ? "selected" : ""}>${esc(p.name)} — ${esc(p.root)} (${p.done}/${p.total})</option>`).join("");
  page = 0;
  loadLines();
}
$("#project-select").addEventListener("change", (e) => { currentProject = e.target.value; page = 0; $("#patch-result").hidden = true; loadLines(); });

function updateSummary(s) {
  $("#tr-title").textContent = s.name;
  $("#tr-sub").textContent = `${engineName(s.engine)}, thư mục ${s.root} · ${s.src} → ${s.tgt} · ${s.review} bản cũ cần xem lại`;
  const pct = s.total ? Math.round((s.done / s.total) * 100) : 0;
  $("#tr-bar").style.width = `${pct}%`;
  $("#tr-count").textContent = `${s.done} / ${s.total} dòng (${pct}%)`;
  $("#tr-run").textContent = s.done >= s.total ? "Đã dịch hết" : `Dịch ${s.total - s.done} dòng còn lại`;
  $("#tr-run").disabled = s.done >= s.total || !!jobTimer;
  $("#tr-try").disabled = s.done >= s.total || !!jobTimer;
  const opt = $(`#project-select option[value="${CSS.escape(s.name)}"]`);
  if (opt) opt.textContent = `${s.name} — ${s.root} (${s.done}/${s.total})`;
  if (optionsProject !== s.name) {
    optionsProject = s.name;
    const o = s.translation_settings || {};
    $("#project-style").value = o.style || "";
    $("#project-glossary").value = JSON.stringify(o.glossary || {}, null, 2);
    $("#project-backend").value = o.backend || "";
    $("#project-model").value = o.model || "";
  }
  const patch = s.mode === "patch";
  $(".patch-row").classList.toggle("replace", !patch);
  $("#patch-mode").textContent = PATCH_TEXT[s.engine] ? PATCH_TEXT[s.engine](s.tgt) : (patch
    ? "Bản dịch được chèn dạng patch riêng, file gốc của game giữ nguyên."
    : "Bản dịch được ghi vào file của game; bản gốc được sao lưu và khôi phục được bằng Gỡ bản dịch.");
  $(".rpg-only").hidden = !s.engine.startsWith("rpgmaker");
  $("#unity-panel").hidden = s.engine !== "unity";
  if (s.engine === "unity") refreshUnity();
  else stopUnityPoll();
  $(".renpy-only").hidden = s.engine !== "renpy";
}
const RPG_TEXT = (l) => `Dạng patch: bản dịch nằm trong thư mục data_${l}/ và được bật bằng plugin KenroriGT_${l}. Thư mục data/ gốc giữ nguyên.`;
const PATCH_TEXT = {
  renpy: (l) => `Dạng patch: bản dịch nằm trong một file riêng (game/zz_kenrorigt_${l}.rpy). File gốc của game giữ nguyên.`,
  rpgmaker_mv: RPG_TEXT,
  rpgmaker_mz: RPG_TEXT,
  unity: (l) => `Dạng patch: bản dịch nằm trong BepInEx/Translation/${l}/Text/KenroriGT.txt và được plugin XUnity.AutoTranslator hiển thị trong game. File gốc của game không bị sửa; Gỡ bản dịch xoá luôn plugin nếu Kenrori Localize đã cài.`,
  tyrano: () => "TyranoScript không nạp được kịch bản từ thư mục khác, nên bản dịch ghi thẳng vào file .ks. Bản gốc được lưu riêng theo bản game và kiểm tra SHA-256; bấm Gỡ bản dịch để khôi phục.",
};
const ENGINE_NAMES = { unity: "Unity", renpy: "Ren'Py", rpgmaker_mv: "RPG Maker MV", rpgmaker_mz: "RPG Maker MZ", tyrano: "TyranoScript" };
const engineName = (id) => ENGINE_NAMES[id] || id;
const KIND = { dialogue: "", choice: "Lựa chọn", name: "Tên", ui: "Giao diện", db: "Dữ liệu" };

async function loadLines() {
  if (!currentProject) return;
  const requestedProject = currentProject;
  const request = ++linesRequest;
  const q = new URLSearchParams({
    name: requestedProject, offset: page * PAGE, limit: PAGE,
    q: $("#tr-search").value, kind: $("#tr-kind").value, status: $("#tr-status").value,
  });
  const r = await api(`/api/entries?${q}`);
  if (request !== linesRequest || currentProject !== requestedProject) return;
  updateSummary(r.summary);
  const list = $("#tr-lines");
  list.innerHTML = r.entries.length ? r.entries.map((e) => `
    <li class="line ${e.translation ? "" : "todo"}" data-id="${esc(e.id)}" data-signature="${e.signature}" data-project="${esc(requestedProject)}">
      <div class="who">${esc(e.speaker || (e.kind === "dialogue" ? "Người dẫn truyện" : KIND[e.kind]))}<small>${esc(e.file.split("/").pop())}</small></div>
      <div class="orig" lang="${esc(r.summary.src)}">${esc(e.text)}</div>
      <div><textarea rows="${Math.min(6, Math.max(2, e.text.split("\n").length + 1))}" aria-label="Bản dịch" placeholder="Chưa dịch">${esc(e.translation)}</textarea><div class="saved"></div></div>
    </li>`).join("") : `<li class="line"><div></div><div class="orig">Không có dòng nào khớp bộ lọc.</div></li>`;
  const pages = Math.max(1, Math.ceil(r.count / PAGE));
  $("#tr-page").textContent = `Trang ${page + 1} / ${pages}, ${r.count} dòng`;
  $("#tr-prev").disabled = page === 0;
  $("#tr-next").disabled = page + 1 >= pages;
}

let searchTimer;
$("#tr-search").addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => { page = 0; loadLines(); }, 250); });
$("#tr-kind").addEventListener("change", () => { page = 0; loadLines(); });
$("#tr-status").addEventListener("change", () => { page = 0; loadLines(); });
$("#tr-prev").addEventListener("click", () => { page--; loadLines(); window.scrollTo(0, 0); });
$("#tr-next").addEventListener("click", () => { page++; loadLines(); window.scrollTo(0, 0); });

// Sửa tay: lưu khi rời ô nhập.
$("#tr-lines").addEventListener("focusout", async (e) => {
  const ta = e.target.closest("textarea");
  if (!ta || ta.value === ta.defaultValue) return;
  const li = ta.closest(".line");
  try {
    await api("/api/entry", { name: li.dataset.project, id: li.dataset.id, signature: li.dataset.signature, translation: ta.value });
    ta.defaultValue = ta.value;
    li.classList.toggle("todo", !ta.value);
    $(".saved", li).textContent = "Đã lưu";
    setTimeout(() => ($(".saved", li).textContent = ""), 1500);
  } catch (err) { toast(err.message, true); }
});

$("#project-options").addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = optionsProject;
  if (!name || name !== currentProject) return;
  try {
    const glossary = JSON.parse($("#project-glossary").value || "{}");
    await api("/api/project/settings", { name, glossary, style: $("#project-style").value,
      backend: $("#project-backend").value, model: $("#project-model").value });
    toast("Đã lưu cấu hình riêng cho " + name);
  } catch (err) { toast(err.message, true); }
});

async function startJob(body) {
  const name = currentProject;
  try {
    if (jobTimer) return;
    const { job } = await api("/api/translate", { name, ...body });
    $("#tr-job").hidden = false;
    $("#tr-run").disabled = $("#tr-try").disabled = true;
    $("#tr-job-text").textContent = `Đang bắt đầu dịch ${name}…`;
    $("#tr-job").dataset.id = job;
    jobTimer = setInterval(async () => {
      const j = await api(`/api/job?id=${job}`);
      $("#tr-job").dataset.id = job;
      $("#tr-job-text").textContent = `${name}: đang dịch ${j.done} / ${j.total} dòng…`;
      if (j.state !== "running") {
        clearInterval(jobTimer);
        jobTimer = null;
        $("#tr-job").hidden = true;
        $("#tr-try").disabled = false;
        if (j.state === "error") toast(`Dịch bị lỗi: ${j.error}`, true);
        else if (j.state === "cancelled") toast(`Đã dừng sau ${j.done} dòng.`);
        else toast(`Đã dịch ${j.done} dòng.`);
        loadLines();
      } else if (j.done && currentProject === name && !document.activeElement?.closest?.("#tr-lines")) {
        loadLines();
      }
    }, 1500);
  } catch (err) { toast(err.message, true); }
}
$("#tr-run").addEventListener("click", () => startJob({}));
$("#tr-try").addEventListener("click", () => startJob({ limit: 20 }));
$("#tr-cancel").addEventListener("click", () => api("/api/cancel", { id: $("#tr-job").dataset.id }));

$("#tr-inject").addEventListener("click", () => {
  $("#inject-desc").textContent = $("#patch-mode").textContent + " Cập nhật yêu cầu bản game và các tệp đã cài còn khớp nhật ký.";
  $("#inject-dialog").showModal();
});
$("#tr-remove").addEventListener("click", () => {
  $("#remove-desc").textContent = "Chỉ gỡ các tệp có nhật ký và khớp SHA-256. Khi có xung đột, hãy kiểm tra bản game và bản sao lưu. Bản dịch của bạn vẫn được giữ trong Kenrori Localize, có thể chèn lại bất cứ lúc nào.";
  $("#remove-dialog").showModal();
});
$("#remove-dialog").addEventListener("close", async () => {
  if ($("#remove-dialog").returnValue !== "ok") return;
  try {
    await api("/api/remove", { name: currentProject });
    toast("Đã gỡ bản dịch. Đã kiểm tra nhật ký cài đặt.");
  } catch (err) { toast(err.message, true); }
});
$("#tr-patch").addEventListener("click", async () => {
  const out = $("#patch-result");
  try {
    const r = await api("/api/patch", { name: currentProject });
    out.hidden = false;
    out.innerHTML = `Đã tạo patch: ${esc(r.path)} <button class="link-btn" data-folder="${esc(r.folder)}">Mở thư mục</button>`;
  } catch (err) { toast(err.message, true); }
});
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-folder]");
  if (b) api("/api/open-folder", { path: b.dataset.folder }).catch((err) => toast(err.message, true));
});
$("#inject-dialog").addEventListener("close", async () => {
  if ($("#inject-dialog").returnValue !== "ok") return;
  try {
    const r = await api("/api/inject", {
      name: currentProject,
      wrap: Number($("#inject-wrap").value) || null,
      font: $("#inject-font").value.trim() || null,
    });
    toast(r.mode === "patch" ? "Đã chèn bản dịch dạng patch. File gốc giữ nguyên. Mở game để xem."
      : "Đã chèn bản dịch (bản gốc đã được sao lưu). Mở game để xem.");
  } catch (err) { toast(err.message, true); }
});


/* ---------------- Unity ---------------- */
let unityTimer = null;
let unityCount = -1;
function stopUnityPoll() { if (unityTimer) { clearInterval(unityTimer); unityTimer = null; } }

async function refreshUnity() {
  if (!currentProject) return;
  let u;
  const requestedProject = currentProject;
  try { u = await api(`/api/unity?${new URLSearchParams({ name: requestedProject })}`); } catch { return; }
  if (requestedProject !== currentProject) return;
  const ok = u.bepinex && u.xunity;
  $("#u-step-plugin").classList.toggle("done", ok);
  $("#u-plugin-state").textContent = ok
    ? ` Đã cài (${u.backend === "il2cpp" ? "IL2CPP" : "Mono"} ${u.arch}).`
    : ` Game ${u.backend === "il2cpp" ? "IL2CPP" : "Mono"} ${u.arch}. Kenrori Localize tải đúng bản BepInEx và XUnity.AutoTranslator từ GitHub và chỉ thêm file mới vào thư mục game.`;
  $("#u-install").hidden = ok;
  $("#u-provider").textContent = u.provider;
  $("#u-bridge").textContent = u.bridge ? "Dừng ghi chữ" : "Bắt đầu ghi chữ";
  $("#u-bridge").className = u.bridge ? "ghost small" : "primary small";
  $("#u-bridge").disabled = !ok && !u.bridge;
  const st = $("#u-bridge-state");
  st.classList.toggle("on", u.bridge && !u.error);
  st.textContent = !u.bridge ? (ok ? "" : "Cài plugin trước.")
    : u.error ? `Lỗi khi dịch: ${u.error}`
    : u.count ? `Đang ghi: ${u.count} câu mới. Câu gần nhất: “${u.last.slice(0, 60)}”`
    : "Đang chờ game… Mở game (nếu đang mở thì khởi động lại game) để plugin nhận cấu hình.";
  if (u.bridge && !unityTimer) unityTimer = setInterval(refreshUnity, 3000);
  if (!u.bridge) stopUnityPoll();
  // Có câu mới: tải lại danh sách, trừ khi đang gõ dở.
  if (u.bridge && unityCount >= 0 && u.count !== unityCount && !document.activeElement?.closest?.("#tr-lines")) loadLines();
  unityCount = u.bridge ? u.count : -1;
}

$("#u-install").addEventListener("click", async (e) => {
  const btn = e.target;
  btn.disabled = true;
  btn.textContent = "Đang tải và cài…";
  try {
    const r = await api("/api/unity/install", { name: currentProject });
    toast(`Đã cài ${r.zips.join(" + ")}. Mở game một lần để plugin khởi tạo.`);
  } catch (err) { toast(err.message, true); }
  btn.disabled = false;
  btn.textContent = "Cài BepInEx + XUnity.AutoTranslator";
  refreshUnity();
});

$("#u-bridge").addEventListener("click", async () => {
  const on = $("#u-bridge").textContent.startsWith("Bắt đầu");
  try {
    await api("/api/unity/bridge", { name: currentProject, on });
    toast(on ? "Đã bật ghi chữ. Mở game và chơi." : "Đã dừng ghi chữ.");
  } catch (err) { toast(err.message, true); }
  refreshUnity();
});

/* ---------------- 3. chơi & dịch ---------------- */
function syncPlayMode() {
  const mode = $('input[name="screen_mode"]:checked')?.value || "clipboard";
  $("#play-steps-clipboard").hidden = mode !== "clipboard";
  $("#play-steps-ocr").hidden = mode !== "ocr";
  $("#ocr-field").hidden = mode !== "ocr";
}
$$('input[name="screen_mode"]').forEach((r) => r.addEventListener("change", syncPlayMode));

let screenTimer = null;
async function refreshScreen() {
  const s = await api("/api/screen");
  $("#play-start").hidden = s.running;
  $("#play-stop").hidden = !s.running;
  $("#play-status").textContent = s.running ? "Cửa sổ dịch đang mở." : "";
  $("#play-status").classList.toggle("on", s.running);
  const log = $("#play-log");
  log.hidden = !(s.log && s.exit_code);
  if (s.log && s.exit_code) log.textContent = `Cửa sổ dịch đã đóng do lỗi:\n${s.log}`;
  if (s.running && !screenTimer) screenTimer = setInterval(refreshScreen, 2000);
  if (!s.running && screenTimer) { clearInterval(screenTimer); screenTimer = null; }
}
$("#play-start").addEventListener("click", async () => {
  const mode = $('input[name="screen_mode"]:checked').value;
  if (mode === "ocr" && $("#play-ocr").value === "ai" && !PROVIDERS[settings.backend]?.vision) {
    toast(`${PROVIDERS[settings.backend]?.name || settings.backend} không đọc được ảnh. Chọn công cụ đọc chữ khác hoặc đổi sang Claude, ChatGPT, Gemini, Grok trong Cài đặt.`, true);
    return;
  }
  try {
    await api("/api/screen/start", { screen_mode: mode, ocr: $("#play-ocr").value });
    toast(mode === "ocr" ? "Đã mở cửa sổ dịch. Kéo chuột quanh khung thoại của game." : "Đã mở cửa sổ dịch. Chơi game, chữ sẽ được dịch tự động.");
    refreshScreen();
  } catch (err) { toast(err.message, true); }
});
$("#play-stop").addEventListener("click", async () => { await api("/api/screen/stop", {}); refreshScreen(); });

/* ---------------- cài đặt ---------------- */
let settings = {};
let PROVIDERS = {};
const KEY_TAG = { saved: ["Đã có key", "ok"], env: ["Key từ biến môi trường", "ok"], none: ["Chưa có key", "warn"], free: ["Không cần key", "ok"] };

function glossaryRow(k = "", v = "") {
  const tr = document.createElement("tr");
  tr.innerHTML = `<td><input class="g-k" value="${esc(k)}" aria-label="Tên gốc"></td><td><input class="g-v" value="${esc(v)}" aria-label="Dịch thành"></td>
    <td><button type="button" class="icon-btn" aria-label="Xoá">✕</button></td>`;
  $(".icon-btn", tr).addEventListener("click", () => tr.remove());
  $("#glossary-rows").append(tr);
}
$("#glossary-add").addEventListener("click", () => { glossaryRow(); $("#glossary-rows tr:last-child input").focus(); });

async function loadProviders() {
  const data = await api("/api/providers");
  PROVIDERS = Object.fromEntries(data.providers.map((p) => [p.id, p]));
  const box = $("#providers");
  $$(".pgroup", box).forEach((g) => g.remove());
  for (const g of data.groups) {
    const list = data.providers.filter((p) => p.group === g.id);
    const div = document.createElement("div");
    div.className = "pgroup";
    div.innerHTML = `<h3>${esc(g.name)}</h3><div class="pgrid">${list.map((p) => `
      <label class="tile"><input type="radio" name="backend" value="${p.id}"><span class="tile-body">
        <strong>${esc(p.name)}<i class="dot" data-dot="${p.id}" title="Đã có key" hidden></i></strong><span>${esc(p.blurb)}</span></span></label>`).join("")}</div>`;
    box.append(div);
  }
  $$('input[name="backend"]', box).forEach((r) => r.addEventListener("change", syncBackend));
}

function currentBackend() { return $('#settings-form input[name="backend"]:checked')?.value || "claude"; }

function syncBackend() {
  const f = $("#settings-form");
  const id = currentBackend();
  const p = PROVIDERS[id];
  if (!p) return;
  $("#pp-name").textContent = p.name;
  $("#pp-blurb").textContent = p.blurb;
  const st = (settings.keys || {})[id] || (p.needs_key ? "none" : "free");
  const [label, cls] = KEY_TAG[st];
  $("#pp-key-tag").textContent = label;
  $("#pp-key-tag").className = `tag ${cls}`;
  // Dịch vụ không bắt buộc key (Ollama, Google…) chỉ hiện ô key nếu có thể nhận key tuỳ chọn.
  $("#pp-key-field").hidden = !p.needs_key && !p.key_env.length;
  f.elements.api_key.value = "";
  f.elements.api_key.placeholder = st === "saved" ? "•••••••• (đã lưu, nhập key mới để thay)" : "Dán key vào đây";
  $("#key-state").textContent = st === "env" ? `Đang dùng key từ ${p.key_env.join(" / ")}.`
    : st === "saved" ? "Key chỉ lưu trên máy này." : p.needs_key ? "Chưa có key." : "Không bắt buộc.";
  $("#pp-key-link").hidden = !p.key_url;
  if (p.key_url) $("#pp-key-link").href = p.key_url;
  $("#pp-key-clear").hidden = st !== "saved";
  $("#pp-url-field").hidden = !p.custom_url;
  f.elements.base_url.value = (settings.base_urls || {})[id] || "";
  f.elements.base_url.placeholder = p.base_url || "https://…/v1";
  $("#pp-model-row").hidden = !p.has_models;
  f.elements.model.value = (settings.models || {})[id] || "";
  f.elements.model.placeholder = p.default_model || "nhập tên model";
  $("#model-list").innerHTML = p.examples.map((m) => `<option value="${esc(m)}">`).join("");
  $(".claude-only").hidden = id !== "claude";
  $("#pp-test-out").hidden = true;
}

function paintReady() {
  for (const id in PROVIDERS) {
    const dot = $(`[data-dot="${id}"]`);
    if (dot) dot.hidden = !PROVIDERS[id].needs_key || !["saved", "env"].includes((settings.keys || {})[id]);
  }
}

async function loadSettings() {
  if (!Object.keys(PROVIDERS).length) await loadProviders();
  settings = await api("/api/settings");
  const f = $("#settings-form");
  const radio = $(`input[name="backend"][value="${settings.backend}"]`, f);
  if (radio) radio.checked = true;
  for (const k of ["src", "tgt", "effort", "style"]) f.elements[k].value = settings[k] || "";
  $("#glossary-rows").innerHTML = "";
  Object.entries(settings.glossary || {}).forEach(([k, v]) => glossaryRow(k, v));
  if (!Object.keys(settings.glossary || {}).length) glossaryRow();
  $(`input[name="screen_mode"][value="${settings.screen_mode || "clipboard"}"]`).checked = true;
  $("#play-ocr").value = settings.ocr === "claude" ? "ai" : settings.ocr || "winocr";
  const p = PROVIDERS[settings.backend];
  $("#rail-backend").textContent = p ? `Đang dùng ${p.name}` : "Cách dịch";
  $("#ocr-ai").disabled = !p?.vision;
  syncBackend();
  paintReady();
  syncPlayMode();
}

function settingsBody() {
  const f = $("#settings-form");
  const glossary = {};
  $$("#glossary-rows tr").forEach((tr) => {
    const k = $(".g-k", tr).value.trim();
    if (k) glossary[k] = $(".g-v", tr).value.trim();
  });
  const id = currentBackend();
  const body = {
    backend: id, provider: id,
    src: f.elements.src.value, tgt: f.elements.tgt.value, effort: f.elements.effort.value,
    style: f.elements.style.value.trim(), glossary,
  };
  if (PROVIDERS[id].has_models) body.model = f.elements.model.value.trim();
  if (PROVIDERS[id].custom_url) body.base_url = f.elements.base_url.value.trim();
  if (f.elements.api_key.value.trim()) body.api_key = f.elements.api_key.value.trim();
  return body;
}

async function saveSettings() {
  await api("/api/settings", settingsBody());
  await loadSettings();
}

$("#settings-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await saveSettings();
    toast("Đã lưu cài đặt.");
  } catch (err) { toast(err.message, true); }
});

$("#pp-key-clear").addEventListener("click", async () => {
  try {
    await api("/api/settings", { provider: currentBackend(), clear_api_key: true });
    await loadSettings();
    toast("Đã xoá key.");
  } catch (err) { toast(err.message, true); }
});

$("#pp-load-models").addEventListener("click", async (e) => {
  const btn = e.target;
  btn.textContent = "Đang tải…";
  try {
    await saveSettings();
    const r = await api("/api/models", { provider: currentBackend() });
    $("#model-list").innerHTML = r.models.map((m) => `<option value="${esc(m)}">`).join("");
    toast(r.models.length ? `Có ${r.models.length} model. Bấm vào ô Model để chọn.` : "Không tìm thấy model nào.");
    $("#model-input").focus();
  } catch (err) { toast(err.message, true); }
  btn.textContent = "Tải danh sách model";
});

$("#pp-test").addEventListener("click", async (e) => {
  const btn = e.target;
  const out = $("#pp-test-out");
  btn.disabled = true;
  btn.textContent = "Đang dịch thử…";
  out.hidden = true;
  try {
    await saveSettings();
    const r = await api("/api/test", { provider: currentBackend() });
    out.className = "pp-test-out";
    out.innerHTML = `<span class="jp">${esc(r.text)}</span>${esc(r.translation)}<small> · ${r.seconds}s${r.model ? " · " + esc(r.model) : ""}</small>`;
  } catch (err) {
    out.className = "pp-test-out err";
    out.textContent = err.message;
  }
  out.hidden = false;
  btn.disabled = false;
  btn.textContent = "Lưu và dịch thử một câu";
});

/* ---------------- khởi động ---------------- */
loadSettings().catch((err) => toast(err.message, true));
const startView = (location.hash || "").slice(1);
show(["scan", "translate", "play", "settings"].includes(startView) ? startView : "scan");
$("#scan-input").focus();
