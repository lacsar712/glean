/* Glean 阅读高亮与批注 —— 前端交互脚本（纯界面展示与交互，不含业务逻辑）。*/

const API = "/api/highlights";

const $ = (id) => document.getElementById(id);
let currentEntryId = "";

function setHint(el, msg, type) {
  el.textContent = msg || "";
  el.className = "hint" + (type ? " " + type : "");
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

async function request(method, url, body) {
  const opts = { method, headers: {} };
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data.detail;
    const msg = Array.isArray(detail)
      ? detail.map((d) => d.msg).join("；")
      : detail || `请求失败（${res.status}）`;
    throw new Error(msg);
  }
  return data;
}

async function loadHighlights() {
  const entryId = $("entryId").value.trim();
  if (!entryId) {
    setHint($("loadHint"), "请输入 entry_id", "err");
    return;
  }
  currentEntryId = entryId;
  try {
    const items = await request("GET", `${API}?entry_id=${encodeURIComponent(entryId)}`);
    renderList(items);
    setHint($("loadHint"), `已加载 ${items.length} 条高亮`, "ok");
  } catch (e) {
    setHint($("loadHint"), e.message, "err");
  }
}

function renderList(items) {
  const box = $("list");
  if (!items || items.length === 0) {
    box.innerHTML = '<div class="empty-state">该条目暂无高亮，先在上方创建一条吧。</div>';
    return;
  }
  box.innerHTML = items.map(renderItem).join("");
}

function renderItem(h) {
  const note = h.note
    ? `<div class="note">${escapeHtml(h.note)}</div>`
    : '<div class="note empty">（无批注）</div>';
  return `
    <div class="hl" data-id="${h.id}">
      <div class="hl-top">
        <span class="swatch ${escapeHtml(h.color)}"></span>
        <span class="hl-meta">偏移 ${h.start_offset}–${h.end_offset} · ${escapeHtml(h.color)}</span>
        <span class="hl-id">#${h.id}</span>
      </div>
      ${note}
      <div class="hl-actions">
        <button class="ghost" onclick="editNote(${h.id}, this)">编辑批注</button>
        <button class="danger" onclick="removeHighlight(${h.id})">删除</button>
      </div>
    </div>`;
}

async function createHighlight() {
  const entryId = $("entryId").value.trim();
  if (!entryId) {
    setHint($("createHint"), "请先填写 entry_id", "err");
    return;
  }
  const payload = {
    entry_id: entryId,
    start_offset: Number($("startOffset").value),
    end_offset: Number($("endOffset").value),
    color: $("color").value,
    note: $("note").value.trim() || null,
  };
  try {
    await request("POST", API, payload);
    setHint($("createHint"), "创建成功", "ok");
    $("note").value = "";
    currentEntryId = entryId;
    await loadHighlights();
  } catch (e) {
    setHint($("createHint"), e.message, "err");
  }
}

async function editNote(id, btn) {
  const card = btn.closest(".hl");
  const currentNote = card.querySelector(".note").classList.contains("empty")
    ? ""
    : card.querySelector(".note").textContent;
  const next = window.prompt("编辑批注（≤500 字，留空即清除）：", currentNote);
  if (next === null) return;
  try {
    await request("PATCH", `${API}/${id}`, { note: next.trim() || null });
    await loadHighlights();
  } catch (e) {
    alert("更新失败：" + e.message);
  }
}

async function removeHighlight(id) {
  if (!window.confirm(`确定删除高亮 #${id}？`)) return;
  try {
    await request("DELETE", `${API}/${id}`);
    await loadHighlights();
  } catch (e) {
    alert("删除失败：" + e.message);
  }
}

$("loadBtn").addEventListener("click", loadHighlights);
$("createBtn").addEventListener("click", createHighlight);
window.addEventListener("DOMContentLoaded", loadHighlights);
