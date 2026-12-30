const titles = {
  overview: ["Overview", "Get a working widget in minutes"],
  knowledge: ["Knowledge", "Add the content visitors can ask about"],
  widget: ["Widget", "Name, colour, greeting, and allowed domains"],
  model: ["Model", "Bring your own OpenAI-compatible API or Ollama"],
  conversations: ["Conversations", "Read what visitors asked"],
};

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: options.body instanceof FormData ? {} : { "Content-Type": "application/json" },
    ...options,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || "Request failed");
  }
  return data;
}

function showView(name) {
  document.querySelectorAll(".view").forEach((el) => el.classList.toggle("active", el.id === `view-${name}`));
  document.querySelectorAll(".nav-btn").forEach((el) => el.classList.toggle("active", el.dataset.view === name));
  const [kicker, title] = titles[name];
  document.getElementById("view-kicker").textContent = kicker;
  document.getElementById("view-title").textContent = title;
}

function renderSources(sources) {
  const root = document.getElementById("source-list");
  if (!sources.length) {
    root.innerHTML = "<p class='hint'>No sources yet.</p>";
    return;
  }
  root.innerHTML = sources.map((source) => `
    <div class="source-item">
      <div>
        <strong>${escapeHtml(source.title)}</strong>
        <small>${escapeHtml(source.kind)} · ${source.chunk_count} chunks${source.origin ? " · " + escapeHtml(source.origin) : ""}</small>
      </div>
      <button class="ghost" data-delete="${source.id}">Delete</button>
    </div>
  `).join("");
}

function renderConversations(items) {
  const root = document.getElementById("convo-list");
  if (!items.length) {
    root.innerHTML = "<p class='hint'>No conversations yet.</p>";
    return;
  }
  root.innerHTML = items.map((item) => `
    <button class="convo-item" data-convo="${item.id}">
      <div>
        <strong>${escapeHtml(item.preview || "Conversation")}</strong>
        <small>${escapeHtml(formatTime(item.updated_at))} · ${item.message_count} messages</small>
      </div>
    </button>
  `).join("");
}

function formatTime(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value || "";
  return date.toLocaleString();
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[ch]));
}

async function refreshOverview() {
  const data = await api("/api/admin/overview");
  document.getElementById("stat-sources").textContent = data.source_count;
  document.getElementById("stat-chunks").textContent = data.chunk_count;
  document.getElementById("stat-convos").textContent = data.conversation_count;
  document.getElementById("embed-code").textContent = data.embed;
  document.getElementById("pill-demo").hidden = !data.demo;
  document.getElementById("pill-model").textContent = data.model_ready ? "Model ready" : "Demo answers";
  const settings = data.settings;
  document.getElementById("bot-name").value = settings.bot_name;
  document.getElementById("bot-color").value = settings.bot_color;
  document.getElementById("bot-greeting").value = settings.bot_greeting;
  document.getElementById("allowed-domains").value = settings.allowed_domains;
  document.getElementById("provider").value = settings.provider;
  document.getElementById("base-url").value = settings.base_url;
  document.getElementById("chat-model").value = settings.chat_model;
  document.getElementById("embedding-model").value = settings.embedding_model;
}

async function refreshSources() {
  const data = await api("/api/admin/sources");
  renderSources(data.sources);
}

async function refreshConversations() {
  const data = await api("/api/admin/conversations");
  renderConversations(data.conversations);
}

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    showView(btn.dataset.view);
    if (btn.dataset.view === "knowledge") refreshSources();
    if (btn.dataset.view === "conversations") refreshConversations();
  });
});

document.getElementById("copy-embed").addEventListener("click", async () => {
  await navigator.clipboard.writeText(document.getElementById("embed-code").textContent);
  document.getElementById("copy-embed").textContent = "Copied";
  setTimeout(() => { document.getElementById("copy-embed").textContent = "Copy"; }, 1200);
});

document.getElementById("paste-save").addEventListener("click", async () => {
  const error = document.getElementById("knowledge-error");
  error.hidden = true;
  try {
    const data = await api("/api/admin/sources/paste", {
      method: "POST",
      body: JSON.stringify({
        title: document.getElementById("paste-title").value,
        text: document.getElementById("paste-text").value,
      }),
    });
    renderSources(data.sources);
    document.getElementById("paste-text").value = "";
  } catch (err) {
    error.hidden = false;
    error.textContent = err.message;
  }
});

