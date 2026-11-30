(() => {
  "use strict";

  const TOKEN_KEY = "forum_access_token";
  const state = {
    currentUser: null,
    topicId: null,
    directoryPage: 1,
    directoryPageSize: 20,
    myVotes: new Map(),
  };
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

  class ApiError extends Error {
    constructor(status, detail, payload) {
      super(formatDetail(detail) || `Request failed with HTTP ${status}`);
      this.name = "ApiError";
      this.status = status;
      this.detail = detail;
      this.payload = payload;
    }
  }

  function formatDetail(detail) {
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail.map((item) => {
        const location = Array.isArray(item.loc) ? item.loc.join(".") : "request";
        const message = item.msg || item.type || "Invalid value";
        return `${location}: ${message}`;
      }).join("\n");
    }
    if (detail && typeof detail === "object") return JSON.stringify(detail, null, 2);
    return "";
  }

  function updateApiDebug(method, path, status, detail = "") {
    const debug = $("#api-debug");
    const label = `${method} ${new URL(path, window.location.origin).pathname} → ${status}`;
    $("#api-debug-summary").textContent = label;
    $("#api-debug-route").textContent = label;
    $("#api-debug-detail").textContent = detail || "No response detail.";
    $("#api-debug-time").textContent = new Date().toLocaleTimeString();
    const failed = String(status).startsWith("HTTP 4")
      || String(status).startsWith("HTTP 5")
      || status === "NETWORK ERROR";
    debug.classList.toggle("has-error", failed);
    debug.classList.toggle("has-success", String(status).startsWith("HTTP 2"));
  }

  async function apiFetch(path, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = new Headers(options.headers || {});
    headers.set("Accept", "application/json");
    const token = localStorage.getItem(TOKEN_KEY);
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const request = { method, headers };
    if (options.body !== undefined) {
      headers.set("Content-Type", "application/json");
      request.body = JSON.stringify(options.body);
    }

    let response;
    try {
      response = await fetch(path, request);
    } catch (error) {
      updateApiDebug(method, path, "NETWORK ERROR", error instanceof Error ? error.message : "Could not reach the API.");
      throw new Error("Could not reach the API. Check that the FastAPI server is running, then try again.");
    }

    let payload = null;
    if (response.status !== 204) {
      const rawText = await response.text();
      if (rawText) {
        try {
          payload = JSON.parse(rawText);
        } catch {
          payload = rawText;
        }
      }
    }
    const detail = payload && typeof payload === "object" ? payload.detail : "";
    const responseDetail = formatDetail(detail) || (typeof payload === "string" ? payload : "");
    updateApiDebug(method, path, `HTTP ${response.status}`, responseDetail);
    if (!response.ok) throw new ApiError(response.status, detail, payload);
    return payload;
  }

  function showMessage(element, message, isError = false) {
    element.textContent = message;
    element.hidden = !message;
    element.classList.toggle("is-error", isError);
  }

  function showToast(message, isError = false) {
    const toast = document.createElement("div");
    toast.className = `toast${isError ? " is-error" : ""}`;
    toast.setAttribute("role", isError ? "alert" : "status");
    toast.textContent = message;
    $("#toast-region").append(toast);
    window.setTimeout(() => toast.remove(), 4800);
  }

  function messageForError(error) {
    if (error instanceof ApiError) return error.message;
    return error instanceof Error ? error.message : "Something went wrong. Please try again.";
  }

  function setBusy(form, busy) {
    const button = $("[data-submit]", form);
    if (!button) return;
    if (busy) {
      button.dataset.idleLabel = button.textContent.trim();
      button.disabled = true;
      button.textContent = button.dataset.loading || "Working…";
      form.setAttribute("aria-busy", "true");
    } else {
      button.disabled = false;
      button.textContent = button.dataset.idleLabel || button.textContent;
      form.removeAttribute("aria-busy");
    }
  }

  function bindForm(form, message, action) {
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      showMessage(message, "");
      setBusy(form, true);
      try {
        await action(new FormData(form));
      } catch (error) {
        showMessage(message, messageForError(error), true);
      } finally {
        setBusy(form, false);
      }
    });
  }

  function renderAuth() {
    const user = state.currentUser;
    const pill = $("#auth-pill");
    const isAdmin = Boolean(user && user.role === "admin" && !user.is_blocked);

    $("#auth-panel").hidden = Boolean(user);
    $("#profile-panel").hidden = !user;
    $("#directory").hidden = !isAdmin;
    pill.classList.toggle("is-signed-in", Boolean(user));
    pill.classList.toggle("is-admin", isAdmin);

    if (!user) {
      $("#auth-pill-text").textContent = "Signed out";
      $("#account-subtitle").textContent = "Sign in to take part";
      $("#reply-create-form").hidden = true;
      return;
    }

    $("#auth-pill-text").textContent = user.username;
    $("#account-subtitle").textContent = isAdmin ? "Administrator account" : "Your profile";
    $("#profile-name").textContent = `${user.first_name} ${user.last_name}`;
    $("#profile-handle").textContent = `@${user.username}`;
    $("#profile-avatar").textContent = (user.first_name || user.username || "F").slice(0, 1).toUpperCase();
    $("#profile-role").textContent = user.role;
    $("#profile-role").classList.toggle("is-admin", user.role === "admin");
    $("#profile-id").textContent = String(user.id);
    $("#profile-email").textContent = user.email;
    $("#profile-created").textContent = user.created_at ? new Date(user.created_at).toLocaleDateString() : "—";
    $("#profile-blocked").hidden = !user.is_blocked;
    $("#profile-first-name").value = user.first_name;
    $("#profile-last-name").value = user.last_name;
    $("#profile-edit-email").value = user.email;
    $("#reply-create-form").hidden = !state.topicId || user.is_blocked;
  }

  function tabTo(tabName) {
    const isLogin = tabName === "login";
    $("#login-form").hidden = !isLogin;
    $("#register-form").hidden = isLogin;
    $("#login-tab").classList.toggle("is-active", isLogin);
    $("#register-tab").classList.toggle("is-active", !isLogin);
    $("#login-tab").setAttribute("aria-selected", String(isLogin));
    $("#register-tab").setAttribute("aria-selected", String(!isLogin));
  }

  function queryString(values) {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(values)) {
      if (value !== "" && value !== null && value !== undefined) params.set(key, String(value));
    }
    const query = params.toString();
    return query ? `?${query}` : "";
  }

  async function searchUsers(page = 1) {
    const message = $("#directory-message");
    showMessage(message, "");
    const form = $("#directory-search-form");
    const wasBusy = form.getAttribute("aria-busy") === "true";
    if (!wasBusy) setBusy(form, true);
    const formData = new FormData(form);
    const query = queryString({
      q: String(formData.get("q") || "").trim(),
      role: formData.get("role"),
      is_blocked: formData.get("is_blocked"),
      page,
      page_size: state.directoryPageSize,
    });
    try {
      const result = await apiFetch(`/api/admin/users${query}`);
      state.directoryPage = result.page;
      renderUsers(result.items);
      renderDirectoryPagination(result);
    } catch (error) {
      showMessage(message, messageForError(error), true);
      $("#directory-results").replaceChildren();
      $("#directory-pagination").hidden = true;
      throw error;
    } finally {
      if (!wasBusy) setBusy(form, false);
    }
  }

  function renderDirectoryPagination(result) {
    const pageCount = Math.max(1, Math.ceil(result.total / result.page_size));
    $("#directory-page-label").textContent = `Page ${result.page} of ${pageCount} · ${result.total} members`;
    $("#directory-previous").disabled = result.page <= 1;
    $("#directory-next").disabled = result.page >= pageCount;
    $("#directory-pagination").hidden = result.total === 0;
  }

  function makeButton(label, className, action) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = className;
    button.textContent = label;
    button.addEventListener("click", action);
    return button;
  }

  async function runAdminAction(action) {
    showMessage($("#directory-message"), "");
    try {
      await action();
    } catch (error) {
      showMessage($("#directory-message"), messageForError(error), true);
    }
  }

  function renderUsers(users) {
    const container = $("#directory-results");
    container.replaceChildren();
    if (!users.length) {
      const empty = document.createElement("p");
      empty.className = "list-placeholder";
      empty.textContent = "No members match these filters.";
      container.append(empty);
      return;
    }

    const list = document.createElement("div");
    list.className = "user-list";
    for (const user of users) {
      const row = document.createElement("article");
      row.className = "user-row";

      const heading = document.createElement("div");
      heading.className = "user-heading";
      const identity = document.createElement("div");
      identity.className = "user-identity";
      const name = document.createElement("strong");
      name.textContent = `${user.first_name} ${user.last_name}`;
      const username = document.createElement("span");
      username.textContent = `@${user.username} · ID ${user.id}`;
      identity.append(name, username);
      const stateLabel = document.createElement("span");
      stateLabel.className = `user-state${user.is_blocked ? " is-blocked" : ""}`;
      stateLabel.textContent = user.is_blocked ? "Blocked" : "Active";
      heading.append(identity, stateLabel);

      const details = document.createElement("div");
      details.className = "user-detail";
      const email = document.createElement("span");
      email.textContent = user.email;
      const roleText = document.createElement("span");
      roleText.textContent = `Role: ${user.role}`;
      details.append(email, roleText);

      const controls = document.createElement("div");
      controls.className = "user-controls";
      const roleSelect = document.createElement("select");
      roleSelect.setAttribute("aria-label", `Role for ${user.username}`);
      for (const role of ["user", "admin"]) {
        const option = document.createElement("option");
        option.value = role;
        option.textContent = role === "admin" ? "Admin" : "User";
        option.selected = user.role === role;
        roleSelect.append(option);
      }
      controls.append(roleSelect, makeButton("Save role", "button button-outline", async () => {
        await runAdminAction(async () => {
          await apiFetch(`/api/admin/users/${user.id}/role`, { method: "PATCH", body: { role: roleSelect.value } });
          showToast(`Updated ${user.username} to ${roleSelect.value}.`);
          await searchUsers(state.directoryPage);
        });
      }));
      controls.append(makeButton("Fetch profile", "button button-quiet", async () => {
        await runAdminAction(async () => {
          await apiFetch(`/api/admin/users/${user.id}`);
          showToast(`Fetched @${user.username} through the admin profile endpoint.`);
        });
      }));

      const blockLabel = user.is_blocked ? "Unblock" : "Block";
      controls.append(makeButton(blockLabel, `button ${user.is_blocked ? "button-outline" : "button-coral"}`, async () => {
        await runAdminAction(async () => {
          const action = user.is_blocked ? "unblock" : "block";
          await apiFetch(`/api/admin/users/${user.id}/${action}`, { method: "POST" });
          showToast(`${user.username} is ${user.is_blocked ? "unblocked" : "blocked"}.`);
          await searchUsers(state.directoryPage);
        });
      }));

      if (state.currentUser && user.id !== state.currentUser.id) {
        controls.append(makeButton("Delete member", "button button-delete", async () => {
          if (!window.confirm(`Permanently delete @${user.username}? This cannot be undone.`)) return;
          await runAdminAction(async () => {
            await apiFetch(`/api/admin/users/${user.id}`, { method: "DELETE" });
            showToast(`Deleted @${user.username}.`);
            await searchUsers(state.directoryPage);
          });
        }));
      }

      row.append(heading, details, controls);
      list.append(row);
    }
    container.append(list);
  }

  async function restoreSession() {
    if (!localStorage.getItem(TOKEN_KEY)) {
      renderAuth();
      return;
    }
    try {
      state.currentUser = await apiFetch("/api/users/me");
      renderAuth();
      if (state.currentUser.role === "admin" && !state.currentUser.is_blocked) await searchUsers(1);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        localStorage.removeItem(TOKEN_KEY);
        state.currentUser = null;
        renderAuth();
        showToast("Your session has expired. Please log in again.", true);
        return;
      }
      renderAuth();
      showToast(`Could not restore your session: ${messageForError(error)}`, true);
    }
  }

  async function runReplyAction(action) {
    showMessage($("#reply-message"), "");
    try {
      await action();
    } catch (error) {
      showMessage($("#reply-message"), messageForError(error), true);
    }
  }

  function showReplyEditor(article, reply) {
    if ($(".reply-edit-form", article)) return;
    const form = document.createElement("form");
    form.className = "reply-edit-form";
    const textarea = document.createElement("textarea");
    textarea.value = reply.content;
    textarea.maxLength = 8192;
    textarea.minLength = 2;
    textarea.setAttribute("aria-label", `Edit reply ${reply.id}`);
    const actions = document.createElement("div");
    actions.className = "reply-actions";
    const save = document.createElement("button");
    save.type = "submit";
    save.className = "button button-mint";
    save.textContent = "Save edit";
    const cancel = makeButton("Cancel", "button button-quiet", () => form.remove());
    actions.append(save, cancel);
    form.append(textarea, actions);
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      save.disabled = true;
      save.textContent = "Saving…";
      try {
        await apiFetch(`/api/replies/${reply.id}`, { method: "PUT", body: { content: textarea.value } });
        showToast(`Updated reply #${reply.id}.`);
        await loadReplies(state.topicId);
      } catch (error) {
        showToast(messageForError(error), true);
        save.disabled = false;
        save.textContent = "Save edit";
      }
    });
    article.append(form);
    textarea.focus();
  }

  function makeReply(reply) {
    const article = document.createElement("article");
    article.className = "reply-item";
    const meta = document.createElement("div");
    meta.className = "reply-meta";
    const author = document.createElement("span");
    author.className = "reply-author";
    author.textContent = `Member #${reply.author_id}`;
    const id = document.createElement("span");
    id.textContent = `Reply #${reply.id}`;
    const date = document.createElement("time");
    date.dateTime = reply.created_at;
    date.textContent = reply.created_at ? new Date(reply.created_at).toLocaleString() : "";
    meta.append(author, id, date);

    const content = document.createElement("p");
    content.className = "reply-content";
    content.textContent = reply.content;
    const actions = document.createElement("div");
    actions.className = "reply-actions";
    const currentUser = state.currentUser;
    const canManage = Boolean(currentUser && (currentUser.id === reply.author_id || currentUser.role === "admin"));
    const canVote = Boolean(currentUser && !currentUser.is_blocked && currentUser.id !== reply.author_id);
    const myVote = state.myVotes.get(reply.id);

    const upvote = makeButton(`↑ ${reply.upvote}`, "button button-quiet", async () => {
      await runReplyAction(async () => {
        await apiFetch(`/api/replies/${reply.id}/vote`, { method: "PUT", body: { vote: 1 } });
        state.myVotes.set(reply.id, 1);
        await loadReplies(state.topicId);
      });
    });
    const downvote = makeButton(`↓ ${reply.downvote}`, "button button-quiet", async () => {
      await runReplyAction(async () => {
        await apiFetch(`/api/replies/${reply.id}/vote`, { method: "PUT", body: { vote: -1 } });
        state.myVotes.set(reply.id, -1);
        await loadReplies(state.topicId);
      });
    });
    if (myVote === 1) upvote.classList.add("is-voted");
    if (myVote === -1) downvote.classList.add("is-voted");
    for (const button of [upvote, downvote]) {
      button.disabled = !canVote;
      if (!currentUser) button.title = "Log in to vote";
      else if (currentUser.id === reply.author_id) button.title = "You cannot vote on your own reply";
      else if (currentUser.is_blocked) button.title = "Blocked accounts cannot vote";
    }
    actions.append(upvote, downvote);
    if (currentUser && !currentUser.is_blocked) {
      actions.append(makeButton("Remove vote", "button button-quiet", async () => {
        await runReplyAction(async () => {
          await apiFetch(`/api/replies/${reply.id}/vote`, { method: "DELETE" });
          state.myVotes.delete(reply.id);
          await loadReplies(state.topicId);
        });
      }));
    }
    if (canManage) {
      actions.append(makeButton("Edit", "button button-outline", () => showReplyEditor(article, reply)));
      actions.append(makeButton("Delete", "button button-coral", async () => {
        if (!window.confirm(`Delete reply #${reply.id}?`)) return;
        await runReplyAction(async () => {
          await apiFetch(`/api/replies/${reply.id}`, { method: "DELETE" });
          showToast(`Deleted reply #${reply.id}.`);
          await loadReplies(state.topicId);
        });
      }));
    }
    actions.append(makeButton("Fetch reply", "button button-quiet", async () => {
      await runReplyAction(async () => {
        await apiFetch(`/api/replies/${reply.id}`);
        showToast(`Fetched reply #${reply.id}.`);
      });
    }));
    article.append(meta, content, actions);
    return article;
  }

  async function loadReplies(topicId) {
    state.topicId = topicId;
    $("#topic-id").value = topicId;
    const list = $("#reply-list");
    list.setAttribute("aria-busy", "true");
    try {
      const replies = await apiFetch(`/api/topics/${topicId}/replies`);
      list.replaceChildren();
      if (!replies.length) {
        const empty = document.createElement("p");
        empty.className = "list-placeholder";
        empty.textContent = "No replies yet. Start the conversation with a reply.";
        list.append(empty);
      } else {
        for (const reply of replies) list.append(makeReply(reply));
      }
      $("#reply-create-form").hidden = !state.currentUser || state.currentUser.is_blocked;
      showMessage($("#reply-message"), `${replies.length} ${replies.length === 1 ? "reply" : "replies"} loaded for topic #${topicId}.`);
    } catch (error) {
      list.replaceChildren();
      const empty = document.createElement("p");
      empty.className = "list-placeholder";
      empty.textContent = "Replies could not be loaded. Check the topic ID and API status.";
      list.append(empty);
      showMessage($("#reply-message"), messageForError(error), true);
      throw error;
    } finally {
      list.removeAttribute("aria-busy");
    }
  }

  function init() {
    $("#api-debug-toggle").addEventListener("click", () => {
      const button = $("#api-debug-toggle");
      const drawer = $("#api-debug-drawer");
      const isOpen = button.getAttribute("aria-expanded") !== "true";
      button.setAttribute("aria-expanded", String(isOpen));
      drawer.hidden = !isOpen;
      $("#api-debug").classList.toggle("is-open", isOpen);
    });

    $$("[data-auth-tab]").forEach((tab) => tab.addEventListener("click", () => tabTo(tab.dataset.authTab)));

    bindForm($("#login-form"), $("#login-message"), async (data) => {
      const result = await apiFetch("/api/auth/login", {
        method: "POST",
        body: { identifier: data.get("identifier"), password: data.get("password") },
      });
      localStorage.setItem(TOKEN_KEY, result.access_token);
      state.currentUser = result.user;
      renderAuth();
      $("#login-form").reset();
      showToast(`Welcome back, ${result.user.first_name}.`);
      if (result.user.role === "admin" && !result.user.is_blocked) await searchUsers(1);
    });

    bindForm($("#register-form"), $("#register-message"), async (data) => {
      const user = await apiFetch("/api/auth/register", {
        method: "POST",
        body: {
          first_name: data.get("first_name"),
          last_name: data.get("last_name"),
          email: data.get("email"),
          username: data.get("username"),
          password: data.get("password"),
        },
      });
      $("#login-identifier").value = user.username;
      $("#register-form").reset();
      tabTo("login");
      showMessage($("#login-message"), "Account created. Log in with your username or email.");
    });

    bindForm($("#profile-edit-form"), $("#profile-message"), async (data) => {
      const user = await apiFetch("/api/users/me", {
        method: "PATCH",
        body: {
          first_name: data.get("first_name"),
          last_name: data.get("last_name"),
          email: data.get("email"),
        },
      });
      state.currentUser = user;
      renderAuth();
      showMessage($("#profile-message"), "Your profile has been updated.");
    });

    bindForm($("#password-form"), $("#password-message"), async (data) => {
      await apiFetch("/api/users/me/password", {
        method: "PUT",
        body: { current_password: data.get("current_password"), new_password: data.get("new_password") },
      });
      $("#password-form").reset();
      showMessage($("#password-message"), "Password changed.");
    });

    $("#logout-button").addEventListener("click", () => {
      localStorage.removeItem(TOKEN_KEY);
      state.currentUser = null;
      state.myVotes.clear();
      renderAuth();
      if (state.topicId) loadReplies(state.topicId).catch((error) => showMessage($("#reply-message"), messageForError(error), true));
      showToast("You’ve logged out.");
    });

    $("#profile-id-lookup").addEventListener("click", async () => {
      if (!state.currentUser) return;
      try {
        await apiFetch(`/api/users/${state.currentUser.id}`);
        showToast(`Fetched your profile through /api/users/${state.currentUser.id}.`);
      } catch (error) {
        showMessage($("#profile-message"), messageForError(error), true);
      }
    });

    $("#delete-account-button").addEventListener("click", async () => {
      if (!window.confirm("Permanently delete your account? This cannot be undone.")) return;
      showMessage($("#account-delete-message"), "");
      try {
        await apiFetch("/api/users/me", { method: "DELETE" });
        localStorage.removeItem(TOKEN_KEY);
        state.currentUser = null;
        state.myVotes.clear();
        renderAuth();
        showToast("Your account has been deleted.");
      } catch (error) {
        showMessage($("#account-delete-message"), messageForError(error), true);
      }
    });

    bindForm($("#directory-search-form"), $("#directory-message"), async () => searchUsers(1));
    $("#directory-previous").addEventListener("click", () => runAdminAction(() => searchUsers(state.directoryPage - 1)));
    $("#directory-next").addEventListener("click", () => runAdminAction(() => searchUsers(state.directoryPage + 1)));
    $("#global-search-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const query = $("#global-search").value.trim();
      if (!query) return;
      if (!state.currentUser || state.currentUser.role !== "admin" || state.currentUser.is_blocked) {
        showToast("User search is available to active admins only. There is no public thread-search endpoint.", true);
        return;
      }
      $("#directory-query").value = query;
      $("#directory").scrollIntoView({ behavior: "smooth", block: "start" });
      await runAdminAction(() => searchUsers(1));
    });

    bindForm($("#topic-lookup-form"), $("#reply-message"), async (data) => {
      const topicId = Number(data.get("topic_id"));
      if (!Number.isSafeInteger(topicId) || topicId < 1) throw new Error("Enter a positive topic ID.");
      await loadReplies(topicId);
    });

    bindForm($("#reply-create-form"), $("#reply-compose-message"), async (data) => {
      if (!state.topicId) throw new Error("Load an existing topic before posting a reply.");
      await apiFetch(`/api/topics/${state.topicId}/replies`, {
        method: "POST",
        body: { content: data.get("content") },
      });
      $("#reply-create-form").reset();
      showToast("Your reply has been posted.");
      await loadReplies(state.topicId);
    });

    renderAuth();
    restoreSession().catch((error) => showToast(messageForError(error), true));
  }

  document.addEventListener("DOMContentLoaded", init);
})();
