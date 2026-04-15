// app.js — Cabinet Cutting Optimizer 前端逻辑

const API_BASE = "http://localhost:8000";

// ── 全局状态 ──────────────────────────────────────────────────────────────────
let currentPlan = null;   // PlanResult
let activeTab = "cutting";

// ── 订单行管理 ────────────────────────────────────────────────────────────────

function addOrderRow() {
  const tbody = document.getElementById("order-body");
  const row = document.createElement("tr");
  row.innerHTML = `
    <td><input type="text" placeholder="C003" /></td>
    <td><input type="number" value="30" min="1" /></td>
    <td><input type="number" value="36" min="1" /></td>
    <td><input type="number" value="1" min="1" /></td>
    <td><button class="btn-del" onclick="removeRow(this)">×</button></td>
  `;
  tbody.appendChild(row);
}

function removeRow(btn) {
  const tbody = document.getElementById("order-body");
  if (tbody.rows.length <= 1) return;
  btn.closest("tr").remove();
}

function readOrders() {
  const rows = document.querySelectorAll("#order-body tr");
  const orders = [];
  for (const row of rows) {
    const inputs = row.querySelectorAll("input");
    const order_id = inputs[0].value.trim();
    const cabinet_width = parseFloat(inputs[1].value);
    const cabinet_height = parseFloat(inputs[2].value);
    const quantity = parseInt(inputs[3].value, 10);
    if (!order_id || isNaN(cabinet_width) || isNaN(cabinet_height) || isNaN(quantity)) {
      showError("请检查订单数据，确保所有字段填写正确");
      return null;
    }
    orders.push({ order_id, cabinet_width, cabinet_height, quantity });
  }
  return orders;
}

// ── API 调用 ──────────────────────────────────────────────────────────────────

async function runOptimize() {
  const orders = readOrders();
  if (!orders) return;

  hideError();
  setBtnLoading("optimize-btn", true, "计算中...");

  try {
    const res = await fetch(`${API_BASE}/optimize`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ orders }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `HTTP ${res.status}`);
    }
    currentPlan = await res.json();
    renderAll();
    document.getElementById("report-btn").style.display = "block";
  } catch (err) {
    showError(`请求失败：${err.message}`);
  } finally {
    setBtnLoading("optimize-btn", false, "开始计算");
  }
}

async function runReport() {
  const orders = readOrders();
  if (!orders) return;

  setBtnLoading("report-btn", true, "生成中...");

  try {
    const res = await fetch(`${API_BASE}/report`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ orders }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    document.getElementById("report-content").textContent = data.report;
    document.getElementById("report-section").classList.remove("hidden");
  } catch (err) {
    showError(`报告生成失败：${err.message}`);
  } finally {
    setBtnLoading("report-btn", false, "生成 AI 报告");
  }
}

// ── Tab 切换 ──────────────────────────────────────────────────────────────────

function switchTab(tab) {
  activeTab = tab;
  const ALL_TABS = ["cutting", "batches", "mapping", "layout"];
  document.querySelectorAll(".tab").forEach((el, i) => {
    el.classList.toggle("active", ALL_TABS[i] === tab);
  });
  ALL_TABS.forEach(t => {
    document.getElementById("tab-" + t).classList.toggle("hidden", t !== tab);
  });
  renderActiveTab();
}

// ── 渲染入口 ──────────────────────────────────────────────────────────────────

function renderAll() {
  document.getElementById("empty-state").classList.add("hidden");
  document.getElementById("result-panel").classList.remove("hidden");
  renderStatCards();
  renderActiveTab();
}

function renderActiveTab() {
  if (!currentPlan) return;
  if (activeTab === "cutting") renderCuttingPlan(currentPlan);
  if (activeTab === "batches") renderBatches(currentPlan);
  if (activeTab === "mapping") renderMapping(currentPlan);
  if (activeTab === "layout") renderLayout(currentPlan);
}

// ── 统计卡片 ──────────────────────────────────────────────────────────────────

