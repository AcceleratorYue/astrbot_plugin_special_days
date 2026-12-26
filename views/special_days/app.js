const bridge = window.AstrBotPluginView || window.AstrBotPluginPage;
const $ = (id) => document.getElementById(id);

const state = {
  allDays: [],
  globalDays: [],
  sessionDays: [],
  builtinDays: [],
  categoryFilter: "",
  activeTab: "all",
  editingId: "",
  search: "",
  confirmResolve: null,
};

const TONE_LABELS = {
  celebration: "庆祝/生日",
  festive: "节日",
  commemorate: "纪念/缅怀",
  meme: "玩梗",
  solemn: "庄重/公祭",
  neutral: "普通",
};

function toast(el, text, kind = "") {
  el.textContent = text || "";
  el.className = "toast" + (kind ? ` ${kind}` : "");
}

function unwrap(resp) {
  if (resp && resp.status === "error") {
    throw new Error(resp.message || "请求失败");
  }
  if (resp && resp.ok === false) {
    throw new Error(resp.error || "请求失败");
  }
  return resp || {};
}

async function apiGet(endpoint, params) {
  return unwrap(await bridge.apiGet(endpoint, params));
}

async function apiPost(endpoint, body) {
  return unwrap(await bridge.apiPost(endpoint, body));
}

function openConfirm(title, message) {
  return new Promise((resolve) => {
    state.confirmResolve = resolve;
    $("confirm-title").textContent = title;
    $("confirm-message").textContent = message;
    $("confirm-backdrop").hidden = false;
    $("confirm-ok").focus();
  });
}

function closeConfirm(result) {
  $("confirm-backdrop").hidden = true;
  const resolve = state.confirmResolve;
  state.confirmResolve = null;
  if (resolve) resolve(result);
}

function resetForm() {
  state.editingId = "";
  $("day-id").value = "";
  $("name").value = "";
  $("date").value = "";
  $("tone").value = "celebration";
  $("priority").value = "50";
  $("scope_umo").value = "";
  $("scope_umo").disabled = false;
  $("enabled").value = "true";
  $("description").value = "";
  $("editor-title").textContent = "新增自定义日程";
  $("editing-badge").hidden = true;
  $("editing-badge").textContent = "";
  renderRows();
}

function fillEdit(day) {
  state.editingId = day.id;
  $("day-id").value = day.id;
  $("name").value = day.name || "";
  $("date").value = day.rule_input || day.rule_text || "";
  $("tone").value = day.tone || "neutral";
  $("priority").value = String(day.priority ?? 50);
  $("scope_umo").value = day.scope_umo || "";
  $("scope_umo").disabled = true;
  $("enabled").value = day.enabled ? "true" : "false";
  $("description").value = day.description || "";
  const scopeLabel = day.scope_umo ? `会话 ${day.scope_umo}` : "全局";
  $("editor-title").textContent = "编辑自定义日程";
  $("editing-badge").textContent = `${day.name} · ${scopeLabel} · ${day.id}`;
  $("editing-badge").hidden = false;
  renderRows();
  $("editor-card").scrollIntoView({ behavior: "smooth", block: "start" });
}

function currentSourceList() {
  if (state.activeTab === "global") return state.globalDays;
  if (state.activeTab === "session") return state.sessionDays;
  if (state.activeTab === "builtin") return state.builtinDays;
  return state.allDays;
}

function syncCategoryFilter() {
  const select = $("category-filter");
  const cats = Array.from(new Set(currentSourceList().map((d) => d.category || (d.scope_umo ? "自定义" : "内置")))).sort();
  const current = state.categoryFilter;
  select.innerHTML = '<option value="">全部分类</option>';
  for (const c of cats) {
    const opt = document.createElement("option");
    opt.value = c;
    opt.textContent = c;
    select.appendChild(opt);
  }
  select.value = cats.includes(current) ? current : "";
  if (select.value !== current) state.categoryFilter = "";
}

async function copyBuiltinId(id, name) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(id);
      toast($("toast"), `已复制「${name}」ID：${id}`, "ok");
      return;
    }
  } catch (e) {
    // fall through
  }
  toast($("toast"), `「${name}」ID：${id}（请手动选中复制）`, "ok");
}

