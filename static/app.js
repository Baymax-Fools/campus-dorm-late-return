let currentUser = null;

const ROLE_LABELS = {
  student: "在校学生",
  dorm_admin: "宿舍管理员",
  counselor: "学院辅导员",
};

const STATUS_LABELS = {
  recorded: "已登记违纪",
  pending: "报备待审批",
  approved: "报备已批准",
  rejected: "报备已驳回",
  appealed: "申诉复核中",
  revoked: "申诉已撤销",
};

const SEVERITY_LABELS = {
  mild: "轻度晚归",
  severe: "严重晚归",
  unreturned: "彻夜未归",
};

function todayStr() {
  return new Date().toISOString().slice(0, 10);
}

function showToast(msg, type = "ok") {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.className = `toast ${type}`;
  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => el.classList.add("hidden"), 3200);
}

async function api(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const body = await res.json();
  if (!res.ok || body.code !== 0) {
    throw new Error(body.message || "请求失败");
  }
  return body;
}

async function loadDormOptionsForRegister() {
  try {
    const res = await api("/api/dorms");
    const sel = document.getElementById("reg-dorm-select");
    sel.innerHTML = res.data.map((d) =>
      `<option value="${d.id}">${d.building} ${d.room_no}（已住 ${d.occupied}/${d.capacity}）</option>`
    ).join("");
  } catch { /* ignore */ }
}

function renderUserPanel() {
  const panel = document.getElementById("user-panel");
  if (!currentUser) {
    panel.innerHTML = `<span>未登录</span>`;
    return;
  }
  const dormInfo = currentUser.building ? ` · ${currentUser.building} ${currentUser.room_no}` : "";
  panel.innerHTML = `
    <span>${currentUser.full_name}（${ROLE_LABELS[currentUser.role]}${dormInfo}）</span>
    <button class="btn btn-ghost sm" onclick="logout()">退出登录</button>
  `;
}

async function syncViewByAuth() {
  renderUserPanel();
  const authView = document.getElementById("auth-view");
  const appView = document.getElementById("app-view");
  if (!currentUser) {
    authView.classList.remove("hidden");
    appView.classList.add("hidden");
    loadDormOptionsForRegister();
    return;
  }

  authView.classList.add("hidden");
  appView.classList.remove("hidden");
  const isManager = currentUser.role === "dorm_admin" || currentUser.role === "counselor";
  document.querySelectorAll(".manager-only").forEach((el) => el.classList.toggle("hidden", !isManager));
  document.querySelectorAll(".student-only").forEach((el) => el.classList.toggle("hidden", isManager));

  document.getElementById("pre-date").value = todayStr();
  document.getElementById("reg-late-date").value = todayStr();

  // 切回默认面板
  document.querySelector('.nav-btn[data-panel="records"]').click();

  await loadBuildings();
  await loadRecords();
  await loadStats();
  if (isManager) {
    await loadStudents();
  } else {
    await loadMyWarning();
  }
}

async function loadMyWarning() {
  const banner = document.getElementById("student-warning-banner");
  try {
    const res = await api("/api/records/my-warning");
    const w = res.data;
    if (w.warning_level === "red") {
      banner.className = "warning-banner red";
      banner.textContent = `🚨 红色晚归预警：您本月（${w.year_month}）违纪晚归已达 ${w.violation_count} 次（预警阈值 ${w.threshold} 次），请按时归寝并及时联系辅导员！`;
    } else if (w.warning_level === "yellow") {
      banner.className = "warning-banner yellow";
      banner.textContent = `⚠️ 黄色晚归提醒：您本月（${w.year_month}）已有 ${w.violation_count} 次违纪晚归，再违纪 1 次将触发红色预警。`;
    } else {
      banner.className = "warning-banner hidden";
    }
  } catch {
    banner.className = "warning-banner hidden";
  }
}

async function checkAuth() {
  try {
    const res = await api("/api/auth/me");
    currentUser = res.data;
  } catch {
    currentUser = null;
  }
  syncViewByAuth();
}