function renderStatCards() {
  const stackCount = currentPlan.batches.filter(b => b.sheet_ids.length > 1).length;
  document.getElementById("stat-sheets").textContent = currentPlan.total_sheets;
  document.getElementById("stat-util").textContent = (currentPlan.utilization * 100).toFixed(1);
  document.getElementById("stat-batches").textContent = currentPlan.total_batches;
  document.getElementById("stat-stack").textContent = stackCount;
}

// ── Tab 1：切割计划 ───────────────────────────────────────────────────────────

function renderCuttingPlan(plan) {
  const container = document.getElementById("tab-cutting");
  if (!plan.sheets.length) { container.innerHTML = "<p>无数据</p>"; return; }

  const grid = document.createElement("div");
  grid.className = "sheets-grid";

  for (const sheet of plan.sheets) {
    const card = document.createElement("div");
    card.className = "sheet-card";

    const wastePercent = (sheet.waste_area / (48 * 96) * 100).toFixed(1);
    card.innerHTML = `
      <div class="sheet-header">
        <span class="sheet-title">板材 #${sheet.sheet_id}</span>
        <span class="util-badge">利用率 ${(sheet.utilization * 100).toFixed(1)}%</span>
      </div>
      <div class="strip-list">
        ${sheet.strips.map(strip => `
          <div class="strip-row">
            <span class="strip-width-tag">${strip.strip_width}"</span>
            <div class="parts-list">
              ${strip.parts.map(p => {
                const dw = p.rotated ? p.height : p.width;
                const dh = p.rotated ? p.width  : p.height;
                return `<span class="part-chip ${p.part_type}" title="${p.part_id}&#10;${dw}"×${dh}"${p.rotated ? ' (已旋转)' : ''}">
                  ${p.part_type} ${dw}"×${dh}"
                </span>`;
              }).join("")}
            </div>
          </div>
        `).join("")}
        <div style="font-size:11px;color:var(--text-muted);margin-top:4px;">余料 ${sheet.waste_area.toFixed(1)} sq" (${wastePercent}%)</div>
      </div>
    `;
    grid.appendChild(card);
  }

  container.innerHTML = "";
  container.appendChild(grid);
}

// ── Tab 2：效率批次 ───────────────────────────────────────────────────────────

function renderBatches(plan) {
  const container = document.getElementById("tab-batches");
  if (!plan.batches.length) { container.innerHTML = "<p>无数据</p>"; return; }

  const stackable = plan.batches.filter(b => b.sheet_ids.length > 1);
  const single    = plan.batches.filter(b => b.sheet_ids.length <= 1);

  let html = `<div class="batch-list">`;

  if (stackable.length) {
    html += `<div style="font-size:12px;color:var(--success);font-weight:600;margin-bottom:4px;">可叠切批次 (${stackable.length})</div>`;
    for (const b of stackable) {
      const [w, h] = b.dimensions;
      html += `
        <div class="batch-row stackable">
          <span class="batch-id">批次 ${b.batch_id}</span>
          <span class="batch-dims">${w}" × ${h}"</span>
          <span class="stack-badge">叠 ${b.stack_count} 张</span>
          <span class="batch-sheets">板 ${b.sheet_ids.map(s => "#" + s).join(", ")}</span>
        </div>`;
    }
  }

  if (single.length) {
    html += `<div style="font-size:12px;color:var(--text-muted);font-weight:600;margin:12px 0 4px;">单张切割 (${single.length})</div>`;
    for (const b of single) {
      const [w, h] = b.dimensions;
      html += `
        <div class="batch-row">
          <span class="batch-id">批次 ${b.batch_id}</span>
          <span class="batch-dims">${w}" × ${h}"</span>
          <span class="stack-badge single">1 张</span>
          <span class="batch-sheets">板 #${b.sheet_ids[0]}</span>
        </div>`;
    }
  }

  html += `</div>`;
  container.innerHTML = html;
}

// ── Tab 3：订单映射 ───────────────────────────────────────────────────────────

