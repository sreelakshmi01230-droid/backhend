const authView = document.getElementById("auth-view");
const profileView = document.getElementById("profile-view");
const statusBanner = document.getElementById("status-banner");

const tabLogin = document.getElementById("tab-login");
const tabRegister = document.getElementById("tab-register");
const loginForm = document.getElementById("login-form");
const registerForm = document.getElementById("register-form");
const logoutBtn = document.getElementById("logout-btn");

const profileUsername = document.getElementById("profile-username");
const profileEmail = document.getElementById("profile-email");
const profileCreated = document.getElementById("profile-created");

const recoveryForm = document.getElementById("recovery-form");
const testNotifyForm = document.getElementById("test-notify-form");
const clearTestBtn = document.getElementById("clear-test-btn");
const pipelineResults = document.getElementById("pipeline-results");
const agentTrace = document.getElementById("agent-trace");
const problemOutput = document.getElementById("problem-output");
const recoveryList = document.getElementById("recovery-list");
const alternativesList = document.getElementById("alternatives-list");
const notificationsList = document.getElementById("notifications-list");

function showBanner(message, type) {
  statusBanner.textContent = message;
  statusBanner.className = `banner ${type}`;
}

function clearBanner() {
  statusBanner.textContent = "";
  statusBanner.className = "banner hidden";
}

function setMode(mode) {
  clearBanner();
  const isLogin = mode === "login";
  tabLogin.classList.toggle("active", isLogin);
  tabRegister.classList.toggle("active", !isLogin);
  tabLogin.setAttribute("aria-selected", String(isLogin));
  tabRegister.setAttribute("aria-selected", String(!isLogin));
  loginForm.classList.toggle("hidden", !isLogin);
  registerForm.classList.toggle("hidden", isLogin);
}

function showProfile(user) {
  profileUsername.textContent = user.username;
  profileEmail.textContent = user.email;
  profileCreated.textContent = user.created_at;
  authView.classList.add("hidden");
  profileView.classList.remove("hidden");
  loadNotifications();
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = String(text ?? "");
  return div.innerHTML;
}

function renderPipelineResults(data) {
  pipelineResults.classList.remove("hidden");

  agentTrace.innerHTML = (data.agent_logs || [])
    .map(
      (log) => `
        <div class="agent-card">
          <strong>${escapeHtml(log.agent_name)} (${escapeHtml(log.status)})</strong>
          <p>${escapeHtml(log.summary)}</p>
        </div>
      `
    )
    .join("");

  const p = data.problem_analysis || {};
  const impact = data.impact_assessment || {};
  problemOutput.innerHTML = `
    <p><strong>Problem:</strong> ${escapeHtml(p.problem_statement)}</p>
    <p><strong>Category:</strong> ${escapeHtml(p.category)} | <strong>Severity:</strong> ${escapeHtml(p.severity)}</p>
    <p><strong>Connection Risk:</strong> ${escapeHtml(impact.connection_risk)} (est. ${escapeHtml(impact.estimated_missed_connections)} missed)</p>
    <p><strong>Care Tier:</strong> ${escapeHtml(impact.care_tier)}</p>
  `;

  recoveryList.innerHTML = (data.recovery_suggestions || [])
    .map(
      (item) =>
        `<li><strong>P${escapeHtml(item.priority)} (${escapeHtml(item.owner)}):</strong> ${escapeHtml(item.action)} (~${escapeHtml(item.eta_minutes)}m)</li>`
    )
    .join("");

  alternativesList.innerHTML = (data.alternative_solutions || [])
    .map(
      (alt) =>
        `<li><strong>${escapeHtml(alt.title)}:</strong> ${escapeHtml(alt.description)} <em>(${escapeHtml(alt.eligibility)})</em></li>`
    )
    .join("");
}