function renderRows() {
  syncCategoryFilter();
  $("builtin-hint").hidden = state.activeTab !== "builtin";
  $("export-global").hidden = state.activeTab === "builtin";
  $("export-all").hidden = state.activeTab === "builtin";

  const q = state.search.trim().toLowerCase();
  const cf = state.categoryFilter;
  const list = currentSourceList().filter((d) => {
    if (cf && (d.category || (d.scope_umo ? "自定义" : "内置")) !== cf) return false;
    if (!q) return true;
    const hay = `${d.name} ${d.rule_text} ${d.description} ${d.scope_umo} ${d.tone} ${d.category || ""} ${d.id}`.toLowerCase();
    return hay.includes(q);
  });

  const tbody = $("rows");
  tbody.innerHTML = "";
  $("empty").hidden = list.length > 0;

  for (const day of list) {
    const tr = document.createElement("tr");
    if (!day.enabled) tr.classList.add("is-disabled");
    if (state.editingId && state.editingId === day.id) tr.classList.add("is-editing");

    const addTd = (text, cls = "") => {
      const td = document.createElement("td");
      td.textContent = text;
      if (cls) td.className = cls;
      tr.appendChild(td);
      return td;
    };

    const nameTd = document.createElement("td");
    const nameSpan = document.createElement("div");
    nameSpan.textContent = day.name;
    nameTd.appendChild(nameSpan);
    if (day.category && day.category !== "自定义") {
      const sub = document.createElement("div");
      sub.className = "name-sub";
      sub.textContent = day.category;
      nameTd.appendChild(sub);
    }
    if (day.builtin) {
      const subId = document.createElement("div");
      subId.className = "name-sub";
      subId.textContent = `id: ${day.id}`;
      nameTd.appendChild(subId);
    }
    tr.appendChild(nameTd);
    addTd(day.builtin ? "内置" : (day.scope_umo ? day.scope_umo : "全局"), "scope-cell");
    addTd(day.rule_text || "");

    const toneTd = document.createElement("td");
    const pill = document.createElement("span");
    pill.className = `pill pill-${day.tone || "neutral"}`;
    pill.textContent = day.tone_label || TONE_LABELS[day.tone] || day.tone;
    toneTd.appendChild(pill);
    tr.appendChild(toneTd);

    addTd(String(day.priority ?? 50));
    addTd(day.description || "", "desc-cell");
    addTd(day.enabled ? "启用" : (day.builtin ? "已停用(配置)" : "停用"));

    const actTd = document.createElement("td");
    actTd.className = "actions";

    const toggleBtn = document.createElement("button");
    toggleBtn.type = "button";
    toggleBtn.textContent = day.enabled ? "停用" : "启用";
    toggleBtn.onclick = async () => {
      try {
        const res = await apiPost("webui/update", {
          id: day.id,
          enabled: !day.enabled,
        });
        render(res);
        toast($("toast"), `${day.name} 已${day.enabled ? "停用" : "启用"}`, "ok");
      } catch (err) {
        toast($("toast"), err.message || "切换状态失败", "error");
      }
    };

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.textContent = "编辑";
    editBtn.onclick = () => fillEdit(day);

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.textContent = "删除";
    delBtn.className = "danger";
    delBtn.onclick = async () => {
      const scopeDesc = day.scope_umo ? `（会话 ${day.scope_umo}）` : "（全局）";
      const ok = await openConfirm("确认删除日程", `确定要删除「${day.name}」${scopeDesc} 吗？删除后无法恢复。`);
      if (!ok) return;
      try {
        const res = await apiPost("webui/delete", { id: day.id });
        if (state.editingId === day.id) resetForm();
        render(res);
        toast($("toast"), `已删除「${day.name}」`, "ok");
      } catch (err) {
        toast($("toast"), err.message || "删除失败", "error");
      }
    };

    if (day.builtin) {
      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.textContent = "复制 ID";
      copyBtn.onclick = () => copyBuiltinId(day.id, day.name);
      actTd.appendChild(copyBtn);
    } else {
      actTd.append(toggleBtn, editBtn, delBtn);
    }
    tr.appendChild(actTd);
    tbody.appendChild(tr);
  }
}

function renderUpcoming(items) {
  const box = $("upcoming-list");
  box.innerHTML = "";
  if (!Array.isArray(items) || items.length === 0) {
    const empty = document.createElement("div");
    empty.className = "muted small";
    empty.textContent = "未来 14 天内没有匹配的特殊日程。";
    box.appendChild(empty);
    return;
  }
  for (const it of items) {
    const card = document.createElement("div");
    card.className = "upcoming-item";
    const when = it.days_from_now === 0 ? "今天" : it.days_from_now === 1 ? "明天" : `${it.days_from_now} 天后`;
    const top = document.createElement("div");
    top.style.display = "flex";
    top.style.justifyContent = "space-between";
    top.style.gap = "6px";
    const title = document.createElement("strong");
    title.textContent = it.name;
    const badge = document.createElement("span");
    badge.className = `pill pill-${it.tone || "neutral"}`;
    badge.textContent = TONE_LABELS[it.tone] || it.tone;
    top.append(title, badge);
    const meta = document.createElement("span");
    meta.className = "muted small";
    meta.textContent = `${it.date}（${when}）`;
    card.append(top, meta);
    box.appendChild(card);
  }
}

