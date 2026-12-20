(() => {
  const catalogUrl = "catalog.json";
  const membersUrl = "members.json";
  const BOARD_KEY = "nojutsu-board";
  const LEGACY_GOAL_KEY = "nojutsu-goals";
  const CAPTIONS = {
    spring: "Spring arc",
    summer: "Summer arc",
    autumn: "Autumn arc",
    winter: "Winter arc",
    newyear: "New year arc",
    valentine: "Heart arc",
    stpatrick: "Luck arc",
    easter: "Spring arc",
    july4: "Liberty arc",
    halloween: "Night arc",
    thanksgiving: "Harvest arc",
    christmas: "Winter arc",
    default: "Household arc",
  };

  const board = document.getElementById("board");
  const paths = document.getElementById("paths");
  const heroWelcome = document.getElementById("hero-welcome");
  const heroHousehold = document.getElementById("hero-household");
  const themeToggle = document.getElementById("theme-toggle");
  const seasonToggle = document.getElementById("season-toggle");
  const heroCaption = document.getElementById("hero-caption");
  const postDialog = document.getElementById("post-dialog");
  const postForm = document.getElementById("post-form");
  const postKind = document.getElementById("post-kind");
  const postTitle = document.getElementById("post-title");
  const postCopy = document.getElementById("post-copy");
  const postNameLabel = document.getElementById("post-name-label");
  const postOwner = document.getElementById("post-owner");
  const postSubmit = document.getElementById("post-submit");
  const snow = document.getElementById("snow");
  const holidayFx = document.getElementById("holiday-fx");
  const holidayTrim = document.getElementById("holiday-trim");
  const SEASON_FX = {
    newyear: ["spark"],
    valentine: ["heart"],
    stpatrick: ["shamrock"],
    easter: ["bunny"],
    july4: ["spark", "star"],
    halloween: ["bat", "pumpkin"],
    thanksgiving: ["leaf"],
    spring: ["blossom"],
    summer: ["firefly"],
    autumn: ["leaf"],
  };
  const SEASON_TRIM = {
    newyear: ["burst"],
    valentine: ["heart"],
    stpatrick: ["shamrock"],
    easter: ["bunny"],
    july4: ["flag", "burst"],
    halloween: ["bat", "pumpkin"],
    thanksgiving: ["leaf"],
    spring: ["blossom"],
    summer: ["sun"],
    autumn: ["leaf"],
    winter: ["snowflake"],
  };

  const memberNames = new Map();
  let catalogDoc = { paths: [], sections: [] };
  let membersDoc = { members: [] };
  let boardState = readBoardState();
  let countdownTimer = 0;

  function esc(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function emptyKind() {
    return { posted: [], checks: {}, extraTasks: {} };
  }

  function normalizeKind(value) {
    if (!value || typeof value !== "object") return emptyKind();
    return {
      posted: Array.isArray(value.posted) ? value.posted : [],
      checks: value.checks && typeof value.checks === "object" ? value.checks : {},
      extraTasks: value.extraTasks && typeof value.extraTasks === "object" ? value.extraTasks : {},
    };
  }

  function readBoardState() {
    try {
      const parsed = JSON.parse(localStorage.getItem(BOARD_KEY) || "null");
      if (parsed && typeof parsed === "object") {
        return {
          goals: normalizeKind(parsed.goals),
          projects: normalizeKind(parsed.projects),
        };
      }
      const legacy = JSON.parse(localStorage.getItem(LEGACY_GOAL_KEY) || "null");
      if (legacy) {
        return { goals: normalizeKind(legacy), projects: emptyKind() };
      }
    } catch (_) {
      /* ignore */
    }
    return { goals: emptyKind(), projects: emptyKind() };
  }

  function writeBoardState() {
    try {
      localStorage.setItem(BOARD_KEY, JSON.stringify(boardState));
    } catch (_) {
      /* ignore */
    }
  }

  function kindState(kind) {
    return boardState[kind] || emptyKind();
  }

  function slug(value) {
    return String(value || "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "")
      .slice(0, 40) || "item";
  }

  function todayStamp() {
    const now = new Date();
    const month = String(now.getMonth() + 1).padStart(2, "0");
    const day = String(now.getDate()).padStart(2, "0");
    return `${now.getFullYear()}-${month}-${day}`;
  }

  function dueEnd(due) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(String(due || ""))) return null;
    const end = new Date(`${due}T23:59:59`);
    return Number.isNaN(end.getTime()) ? null : end;
  }

  function countdownParts(due) {
    const end = dueEnd(due);
    if (!end) return null;
    const delta = end.getTime() - Date.now();
    const overdue = delta < 0;
    const total = Math.abs(delta);
    return {
      overdue,
      days: Math.floor(total / 86400000),
      hours: Math.floor((total % 86400000) / 3600000),
      minutes: Math.floor((total % 3600000) / 60000),
      seconds: Math.floor((total % 60000) / 1000),
    };
  }

  function countdownMarkup(due) {
    const parts = countdownParts(due);
    if (!parts) return "";
    const state = parts.overdue ? "overdue" : "running";
    const label = parts.overdue ? "Overdue by" : "Time left";
    return `
      <p class="goal-due">${esc(label)} · complete by ${esc(due)}</p>
      <div class="countdown" data-due="${esc(due)}" data-state="${state}" role="timer" aria-label="${esc(label)}">
        <span><b>${parts.days}</b><small>Days</small></span>
        <span><b>${String(parts.hours).padStart(2, "0")}</b><small>Hours</small></span>
        <span><b>${String(parts.minutes).padStart(2, "0")}</b><small>Mins</small></span>
        <span><b>${String(parts.seconds).padStart(2, "0")}</b><small>Secs</small></span>
      </div>`;
  }

  function ownerChips(owners = []) {
    return owners
      .map((id) => `<span class="chip">${esc(memberNames.get(id) || id)}</span>`)
      .join("");
  }

  function tagChips(tags = []) {
    return tags.map((tag) => `<span class="chip">#${esc(tag)}</span>`).join("");
  }

  function catalogItems(kind) {
    const section = (catalogDoc.sections || []).find((item) => item.id === kind);
    const state = kindState(kind);
    return (section?.items || []).map((item) => {
      const seeded = (item.tasks || []).map((task, index) => {
        const id = task.id || `task-${index + 1}`;
        return {
          id,
          text: task.text || "",
          done: Boolean(state.checks[item.id]?.[id] ?? task.done),
        };
      });
      const extras = (state.extraTasks[item.id] || []).map((task) => ({
        id: task.id,
        text: task.text || "",
        done: Boolean(task.done),
      }));
      return { ...item, source: "catalog", tasks: [...seeded, ...extras] };
    });
  }

  function allItems(kind) {
    return [...catalogItems(kind), ...(kindState(kind).posted || [])];
  }

  function itemStatus(item) {
    const tasks = item.tasks || [];
    if (tasks.length && tasks.every((task) => task.done)) return "done";
    const parts = countdownParts(item.due);
    if (parts?.overdue) return "paused";
    return item.status || "active";
  }

  function renderPaths(list = []) {
    paths.innerHTML = list
      .map((path) => {
        const external = String(path.target || "").startsWith("http");
        const rel = external ? ' rel="noopener" target="_blank"' : "";
        return `
      <a class="path" href="${esc(path.target)}"${rel}>
        <h3>${esc(path.title)}</h3>
        <p>${esc(path.body)}</p>
      </a>`;
      })
      .join("");
  }

  function renderItem(item) {
    const link =
      item.url && item.linkLabel
        ? `<a class="item-link" href="${esc(item.url)}" ${
            String(item.url).startsWith("http") ? 'rel="noopener" target="_blank"' : ""
          }>${esc(item.linkLabel)}</a>`
        : "";
    return `
      <article class="item">
        <div class="item-top">
          <h3>${esc(item.name)}</h3>
          <span class="status" data-status="${esc(item.status || "active")}">${esc(item.status || "active")}</span>
        </div>
        <p>${esc(item.blurb || "")}</p>
        <div class="meta-row">
          ${ownerChips(item.owners)}
          ${tagChips(item.tags)}
        </div>
        ${link}
      </article>`;
  }

  function renderCard(kind, item) {
    const status = itemStatus(item);
    const tasks = item.tasks || [];
    const doneCount = tasks.filter((task) => task.done).length;
    const checklist = tasks.length
      ? `<ul class="checklist">${tasks
          .map(
            (task) => `
        <li>
          <label>
            <input type="checkbox" data-kind="${esc(kind)}" data-goal="${esc(item.id)}" data-task="${esc(task.id)}" ${
              task.done ? "checked" : ""
            } />
            <span class="${task.done ? "done" : ""}">${esc(task.text)}</span>
          </label>
        </li>`
          )
          .join("")}</ul>`
      : "";
    const progress = tasks.length ? `<p class="goal-progress">${doneCount} of ${tasks.length} tasks done</p>` : "";
    const link =
      item.url && item.linkLabel
        ? `<a class="item-link" href="${esc(item.url)}" ${
            String(item.url).startsWith("http") ? 'rel="noopener" target="_blank"' : ""
          }>${esc(item.linkLabel)}</a>`
        : "";
    const remove =
      item.source === "local"
        ? `<button type="button" class="ghost-btn" data-remove-kind="${esc(kind)}" data-remove-goal="${esc(item.id)}">Remove</button>`
        : "";
    return `
      <article class="goal-card" data-goal-card="${esc(item.id)}">
        <div class="item-top">
          <h3>${esc(item.name)}</h3>
          <span class="status" data-status="${esc(status)}">${esc(status)}</span>
        </div>
        <p>${esc(item.blurb || "")}</p>
        ${countdownMarkup(item.due)}
        ${progress}
        ${checklist}
        <div class="goal-task-add">
          <input type="text" maxlength="80" data-kind="${esc(kind)}" data-add-task="${esc(item.id)}" placeholder="Add a task" />
          <button type="button" class="ghost-btn" data-kind="${esc(kind)}" data-add-task-btn="${esc(item.id)}">Add</button>
        </div>
        <div class="meta-row">
          ${ownerChips(item.owners)}
          ${tagChips(item.tags)}
          ${item.source === "local" ? '<span class="chip">Posted here</span>' : ""}
        </div>
        ${link}
        <div class="goal-actions">${remove}</div>
      </article>`;
  }

  function sectionHead(section, kind) {
    const plus =
      kind === "projects" || kind === "goals"
        ? `<button type="button" class="plus-btn" data-open-post="${esc(kind)}" aria-label="Post a ${
            kind === "goals" ? "goal" : "project"
          }">+</button>`
        : "";
    return `
      <div class="section-head">
        <div>
          <h2>${esc(section.title)}</h2>
          <p class="section-sub">${esc(section.subtitle || "")}</p>
        </div>
        ${plus}
      </div>`;
  }

  function renderSections(sections = []) {
    board.innerHTML = sections
      .map((section) => {
        if (section.id === "goals" || section.id === "projects") {
          return `
        <section class="board-section" id="section-${esc(section.id)}">
          ${sectionHead(section, section.id)}
          <div class="goal-grid" data-grid="${esc(section.id)}">${renderKindGrid(section.id)}</div>
        </section>`;
        }

        const items = (section.items || []).map(renderItem).join("");
        return `
        <section class="board-section" id="section-${esc(section.id)}">
          ${sectionHead(section, section.id)}
          <div class="item-grid">${items}</div>
        </section>`;
      })
      .join("");
  }

  function emptyBoard(kind) {
    const noun = kind === "goals" ? "goal" : "project";
    return `<p class="empty-board">Nothing posted yet. Use + to add a ${esc(noun)}.</p>`;
  }

  function renderKindGrid(kind) {
    const items = allItems(kind);
    if (!items.length) return emptyBoard(kind);
    return items.map((item) => renderCard(kind, item)).join("");
  }

  function refreshKind(kind) {
    const grid = board.querySelector(`[data-grid="${kind}"]`);
    if (!grid) {
      renderBoard();
      return;
    }
    grid.innerHTML = renderKindGrid(kind);
    tickCountdowns();
  }

  function renderBoard() {
    renderPaths(catalogDoc.paths || []);
    renderSections(catalogDoc.sections || []);
    tickCountdowns();
  }

  function syncScrollPadding() {
    const header = document.querySelector(".top");
    if (!header) return;
    const pad = Math.ceil(header.getBoundingClientRect().height) + 12;
    document.documentElement.style.scrollPaddingTop = `${pad}px`;
  }

  function restoreHash() {
    const id = decodeURIComponent(location.hash.slice(1));
    if (!id) return;
    const run = () => {
      const target = document.getElementById(id);
      if (!target) return;
      syncScrollPadding();
      const header = document.querySelector(".top");
      const pad = (header ? header.getBoundingClientRect().height : 0) + 12;
      const top = window.scrollY + target.getBoundingClientRect().top - pad;
      const html = document.documentElement;
      const prev = html.style.scrollBehavior;
      html.style.scrollBehavior = "auto";
      html.scrollTop = Math.max(0, top);
      html.style.scrollBehavior = prev;
    };
    requestAnimationFrame(() => requestAnimationFrame(run));
  }

  function tickCountdowns() {
    document.querySelectorAll(".countdown[data-due]").forEach((node) => {
      const parts = countdownParts(node.getAttribute("data-due"));
      if (!parts) return;
      node.dataset.state = parts.overdue ? "overdue" : "running";
      const values = [parts.days, parts.hours, parts.minutes, parts.seconds];
      node.querySelectorAll("b").forEach((cell, index) => {
        cell.textContent = index === 0 ? String(values[index]) : String(values[index]).padStart(2, "0");
      });
      const due = node.closest(".goal-card")?.querySelector(".goal-due");
      if (due) {
        due.textContent = `${parts.overdue ? "Overdue by" : "Time left"} · complete by ${node.getAttribute("data-due")}`;
      }
    });
  }

  function resetTaskRows() {
    const rows = document.getElementById("goal-task-rows");
    if (!rows) return;
    rows.innerHTML = `
      <div class="goal-task-row">
        <input name="task" type="text" maxlength="80" required placeholder="First task" />
        <button type="button" class="ghost-btn" data-remove-task>Remove</button>
      </div>`;
  }

  function addTaskRow() {
    const rows = document.getElementById("goal-task-rows");
    if (!rows) return;
    const row = document.createElement("div");
    row.className = "goal-task-row";
    row.innerHTML = `
      <input name="task" type="text" maxlength="80" placeholder="Next task" />
      <button type="button" class="ghost-btn" data-remove-task>Remove</button>`;
    rows.append(row);
    row.querySelector("input")?.focus();
  }

  function fillOwners() {
    if (!postOwner) return;
    postOwner.innerHTML = (membersDoc.members || [])
      .map((member) => `<option value="${esc(member.id)}">${esc(member.name)}</option>`)
      .join("");
  }

  function openPost(kind) {
    if (!postDialog || !postForm) return;
    const isGoal = kind === "goals";
    postKind.value = kind;
    postTitle.textContent = isGoal ? "Post a goal" : "Post a project";
    postCopy.textContent = isGoal
      ? "Give the goal a finish date and a checklist."
      : "Give the project a finish date and a checklist.";
    postNameLabel.textContent = isGoal ? "Goal" : "Project";
    postSubmit.textContent = isGoal ? "Post goal" : "Post project";
    postForm.reset();
    postKind.value = kind;
    postForm.due.value = todayStamp();
    fillOwners();
    resetTaskRows();
    postDialog.showModal();
    postForm.name.focus();
  }

  function closePost() {
    postDialog?.close();
  }

  function postItem(form) {
    const data = new FormData(form);
    const kind = String(data.get("kind") || "goals");
    if (kind !== "goals" && kind !== "projects") return;
    const name = String(data.get("name") || "").trim();
    const due = String(data.get("due") || "").trim();
    const blurb = String(data.get("blurb") || "").trim();
    const owner = String(data.get("owner") || "household").trim();
    const tasks = [...form.querySelectorAll('input[name="task"]')]
      .map((input) => String(input.value || "").trim())
      .filter(Boolean)
      .map((text, index) => ({ id: `task-${index + 1}`, text, done: false }));
    if (!name || !dueEnd(due) || !tasks.length) return;
    kindState(kind).posted.push({
      id: `local-${slug(name)}-${Date.now()}`,
      name,
      blurb,
      due,
      status: "active",
      owners: [owner],
      tags: ["posted"],
      tasks,
      source: "local",
    });
    writeBoardState();
    closePost();
    refreshKind(kind);
    document.getElementById(`section-${kind}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function toggleTask(kind, itemId, taskId, done) {
    const state = kindState(kind);
    const posted = state.posted.find((item) => item.id === itemId);
    if (posted) {
      const task = (posted.tasks || []).find((item) => item.id === taskId);
      if (task) task.done = done;
    } else {
      const extra = (state.extraTasks[itemId] || []).find((item) => item.id === taskId);
      if (extra) extra.done = done;
      else {
        state.checks[itemId] = state.checks[itemId] || {};
        state.checks[itemId][taskId] = done;
      }
    }
    writeBoardState();
    refreshKind(kind);
  }

  function addItemTask(kind, itemId, text) {
    const value = String(text || "").trim();
    if (!value) return;
    const state = kindState(kind);
    const posted = state.posted.find((item) => item.id === itemId);
    const task = { id: `task-${Date.now()}`, text: value, done: false };
    if (posted) {
      posted.tasks = posted.tasks || [];
      posted.tasks.push(task);
    } else {
      state.extraTasks[itemId] = state.extraTasks[itemId] || [];
      state.extraTasks[itemId].push(task);
    }
    writeBoardState();
    refreshKind(kind);
  }

  function removeItem(kind, itemId) {
    const state = kindState(kind);
    state.posted = state.posted.filter((item) => item.id !== itemId);
    writeBoardState();
    refreshKind(kind);
  }

  function paintSnow() {
    if (!snow || snow.childElementCount) return;
    const flakes = window.matchMedia("(max-width: 820px)").matches ? 28 : 52;
    for (let i = 0; i < flakes; i += 1) {
      const flake = document.createElement("span");
      flake.className = "flake";
      flake.style.setProperty("--x", `${Math.random() * 100}%`);
      flake.style.setProperty("--size", `${5 + Math.random() * 11}px`);
      flake.style.setProperty("--delay", `${-Math.random() * 14}s`);
      flake.style.setProperty("--dur", `${7 + Math.random() * 9}s`);
      flake.style.setProperty("--drift", `${-42 + Math.random() * 84}px`);
      flake.style.setProperty("--spin", `${Math.random() > 0.5 ? 1 : -1}`);
      snow.append(flake);
    }
  }

  function paintSeasonDecor(season) {
    const mobile = window.matchMedia("(max-width: 820px)").matches;
    const trimKinds = SEASON_TRIM[season] || [];
    if (holidayTrim) {
      holidayTrim.replaceChildren();
      if (trimKinds.length) {
        const bits = mobile ? 9 : 16;
        for (let i = 0; i < bits; i += 1) {
          const bit = document.createElement("span");
          bit.className = `trim-bit trim-${trimKinds[i % trimKinds.length]}`;
          bit.style.setProperty("--i", String(i));
          holidayTrim.append(bit);
        }
      }
    }
    if (!holidayFx) return;
    holidayFx.replaceChildren();
    const kinds = SEASON_FX[season] || [];
    kinds.forEach((kind) => {
      const count =
        kind === "spark" ? (mobile ? 12 : 22) : kind === "bunny" || kind === "pumpkin" ? (mobile ? 8 : 12) : mobile ? 12 : 18;
      for (let i = 0; i < count; i += 1) {
        const bit = document.createElement("span");
        bit.className = `fx fx-${kind}`;
        bit.style.setProperty("--x", `${6 + Math.random() * 88}%`);
        bit.style.setProperty("--y", `${kind === "bunny" ? 58 + Math.random() * 28 : 8 + Math.random() * 70}%`);
        bit.style.setProperty("--size", `${kind === "bunny" || kind === "pumpkin" ? 18 + Math.random() * 14 : 10 + Math.random() * 16}px`);
        bit.style.setProperty("--delay", `${-Math.random() * 8}s`);
        bit.style.setProperty(
          "--dur",
          `${kind === "spark" || kind === "star" ? 2.2 + Math.random() * 2.4 : kind === "bunny" ? 3.2 + Math.random() * 2.4 : 7 + Math.random() * 8}s`
        );
        bit.style.setProperty("--drift", `${-48 + Math.random() * 96}px`);
        bit.style.setProperty("--spin", `${Math.random() > 0.5 ? 1 : -1}`);
        bit.style.setProperty("--hue", String(i % 3));
        holidayFx.append(bit);
      }
    });
  }

  function labelControls(state) {
    const modeLabel = { system: "System", light: "Light", dark: "Dark" };
    const labels = window.NojutsuTheme?.SEASON_LABELS || {};
    if (themeToggle) {
      themeToggle.textContent = modeLabel[state.mode] || "Theme";
      themeToggle.setAttribute("aria-label", `Theme: ${modeLabel[state.mode] || state.mode}`);
    }
    if (seasonToggle) {
      const calendar = window.NojutsuTheme?.calendarSeason?.() || state.season;
      const autoLabel = `Auto · ${labels[calendar] || calendar}`;
      seasonToggle.innerHTML = (window.NojutsuTheme?.SEASON_CHOICES || ["auto"])
        .map((choice) => {
          const text = choice === "auto" ? autoLabel : labels[choice] || choice;
          return `<option value="${esc(choice)}" ${choice === state.choice ? "selected" : ""}>${esc(text)}</option>`;
        })
        .join("");
      seasonToggle.setAttribute("aria-label", `Season theme: ${state.choice === "auto" ? autoLabel : labels[state.choice] || state.choice}`);
    }
    if (heroCaption) heroCaption.textContent = CAPTIONS[state.season] || "Household arc";
    paintSeasonDecor(state.season);
    syncScrollPadding();
  }

  function cycleTheme() {
    const state = window.NojutsuTheme?.cycleMode() || { mode: "system", choice: "auto", season: "default" };
    labelControls(state);
  }

  function changeSeason() {
    const state = window.NojutsuTheme?.setSeason(seasonToggle.value) || {
      mode: "system",
      choice: "auto",
      season: "default",
    };
    labelControls(state);
  }

  async function boot() {
    const [catalog, members] = await Promise.all([
      fetch(catalogUrl).then((r) => r.json()),
      fetch(membersUrl).then((r) => r.json()),
    ]);
    catalogDoc = catalog;
    membersDoc = members;
    (membersDoc.members || []).forEach((m) => memberNames.set(m.id, m.name));

    if (membersDoc.household) heroHousehold.textContent = `${membersDoc.household} household`;
    if (membersDoc.blurb) heroWelcome.textContent = membersDoc.blurb;
    else if (catalog.welcome) heroWelcome.textContent = catalog.welcome;

    paintSnow();
    renderBoard();
    syncScrollPadding();
    restoreHash();
    window.addEventListener("load", restoreHash, { once: true });
    if (!countdownTimer) countdownTimer = window.setInterval(tickCountdowns, 1000);
  }

  postForm?.addEventListener("submit", (event) => {
    event.preventDefault();
    postItem(postForm);
  });

  document.getElementById("post-close")?.addEventListener("click", closePost);
  document.getElementById("add-task-row")?.addEventListener("click", addTaskRow);

  postForm?.addEventListener("click", (event) => {
    const target = event.target.closest("button");
    if (!target?.hasAttribute("data-remove-task")) return;
    const rows = document.querySelectorAll("#goal-task-rows .goal-task-row");
    if (rows.length > 1) target.closest(".goal-task-row")?.remove();
  });

  board?.addEventListener("click", (event) => {
    const open = event.target.closest("[data-open-post]");
    if (open) {
      openPost(open.getAttribute("data-open-post"));
      return;
    }
    const target = event.target.closest("button");
    if (!target) return;
    const addId = target.getAttribute("data-add-task-btn");
    if (addId) {
      const kind = target.getAttribute("data-kind") || "goals";
      const input = board.querySelector(`input[data-add-task="${CSS.escape(addId)}"][data-kind="${CSS.escape(kind)}"]`);
      addItemTask(kind, addId, input?.value);
    }
    const removeId = target.getAttribute("data-remove-goal");
    if (removeId) removeItem(target.getAttribute("data-remove-kind") || "goals", removeId);
  });

  board?.addEventListener("change", (event) => {
    const input = event.target;
    if (!(input instanceof HTMLInputElement) || input.type !== "checkbox") return;
    const goalId = input.getAttribute("data-goal");
    const taskId = input.getAttribute("data-task");
    const kind = input.getAttribute("data-kind") || "goals";
    if (goalId && taskId) toggleTask(kind, goalId, taskId, input.checked);
  });

  board?.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    const input = event.target;
    if (!(input instanceof HTMLInputElement) || !input.hasAttribute("data-add-task")) return;
    event.preventDefault();
    addItemTask(input.getAttribute("data-kind") || "goals", input.getAttribute("data-add-task"), input.value);
  });

  themeToggle?.addEventListener("click", cycleTheme);
  seasonToggle?.addEventListener("change", changeSeason);
  window.addEventListener("hashchange", restoreHash);
  window.addEventListener("resize", syncScrollPadding);
  labelControls(window.NojutsuTheme?.apply() || { mode: "system", choice: "auto", season: "default" });

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("sw.js").catch(() => {});
    });
  }

  boot().catch((err) => {
    board.innerHTML = `<p class="section-sub">Could not load catalog: ${esc(err.message)}</p>`;
  });
})();