function renderNotifications(items) {
  if (!items || items.length === 0) {
    notificationsList.innerHTML =
      '<p class="empty-state">No notifications yet. Run the recovery pipeline or send a test notification.</p>';
    return;
  }

  notificationsList.innerHTML = items
    .map((n) => {
      const badgeClass = n.test_mode ? "badge-test" : "badge-live";
      const badgeLabel = n.test_mode ? "Test Mode" : "Live";
      return `
        <article class="notification-item">
          <div class="notification-meta">
            <span><strong>${escapeHtml(n.channel)}</strong> · ${escapeHtml(n.audience)}</span>
            <span class="badge ${badgeClass}">${badgeLabel} · ${escapeHtml(n.status)}</span>
          </div>
          <div><strong>${escapeHtml(n.subject)}</strong></div>
          <p>${escapeHtml(n.body)}</p>
        </article>
      `;
    })
    .join("");
}

async function loadNotifications() {
  try {
    const data = await apiRequest("/api/notifications", { method: "GET" });
    renderNotifications(data.notifications);
  } catch {
    // Ignore when unauthenticated
  }
}

function showAuth() {
  profileView.classList.add("hidden");
  authView.classList.remove("hidden");
}

async function apiRequest(url, options = {}) {
  const response = await fetch(url, {
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || `Request failed (${response.status})`);
  }
  return data;
}

tabLogin.addEventListener("click", () => setMode("login"));
tabRegister.addEventListener("click", () => setMode("register"));

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearBanner();

  const identifier = document.getElementById("login-identifier").value.trim();
  const password = document.getElementById("login-password").value;

  try {
    const data = await apiRequest("/api/login", {
      method: "POST",
      body: JSON.stringify({ identifier, password }),
    });
    loginForm.reset();
    showBanner(data.message, "success");
    showProfile(data.user);
  } catch (err) {
    showBanner(err.message, "error");
  }
});

registerForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearBanner();

  const username = document.getElementById("register-username").value.trim();
  const email = document.getElementById("register-email").value.trim();
  const password = document.getElementById("register-password").value;

  try {
    const data = await apiRequest("/api/register", {
      method: "POST",
      body: JSON.stringify({ username, email, password }),
    });
    registerForm.reset();
    showBanner(data.message, "success");
    showProfile(data.user);
  } catch (err) {
    showBanner(err.message, "error");
  }
});

logoutBtn.addEventListener("click", async () => {
  clearBanner();
  try {
    const data = await apiRequest("/api/logout", { method: "POST" });
    pipelineResults.classList.add("hidden");
    showAuth();
    showBanner(data.message, "success");
  } catch (err) {
    showBanner(err.message, "error");
  }
});

recoveryForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearBanner();

  const payload = {
    route: document.getElementById("inc-route").value.trim(),
    incident_type: document.getElementById("inc-type").value,
    delay_minutes: Number(document.getElementById("inc-delay").value),
    affected_passengers: Number(document.getElementById("inc-passengers").value),
    test_mode: document.getElementById("inc-test-mode").checked,
    notes: document.getElementById("inc-notes").value.trim(),
  };

  try {
    const data = await apiRequest("/api/recovery/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    renderPipelineResults(data);
    await loadNotifications();
    showBanner(
      `6-agent workflow completed (${data.test_mode ? "Test Mode" : "Live Mode"}).`,
      "success"
    );
  } catch (err) {
    showBanner(err.message, "error");
  }
});

testNotifyForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearBanner();

  const payload = {
    route: document.getElementById("test-route").value.trim(),
    channel: document.getElementById("test-channel").value,
    message: document.getElementById("test-message").value.trim(),
  };

  try {
    await apiRequest("/api/notifications/test", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    testNotifyForm.reset();
    await loadNotifications();
    showBanner("Test notification simulated and logged.", "success");
  } catch (err) {
    showBanner(err.message, "error");
  }
});

clearTestBtn.addEventListener("click", async () => {
  clearBanner();
  try {
    const data = await apiRequest("/api/notifications/test", { method: "DELETE" });
    await loadNotifications();
    showBanner(`Cleared ${data.deleted} test notification(s).`, "success");
  } catch (err) {
    showBanner(err.message, "error");
  }
});

(async function restoreSession() {
  try {
    const data = await apiRequest("/api/me", { method: "GET" });
    showProfile(data.user);
  } catch {
    showAuth();
  }
})();