function renderMapping(plan) {
  const container = document.getElementById("tab-mapping");

  const orderIds = Array.from(document.querySelectorAll("#order-body tr"))
    .map(row => row.querySelectorAll("input")[0].value.trim())
    .filter(Boolean);

  const mapping = {};

  for (const sheet of plan.sheets) {
    for (const strip of sheet.strips) {
      for (const part of strip.parts) {
        const order_id = orderIds.find(id => part.part_id.startsWith(id + "-")) || part.part_id.split("-")[0];
        const cabinet  = part.part_id.slice(0, order_id.length + 2);
        if (!mapping[order_id]) mapping[order_id] = [];
        mapping[order_id].push({
          cabinet,
          type: part.part_type,
          sheet_id: sheet.sheet_id,
          dims: `${part.width}" × ${part.height}"`,
        });
      }
    }
  }

  const TYPE_LABELS = { side: "侧板", top: "顶板", bottom: "底板", back: "背板" };

  let html = `<table class="mapping-table"><thead><tr>
    <th>订单</th><th>柜体</th><th>零件类型</th><th>尺寸</th><th>板材</th>
  </tr></thead><tbody>`;

  for (const [order_id, parts] of Object.entries(mapping)) {
    parts.sort((a, b) => a.cabinet.localeCompare(b.cabinet) || a.type.localeCompare(b.type));
    parts.forEach((p, i) => {
      html += `<tr>
        <td>${i === 0 ? `<strong>${order_id}</strong>` : ""}</td>
        <td>${p.cabinet}</td>
        <td><span class="part-chip ${p.type}">${TYPE_LABELS[p.type] || p.type}</span></td>
        <td>${p.dims}</td>
        <td>板 #${p.sheet_id}</td>
      </tr>`;
    });
  }

  html += `</tbody></table>`;
  container.innerHTML = html;
}

// ── 工具函数 ──────────────────────────────────────────────────────────────────

function setBtnLoading(id, loading, text) {
  const btn = document.getElementById(id);
  btn.disabled = loading;
  btn.textContent = text;
}

function showError(msg) {
  const el = document.getElementById("error-msg");
  el.textContent = msg;
  el.classList.remove("hidden");
}

function hideError() {
  document.getElementById("error-msg").classList.add("hidden");
}

// ── CSV 导入 ──────────────────────────────────────────────────────────────────

function triggerCSVImport() {
  document.getElementById("csv-file-input").value = "";
  document.getElementById("csv-file-input").click();
}