document.getElementById("upload-save").addEventListener("click", async () => {
  const error = document.getElementById("knowledge-error");
  error.hidden = true;
  const file = document.getElementById("upload-file").files[0];
  if (!file) {
    error.hidden = false;
    error.textContent = "Choose a file first.";
    return;
  }
  const body = new FormData();
  body.append("file", file);
  try {
    const data = await api("/api/admin/sources/upload", { method: "POST", body });
    renderSources(data.sources);
  } catch (err) {
    error.hidden = false;
    error.textContent = err.message;
  }
});

document.getElementById("crawl-save").addEventListener("click", async () => {
  const error = document.getElementById("knowledge-error");
  error.hidden = true;
  try {
    const data = await api("/api/admin/sources/crawl", {
      method: "POST",
      body: JSON.stringify({
        url: document.getElementById("crawl-url").value,
        page_cap: Number(document.getElementById("crawl-cap").value || 10),
      }),
    });
    renderSources(data.sources);
  } catch (err) {
    error.hidden = false;
    error.textContent = err.message;
  }
});

document.getElementById("source-list").addEventListener("click", async (event) => {
  const id = event.target.dataset.delete;
  if (!id) return;
  const data = await api(`/api/admin/sources/${id}`, { method: "DELETE" });
  renderSources(data.sources);
});

document.getElementById("widget-save").addEventListener("click", async () => {
  await api("/api/admin/widget", {
    method: "POST",
    body: JSON.stringify({
      bot_name: document.getElementById("bot-name").value,
      bot_color: document.getElementById("bot-color").value,
      bot_greeting: document.getElementById("bot-greeting").value,
      allowed_domains: document.getElementById("allowed-domains").value,
    }),
  });
  const ok = document.getElementById("widget-ok");
  ok.hidden = false;
  setTimeout(() => { ok.hidden = true; }, 1500);
});

document.getElementById("model-save").addEventListener("click", async () => {
  const error = document.getElementById("model-error");
  const ok = document.getElementById("model-ok");
  error.hidden = true;
  try {
    await api("/api/admin/model", {
      method: "POST",
      body: JSON.stringify({
        provider: document.getElementById("provider").value,
        base_url: document.getElementById("base-url").value,
        api_key: document.getElementById("api-key").value,
        chat_model: document.getElementById("chat-model").value,
        embedding_model: document.getElementById("embedding-model").value,
      }),
    });
    document.getElementById("api-key").value = "";
    ok.hidden = false;
    ok.textContent = "Model settings saved.";
    refreshOverview();
  } catch (err) {
    error.hidden = false;
    error.textContent = err.message;
  }
});

document.getElementById("model-clear").addEventListener("click", async () => {
  await api("/api/admin/model", {
    method: "POST",
    body: JSON.stringify({
      provider: document.getElementById("provider").value,
      base_url: document.getElementById("base-url").value,
      chat_model: document.getElementById("chat-model").value,
      embedding_model: document.getElementById("embedding-model").value,
      clear_api_key: true,
    }),
  });
  document.getElementById("model-ok").hidden = false;
  document.getElementById("model-ok").textContent = "API key cleared.";
});

document.getElementById("model-test").addEventListener("click", async () => {
  const error = document.getElementById("model-error");
  const ok = document.getElementById("model-ok");
  error.hidden = true;
  try {
    const data = await api("/api/admin/model/test", { method: "POST" });
    ok.hidden = false;
    ok.textContent = `Connection worked: ${data.reply}`;
  } catch (err) {
    error.hidden = false;
    error.textContent = err.message;
  }
});

document.getElementById("convo-list").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-convo]");
  if (!button) return;
  const data = await api(`/api/admin/conversations/${button.dataset.convo}`);
  document.getElementById("convo-detail").innerHTML = data.messages.map((message) => `
    <div class="bubble ${message.role}">
      <strong>${escapeHtml(message.role)}</strong>
      <div>${escapeHtml(message.content)}</div>
    </div>
  `).join("");
});

refreshOverview().catch(() => {});
refreshSources().catch(() => {});
