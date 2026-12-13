(() => {
  "use strict";

  const TOKEN_KEY = "forum_access_token";
  const state = {
    currentUser: null,
    topicId: null,
    topic: null,
    topics: [],
    topicQuery: "",
    topicSort: "newest",
    topicPage: 1,
    topicPageSize: 20,
    topicTotal: 0,
    tags: [],
    tagFilter: "",
    createTags: new Set(),
    editTags: new Set(),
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

  function openConfirmDialog({ title, description, confirmLabel = "Confirm", onConfirm }) {
    const dialog = $("#confirm-dialog");
    $("#confirm-dialog-title").textContent = title;
    $("#confirm-dialog-description").textContent = description;
    $("#confirm-dialog-confirm").textContent = confirmLabel;
    $("#confirm-dialog-confirm").className = "button button-danger";

    const cancel = $("#confirm-dialog-cancel");
    const form = $("#confirm-dialog-form");
    const closeHandler = () => {
      form.removeEventListener("submit", submitHandler);
      cancel.removeEventListener("click", cancelHandler);
    };
    const cancelHandler = () => {
      dialog.close();
      closeHandler();
    };
    const submitHandler = async (event) => {
      event.preventDefault();
      $("#confirm-dialog-confirm").disabled = true;
      try {
        await onConfirm();
        dialog.close();
      } catch (error) {
        showToast(messageForError(error), true);
      } finally {
        $("#confirm-dialog-confirm").disabled = false;
        closeHandler();
      }
    };
    cancel.addEventListener("click", cancelHandler);
    form.addEventListener("submit", submitHandler);
    dialog.showModal();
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
    const headerLogin = $("#header-login-link");
    const headerRegister = $("#header-register-link");
    const isAdmin = Boolean(user && user.role === "admin" && !user.is_blocked);

    $("#auth-panel").hidden = Boolean(user);
    $("#profile-panel").hidden = !user;
    $("#directory").hidden = !isAdmin;
    $("#admin-nav-link").hidden = !isAdmin;
    $("#tag-request-toggle").hidden = !user || Boolean(user.is_blocked);
    if (!user || user.is_blocked) toggleTagRequestForm(false);
    // Totals are for signed-out visitors; members get the live feed instead.
    $("#stats-strip").hidden = Boolean(user);
    pill.classList.toggle("is-signed-in", Boolean(user));
    pill.classList.toggle("is-admin", isAdmin);
    pill.hidden = !user;
    headerLogin.hidden = Boolean(user);
    headerRegister.hidden = Boolean(user);

    if (!user) {
      $("#auth-pill-text").textContent = "Signed out";
      renderTopicDetail();
      syncComposers();
      return;
    }

    $("#auth-pill-text").textContent = user.username;
    pill.setAttribute("aria-label", `Account menu for ${user.username}`);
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
    renderTopicDetail();
    syncComposers();
  }

  function tabTo(tabName) {
    const isLogin = tabName === "login";
    $("#login-form").hidden = !isLogin;
    $("#register-form").hidden = isLogin;
    $("#login-tab").classList.toggle("is-active", isLogin);
    $("#register-tab").classList.toggle("is-active", !isLogin);
    $("#login-tab").setAttribute("aria-selected", String(isLogin));
    $("#register-tab").setAttribute("aria-selected", String(!isLogin));
    $("#login-tab").tabIndex = isLogin ? 0 : -1;
    $("#register-tab").tabIndex = isLogin ? -1 : 0;
  }

  let standaloneAdminLocation = null;

  function restoreStandaloneElements() {
    const directory = $("#directory");
    if (standaloneAdminLocation && directory.parentElement === $("#standalone-admin-slot")) {
      standaloneAdminLocation.parent.insertBefore(directory, standaloneAdminLocation.nextSibling);
    }
  }

  function applyStandaloneView() {
    const route = window.location.hash.replace(/^#/, "");
    const loginView = $("#standalone-login");
    const adminView = $("#standalone-admin");
    const mainView = $("#main-content");
    for (const [id, target] of [["header-login-link", "login"], ["header-register-link", "register"]]) {
      const link = $(`#${id}`);
      if (route === target) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }

    if (route === "login" || route === "register") {
      if (state.currentUser) {
        window.location.hash = "account";
        return;
      }
      $("#account-section").hidden = false;
      $("#account-section .compact-heading").hidden = true;
      $("#standalone-auth-title").textContent = route === "register" ? "Create your account" : "Welcome back";
      tabTo(route);
      loginView.hidden = false;
      adminView.hidden = true;
      mainView.hidden = true;
      document.body.classList.add("is-standalone");
      window.setTimeout(() => {
        $(route === "register" ? "#register-first-name" : "#login-identifier").focus();
      }, 0);
      return;
    }

    if (route === "account") {
      if (!state.currentUser) {
        window.location.hash = "login";
        return;
      }
      $("#account-section").hidden = false;
      $("#account-section .compact-heading").hidden = true;
      $("#auth-panel").hidden = true;
      $("#profile-panel").hidden = false;
      $("#standalone-auth-title").textContent = "Your account";
      loginView.hidden = false;
      adminView.hidden = true;
      mainView.hidden = true;
      document.body.classList.add("is-standalone");
      return;
    }

    if (route === "admin") {
      if (!state.currentUser || state.currentUser.role !== "admin" || state.currentUser.is_blocked) {
        if (localStorage.getItem(TOKEN_KEY)) {
          loginView.hidden = true;
          adminView.hidden = false;
          mainView.hidden = true;
          document.body.classList.add("is-standalone");
          return;
        }
        showToast("Admin access is required.", true);
        window.location.hash = "";
        return;
      }
      if (!standaloneAdminLocation) {
        const directory = $("#directory");
        standaloneAdminLocation = { parent: directory.parentElement, nextSibling: directory.nextSibling };
      }
      $("#standalone-admin-slot").append($("#directory"));
      $("#directory").hidden = false;
      $("#tag-admin").hidden = false;
      loadTagAdmin().catch((error) => showMessage($("#tag-admin-message"), messageForError(error), true));
      loginView.hidden = true;
      adminView.hidden = false;
      mainView.hidden = true;
      document.body.classList.add("is-standalone");
      return;
    }

    restoreStandaloneElements();
    $("#account-section").hidden = true;
    $("#account-section .compact-heading").hidden = false;
    loginView.hidden = true;
    adminView.hidden = true;
    mainView.hidden = false;
    document.body.classList.remove("is-standalone");
  }

  function queryString(values) {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(values)) {
      if (value !== "" && value !== null && value !== undefined) params.set(key, String(value));
    }
    const query = params.toString();
    return query ? `?${query}` : "";
  }

  async function findUserMatches(query) {
    const normalizedQuery = query.trim().toLocaleLowerCase();
    const memberQuery = normalizedQuery.startsWith("@") && !normalizedQuery.slice(1).includes("@")
      ? normalizedQuery.slice(1)
      : normalizedQuery;

    const terms = [...new Set(memberQuery.split(/\s+/).filter(Boolean))];
    if (terms.length > 4) throw new Error("Search using four terms or fewer.");
    const results = await Promise.all(terms.map((term) => apiFetch(`/api/admin/users${queryString({
      q: term,
      page: 1,
      page_size: 100,
    })}`)));
    const candidates = new Map();
    for (const result of results) {
      for (const user of result.items) candidates.set(user.id, user);
    }

    const matches = [...candidates.values()].filter((user) => {
      const searchableFields = [
        user.first_name,
        user.last_name,
        `${user.first_name} ${user.last_name}`,
        user.username,
        user.email,
        String(user.id),
      ].map((value) => value.toLocaleLowerCase());
      return terms.every((term) => searchableFields.some((field) => field.includes(term)));
    });
    const scoreUser = (user) => {
      const fullName = `${user.first_name} ${user.last_name}`.toLocaleLowerCase();
      const username = user.username.toLocaleLowerCase();
      const email = user.email.toLocaleLowerCase();
      const searchableFields = [fullName, username, email];
      let score = String(user.id) === memberQuery ? 1000 : 0;
      if (searchableFields.some((field) => field === memberQuery)) score += 100;
      if (searchableFields.some((field) => field.startsWith(memberQuery))) score += 20;
      for (const term of terms) {
        if (searchableFields.some((field) => field.startsWith(term))) score += 2;
      }
      return score;
    };

    return matches
      .sort((left, right) => scoreUser(right) - scoreUser(left) || left.id - right.id)
      .slice(0, 2);
  }

  async function searchUsers() {
    const message = $("#directory-message");
    showMessage(message, "");
    const form = $("#directory-search-form");
    const query = $("#directory-query").value.trim();
    const resultsContainer = $("#directory-results");
    if (!query) {
      const prompt = document.createElement("p");
      prompt.className = "list-placeholder";
      prompt.textContent = "Search for a member to manage their account.";
      resultsContainer.replaceChildren(prompt);
      showMessage(message, "Enter a name, username, email, or member ID.");
      return;
    }

    const wasBusy = form.getAttribute("aria-busy") === "true";
    if (!wasBusy) setBusy(form, true);
    try {
      const users = await findUserMatches(query);
      renderUsers(users);
      const summary = users.length === 0
        ? `No members match “${query}”. Try a name, username, email, or ID.`
        : users.length === 1
          ? `1 closest match for “${query}”.`
          : `Showing the 2 closest matches for “${query}”.`;
      showMessage(message, summary);
    } catch (error) {
      showMessage(message, messageForError(error), true);
      resultsContainer.replaceChildren();
      throw error;
    } finally {
      if (!wasBusy) setBusy(form, false);
    }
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
    if (!users.length) return;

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
      const isSelf = Boolean(state.currentUser && user.id === state.currentUser.id);
      if (isSelf) {
        roleSelect.disabled = true;
        roleSelect.title = "You cannot change your own role";
      }
      controls.append(roleSelect, makeButton(isSelf ? "Role locked" : "Save role", "button button-outline", async () => {
        if (isSelf) return;
        await runAdminAction(async () => {
          await apiFetch(`/api/admin/users/${user.id}/role`, { method: "PATCH", body: { role: roleSelect.value } });
          showToast(`Updated @${user.username} to ${roleSelect.value}.`);
          await searchUsers();
        });
      }));

      const blockLabel = user.is_blocked ? "Unblock" : "Block";
      const blockButton = makeButton(isSelf ? "Self account" : blockLabel, `button ${user.is_blocked ? "button-outline" : "button-danger"}`, async () => {
        if (isSelf) return;
        await runAdminAction(async () => {
          const action = user.is_blocked ? "unblock" : "block";
          await apiFetch(`/api/admin/users/${user.id}/${action}`, { method: "POST" });
          showToast(`${user.username} is ${user.is_blocked ? "unblocked" : "blocked"}.`);
          await searchUsers();
        });
      });
      blockButton.disabled = isSelf;
      if (isSelf) blockButton.title = "You cannot block or unblock your own account";
      controls.append(blockButton);

      if (state.currentUser && user.id !== state.currentUser.id) {
        controls.append(makeButton("Delete member", "button button-delete", async () => {
          openConfirmDialog({
            title: `Delete @${user.username}?`,
            description: "This permanently removes the member and cannot be undone.",
            confirmLabel: "Delete member",
            onConfirm: async () => {
              await runAdminAction(async () => {
                await apiFetch(`/api/admin/users/${user.id}`, { method: "DELETE" });
                showToast(`Deleted @${user.username}.`);
                await searchUsers();
              });
            },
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
      applyStandaloneView();
      await loadInvitations();
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        localStorage.removeItem(TOKEN_KEY);
        state.currentUser = null;
        renderAuth();
        showToast("Your session has expired. Please log in again.", true);
        if (window.location.hash === "#admin") window.location.hash = "";
        return;
      }
      renderAuth();
      showToast(`Could not restore your session: ${messageForError(error)}`, true);
    }
  }

  async function runReplyAction(action, article = null) {
    showMessage($("#reply-message"), "");
    const inline = article ? $(".reply-inline-message", article) : null;
    if (inline) showMessage(inline, "");
    try {
      await action();
    } catch (error) {
      if (inline) showMessage(inline, messageForError(error), true);
      else showMessage($("#reply-message"), messageForError(error), true);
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
      let inline = $(".reply-inline-message", article);
      if (!inline) {
        inline = document.createElement("div");
        inline.className = "inline-message reply-inline-message";
        inline.setAttribute("role", "status");
        article.append(inline);
      }
      showMessage(inline, "");
      try {
        await apiFetch(`/api/replies/${reply.id}`, { method: "PUT", body: { content: textarea.value } });
        reply.content = textarea.value;
        const content = $(".reply-content", article);
        content.textContent = textarea.value;
        form.remove();
        showMessage(inline, "Reply updated.");
      } catch (error) {
        showMessage(inline, messageForError(error), true);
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
    article.id = `reply-${reply.id}`;
    const isBest = Boolean(state.topic && state.topic.best_reply_id === reply.id);
    if (isBest) article.classList.add("is-best");
    const meta = document.createElement("div");
    meta.className = "reply-meta";
    const authorName = reply.author_username ? `@${reply.author_username}` : `Member ${reply.author_id}`;
    const author = state.currentUser && reply.author_id != null
      ? makeButton(authorName, "link-button", () => openRepliesOf(reply.author_id, reply.author_username || String(reply.author_id)))
      : document.createElement("span");
    author.classList.add("reply-author");
    author.textContent = authorName;
    const date = document.createElement("time");
    date.dateTime = reply.created_at;
    if (reply.created_at) {
      const parsed = new Date(reply.created_at);
      date.textContent = Number.isNaN(parsed.getTime())
        ? ""
        : new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(parsed);
    }
    meta.append(author, date);
    if (isBest) {
      const best = document.createElement("span");
      best.className = "badge badge-best";
      best.textContent = "Best answer";
      meta.append(best);
    }

    const content = document.createElement("p");
    content.className = "reply-content";
    content.textContent = reply.content;
    const actions = document.createElement("div");
    actions.className = "reply-actions";
    const currentUser = state.currentUser;
    const isAdmin = currentUser && currentUser.role === "admin";
    const canEdit = Boolean(currentUser && currentUser.id === reply.author_id && !isAdmin);
    const canDelete = Boolean(currentUser && (currentUser.id === reply.author_id || isAdmin));
    const canVote = Boolean(currentUser && !currentUser.is_blocked && currentUser.id !== reply.author_id);
    const myVote = state.myVotes.get(reply.id);

    const upvote = makeButton(`↑ ${reply.upvote}`, "button button-quiet", () => {});
    const downvote = makeButton(`↓ ${reply.downvote}`, "button button-quiet", () => {});
    upvote.setAttribute("aria-label", `Upvote, ${reply.upvote} votes`);
    downvote.setAttribute("aria-label", `Downvote, ${reply.downvote} votes`);
    upvote.setAttribute("aria-pressed", String(myVote === 1));
    downvote.setAttribute("aria-pressed", String(myVote === -1));
    if (myVote === 1) upvote.classList.add("is-voted");
    if (myVote === -1) downvote.classList.add("is-voted");

    let undoVote = null;
    const updateVoteButtons = () => {
      const vote = state.myVotes.get(reply.id);
      upvote.textContent = `↑ ${reply.upvote}`;
      downvote.textContent = `↓ ${reply.downvote}`;
      upvote.setAttribute("aria-label", `Upvote, ${reply.upvote} votes`);
      downvote.setAttribute("aria-label", `Downvote, ${reply.downvote} votes`);
      upvote.setAttribute("aria-pressed", String(vote === 1));
      downvote.setAttribute("aria-pressed", String(vote === -1));
      upvote.classList.toggle("is-voted", vote === 1);
      downvote.classList.toggle("is-voted", vote === -1);
      if (undoVote) undoVote.hidden = vote === undefined;
    };
    const applyVote = async (vote) => {
      await runReplyAction(async () => {
        const previous = state.myVotes.get(reply.id);
        if (previous === vote) {
          await apiFetch(`/api/replies/${reply.id}/vote`, { method: "DELETE" });
          if (vote === 1) reply.upvote = Math.max(0, reply.upvote - 1);
          if (vote === -1) reply.downvote = Math.max(0, reply.downvote - 1);
          state.myVotes.delete(reply.id);
        } else {
          await apiFetch(`/api/replies/${reply.id}/vote`, { method: "PUT", body: { vote } });
          if (previous === 1) reply.upvote = Math.max(0, reply.upvote - 1);
          if (previous === -1) reply.downvote = Math.max(0, reply.downvote - 1);
          if (vote === 1) reply.upvote += 1;
          if (vote === -1) reply.downvote += 1;
          state.myVotes.set(reply.id, vote);
        }
        updateVoteButtons();
        showToast(previous === vote ? "Vote removed." : "Vote recorded.");
      }, article);
    };
    upvote.onclick = () => applyVote(1);
    downvote.onclick = () => applyVote(-1);
    for (const button of [upvote, downvote]) {
      button.disabled = !canVote;
      if (!currentUser) button.title = "Log in to vote";
      else if (currentUser.id === reply.author_id) button.title = "You cannot vote on your own reply";
      else if (currentUser.is_blocked) button.title = "Blocked accounts cannot vote";
    }
    actions.append(upvote, downvote);
    undoVote = makeButton("Undo vote", "button button-quiet", async () => {
      await runReplyAction(async () => {
        await apiFetch(`/api/replies/${reply.id}/vote`, { method: "DELETE" });
        const previous = state.myVotes.get(reply.id);
        if (previous === 1) reply.upvote = Math.max(0, reply.upvote - 1);
        if (previous === -1) reply.downvote = Math.max(0, reply.downvote - 1);
        state.myVotes.delete(reply.id);
        updateVoteButtons();
        showToast("Vote removed.");
      }, article);
    });
    undoVote.hidden = myVote === undefined;
    actions.append(undoVote);
    const canMarkBest = Boolean(
      state.currentUser
      && state.topic
      && !state.currentUser.is_blocked
      && (isAdmin || state.currentUser.id === state.topic.author_id),
    );
    if (canMarkBest) {
      actions.append(makeButton(
        isBest ? "Clear best answer" : "Mark best answer",
        "button button-quiet",
        () => markBestAnswer(isBest ? null : reply.id),
      ));
    }
    if (canEdit) {
      actions.append(makeButton("Edit", "button button-outline", () => showReplyEditor(article, reply)));
    }
    if (canDelete) {
      actions.append(makeButton("Delete", "button button-danger", async () => {
        openConfirmDialog({
          title: "Delete this reply?",
          description: "This removes the reply and cannot be undone.",
          confirmLabel: "Delete reply",
          onConfirm: async () => {
            await runReplyAction(async () => {
              await apiFetch(`/api/replies/${reply.id}`, { method: "DELETE" });
              article.remove();
              showToast("Reply deleted.");
            }, article);
          },
        });
      }));
    }
    const inline = document.createElement("div");
    inline.className = "inline-message reply-inline-message";
    inline.setAttribute("role", "status");
    inline.hidden = true;
    article.append(meta, content, actions, inline);
    return article;
  }

  function formatDate(value) {
    if (!value) return "";
    const parsed = new Date(value);
    if (Number.isNaN(parsed.getTime())) return "";
    return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(parsed);
  }

  function topicBadge(label, variant) {
    const badge = document.createElement("span");
    badge.className = `badge ${variant}`;
    badge.textContent = label;
    return badge;
  }

  function emptyFeed(title, description) {
    const empty = document.createElement("div");
    empty.className = "feed-empty";
    const mark = document.createElement("div");
    mark.className = "empty-mark";
    mark.setAttribute("aria-hidden", "true");
    mark.innerHTML = '<svg viewBox="0 0 48 48" fill="none"><path d="M9 10.5h30v22H23l-9 7v-7H9v-22Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M16 18h16M16 24h11" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>';
    const copy = document.createElement("div");
    copy.className = "feed-empty-copy";
    const heading = document.createElement("h3");
    heading.textContent = title;
    const paragraph = document.createElement("p");
    paragraph.textContent = description;
    copy.append(heading, paragraph);
    empty.append(mark, copy);
    return empty;
  }

  function tagChip(label, className, onActivate) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = className;
    chip.textContent = label;
    if (onActivate) chip.addEventListener("click", onActivate);
    return chip;
  }

  function renderTagFilter() {
    const wrap = $("#tag-filter");
    const chips = $("#tag-filter-chips");
    chips.replaceChildren();
    if (!state.tags.length) {
      wrap.hidden = true;
      return;
    }
    wrap.hidden = false;
    const select = (value) => {
      state.tagFilter = value;
      state.topicPage = 1;
      renderTagFilter();
      loadTopics();
    };
    chips.append(tagChip("All", `tag-chip${state.tagFilter === "" ? " is-active" : ""}`, () => select("")));
    for (const name of state.tags) {
      chips.append(tagChip(name, `tag-chip${state.tagFilter === name ? " is-active" : ""}`, () => select(name)));
    }
  }

  function renderTagChoices(container, selected) {
    if (!container) return;
    container.replaceChildren();
    if (!state.tags.length) {
      const empty = document.createElement("span");
      empty.className = "field-hint";
      empty.textContent = "No approved tags yet — request one below the list.";
      container.append(empty);
      return;
    }
    for (const name of state.tags) {
      const isOn = selected.has(name);
      const choice = tagChip(name, `tag-choice${isOn ? " is-selected" : ""}`, () => {
        if (selected.has(name)) selected.delete(name);
        else if (selected.size >= 8) {
          showToast("A discussion can have at most 8 tags.", true);
          return;
        } else selected.add(name);
        renderTagChoices(container, selected);
      });
      choice.setAttribute("aria-pressed", String(isOn));
      container.append(choice);
    }
  }

  function authorLabel(topic) {
    // The payload keeps author_id for the author/admins (so the manage buttons
    // work), but an anonymous topic must never show a name or a member number.
    if (topic.is_anonymous) return "Anonymous";
    if (topic.author_username) return `@${topic.author_username}`;
    return topic.author_id == null ? "Anonymous" : `Member #${topic.author_id}`;
  }

  function makeTopicCard(topic) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "topic-card";
    card.dataset.topicId = String(topic.id);
    card.setAttribute("aria-label", `Open discussion: ${topic.title}`);
    card.addEventListener("click", () => {
      openTopic(topic.id).catch((error) => showMessage($("#reply-message"), messageForError(error), true));
    });

    const title = document.createElement("span");
    title.className = "topic-card-title";
    title.textContent = topic.title;

    const badges = document.createElement("span");
    badges.className = "topic-card-badges";
    if (topic.is_private) badges.append(topicBadge("Private", "badge-private"));
    if (topic.is_locked) badges.append(topicBadge("Locked", "badge-locked"));
    if (topic.is_anonymous) badges.append(topicBadge("Anonymous", "badge-anonymous"));

    const plainText = String(topic.content || "").replace(/\s+/g, " ").trim();
    const excerpt = document.createElement("span");
    excerpt.className = "topic-card-excerpt";
    excerpt.textContent = plainText.length > 180 ? `${plainText.slice(0, 180)}…` : plainText;

    const tagRow = document.createElement("span");
    tagRow.className = "topic-card-tags";
    for (const name of topic.tags || []) {
      const chip = document.createElement("span");
      chip.className = "badge badge-tag";
      chip.textContent = name;
      tagRow.append(chip);
    }

    const meta = document.createElement("span");
    meta.className = "topic-card-meta";
    meta.textContent = [authorLabel(topic), formatDate(topic.created_at), `Topic #${topic.id}`]
      .filter(Boolean)
      .join(" · ");

    card.append(title);
    if (badges.childElementCount) card.append(badges);
    if (tagRow.childElementCount) card.append(tagRow);
    card.append(excerpt, meta);
    return card;
  }

  function renderTopics() {
    const container = $("#topic-list");
    container.replaceChildren();

    const filtered = state.tagFilter ? ` tagged “${state.tagFilter}”` : "";
    const searched = state.topicQuery ? ` matching “${state.topicQuery}”` : "";

    if (!state.topics.length) {
      const hasFilters = Boolean(state.topicQuery || state.tagFilter);
      $("#feed-subtitle").textContent = hasFilters ? "No matching discussions" : "Community conversations";
      container.append(hasFilters
        ? emptyFeed("No matches", "Try a different search or choose “All” in the tag filter.")
        : emptyFeed("No discussions yet", "Start the first conversation with the “New discussion” button."));
      return;
    }

    $("#feed-subtitle").textContent =
      `${state.topicTotal} discussion${state.topicTotal === 1 ? "" : "s"}${filtered}${searched}`;

    for (const topic of state.topics) container.append(makeTopicCard(topic));
    markActiveTopic();
  }

  function renderPager() {
    const pager = $("#feed-pager");
    const pages = Math.max(1, Math.ceil(state.topicTotal / state.topicPageSize));
    if (state.topicTotal <= state.topicPageSize) {
      pager.hidden = true;
      return;
    }
    pager.hidden = false;
    $("#feed-page-label").textContent = `Page ${state.topicPage} of ${pages}`;
    $("#feed-prev").disabled = state.topicPage <= 1;
    $("#feed-next").disabled = state.topicPage >= pages;
  }

  function markActiveTopic() {
    $$(".topic-card").forEach((card) => {
      const active = Number(card.dataset.topicId) === state.topicId;
      card.classList.toggle("is-active", active);
      if (active) card.setAttribute("aria-current", "true");
      else card.removeAttribute("aria-current");
    });
  }

  function renderTopicDetail() {
    const topic = state.topic;
    $("#topic-detail").hidden = !topic;
    $("#topic-placeholder").hidden = Boolean(topic);
    const actions = $("#topic-detail-actions");
    actions.replaceChildren();

    if (!topic) {
      $("#topic-edit-form").hidden = true;
      hideTopicMembers();
      toggleInviteForm(false);
      toggleTagForm(false);
      $("#topic-detail-tags").replaceChildren();
      return;
    }

    $("#topic-detail-title").textContent = topic.title;
    $("#topic-detail-content").textContent = topic.content;
    $("#topic-detail-meta").textContent = [
      `Topic #${topic.id}`,
      authorLabel(topic),
      formatDate(topic.created_at),
    ].filter(Boolean).join(" · ");

    const badges = $("#topic-detail-badges");
    badges.replaceChildren();
    if (topic.is_private) badges.append(topicBadge("Private", "badge-private"));
    if (topic.is_locked) badges.append(topicBadge("Locked", "badge-locked"));
    if (topic.is_anonymous) badges.append(topicBadge("Anonymous", "badge-anonymous"));

    const tagRow = $("#topic-detail-tags");
    tagRow.replaceChildren();
    for (const name of topic.tags || []) tagRow.append(topicBadge(name, "badge-tag"));

    const user = state.currentUser;
    const canManage = Boolean(user && (user.role === "admin"
      || (user.id != null && topic.author_id != null && user.id === topic.author_id)));

    if (topic.is_private) {
      $("#topic-members").hidden = false;
      loadTopicMembers(topic.id);
    } else {
      hideTopicMembers();
    }
    toggleInviteForm(false);
    toggleTagForm(false);

    if (!canManage || user.is_blocked) return;

    if (topic.is_private) {
      actions.append(makeButton("Invite member", "button button-quiet", () => {
        toggleInviteForm($("#topic-invite-form").hidden);
      }));
    }

    if (user.role === "admin") {
      actions.append(makeButton(
        topic.is_locked ? "Unlock" : "Lock",
        "button button-quiet",
        () => runTopicAction($("#topic-detail-message"), async () => {
          const updated = await apiFetch(`/api/topic/${topic.id}/lock`, {
            method: "PATCH",
            body: { is_locked: !topic.is_locked },
          });
          state.topic = updated;
          renderTopicDetail();
          syncComposers();
          await loadTopics();
          showToast(updated.is_locked ? "Discussion locked." : "Discussion unlocked.");
        }),
      ));
    }

    if (!topic.is_locked) {
      actions.append(makeButton("Edit", "button button-outline", showTopicEditor));
      actions.append(makeButton("Edit tags", "button button-quiet", showTagEditor));
      actions.append(makeButton(
        topic.is_private ? "Make public" : "Make private",
        "button button-quiet",
        () => runTopicAction($("#topic-detail-message"), async () => {
          const updated = await apiFetch(`/api/topic/edit/${topic.id}`, {
            method: "PATCH",
            body: { is_private: !topic.is_private },
          });
          state.topic = updated;
          renderTopicDetail();
          await loadTopics();
          showToast(updated.is_private ? "Discussion is now private." : "Discussion is now public.");
        }),
      ));
    }
    actions.append(makeButton("Delete", "button button-danger", () => {
      openConfirmDialog({
        title: "Delete this discussion?",
        description: "This removes the topic and all of its replies. It cannot be undone.",
        confirmLabel: "Delete discussion",
        onConfirm: async () => {
          await apiFetch(`/api/topic/delete/${topic.id}`, { method: "DELETE" });
          clearTopicView();
          await loadTopics();
          showToast("Discussion deleted.");
        },
      });
    }));
  }

  function toggleTagForm(show) {
    const form = $("#topic-tag-form");
    form.hidden = !show;
    if (show) {
      $("#topic-edit-tags").focus();
      return;
    }
    showMessage($("#topic-tag-message"), "");
  }

  function showTagEditor() {
    const topic = state.topic;
    if (!topic) return;
    state.editTags = new Set(topic.tags || []);
    renderTagChoices($("#topic-edit-tags"), state.editTags);
    $("#topic-tag-form").hidden = false;
    showMessage($("#topic-tag-message"), "");
  }

  async function loadTags() {
    try {
      const tags = await apiFetch("/api/tags");
      state.tags = (Array.isArray(tags) ? tags : []).map((tag) => tag.name);
    } catch (error) {
      state.tags = [];
      showToast(`Could not load tags: ${messageForError(error)}`, true);
    }
    renderTagFilter();
    renderTagChoices($("#topic-create-tags"), state.createTags);
    renderTagChoices($("#topic-edit-tags"), state.editTags);
  }

  function toggleTagRequestForm(show) {
    const form = $("#tag-request-form");
    form.hidden = !show;
    $("#tag-request-toggle").setAttribute("aria-expanded", String(show));
    if (show) {
      $("#tag-request-name").focus();
      return;
    }
    form.reset();
    showMessage($("#tag-request-message"), "");
  }

  function hideTopicMembers() {
    $("#topic-members").hidden = true;
    $("#topic-members-list").replaceChildren();
    showMessage($("#topic-members-message"), "");
  }

  function toggleInviteForm(show) {
    const form = $("#topic-invite-form");
    form.hidden = !show;
    if (show) {
      $("#topic-invite-query").focus();
      return;
    }
    form.reset();
    $("#topic-invite-results").replaceChildren();
    showMessage($("#topic-invite-message"), "");
  }

  function isTopicManager() {
    const user = state.currentUser;
    const topic = state.topic;
    if (!user || !topic) return false;
    return user.role === "admin" || (user.id != null && topic.author_id != null && user.id === topic.author_id);
  }

  function makeMemberRow(member, topicId) {
    const row = document.createElement("div");
    row.className = "user-row";

    const heading = document.createElement("div");
    heading.className = "user-heading";
    const identity = document.createElement("div");
    identity.className = "user-identity";
    const name = document.createElement("strong");
    name.textContent = `@${member.username}`;
    identity.append(name);
    const status = document.createElement("span");
    status.className = `user-state${member.status === "accepted" ? "" : " is-pending"}`;
    status.textContent = member.status === "accepted" ? "Member" : "Invited";
    heading.append(identity, status);
    row.append(heading);

    if (member.status === "invited" && isTopicManager()) {
      const controls = document.createElement("div");
      controls.className = "user-controls";
      controls.append(makeButton("Revoke", "button button-quiet", () => {
        revokeTopicInvitation(topicId, member.user_id);
      }));
      row.append(controls);
    }

    return row;
  }

  async function loadTopicMembers(topicId) {
    const list = $("#topic-members-list");
    list.setAttribute("aria-busy", "true");
    try {
      const members = await apiFetch(`/api/topic/${topicId}/members`);
      if (state.topicId !== topicId) return;
      list.replaceChildren();
      showMessage($("#topic-members-message"), "");
      if (!members.length) {
        const empty = document.createElement("p");
        empty.className = "list-placeholder";
        empty.textContent = "Nobody has been invited yet.";
        list.append(empty);
        return;
      }
      for (const member of members) list.append(makeMemberRow(member, topicId));
    } catch (error) {
      if (state.topicId !== topicId) return;
      list.replaceChildren();
      showMessage($("#topic-members-message"), messageForError(error), true);
    } finally {
      list.removeAttribute("aria-busy");
    }
  }

  async function revokeTopicInvitation(topicId, userId) {
    await runTopicAction($("#topic-members-message"), async () => {
      await apiFetch(`/api/topic/${topicId}/invitations/${userId}`, { method: "DELETE" });
      showToast("Invitation revoked.");
      await loadTopicMembers(topicId);
    });
  }

  function renderInviteResults(candidates, topicId) {
    const container = $("#topic-invite-results");
    container.replaceChildren();
    if (!candidates.length) {
      const empty = document.createElement("p");
      empty.className = "list-placeholder";
      empty.textContent = "No members match that search.";
      container.append(empty);
      return;
    }
    const list = document.createElement("div");
    list.className = "user-list";
    for (const candidate of candidates) {
      const row = document.createElement("div");
      row.className = "user-row";
      const identity = document.createElement("div");
      identity.className = "user-identity";
      const name = document.createElement("strong");
      name.textContent = `@${candidate.username}`;
      const detail = document.createElement("span");
      detail.textContent = `${candidate.first_name} ${candidate.last_name} · ID ${candidate.id}`;
      identity.append(name, detail);
      const controls = document.createElement("div");
      controls.className = "user-controls";
      controls.append(makeButton("Invite", "button button-mint", () => {
        sendTopicInvitation(topicId, candidate);
      }));
      row.append(identity, controls);
      list.append(row);
    }
    container.append(list);
  }

  async function sendTopicInvitation(topicId, candidate) {
    await runTopicAction($("#topic-invite-message"), async () => {
      await apiFetch(`/api/topic/${topicId}/invitations`, {
        method: "POST",
        body: { user_id: candidate.id },
      });
      showMessage($("#topic-invite-message"), `Invited @${candidate.username}.`);
      $("#topic-invite-results").replaceChildren();
      $("#topic-invite-query").value = "";
      await loadTopicMembers(topicId);
    });
  }

  function makeInvitationRow(invitation) {
    const row = document.createElement("div");
    row.className = "invitation-row";

    const heading = document.createElement("div");
    heading.className = "invitation-heading";
    const title = document.createElement("strong");
    title.textContent = invitation.title;
    const meta = document.createElement("span");
    meta.className = "user-state";
    meta.textContent = `Topic #${invitation.topic_id}`;
    heading.append(title, meta);

    const actions = document.createElement("div");
    actions.className = "invitation-actions";
    actions.append(makeButton("Accept", "button button-mint", () => {
      respondToInvitation(invitation.topic_id, "accept");
    }));
    actions.append(makeButton("Decline", "button button-quiet", () => {
      respondToInvitation(invitation.topic_id, "reject");
    }));

    row.append(heading, actions);
    return row;
  }

  async function respondToInvitation(topicId, decision) {
    await runTopicAction($("#invitations-message"), async () => {
      await apiFetch(`/api/topic/${topicId}/invitations/${decision}`, { method: "POST" });
      await loadInvitations();
      await loadTopics();
      if (decision === "accept") {
        showToast("Invitation accepted.");
        await openTopic(topicId).catch((error) => {
          showMessage($("#reply-message"), messageForError(error), true);
        });
      } else {
        showToast("Invitation declined.");
      }
    });
  }

  async function loadInvitations() {
    const section = $("#invitations-section");
    const list = $("#invitations-list");
    if (!state.currentUser) {
      section.hidden = true;
      list.replaceChildren();
      showMessage($("#invitations-message"), "");
      return;
    }
    try {
      const invitations = await apiFetch("/api/topic/invitations");
      list.replaceChildren();
      if (!invitations.length) {
        section.hidden = true;
        showMessage($("#invitations-message"), "");
        return;
      }
      for (const invitation of invitations) list.append(makeInvitationRow(invitation));
      section.hidden = false;
      showMessage($("#invitations-message"), "");
    } catch (error) {
      section.hidden = true;
      showToast(`Could not load invitations: ${messageForError(error)}`, true);
    }
  }

  async function loadTopics() {
    const list = $("#topic-list");
    list.setAttribute("aria-busy", "true");
    try {
      const payload = await apiFetch(`/api/topic${queryString({
        q: state.topicQuery,
        sort: state.topicSort,
        tag: state.tagFilter,
        page: state.topicPage,
        page_size: state.topicPageSize,
      })}`);
      state.topics = Array.isArray(payload.items) ? payload.items : [];
      state.topicTotal = Number(payload.total) || 0;
      renderTopics();
      renderPager();
      showMessage($("#feed-message"), "");
    } catch (error) {
      state.topics = [];
      state.topicTotal = 0;
      renderTopics();
      renderPager();
      showMessage($("#feed-message"), `Could not load discussions: ${messageForError(error)}`, true);
    } finally {
      list.removeAttribute("aria-busy");
    }
  }

  async function markBestAnswer(replyId) {
    if (!state.topic) return;
    const topicId = state.topic.id;
    await runReplyAction(async () => {
      const updated = await apiFetch(`/api/topic/edit/${topicId}`, {
        method: "PATCH",
        body: { best_reply_id: replyId },
      });
      state.topic = updated;
      renderTopicDetail();
      await loadReplies(topicId);
      showToast(replyId ? "Best answer selected." : "Best answer cleared.");
    });
  }

  async function applySearch(query) {
    state.topicQuery = query;
    state.topicPage = 1;
    await loadTopics();

    if (!query) return;
    if (state.topicTotal === 1 && state.topics.length === 1) {
      await openTopic(state.topics[0].id)
        .catch((error) => showMessage($("#reply-message"), messageForError(error), true));
      return;
    }
    if (!state.topicTotal) {
      const topicId = Number(query);
      if (Number.isSafeInteger(topicId) && topicId > 0) {
        try {
          await openTopic(topicId);
          return;
        } catch (error) {
          showToast(`No discussion #${topicId} found.`, true);
          return;
        }
      }
      showToast(`No discussions match “${query}”.`, true);
      return;
    }
    $("#main-content").scrollIntoView({ behavior: "smooth", block: "start" });
    const firstCard = $(".topic-card");
    if (firstCard) firstCard.focus();
  }

  async function loadStats() {
    try {
      const stats = await apiFetch("/api/stats");
      $("#stats-users").textContent = String(stats.users ?? 0);
      $("#stats-topics").textContent = String(stats.topics ?? 0);
      $("#stats-replies").textContent = String(stats.replies ?? 0);
    } catch {
      // Totals are decorative for signed-out visitors; never block the page.
      $("#stats-strip").hidden = true;
    }
  }

  async function loadMyActivity() {
    if (!state.currentUser) return;
    const message = $("#my-activity-message");
    showMessage(message, "");
    try {
      const [topics, replies] = await Promise.all([
        apiFetch("/api/users/me/topics"),
        apiFetch("/api/users/me/replies"),
      ]);
      renderMyTopics(topics);
      renderMyReplies(replies);
    } catch (error) {
      showMessage(message, messageForError(error), true);
    }
  }

  function renderMyTopics(topics) {
    const list = $("#my-topics-list");
    list.replaceChildren();
    if (!topics.length) {
      const empty = document.createElement("p");
      empty.className = "list-placeholder";
      empty.textContent = "You have not started a discussion yet.";
      list.append(empty);
      return;
    }
    for (const topic of topics) {
      const row = document.createElement("div");
      row.className = "user-row";
      const identity = document.createElement("div");
      identity.className = "user-identity";
      const name = document.createElement("strong");
      name.textContent = topic.title;
      const detail = document.createElement("span");
      detail.textContent = [
        `Topic #${topic.id}`,
        `${topic.reply_count ?? 0} ${topic.reply_count === 1 ? "reply" : "replies"}`,
        topic.is_private ? "private" : null,
      ].filter(Boolean).join(" · ");
      identity.append(name, detail);
      const controls = document.createElement("div");
      controls.className = "user-controls";
      controls.append(makeButton("Open", "button button-quiet", () => {
        openTopic(topic.id)
          .catch((error) => showMessage($("#my-activity-message"), messageForError(error), true));
      }));
      row.append(identity, controls);
      list.append(row);
    }
  }

  function renderMyReplies(replies) {
    const list = $("#my-replies-list");
    list.replaceChildren();
    if (!replies.length) {
      const empty = document.createElement("p");
      empty.className = "list-placeholder";
      empty.textContent = "You have not replied yet.";
      list.append(empty);
      return;
    }
    for (const reply of replies) {
      const row = document.createElement("div");
      row.className = "user-row";
      const identity = document.createElement("div");
      identity.className = "user-identity";
      const text = document.createElement("strong");
      const content = String(reply.content || "");
      text.textContent = content.length > 80 ? `${content.slice(0, 80)}…` : content;
      const detail = document.createElement("span");
      detail.textContent = `Reply #${reply.id} · topic #${reply.topic_id} · +${reply.upvote} / ${reply.downvote}`;
      identity.append(text, detail);
      const controls = document.createElement("div");
      controls.className = "user-controls";
      controls.append(makeButton("Open topic", "button button-quiet", () => {
        openTopic(reply.topic_id)
          .catch((error) => showMessage($("#my-activity-message"), messageForError(error), true));
      }));
      row.append(identity, controls);
      list.append(row);
    }
  }

  async function openTopic(topicId, options = {}) {
    const topic = await apiFetch(`/api/topic/${topicId}`);
    state.topic = topic;
    state.topicId = topic.id;
    renderTopicDetail();
    syncComposers();
    if (options.updateUrl !== false) {
      const url = new URL(window.location.href);
      if (Number(url.searchParams.get("topic")) !== topic.id) {
        url.searchParams.set("topic", String(topic.id));
        window.history.pushState({ topicId: topic.id }, "", url);
      }
    }
    markActiveTopic();
    await loadReplies(topic.id);
    if (options.scroll !== false) $("#reply-tools").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function clearTopicView({ updateUrl = true } = {}) {
    state.topic = null;
    state.topicId = null;
    state.myVotes.clear();
    renderTopicDetail();
    syncComposers();
    showMessage($("#reply-message"), "");
    $("#reply-subtitle").textContent = "Open a discussion to read and join it";
    const list = $("#reply-list");
    list.replaceChildren();
    const empty = document.createElement("p");
    empty.className = "list-placeholder";
    empty.textContent = "Replies will appear here after you open a discussion.";
    list.append(empty);
    markActiveTopic();
    if (updateUrl) {
      const url = new URL(window.location.href);
      url.searchParams.delete("topic");
      window.history.pushState({}, "", url);
    }
  }

  function toggleTopicCreateForm(show) {
    const form = $("#topic-create-form");
    form.hidden = !show;
    $("#new-topic-toggle").setAttribute("aria-expanded", String(show));
    if (show) {
      $("#topic-title").focus();
      return;
    }
    form.reset();
    state.createTags.clear();
    renderTagChoices($("#topic-create-tags"), state.createTags);
    showMessage($("#topic-create-message"), "");
  }

  function showTopicEditor() {
    const topic = state.topic;
    if (!topic) return;
    $("#topic-edit-title").value = topic.title;
    $("#topic-edit-content").value = topic.content;
    $("#topic-edit-private").checked = Boolean(topic.is_private);
    $("#topic-edit-anonymous").checked = Boolean(topic.is_anonymous);
    $("#topic-edit-form").hidden = false;
    showMessage($("#topic-edit-message"), "");
    $("#topic-edit-title").focus();
  }

  function syncComposers() {
    const user = state.currentUser;
    const signedIn = Boolean(user);
    const blocked = Boolean(user && user.is_blocked);
    const locked = Boolean(state.topic && state.topic.is_locked);

    $("#new-topic-toggle").hidden = !signedIn || blocked;
    if (!signedIn || blocked) toggleTopicCreateForm(false);
    $("#reply-create-form").hidden = !signedIn || blocked || !state.topicId || locked;
    $("#topic-locked-notice").hidden = !locked || !state.topicId;
  }

  async function runTopicAction(element, action) {
    showMessage(element, "");
    try {
      await action();
    } catch (error) {
      showMessage(element, messageForError(error), true);
    }
  }

  function makeTagAdminRow(tag) {
    const row = document.createElement("div");
    row.className = "user-row";
    const heading = document.createElement("div");
    heading.className = "user-heading";
    const name = document.createElement("strong");
    name.textContent = `#${tag.name}`;
    const status = document.createElement("span");
    status.className = `user-state${tag.status === "pending" ? " is-pending" : ""}`;
    status.textContent = tag.status === "pending" ? "Requested" : "Approved";
    heading.append(name, status);

    const controls = document.createElement("div");
    controls.className = "user-controls";
    if (tag.status === "pending") {
      controls.append(makeButton("Approve", "button button-mint", () => runTagAdminAction(async () => {
        await apiFetch(`/api/admin/tags/${tag.id}`, { method: "PATCH", body: { status: "approved" } });
        showToast(`#${tag.name} is approved.`);
      })));
    }
    controls.append(makeButton(tag.status === "pending" ? "Reject" : "Delete", "button button-danger", () => {
      runTagAdminAction(async () => {
        await apiFetch(`/api/admin/tags/${tag.id}`, { method: "DELETE" });
        showToast(tag.status === "pending" ? `Request for #${tag.name} rejected.` : `#${tag.name} deleted.`);
      });
    }));
    row.append(heading, controls);
    return row;
  }

  async function runTagAdminAction(action) {
    showMessage($("#tag-admin-message"), "");
    try {
      await action();
      await loadTagAdmin();
      await loadTags();
    } catch (error) {
      showMessage($("#tag-admin-message"), messageForError(error), true);
    }
  }

  function fillTagAdminList(list, tags, emptyText) {
    list.replaceChildren();
    if (!tags.length) {
      const empty = document.createElement("p");
      empty.className = "list-placeholder";
      empty.textContent = emptyText;
      list.append(empty);
      return;
    }
    for (const tag of tags) list.append(makeTagAdminRow(tag));
  }

  async function loadTagAdmin() {
    const tags = await apiFetch("/api/admin/tags");
    fillTagAdminList($("#tag-admin-pending"), tags.filter((tag) => tag.status === "pending"), "No tag requests right now.");
    fillTagAdminList($("#tag-admin-approved"), tags.filter((tag) => tag.status === "approved"), "No approved tags yet.");
  }

  const MEMBER_REPLY_PAGE_SIZE = 10;

  function makeMemberReplyRow(reply) {
    const row = document.createElement("div");
    row.className = "member-reply-row";
    const text = document.createElement("p");
    const plain = String(reply.content || "").replace(/\s+/g, " ").trim();
    text.textContent = plain.length > 220 ? `${plain.slice(0, 220)}…` : plain;
    const meta = document.createElement("div");
    meta.className = "member-reply-meta";
    const date = document.createElement("span");
    date.textContent = formatDate(reply.created_at);
    const votes = document.createElement("span");
    votes.textContent = `↑ ${reply.upvote} · ↓ ${reply.downvote}`;
    const open = makeButton(`Open topic #${reply.topic_id}`, "link-button", () => {
      openTopic(reply.topic_id)
        .then(() => {
          const target = document.getElementById(`reply-${reply.id}`);
          if (target) target.scrollIntoView({ behavior: "smooth", block: "center" });
        })
        .catch((error) => showToast(messageForError(error), true));
    });
    meta.append(date, votes, open);
    row.append(text, meta);
    return row;
  }

  async function showMemberReplies({ userId, username, mine = false }, page = 1) {
    const section = $("#member-replies-section");
    const list = $("#member-replies-list");
    const path = `/api/users/${userId}/replies`;
    showMessage($("#member-replies-message"), "");
    if (page === 1) {
      $("#member-replies-title").textContent = mine ? "Your replies" : `Replies by @${username}`;
      $("#member-replies-subtitle").textContent = "Loading…";
      list.replaceChildren();
      section.hidden = false;
      section.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    try {
      const payload = await apiFetch(`${path}${queryString({ page, page_size: MEMBER_REPLY_PAGE_SIZE })}`);
      $(".member-replies-more", list)?.remove();
      for (const reply of payload.items) list.append(makeMemberReplyRow(reply));
      const shown = (page - 1) * MEMBER_REPLY_PAGE_SIZE + payload.items.length;
      $("#member-replies-subtitle").textContent = `${payload.total} ${payload.total === 1 ? "reply" : "replies"}`;
      if (!payload.total) {
        const empty = document.createElement("p");
        empty.className = "list-placeholder";
        empty.textContent = mine ? "You haven’t replied to anything yet." : "No replies you can see.";
        list.append(empty);
      } else if (shown < payload.total) {
        const more = makeButton("Load more", "button button-small member-replies-more", () => {
          more.disabled = true;
          showMemberReplies({ userId, username, mine }, page + 1);
        });
        list.append(more);
      }
    } catch (error) {
      $("#member-replies-subtitle").textContent = "";
      showMessage($("#member-replies-message"), messageForError(error), true);
    }
  }

  function hideMemberReplies() {
    $("#member-replies-section").hidden = true;
    $("#member-replies-list").replaceChildren();
  }

  function openRepliesOf(userId, username) {
    const mine = Boolean(state.currentUser && state.currentUser.id === userId);
    return showMemberReplies({ userId, username, mine });
  }

  async function loadTopMembers() {
    const list = $("#top-members-list");
    try {
      const members = await apiFetch("/api/users/top-voted");
      list.replaceChildren();
      showMessage($("#top-members-message"), members.length ? "" : "Nobody has received votes yet.");
      for (const member of members) {
        const item = document.createElement("li");
        const name = state.currentUser
          ? makeButton(`@${member.username}`, "link-button", () => openRepliesOf(member.user_id, member.username))
          : document.createTextNode(`@${member.username}`);
        const stats = document.createElement("span");
        stats.className = "mono";
        stats.textContent = ` · ratio ${Number(member.ratio).toFixed(2)} (↑${member.upvotes} ↓${member.downvotes})`;
        item.append(name, stats);
        list.append(item);
      }
    } catch (error) {
      list.replaceChildren();
      showMessage($("#top-members-message"), `Could not load top members: ${messageForError(error)}`, true);
    }
  }

  async function refreshAfterAuthChange() {
    loadTopMembers();
    renderTopicDetail();
    syncComposers();
    await loadTopics();
    await loadInvitations();
    if (state.topicId) {
      await openTopic(state.topicId, { updateUrl: false, scroll: false })
        .catch(() => clearTopicView({ updateUrl: false }));
    }
  }

  const REPLY_PAGE_SIZE = 100;

  async function fetchAllReplies(topicId) {
    const replies = [];
    for (let page = 1; ; page += 1) {
      const payload = await apiFetch(`/api/topics/${topicId}/replies${queryString({ page, page_size: REPLY_PAGE_SIZE })}`);
      replies.push(...payload.items);
      if (!payload.items.length || replies.length >= payload.total) return replies;
    }
  }

  async function loadReplies(topicId) {
    const list = $("#reply-list");
    list.setAttribute("aria-busy", "true");
    try {
      const replies = await fetchAllReplies(topicId);
      list.replaceChildren();
      if (!replies.length) {
        const empty = document.createElement("p");
        empty.className = "list-placeholder";
        empty.textContent = "No replies yet. Start the conversation with a reply.";
        list.append(empty);
      } else {
        for (const reply of replies) list.append(makeReply(reply));
      }
      $("#reply-subtitle").textContent = `${replies.length} ${replies.length === 1 ? "reply" : "replies"}`;
      syncComposers();
      showMessage($("#reply-message"), "");
    } catch (error) {
      list.replaceChildren();
      const empty = document.createElement("p");
      empty.className = "list-placeholder";
      empty.textContent = "This discussion could not be opened.";
      list.append(empty);
      showMessage($("#reply-message"), messageForError(error), true);
      throw error;
    } finally {
      list.removeAttribute("aria-busy");
    }
  }

  // The confirmation link redirects to /?email_confirmed=1#login (or =0 when
  // the link is invalid or expired). Show the result once, then tidy the URL.
  function showEmailConfirmation() {
    const params = new URLSearchParams(window.location.search);
    const result = params.get("email_confirmed");
    if (result === null) return;
    params.delete("email_confirmed");
    const query = params.toString();
    window.history.replaceState(null, "", `${window.location.pathname}${query ? `?${query}` : ""}${window.location.hash}`);
    if (result === "1") {
      showMessage($("#login-message"), "Email confirmed. You can log in now.");
    } else {
      showMessage($("#login-message"), "This confirmation link is invalid or has expired.", true);
    }
  }

  function init() {
    $("#standalone-auth-slot").append($("#account-section"));
    if (new URLSearchParams(window.location.search).get("debug") === "1") {
      $("#api-debug").hidden = false;
    }
    $("#api-debug-toggle").addEventListener("click", () => {
      const button = $("#api-debug-toggle");
      const drawer = $("#api-debug-drawer");
      const isOpen = button.getAttribute("aria-expanded") !== "true";
      button.setAttribute("aria-expanded", String(isOpen));
      drawer.hidden = !isOpen;
      $("#api-debug").classList.toggle("is-open", isOpen);
    });

    $$("[data-auth-tab]").forEach((tab) => {
      tab.addEventListener("click", () => {
        window.location.hash = tab.dataset.authTab;
      });
      tab.addEventListener("keydown", (event) => {
        if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
        event.preventDefault();
        const next = tab.dataset.authTab === "login" ? "register" : "login";
        window.location.hash = next;
        $(`[data-auth-tab="${next}"]`).focus();
      });
    });

    bindForm($("#login-form"), $("#login-message"), async (data) => {
      const result = await apiFetch("/api/auth/login", {
        method: "POST",
        body: { identifier: data.get("identifier"), password: data.get("password") },
      });
      localStorage.setItem(TOKEN_KEY, result.access_token);
      state.currentUser = result.user;
      renderAuth();
      if (window.location.hash === "#login") window.location.hash = "";
      $("#login-form").reset();
      showToast(`Welcome back, ${result.user.first_name}.`);
      refreshAfterAuthChange().catch((error) => showToast(messageForError(error), true));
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
      showMessage(
        $("#login-message"),
        "Account created. Check your email for the confirmation link, then log in with your username or email.",
      );
      window.location.hash = "login";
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
      loadInvitations();
      hideMemberReplies();
      loadTopMembers();
      if (window.location.hash === "#admin" || window.location.hash === "#login" || window.location.hash === "#register" || window.location.hash === "#account") {
        window.location.hash = "";
      }
      if (state.topicId) {
        refreshAfterAuthChange().catch((error) => showMessage($("#reply-message"), messageForError(error), true));
      } else {
        loadTopics();
      }
      showToast("You’ve logged out.");
    });

    $("#delete-account-button").addEventListener("click", async () => {
      openConfirmDialog({
        title: "Delete your account?",
        description: "This permanently removes your account and cannot be undone.",
        confirmLabel: "Delete account",
        onConfirm: async () => {
          showMessage($("#account-delete-message"), "");
          await apiFetch("/api/users/me", { method: "DELETE" });
          localStorage.removeItem(TOKEN_KEY);
          state.currentUser = null;
          state.myVotes.clear();
          renderAuth();
          clearTopicView();
          loadTopics();
          showToast("Your account has been deleted.");
        },
      });
    });

    bindForm($("#directory-search-form"), $("#directory-message"), async () => searchUsers());

    const myActivity = $("#my-activity");
    myActivity.addEventListener("toggle", () => {
      if (myActivity.open) loadMyActivity();
    });

    const closeAccountMenu = () => {
      $("#account-menu").hidden = true;
      $("#auth-pill").setAttribute("aria-expanded", "false");
    };
    $("#auth-pill").addEventListener("click", () => {
      const menu = $("#account-menu");
      const open = menu.hidden;
      menu.hidden = !open;
      $("#auth-pill").setAttribute("aria-expanded", String(open));
      if (open) $("#account-menu-profile").focus();
    });
    $("#account-menu-profile").addEventListener("click", () => {
      closeAccountMenu();
      window.location.hash = "account";
    });
    $("#account-menu-logout").addEventListener("click", () => {
      closeAccountMenu();
      $("#logout-button").click();
    });
    document.addEventListener("click", (event) => {
      if (!$("#account-menu").hidden && !event.target.closest("#auth-pill, #account-menu")) closeAccountMenu();
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !$("#account-menu").hidden) {
        closeAccountMenu();
        $("#auth-pill").focus();
      }
    });

    $("#new-topic-toggle").addEventListener("click", () => {
      toggleTopicCreateForm($("#topic-create-form").hidden);
    });
    $("#topic-create-cancel").addEventListener("click", () => toggleTopicCreateForm(false));

    bindForm($("#topic-create-form"), $("#topic-create-message"), async (data) => {
      const chosenTags = [...state.createTags];
      const topic = await apiFetch("/api/topic/create", {
        method: "POST",
        body: {
          title: data.get("title"),
          content: data.get("content"),
          is_private: data.get("is_private") === "on",
          is_anonymous: data.get("is_anonymous") === "on",
        },
      });
      if (chosenTags.length) {
        try {
          await apiFetch(`/api/topics/${topic.id}/tags`, {
            method: "PUT",
            body: { tags: chosenTags },
          });
        } catch (error) {
          // The topic exists either way; a rejected tag should not lose the post.
          showToast(`Topic published, but the tags were not saved: ${messageForError(error)}`, true);
        }
      }
      toggleTopicCreateForm(false);
      await loadTopics();
      await openTopic(topic.id);
      showToast("Discussion published.");
    });

    bindForm($("#topic-tag-form"), $("#topic-tag-message"), async () => {
      if (!state.topic) throw new Error("Open a discussion before editing its tags.");
      const tags = [...state.editTags];
      if (!tags.length) throw new Error("Pick at least one tag.");
      const saved = await apiFetch(`/api/topics/${state.topic.id}/tags`, {
        method: "PUT",
        body: { tags },
      });
      state.topic.tags = (Array.isArray(saved) ? saved : []).map((tag) => tag.name);
      toggleTagForm(false);
      renderTopicDetail();
      await loadTopics();
      showToast("Tags updated.");
    });

    $("#topic-tag-cancel").addEventListener("click", () => toggleTagForm(false));

    $("#tag-request-toggle").addEventListener("click", () => {
      toggleTagRequestForm($("#tag-request-form").hidden);
    });
    $("#tag-request-cancel").addEventListener("click", () => toggleTagRequestForm(false));

    bindForm($("#tag-request-form"), $("#tag-request-message"), async (data) => {
      const name = String(data.get("name") || "").trim();
      if (!name) throw new Error("Enter a tag name.");
      await apiFetch("/api/tags/requests", {
        method: "POST",
        body: { name },
      });
      toggleTagRequestForm(false);
      showToast(`Requested “${name}”. An admin has to approve it.`);
    });

    $("#topic-edit-cancel").addEventListener("click", () => {
      $("#topic-edit-form").hidden = true;
      showMessage($("#topic-edit-message"), "");
    });

    bindForm($("#topic-invite-form"), $("#topic-invite-message"), async (data) => {
      if (!state.topicId) throw new Error("Open a private discussion before inviting members.");
      const query = String(data.get("q") || "").trim();
      if (!query) throw new Error("Enter a name, username, or member ID.");
      const payload = await apiFetch(`/api/users${queryString({ q: query, page: 1, page_size: 5 })}`);
      renderInviteResults(Array.isArray(payload.items) ? payload.items : [], state.topicId);
    });

    $("#topic-invite-cancel").addEventListener("click", () => toggleInviteForm(false));

    bindForm($("#topic-edit-form"), $("#topic-edit-message"), async (data) => {
      if (!state.topic) throw new Error("Open a discussion before editing it.");
      const updated = await apiFetch(`/api/topic/edit/${state.topic.id}`, {
        method: "PATCH",
        body: {
          title: data.get("title"),
          content: data.get("content"),
          is_private: data.get("is_private") === "on",
          is_anonymous: data.get("is_anonymous") === "on",
        },
      });
      state.topic = updated;
      $("#topic-edit-form").hidden = true;
      renderTopicDetail();
      syncComposers();
      await loadTopics();
      showToast("Discussion updated.");
    });

    $("#topic-search-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      await applySearch($("#topic-search").value.trim());
    });

    $("#feed-sort").addEventListener("change", () => {
      state.topicSort = $("#feed-sort").value;
      state.topicPage = 1;
      loadTopics();
    });

    $("#feed-prev").addEventListener("click", () => {
      if (state.topicPage <= 1) return;
      state.topicPage -= 1;
      loadTopics();
    });

    $("#feed-next").addEventListener("click", () => {
      state.topicPage += 1;
      loadTopics();
    });

    // Typing searches the server (title + content), debounced so we do not fire
    // a request per keystroke. "search" fires on the native clear button.
    let searchTimer = null;
    $("#topic-search").addEventListener("input", () => {
      window.clearTimeout(searchTimer);
      searchTimer = window.setTimeout(() => {
        state.topicQuery = $("#topic-search").value.trim();
        state.topicPage = 1;
        loadTopics();
      }, 300);
    });

    $("#topic-search").addEventListener("search", () => {
      window.clearTimeout(searchTimer);
      state.topicQuery = $("#topic-search").value.trim();
      state.topicPage = 1;
      loadTopics();
    });

    bindForm($("#reply-create-form"), $("#reply-compose-message"), async (data) => {
      if (!state.topicId) throw new Error("Open a discussion before posting a reply.");
      await apiFetch(`/api/topics/${state.topicId}/replies`, {
        method: "POST",
        body: { content: data.get("content") },
      });
      $("#reply-create-form").reset();
      showToast("Your reply has been posted.");
      await loadReplies(state.topicId);
    });

    $("#member-replies-close").addEventListener("click", hideMemberReplies);
    bindForm($("#tag-admin-create-form"), $("#tag-admin-message"), async (data) => {
      const tag = await apiFetch("/api/admin/tags", { method: "POST", body: { name: data.get("name") } });
      $("#tag-admin-create-form").reset();
      showToast(`#${tag.name} added.`);
      await loadTagAdmin();
      await loadTags();
    });

    renderAuth();
    loadTags();
    loadStats();
    loadTopMembers();
    loadTopics();
    const initialTopic = Number(new URLSearchParams(window.location.search).get("topic"));
    if (Number.isSafeInteger(initialTopic) && initialTopic > 0) {
      openTopic(initialTopic, { updateUrl: false, scroll: false }).catch((error) => {
        showMessage($("#reply-message"), messageForError(error), true);
      });
    }
    showEmailConfirmation();
    window.addEventListener("hashchange", applyStandaloneView);
    applyStandaloneView();
    window.addEventListener("popstate", () => {
      const topicId = Number(new URLSearchParams(window.location.search).get("topic"));
      if (Number.isSafeInteger(topicId) && topicId > 0) {
        openTopic(topicId, { updateUrl: false, scroll: false }).catch((error) => {
          showMessage($("#reply-message"), messageForError(error), true);
        });
      } else {
        clearTopicView({ updateUrl: false });
      }
    });
    restoreSession().catch((error) => showToast(messageForError(error), true));
  }

  document.addEventListener("DOMContentLoaded", init);
})();