function handleCSVFile(event) {
  const file = event.target.files[0];
  if (!file) return;

  const reader = new FileReader();
  reader.onload = (e) => {
    const lines = e.target.result.trim().split(/\r?\n/);
    if (lines.length < 2) { showError("CSV 文件为空或缺少数据行"); return; }

    const headers = lines[0].split(",").map(h => h.trim().toLowerCase());
    const idx = {
      order_id:       headers.indexOf("order_id"),
      cabinet_width:  headers.indexOf("cabinet_width"),
      cabinet_height: headers.indexOf("cabinet_height"),
      quantity:       headers.indexOf("quantity"),
    };
    if (Object.values(idx).some(i => i === -1)) {
      showError("CSV 表头缺少必要字段：order_id, cabinet_width, cabinet_height, quantity");
      return;
    }

    const rows = [];
    for (let i = 1; i < lines.length; i++) {
      const cols = lines[i].split(",").map(c => c.trim());
      if (cols.length < 4 || cols.every(c => c === "")) continue;
      rows.push({
        order_id:       cols[idx.order_id],
        cabinet_width:  parseFloat(cols[idx.cabinet_width]),
        cabinet_height: parseFloat(cols[idx.cabinet_height]),
        quantity:       parseInt(cols[idx.quantity], 10),
      });
    }

    if (rows.length === 0) { showError("CSV 中没有有效数据行"); return; }

    const tbody = document.getElementById("order-body");
    tbody.innerHTML = "";
    for (const row of rows) {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><input type="text" value="${row.order_id}" /></td>
        <td><input type="number" value="${row.cabinet_width}" min="1" /></td>
        <td><input type="number" value="${row.cabinet_height}" min="1" /></td>
        <td><input type="number" value="${row.quantity}" min="1" /></td>
        <td><button class="btn-del" onclick="removeRow(this)">×</button></td>
      `;
      tbody.appendChild(tr);
    }
    hideError();
  };
  reader.readAsText(file, "utf-8");
}

// ── CSV 导出 ──────────────────────────────────────────────────────────────────

function downloadCSV(filename, content) {
  const blob = new Blob(["\uFEFF" + content], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function exportCuttingList() {
  if (!currentPlan) return;
  const orderIds = Array.from(document.querySelectorAll("#order-body tr"))
    .map(r => r.querySelectorAll("input")[0].value.trim());

  const rows = [["sheet_id", "strip_width", "part_id", "order_id", "cabinet", "part_type", "width", "height", "x", "y", "rotated"]];
  for (const sheet of currentPlan.sheets) {
    for (const strip of sheet.strips) {
      for (const p of strip.parts) {
        const order_id = orderIds.find(id => p.part_id.startsWith(id + "-")) || p.part_id.split("-")[0];
        const cabinet  = p.part_id.slice(0, order_id.length + 2);
        rows.push([sheet.sheet_id, strip.strip_width, p.part_id, order_id, cabinet, p.part_type, p.width, p.height, p.x, p.y, p.rotated]);
      }
    }
  }
  downloadCSV("cutting_list.csv", rows.map(r => r.join(",")).join("\n"));
}

// ── 布局图 ────────────────────────────────────────────────────────────────────

function renderLayout(plan) {
  const container = document.getElementById("tab-layout");
  if (!plan.sheets.length) { container.innerHTML = "<p>无数据</p>"; return; }

  // 哪些 part_id 属于可叠切批次（跨多张板）
  const stackableIds = new Set();
  for (const batch of plan.batches) {
    if (batch.sheet_ids.length > 1) {
      for (const pid of batch.parts) stackableIds.add(pid);
    }
  }

  const SCALE = 4.5;   // px per inch：48" → 216px, 96" → 432px
  const SW = 48 * SCALE;
  const SH = 96 * SCALE;
  const NS = "http://www.w3.org/2000/svg";

  const TYPE_COLOR = {
    side:   { fill: "#ECFDF5", stroke: "#34D399" },
    top:    { fill: "#EFF6FF", stroke: "#60A5FA" },
    bottom: { fill: "#F5F3FF", stroke: "#A78BFA" },
    back:   { fill: "#FFF7ED", stroke: "#FBBF24" },
  };

  const wrap = document.createElement("div");

  // 图例
  const legend = document.createElement("div");
  legend.className = "layout-legend";
  const TYPE_LABELS = { side: "侧板", top: "顶板", bottom: "底板", back: "背板" };
  for (const [type, c] of Object.entries(TYPE_COLOR)) {
    legend.innerHTML += `<span class="legend-item">
      <span class="legend-swatch" style="background:${c.fill};border-color:${c.stroke}"></span>
      ${TYPE_LABELS[type]}
    </span>`;
  }
  legend.innerHTML += `<span class="legend-item">
    <span class="legend-swatch stackable-swatch"></span>可叠切
  </span>`;
  wrap.appendChild(legend);

  // 板材网格
  const grid = document.createElement("div");
  grid.className = "layout-grid";

  for (const sheet of plan.sheets) {
    const sheetWrap = document.createElement("div");
    sheetWrap.className = "layout-sheet-wrap";

    const sheetLabel = document.createElement("div");
    sheetLabel.className = "layout-sheet-label";
    sheetLabel.textContent = `板材 #${sheet.sheet_id}  ·  利用率 ${(sheet.utilization * 100).toFixed(1)}%`;

    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("width", SW);
    svg.setAttribute("height", SH);
    svg.setAttribute("viewBox", `0 0 ${SW} ${SH}`);
    svg.className = "layout-svg";

    // 板材背景
    const bg = document.createElementNS(NS, "rect");
    bg.setAttribute("width", SW); bg.setAttribute("height", SH);
    bg.setAttribute("fill", "#F9FAFB");
    svg.appendChild(bg);

    for (const strip of sheet.strips) {
      for (const p of strip.parts) {
        const dw = p.rotated ? p.height : p.width;
        const dh = p.rotated ? p.width  : p.height;
        const rx = p.x * SCALE;
        const ry = p.y * SCALE;
        const rw = dw * SCALE;
        const rh = dh * SCALE;

        const c = TYPE_COLOR[p.part_type] || { fill: "#F3F4F6", stroke: "#9CA3AF" };
        const isStack = stackableIds.has(p.part_id);

        const rect = document.createElementNS(NS, "rect");
        rect.setAttribute("x", rx + 0.5);
        rect.setAttribute("y", ry + 0.5);
        rect.setAttribute("width", Math.max(rw - 1, 1));
        rect.setAttribute("height", Math.max(rh - 1, 1));
        rect.setAttribute("fill", c.fill);
        rect.setAttribute("stroke", isStack ? "#10B981" : c.stroke);
        rect.setAttribute("stroke-width", isStack ? "2" : "1");
        rect.setAttribute("rx", "2");

        const title = document.createElementNS(NS, "title");
        const orderPart = p.part_id.split("-").slice(0, -1).join("-");
        title.textContent = `${p.part_id}\n${dw}" × ${dh}"${p.rotated ? " (旋转)" : ""}${isStack ? "\n★ 可叠切" : ""}`;
        rect.appendChild(title);
        svg.appendChild(rect);

        // 文字标签（空间足够时）
        if (rw > 28 && rh > 14) {
          const text = document.createElementNS(NS, "text");
          text.setAttribute("x", rx + rw / 2);
          text.setAttribute("y", ry + rh / 2 + 3);
          text.setAttribute("text-anchor", "middle");
          text.setAttribute("font-size", "7");
          text.setAttribute("fill", "#374151");
          text.setAttribute("pointer-events", "none");
          text.textContent = orderPart;
          svg.appendChild(text);
        }
      }
    }

    // 板材边框
    const border = document.createElementNS(NS, "rect");
    border.setAttribute("width", SW - 1); border.setAttribute("height", SH - 1);
    border.setAttribute("x", "0.5"); border.setAttribute("y", "0.5");
    border.setAttribute("fill", "none");
    border.setAttribute("stroke", "#D1D5DB");
    border.setAttribute("stroke-width", "1");
    svg.appendChild(border);

    sheetWrap.appendChild(sheetLabel);
    sheetWrap.appendChild(svg);
    grid.appendChild(sheetWrap);
  }

  wrap.appendChild(grid);
  container.innerHTML = "";
  container.appendChild(wrap);
}

function exportOrderMapping() {
  if (!currentPlan) return;
  const orderIds = Array.from(document.querySelectorAll("#order-body tr"))
    .map(r => r.querySelectorAll("input")[0].value.trim());

  const partBatchMap = {};
  for (const batch of currentPlan.batches) {
    for (const part_id of batch.parts) {
      partBatchMap[part_id] = batch.batch_id;
    }
  }

  const rows = [["order_id", "cabinet", "part_type", "width", "height", "sheet_id", "batch_id"]];
  for (const sheet of currentPlan.sheets) {
    for (const strip of sheet.strips) {
      for (const p of strip.parts) {
        const order_id = orderIds.find(id => p.part_id.startsWith(id + "-")) || p.part_id.split("-")[0];
        const cabinet  = p.part_id.slice(0, order_id.length + 2);
        rows.push([order_id, cabinet, p.part_type, p.width, p.height, sheet.sheet_id, partBatchMap[p.part_id] ?? ""]);
      }
    }
  }
  downloadCSV("order_mapping.csv", rows.map(r => r.join(",")).join("\n"));
}