function render(data) {
  state.allDays = Array.isArray(data.all_days) ? data.all_days : Array.isArray(data.days) ? data.days : [];
  state.globalDays = Array.isArray(data.global_days) ? data.global_days : state.allDays.filter((d) => !d.scope_umo);
  state.sessionDays = Array.isArray(data.session_days) ? data.session_days : state.allDays.filter((d) => Boolean(d.scope_umo));
  state.builtinDays = Array.isArray(data.builtin_days) ? data.builtin_days : [];

  $("version").textContent = data.version || "-";
  $("builtin").textContent = `${data.builtin_count ?? "-"} 条`;
  $("today-tz").textContent = `${data.today || "-"} · ${data.timezone || "-"}`;
  $("holiday-years").textContent = Array.isArray(data.holiday_years) && data.holiday_years.length
    ? data.holiday_years.join(" / ")
    : "未加载";
  $("holiday-updated").textContent = data.holiday_cache_updated
    ? `缓存更新：${String(data.holiday_cache_updated).replace("T", " ").slice(0, 19)}`
    : "使用内置快照";

  $("today-preview").textContent = data.today_preview || "（今天没有匹配的内置或全局日程，不会向模型注入任何背景提示）";

  $("count-all").textContent = String(state.allDays.length);
  $("count-global").textContent = String(state.globalDays.length);
  $("count-session").textContent = String(state.sessionDays.length);
  $("count-builtin").textContent = String(state.builtinDays.length);

  renderRows();
  renderUpcoming(data.upcoming);
}

async function load() {
  try {
    render(await apiGet("webui/state"));
  } catch (err) {
    toast($("toast"), err.message || "加载失败", "error");
  }
}

async function downloadExport(includeSessions) {
  try {
    const r = await apiGet("webui/export", { include_sessions: includeSessions ? "true" : "false" });
    const blob = new Blob([JSON.stringify({ version: 1, days: r.days || [] }, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = includeSessions ? "special_days_all.json" : "special_days_global.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast($("toast"), includeSessions ? "已导出全部日程" : "已导出全局日程", "ok");
  } catch (err) {
    toast($("toast"), err.message || "导出失败", "error");
  }
}

if (!bridge) {
  document.body.innerHTML =
    '<main class="container"><p class="toast error">页面 Bridge 未加载，请从 AstrBot 插件管理页打开或刷新。</p></main>';
} else {
  const ctx = await bridge.ready();
  if (typeof bridge.onContext === "function") {
    bridge.onContext((nextCtx) => {
      if (nextCtx && typeof nextCtx.isDark === "boolean") {
        document.documentElement.setAttribute("data-theme", nextCtx.isDark ? "dark" : "light");
      }
    });
  }
  if (ctx && typeof ctx.isDark === "boolean") {
    document.documentElement.setAttribute("data-theme", ctx.isDark ? "dark" : "light");
  }

  $("confirm-cancel").onclick = () => closeConfirm(false);
  $("confirm-ok").onclick = () => closeConfirm(true);
  $("confirm-backdrop").onclick = (ev) => {
    if (ev.target === $("confirm-backdrop")) closeConfirm(false);
  };

  for (const btn of document.querySelectorAll(".tab")) {
    btn.onclick = () => {
      for (const b of document.querySelectorAll(".tab")) b.classList.remove("active");
      btn.classList.add("active");
      state.activeTab = btn.dataset.tab || "all";
      renderRows();
    };
  }

  $("search").oninput = (ev) => {
    state.search = ev.target.value || "";
    renderRows();
  };
  $("category-filter").onchange = (ev) => {
    state.categoryFilter = ev.target.value || "";
    renderRows();
  };

  $("save").onclick = async () => {
    const body = {
      name: $("name").value.trim(),
      date: $("date").value.trim(),
      tone: $("tone").value,
      priority: Number($("priority").value || 50),
      description: $("description").value.trim(),
      enabled: $("enabled").value === "true",
    };
    if (!body.name || !body.date) {
      return toast($("toast"), "名称和日期规则不能为空", "error");
    }
    const id = $("day-id").value;
    if (!id) {
      body.scope_umo = $("scope_umo").value.trim();
    }
    try {
      const result = id
        ? await apiPost("webui/update", { ...body, id })
        : await apiPost("webui/create", body);
      resetForm();
      render(result);
      toast($("toast"), id ? "已更新" : "已创建", "ok");
    } catch (err) {
      toast($("toast"), err.message || "保存失败", "error");
    }
  };

  $("reset").onclick = resetForm;
  $("refresh").onclick = load;

  $("refresh-holidays").onclick = async () => {
    const btn = $("refresh-holidays");
    btn.disabled = true;
    try {
      const res = await apiPost("webui/refresh-holidays", {});
      render(res);
      toast($("toast"), res.message || "节假日已刷新", "ok");
    } catch (err) {
      toast($("toast"), err.message || "节假日刷新失败", "error");
    } finally {
      btn.disabled = false;
    }
  };

  $("export-global").onclick = () => downloadExport(false);
  $("export-all").onclick = () => downloadExport(true);

  $("import").onclick = async () => {
    const text = $("import-data").value.trim();
    if (!text) return toast($("import-toast"), "请先粘贴 JSON", "error");
    try {
      const res = await apiPost("webui/import", {
        data: text,
        scope_umo: $("import-scope").value.trim(),
      });
      render(res);
      const errNote = res.errors && res.errors.length ? `；错误 ${res.errors.length} 条` : "";
      toast(
        $("import-toast"),
        `导入完成：新增 ${res.imported}，跳过 ${res.skipped}${errNote}`,
        "ok",
      );
    } catch (err) {
      toast($("import-toast"), err.message || "导入失败", "error");
    }
  };

  await load();
}
