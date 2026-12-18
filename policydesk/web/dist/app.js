(function () {
  "use strict";

  const CSRF_HEADER = { "X-Requested-With": "policydesk" };
  const badge = document.getElementById("user-badge");
  const output = document.getElementById("answer-output");

  async function api(path, options) {
    const res = await fetch(path, {
      credentials: "same-origin",
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...CSRF_HEADER,
        ...(options && options.headers ? options.headers : {}),
      },
    });
    return res.json();
  }

  async function refreshProfile() {
    try {
      const data = await api("/api/v1/auth/me", { method: "GET", headers: {} });
      badge.textContent = data.user ? `${data.user.name} (${data.user.role})` : "Not signed in";
    } catch (_) {
      badge.textContent = "Not signed in";
    }
  }

  document.getElementById("login-form").addEventListener("submit", async function (event) {
    event.preventDefault();
    const email = document.getElementById("email").value;
    const password = document.getElementById("password").value;
    const data = await api("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    output.textContent = JSON.stringify(data, null, 2);
    await refreshProfile();
  });

  document.getElementById("logout-btn").addEventListener("click", async function () {
    const data = await api("/api/v1/auth/logout", { method: "POST", body: "{}" });
    output.textContent = JSON.stringify(data, null, 2);
    await refreshProfile();
  });

  document.getElementById("ask-form").addEventListener("submit", async function (event) {
    event.preventDefault();
    const question = document.getElementById("question").value;
    const data = await api("/api/v1/ask", {
      method: "POST",
      body: JSON.stringify({ question }),
    });
    output.textContent = JSON.stringify(data, null, 2);
  });

  refreshProfile();
})();
