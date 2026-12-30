(function () {
  if (window.__xtzLoaded) return;
  window.__xtzLoaded = true;

  var script = document.currentScript || document.querySelector('script[src*="widget.js"]');
  var bot = (script && script.getAttribute("data-bot")) || "";
  var origin = script && script.src ? new URL(script.src).origin : window.location.origin;
  var state = {
    open: false,
    config: { name: "Assistant", color: "#0F6E6B", greeting: "Hi — ask me anything about this site." },
    conversationId: sessionStorage.getItem("xtz_conversation") || "",
    visitorId: localStorage.getItem("xtz_visitor") || "",
  };

  if (!state.visitorId) {
    state.visitorId = Math.random().toString(36).slice(2) + Date.now().toString(36);
    localStorage.setItem("xtz_visitor", state.visitorId);
  }

  var css = document.createElement("style");
  css.textContent = [
    ".kb-root{all:initial;font-family:Segoe UI,Helvetica Neue,sans-serif;}",
    ".kb-launch{position:fixed;right:20px;bottom:20px;width:58px;height:58px;border:0;border-radius:50%;color:#fff;cursor:pointer;box-shadow:0 12px 30px rgba(16,34,38,.25);z-index:2147483000;display:grid;place-items:center;}",
    ".kb-launch svg{width:26px;height:26px;fill:none;stroke:#fff;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;}",
    ".kb-panel{position:fixed;right:20px;bottom:90px;width:min(380px,calc(100vw - 24px));height:min(560px,calc(100vh - 120px));background:#fff;border-radius:18px;box-shadow:0 22px 50px rgba(16,34,38,.22);display:none;flex-direction:column;overflow:hidden;z-index:2147483000;color:#142226;}",
    ".kb-panel.open{display:flex;}",
    ".kb-head{padding:14px 16px;color:#fff;display:flex;justify-content:space-between;align-items:center;}",
    ".kb-head strong{font-size:15px;}",
    ".kb-head button{background:transparent;border:0;color:#fff;font-size:20px;cursor:pointer;}",
    ".kb-log{flex:1;overflow:auto;padding:14px;background:#f6f8f7;display:flex;flex-direction:column;gap:10px;}",
    ".kb-msg{max-width:88%;padding:10px 12px;border-radius:14px;font-size:14px;line-height:1.45;white-space:pre-wrap;}",
    ".kb-msg.bot{background:#fff;border:1px solid #d7e2e0;align-self:flex-start;}",
    ".kb-msg.user{background:#0f6e6b;color:#fff;align-self:flex-end;}",
    ".kb-cites{margin-top:8px;display:flex;flex-wrap:wrap;gap:6px;}",
    ".kb-cites a,.kb-cites span{font-size:11px;background:#eef4f3;color:#0b4f4d;border-radius:999px;padding:3px 8px;text-decoration:none;}",
    ".kb-form{display:flex;gap:8px;padding:10px;border-top:1px solid #e4ecea;background:#fff;}",
    ".kb-form input{flex:1;border:1px solid #d7e2e0;border-radius:999px;padding:10px 12px;font:inherit;}",
    ".kb-form button{border:0;border-radius:999px;padding:10px 14px;color:#fff;cursor:pointer;}",
    ".kb-note{font-size:11px;color:#6b7c80;padding:0 12px 10px;background:#fff;}",
    "@media (max-width:640px){.kb-panel{right:0;bottom:0;width:100vw;height:100vh;border-radius:0;}.kb-launch{right:16px;bottom:16px;}}",
  ].join("");
  document.head.appendChild(css);

  var root = document.createElement("div");
  root.className = "kb-root";
  root.innerHTML = [
    '<button class="kb-launch" type="button" aria-label="Open chat"></button>',
    '<section class="kb-panel" role="dialog" aria-label="Chat">',
    '<div class="kb-head"><strong class="kb-title">Assistant</strong><button type="button" class="kb-close" aria-label="Close chat">×</button></div>',
    '<div class="kb-log"></div>',
    '<form class="kb-form"><input name="q" autocomplete="off" placeholder="Ask a question"><button type="submit">Send</button></form>',
    '<div class="kb-note">Answers come from this site’s content.</div>',
    "</section>",
  ].join("");
  document.body.appendChild(root);

  var launch = root.querySelector(".kb-launch");
  var panel = root.querySelector(".kb-panel");
  var log = root.querySelector(".kb-log");
  var form = root.querySelector(".kb-form");
  var input = form.querySelector("input");
  var title = root.querySelector(".kb-title");
  var send = form.querySelector("button");

  function applyConfig() {
    title.textContent = state.config.name;
    launch.style.background = state.config.color;
    send.style.background = state.config.color;
    root.querySelector(".kb-head").style.background = state.config.color;
    root.querySelector(".kb-msg.user") && (root.querySelectorAll(".kb-msg.user").forEach(function (el) {
      el.style.background = state.config.color;
    }));
  }

  function addMessage(role, text, citations) {
    var el = document.createElement("div");
    el.className = "kb-msg " + (role === "user" ? "user" : "bot");
    if (role === "user") el.style.background = state.config.color;
    el.textContent = text;
    if (citations && citations.length) {
      var cites = document.createElement("div");
      cites.className = "kb-cites";
      citations.forEach(function (cite) {
        var node = cite.url && /^https?:/i.test(cite.url) ? document.createElement("a") : document.createElement("span");
        node.textContent = "[" + cite.n + "] " + cite.title;
        if (node.tagName === "A") {
          node.href = cite.url;
          node.target = "_blank";
          node.rel = "noopener noreferrer";
        }
        cites.appendChild(node);
      });
      el.appendChild(cites);
    }
    log.appendChild(el);
    log.scrollTop = log.scrollHeight;
  }

  var chatIcon = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 6.5A2.5 2.5 0 0 1 7.5 4h9A2.5 2.5 0 0 1 19 6.5v6A2.5 2.5 0 0 1 16.5 15H11l-4 3.5V15H7.5A2.5 2.5 0 0 1 5 12.5z"/></svg>';
  var closeIcon = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 7l10 10M17 7L7 17"/></svg>';

  function setOpen(open) {
    state.open = open;
    panel.classList.toggle("open", open);
    launch.innerHTML = open ? closeIcon : chatIcon;
    launch.setAttribute("aria-label", open ? "Close chat" : "Open chat");
    if (open) input.focus();
  }

  launch.innerHTML = chatIcon;
  launch.addEventListener("click", function () { setOpen(!state.open); });
  root.querySelector(".kb-close").addEventListener("click", function () { setOpen(false); });

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    var message = input.value.trim();
    if (!message) return;
    input.value = "";
    addMessage("user", message);
    fetch(origin + "/api/widget/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        bot: bot,
        message: message,
        conversation_id: state.conversationId || null,
        visitor_id: state.visitorId,
      }),
    }).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok) throw new Error(data.detail || "Could not get an answer.");
        return data;
      });
    }).then(function (data) {
      state.conversationId = data.conversation_id;
      sessionStorage.setItem("xtz_conversation", state.conversationId);
      addMessage("bot", data.answer, data.citations || []);
    }).catch(function (err) {
      addMessage("bot", err.message || "Something went wrong.");
    });
  });

  fetch(origin + "/api/widget/config?bot=" + encodeURIComponent(bot))
    .then(function (response) { return response.json(); })
    .then(function (config) {
      state.config = config;
      applyConfig();
      addMessage("bot", config.greeting);
    })
    .catch(function () {
      applyConfig();
      addMessage("bot", state.config.greeting);
    });
})();