async function quickLogin(username, password) {
  try {
    const res = await api("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    currentUser = res.data;
    showToast(`登录成功，欢迎 ${currentUser.full_name}！`);
    syncViewByAuth();
  } catch (err) {
    showToast(err.message, "err");
  }
}

async function logout() {
  await api("/api/auth/logout", { method: "POST" });
  currentUser = null;
  document.getElementById("student-warning-banner").className = "warning-banner hidden";
  showToast("已安全退出");
  syncViewByAuth();
}

async function loadBuildings() {
  const res = await api("/api/dorms/buildings");
  const sel = document.getElementById("filter-building");
  const prev = sel.value;
  sel.innerHTML = `<option value="">全部楼栋</option>` +
    res.data.map((b) => `<option value="${b}">${b}</option>`).join("");
  sel.value = prev;
}

async function loadRecords() {
  const building = document.getElementById("filter-building").value;
  const status = document.getElementById("filter-status").value;
  const qs = new URLSearchParams();
  if (building) qs.set("building", building);
  if (status) qs.set("status", status);
  const res = await api(`/api/records?${qs}`);
  const tbody = document.getElementById("records-tbody");
  const isManager = currentUser && (currentUser.role === "dorm_admin" || currentUser.role === "counselor");

  tbody.innerHTML = res.data.map((r) => {
    let actions = `<span class="sub">—</span>`;
    if (isManager && (r.status === "pending" || r.status === "appealed")) {
      actions = `
        <button class="btn btn-success sm" onclick="reviewRecord(${r.id}, 'approve')">批准</button>
        <button class="btn btn-danger sm" onclick="reviewRecord(${r.id}, 'reject')">驳回</button>
      `;
    } else if (!isManager && r.status === "recorded") {
      actions = `<button class="btn btn-ghost sm" onclick="appealRecord(${r.id})">发起申诉</button>`;
    }

    const typeText = r.record_type === "pre_report" ? "提前报备" : (r.record_type === "unreturned" ? "彻夜未归" : "门禁晚归");
    return `
      <tr>
        <td>#${r.id}</td>
        <td><strong>${r.student_name}</strong><div class="sub">${r.student_username} · ${r.building} ${r.room_no}</div></td>
        <td>${r.record_date}<div class="sub">归寝：${r.return_time}</div></td>
        <td><strong>${r.late_minutes} 分钟</strong><div class="sub">${SEVERITY_LABELS[r.severity] || r.severity}</div></td>
        <td><strong>${typeText}</strong><div class="sub">${r.reason}</div></td>
        <td>
          <span class="badge badge-${r.status}">${STATUS_LABELS[r.status] || r.status}</span>
          ${r.review_comment ? `<div class="sub">${r.review_comment}</div>` : ""}
        </td>
        <td>${actions}</td>
      </tr>
    `;
  }).join("") || `<tr><td colspan="7" class="sub">暂无晚归或报备记录</td></tr>`;
}

async function reviewRecord(recordId, decision) {
  const comment = decision === "approve" ? "经核实情况属实，予以批准" : "理由不充分，驳回申请";
  try {
    await api(`/api/records/${recordId}/review`, {
      method: "POST",
      body: JSON.stringify({ decision, comment }),
    });
    showToast(decision === "approve" ? "已批准该条申请" : "已驳回该条申请");
    loadRecords();
    loadStats();
  } catch (err) {
    showToast(err.message, "err");
  }
}

async function appealRecord(recordId) {
  const reason = prompt("请输入异常晚归申诉理由（至少 4 个字）：", "校园卡刷卡延迟导致门禁时间误差，申请核查监控");
  if (!reason) return;
  try {
    await api(`/api/records/${recordId}/appeal`, {
      method: "POST",
      body: JSON.stringify({ appeal_reason: reason }),
    });
    showToast("申诉已提交，请等待宿管或辅导员审核");
    loadRecords();
    loadStats();
  } catch (err) {
    showToast(err.message, "err");
  }
}

async function loadStats() {
  const [summary, buildings, warnings] = await Promise.all([
    api("/api/stats/summary"),
    api("/api/stats/buildings"),
    api("/api/stats/warnings?limit=10"),
  ]);
  const s = summary.data;
  document.getElementById("kpi-grid").innerHTML = `
    <div class="kpi-card"><div class="kpi-label">本月晚归/报备总数</div><div class="kpi-value">${s.month_records} 条</div></div>
    <div class="kpi-card"><div class="kpi-label">本月有效违纪晚归</div><div class="kpi-value">${s.month_violations} 次</div></div>
    <div class="kpi-card"><div class="kpi-label">待审批报备 / 申诉</div><div class="kpi-value">${s.pending_reviews} 条</div></div>
    <div class="kpi-card"><div class="kpi-label">本月红色预警人数</div><div class="kpi-value danger">${s.warning_students} 人</div></div>
  `;

  const maxCnt = Math.max(...buildings.data.map((b) => b.total_count), 1);
  document.getElementById("building-bars").innerHTML = buildings.data.map((b) => `
    <div class="bar-row">
      <div class="bar-head"><span>${b.building}</span><span>违纪 ${b.violation_count} 次 / 共 ${b.total_count} 条（严重 ${b.severe_count}）</span></div>
      <div class="bar-track"><div class="bar-fill" style="width:${Math.round((b.total_count / maxCnt) * 100)}%"></div></div>
    </div>
  `).join("");

  const levelMap = { red: "红色预警", yellow: "黄色提醒", normal: "正常" };
  document.getElementById("warnings-tbody").innerHTML = warnings.data.map((w) => `
    <tr>
      <td><strong>${w.full_name}</strong><div class="sub">${w.username}</div></td>
      <td>${w.building} ${w.room_no}</td>
      <td><strong>${w.violation_count} 次</strong></td>
      <td>${w.total_late_minutes} 分钟</td>
      <td><span class="badge badge-${w.warning_level}">${levelMap[w.warning_level]}</span></td>
    </tr>
  `).join("");
}

async function loadStudents() {
  const res = await api("/api/students");
  document.getElementById("students-tbody").innerHTML = res.data.map((s) => `
    <tr>
      <td>${s.username}</td>
      <td><strong>${s.full_name}</strong></td>
      <td>${s.building} ${s.room_no}</td>
      <td>${s.college}</td>
      <td>${s.status === "active" ? "正常" : "冻结"}</td>
    </tr>
  `).join("");
}

// 表单与选项卡绑定
document.querySelectorAll("[data-auth-tab]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-auth-tab]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const target = btn.dataset.authTab;
    document.getElementById("login-form").classList.toggle("hidden", target !== "login");
    document.getElementById("register-form").classList.toggle("hidden", target !== "register");
  });
});

document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  await quickLogin(fd.get("username"), fd.get("password"));
});

document.getElementById("register-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const payload = Object.fromEntries(fd.entries());
  payload.dorm_id = Number(payload.dorm_id);
  try {
    await api("/api/auth/register", { method: "POST", body: JSON.stringify(payload) });
    showToast("注册成功！请使用学号登录系统");
    document.querySelector('[data-auth-tab="login"]').click();
    e.target.reset();
  } catch (err) {
    showToast(err.message, "err");
  }
});

document.getElementById("prereport-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  try {
    await api("/api/records/pre-report", {
      method: "POST",
      body: JSON.stringify(Object.fromEntries(fd.entries())),
    });
    showToast("提前报备已提交，请等待宿管/辅导员审批！");
    e.target.reset();
    document.getElementById("pre-date").value = todayStr();
    loadRecords();
    loadStats();
  } catch (err) {
    showToast(err.message, "err");
  }
});

document.getElementById("register-late-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const payload = Object.fromEntries(fd.entries());
  payload.is_unreturned = document.getElementById("chk-unreturned").checked;
  try {
    const res = await api("/api/records/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    const warn = res.data.warning;
    const extra = warn.is_warning ? `（已触发红色预警：本月累计 ${warn.violation_count} 次！）` : "";
    showToast(`晚归登记成功${extra}`);
    loadRecords();
    loadStats();
  } catch (err) {
    showToast(err.message, "err");
  }
});

document.getElementById("add-dorm-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const payload = Object.fromEntries(fd.entries());
  payload.capacity = Number(payload.capacity);
  try {
    await api("/api/dorms", { method: "POST", body: JSON.stringify(payload) });
    showToast("宿舍房间档案已创建");
    e.target.reset();
    loadBuildings();
    loadStats();
  } catch (err) {
    showToast(err.message, "err");
  }
});

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    document.querySelectorAll(".panel").forEach((p) => p.classList.add("hidden"));
    document.getElementById(`panel-${btn.dataset.panel}`).classList.remove("hidden");
  });
});

checkAuth();
