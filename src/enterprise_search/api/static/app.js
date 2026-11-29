const EXAMPLES = {
  answerable: [
    { label: "RITE sample size", question: "What is the recommended sample size for testing using the RITE method?" },
    {
      label: "Alphabet FX risk",
      question:
        "What risks does Alphabet Inc. face related to foreign currency exchange rates according to their 10-K filing for the period ending December 31, 2024?",
    },
    { label: "GDPR Article 41", question: "What must a body demonstrate to avoid a conflict of interest according to Article 41 of the GDPR?" },
    { label: "UniFi gateway", question: "Ubiquiti Networks USG security gateway for home and business" },
  ],
  refuse: [
    { label: "Tesla revenue", question: "What was Tesla's total revenue in fiscal year 2024?" },
    { label: "World Cup winner", question: "Who won the 2022 FIFA World Cup?" },
    { label: "Docker Swarm vs Compose", question: "What is the difference between Docker Swarm and Docker Compose?" },
  ],
  acl: [
    {
      label: "Cassandra, as carol-eng",
      question: "What does the output look like when validating a Cassandra StatefulSet?",
      user: "carol-eng",
    },
    {
      label: "Cassandra, as alice-hr",
      question: "What does the output look like when validating a Cassandra StatefulSet?",
      user: "alice-hr",
    },
  ],
};

const GROUP_CLASS = {
  Everyone: "chip-everyone",
  HR: "chip-hr",
  Finance: "chip-finance",
  Engineering: "chip-engineering",
  Compliance: "chip-compliance",
  Product: "chip-product",
};

const state = {
  health: "checking", // "checking" | "ok" | "unreachable"
  users: [],
  activeUser: "admin-all",
  compareUser: "",
  question: "",
  rerank: false,
  howItWorksOpen: false,

  status: "idle", // "idle" | "searching" | "streaming" | "done" | "refused" | "error" | "cancelled"
  startedAt: null,
  elapsedMs: 0,
  answerText: "",
  citations: [],
  done: null,
  errorMessage: "",
  abortController: null,
  expandedAlsoIn: new Set(),

  compareRun: null, // { user, status, startedAt, elapsedMs, answerText, citations, done, errorMessage }
};

const els = {
  offlineBanner: document.getElementById("offlineBanner"),
  healthDot: document.getElementById("healthDot"),
  healthLabel: document.getElementById("healthLabel"),
  userGrid: document.getElementById("userGrid"),
  selectedUserSummary: document.getElementById("selectedUserSummary"),
  sidebarDisclosure: document.querySelector(".sidebar-disclosure"),
  askForm: document.getElementById("askForm"),
  questionInput: document.getElementById("questionInput"),
  rerankToggle: document.getElementById("rerankToggle"),
  compareSelect: document.getElementById("compareSelect"),
  charCounter: document.getElementById("charCounter"),
  askBtn: document.getElementById("askBtn"),
  chipsAnswerable: document.getElementById("chipsAnswerable"),
  chipsRefuse: document.getElementById("chipsRefuse"),
  chipsAcl: document.getElementById("chipsAcl"),
  resultsSection: document.getElementById("resultsSection"),
  answerColumn: document.getElementById("answerColumn"),
  sourcesColumn: document.getElementById("sourcesColumn"),
  answerEmptyState: document.getElementById("answerEmptyState"),
  sourcesEmptyState: document.getElementById("sourcesEmptyState"),
  howItWorksBtn: document.getElementById("howItWorksBtn"),
  howModal: document.getElementById("howModal"),
  howCloseBtn: document.getElementById("howCloseBtn"),
};

let timerInterval = null;
let rafPending = false;

function createSvgCheck() {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("width", "10");
  svg.setAttribute("height", "10");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "3.5");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  const poly = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
  poly.setAttribute("points", "20 6 9 17 4 12");
  svg.appendChild(poly);
  return svg;
}

function renderHealth() {
  els.healthDot.classList.remove("is-ok", "is-bad");
  if (state.health === "ok") {
    els.healthDot.classList.add("is-ok");
    els.healthLabel.textContent = "API connected";
    els.offlineBanner.hidden = true;
  } else if (state.health === "unreachable") {
    els.healthDot.classList.add("is-bad");
    els.healthLabel.textContent = "API unreachable";
    els.offlineBanner.hidden = false;
  } else {
    els.healthLabel.textContent = "Checking API…";
    els.offlineBanner.hidden = true;
  }
}

function renderUsers() {
  els.userGrid.replaceChildren();
  const activeUser = state.users.find((user) => user.user_id === state.activeUser);
  els.selectedUserSummary.textContent = activeUser ? activeUser.user_id : state.activeUser;
  for (const user of state.users) {
    const isSelected = user.user_id === state.activeUser;
    const card = document.createElement("button");
    card.type = "button";
    card.className = "user-card";
    card.setAttribute("role", "radio");
    card.setAttribute("aria-checked", String(isSelected));
    card.addEventListener("click", () => {
      state.activeUser = user.user_id;
      try {
        localStorage.setItem("enterprise_search_user", user.user_id);
      } catch {
        // ignore storage errors
      }
      renderUsers();
    });

    const top = document.createElement("div");
    top.className = "user-card-top";

    const idSpan = document.createElement("span");
    idSpan.className = "user-id";
    idSpan.textContent = user.user_id;

    const check = document.createElement("span");
    check.className = "user-check";
    if (isSelected) {
      check.appendChild(createSvgCheck());
    }

    top.append(idSpan);

    const chips = document.createElement("div");
    chips.className = "group-chips";
    for (const group of user.groups) {
      const chip = document.createElement("span");
      chip.className = `group-chip ${GROUP_CLASS[group] || "chip-everyone"}`;
      chip.textContent = group;
      chips.appendChild(chip);
    }

    card.append(top, chips, check);
    els.userGrid.appendChild(card);
  }
  renderCompareSelect();
}

function renderCompareSelect() {
  const current = state.compareUser;
  els.compareSelect.replaceChildren();

  const offOpt = document.createElement("option");
  offOpt.value = "";
  offOpt.textContent = "Off (single user)";
  els.compareSelect.appendChild(offOpt);

  for (const user of state.users) {
    if (user.user_id === state.activeUser) continue;
    const opt = document.createElement("option");
    opt.value = user.user_id;
    opt.textContent = user.user_id;
    els.compareSelect.appendChild(opt);
  }

  if (current && current !== state.activeUser && state.users.some((u) => u.user_id === current)) {
    els.compareSelect.value = current;
  } else {
    state.compareUser = "";
    els.compareSelect.value = "";
  }
}

function renderQuestionControls() {
  if (els.questionInput.value !== state.question) {
    els.questionInput.value = state.question;
  }
  const len = state.question.length;
  els.charCounter.textContent = `${len} / 500`;
  els.charCounter.classList.toggle("is-near-limit", len >= 450);

  const running =
    state.status === "searching" ||
    state.status === "streaming" ||
    (state.compareRun &&
      (state.compareRun.status === "searching" || state.compareRun.status === "streaming"));
  els.askBtn.textContent = running ? "Cancel" : "Ask";
  els.askBtn.classList.toggle("is-cancel", running);
  els.askBtn.disabled = !running && state.question.trim().length === 0;
}

function renderExamples() {
  const groups = [
    [els.chipsAnswerable, EXAMPLES.answerable],
    [els.chipsRefuse, EXAMPLES.refuse],
    [els.chipsAcl, EXAMPLES.acl],
  ];

  for (const [container, items] of groups) {
    container.replaceChildren();
    for (const item of items) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "example-chip";
      btn.title = item.question;

      const text = document.createElement("span");
      text.textContent = item.label;
      btn.appendChild(text);

      btn.addEventListener("click", () => {
        state.question = item.question;
        if (item.user) {
          state.activeUser = item.user;
          renderUsers();
        }
        renderQuestionControls();
        els.questionInput.focus();
      });

      container.appendChild(btn);
    }
  }
}

function renderModal() {
  els.howModal.hidden = !state.howItWorksOpen;
}

const desktopSidebarQuery = window.matchMedia("(min-width: 1100px)");

function updateSidebarDisclosure() {
  els.sidebarDisclosure.open = desktopSidebarQuery.matches;
}

/* Safe inline text renderer: supports `code`, **bold**, and [n] citations (no innerHTML) */
function appendInlineTokens(parent, text, validCids, onCiteClick) {
  let i = 0;
  while (i < text.length) {
    if (text[i] === "`") {
      const end = text.indexOf("`", i + 1);
      if (end !== -1) {
        const code = document.createElement("code");
        code.className = "inline-code";
        code.textContent = text.slice(i + 1, end);
        parent.appendChild(code);
        i = end + 1;
        continue;
      }
    }

    if (text[i] === "*" && text[i + 1] === "*") {
      const end = text.indexOf("**", i + 2);
      if (end !== -1) {
        const strong = document.createElement("strong");
        appendInlineTokens(strong, text.slice(i + 2, end), validCids, onCiteClick);
        parent.appendChild(strong);
        i = end + 2;
        continue;
      }
    }

    if (text[i] === "[") {
      const close = text.indexOf("]", i + 1);
      if (close !== -1) {
        const inner = text.slice(i + 1, close);
        if (/^\d+$/.test(inner)) {
          const cid = Number(inner);
          if (validCids.has(cid)) {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "cite-btn";
            btn.textContent = `[${cid}]`;
            btn.setAttribute("aria-label", `Jump to source ${cid}`);
            btn.addEventListener("click", () => onCiteClick(cid));
            parent.appendChild(btn);
            i = close + 1;
            continue;
          }
        }
      }
    }

    // Consume plain text until next special token
    let next = i + 1;
    while (
      next < text.length &&
      text[next] !== "`" &&
      text[next] !== "[" &&
      !(text[next] === "*" && text[next + 1] === "*")
    ) {
      next += 1;
    }
    parent.appendChild(document.createTextNode(text.slice(i, next)));
    i = next;
  }
}

function createCodeBlock(lang, codeText) {
  const wrap = document.createElement("div");
  wrap.className = "code-block-wrap";

  const header = document.createElement("div");
  header.className = "code-block-header";

  const label = document.createElement("span");
  label.textContent = lang || "code";

  const copyBtn = document.createElement("button");
  copyBtn.type = "button";
  copyBtn.className = "btn-copy";
  copyBtn.textContent = "Copy";
  copyBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(codeText);
      copyBtn.textContent = "Copied";
      setTimeout(() => {
        copyBtn.textContent = "Copy";
      }, 1500);
    } catch {
      copyBtn.textContent = "Copy failed";
    }
  });

  header.append(label, copyBtn);

  const pre = document.createElement("pre");
  pre.className = "code-block-pre";
  const code = document.createElement("code");
  code.textContent = codeText;
  pre.appendChild(code);

  wrap.append(header, pre);
  return wrap;
}

/* Safe block renderer: fenced code blocks, - bullet lists, paragraphs */
function renderAnswerContent(container, rawText, validCids, isStreaming, onCiteClick) {
  container.replaceChildren();
  const lines = rawText.replace(/\r\n/g, "\n").split("\n");
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    // Fenced code block (handles unclosed fence gracefully during streaming)
    if (line.trimStart().startsWith("```")) {
      const lang = line.trimStart().slice(3).trim();
      const codeLines = [];
      i += 1;
      while (i < lines.length && !lines[i].trimStart().startsWith("```")) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length && lines[i].trimStart().startsWith("```")) {
        i += 1;
      }
      container.appendChild(createCodeBlock(lang, codeLines.join("\n")));
      continue;
    }

    // Bullet list
    if (/^\s*-\s+/.test(line)) {
      const ul = document.createElement("ul");
      while (i < lines.length && /^\s*-\s+/.test(lines[i])) {
        const li = document.createElement("li");
        const itemText = lines[i].replace(/^\s*-\s+/, "");
        appendInlineTokens(li, itemText, validCids, onCiteClick);
        ul.appendChild(li);
        i += 1;
      }
      container.appendChild(ul);
      continue;
    }

    // Blank line
    if (line.trim() === "") {
      i += 1;
      continue;
    }

    // Paragraph (collect consecutive non-empty, non-list, non-fence lines)
    const paraLines = [];
    while (
      i < lines.length &&
      lines[i].trim() !== "" &&
      !lines[i].trimStart().startsWith("```") &&
      !/^\s*-\s+/.test(lines[i])
    ) {
      paraLines.push(lines[i]);
      i += 1;
    }
    const p = document.createElement("p");
    appendInlineTokens(p, paraLines.join("\n"), validCids, onCiteClick);
    container.appendChild(p);
  }

  if (isStreaming) {
    const caret = document.createElement("span");
    caret.className = "stream-caret";
    caret.setAttribute("aria-hidden", "true");
    if (container.lastElementChild && container.lastElementChild.tagName === "P") {
      container.lastElementChild.appendChild(caret);
    } else {
      container.appendChild(caret);
    }
  }
}

function jumpToSource(cid) {
  const card = document.getElementById(`source-card-${cid}`);
  if (!card) return;
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  card.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "nearest" });
  card.classList.add("is-highlighted");
  setTimeout(() => {
    card.classList.remove("is-highlighted");
  }, 1600);
}

const REFUSAL_THRESHOLD = 0.616;

function createSvgShield() {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("width", "18");
  svg.setAttribute("height", "18");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z");
  svg.appendChild(path);
  return svg;
}

function getRefusalExplanation(done) {
  const reason = done?.refusal_reason;
  if (reason === "low_retrieval_score") {
    const score =
      typeof done.top_dense_score === "number" ? done.top_dense_score.toFixed(2) : "N/A";
    const needed = REFUSAL_THRESHOLD.toFixed(2);
    return `Not enough relevant evidence in the documents available to this user (similarity ${score}, needed ${needed}).`;
  }
  if (reason === "model_refused") {
    return "Related passages were found, but they do not answer the question, so the AI declined.";
  }
  if (reason === "no_context") {
    return "No documents were found.";
  }
  return "Not enough evidence to answer safely.";
}

function createRefusalCard(done, answerText, userId) {
  const card = document.createElement("div");
  card.className = "refusal-card";

  const header = document.createElement("div");
  header.className = "refusal-header";

  const titleWrap = document.createElement("div");
  titleWrap.className = "refusal-title-wrap";

  const iconWrap = document.createElement("span");
  iconWrap.className = "refusal-shield";
  iconWrap.appendChild(createSvgShield());

  const title = document.createElement("h3");
  title.className = "refusal-title";
  title.textContent = `Refused for ${userId}`;

  titleWrap.append(iconWrap, title);

  const timer = document.createElement("span");
  timer.className = "elapsed-timer";
  const sec = done?.latency?.total_s ?? 0;
  timer.textContent = `${sec.toFixed(1)} s`;

  header.append(titleWrap, timer);

  const answer = document.createElement("p");
  answer.className = "refusal-answer";
  answer.textContent =
    answerText || "I could not find this in the documents you have access to.";

  const reason = document.createElement("p");
  reason.className = "refusal-reason";
  reason.textContent = getRefusalExplanation(done);

  const note = document.createElement("p");
  note.className = "refusal-note";
  note.textContent = "This is intended behaviour: the system refuses instead of guessing.";

  card.append(header, answer, reason, note);
  return card;
}

function createResultStrip(done) {
  const strip = document.createElement("section");
  strip.className = "result-strip";
  strip.setAttribute("aria-label", "Verification and performance metrics");

  // 1. Verification badges
  const badges = document.createElement("div");
  badges.className = "strip-badges";

  const invalid = Array.isArray(done.invalid_citations) ? done.invalid_citations : [];
  const citedCount = Array.isArray(done.citations) ? done.citations.length : 0;

  if (invalid.length > 0) {
    const b = document.createElement("span");
    b.className = "proof-badge is-danger";
    b.textContent = "Cited a source that was not provided";
    badges.appendChild(b);
  } else if (!done.refused) {
    const b = document.createElement("span");
    b.className = "proof-badge is-ok";
    b.textContent = `${citedCount} citation${citedCount === 1 ? "" : "s"} verified`;
    badges.appendChild(b);
  }

  if (done.uncited && !done.refused) {
    const b = document.createElement("span");
    b.className = "proof-badge is-warn";
    b.textContent = "Answer has no citations";
    badges.appendChild(b);
  }

  if (badges.childElementCount > 0) {
    strip.appendChild(badges);
  }

  // 2. Metrics grid: Latency, Evidence meter, Cost & Tokens
  const grid = document.createElement("div");
  grid.className = "proof-grid";

  // Latency stacked bar
  const latBlock = document.createElement("div");
  latBlock.className = "proof-block";
  const lat = done.latency || {};
  const segments = [
    { key: "embed_s", label: "Embed", cls: "seg-embed", val: Number(lat.embed_s || 0) },
    { key: "retrieve_s", label: "Retrieve", cls: "seg-retrieve", val: Number(lat.retrieve_s || 0) },
    { key: "rerank_s", label: "Rerank", cls: "seg-rerank", val: Number(lat.rerank_s || 0) },
    { key: "generate_s", label: "Generate", cls: "seg-generate", val: Number(lat.generate_s || 0) },
  ].filter((s) => s.val > 0);
  const sumParts = segments.reduce((acc, s) => acc + s.val, 0) || 1;
  const totalS = Number(lat.total_s ?? sumParts);

  const latRow = document.createElement("div");
  latRow.className = "proof-label-row";
  const latLbl = document.createElement("span");
  latLbl.className = "proof-label";
  latLbl.textContent = "Latency";
  const latVal = document.createElement("span");
  latVal.className = "proof-value";
  latVal.textContent = `${totalS.toFixed(2)} s`;
  latRow.append(latLbl, latVal);

  const bar = document.createElement("div");
  bar.className = "latency-bar";
  for (const seg of segments) {
    const el = document.createElement("div");
    el.className = `latency-seg ${seg.cls}`;
    el.style.width = `${(seg.val / sumParts) * 100}%`;
    el.title = `${seg.label}: ${seg.val.toFixed(2)} s`;
    bar.appendChild(el);
  }

  const legend = document.createElement("div");
  legend.className = "latency-legend";
  for (const seg of segments) {
    const item = document.createElement("span");
    item.className = "legend-item";
    const dot = document.createElement("span");
    dot.className = `legend-dot ${seg.cls}`;
    const txt = document.createElement("span");
    txt.textContent = `${seg.label} ${seg.val.toFixed(2)}s`;
    item.append(dot, txt);
    legend.appendChild(item);
  }

  latBlock.append(latRow, bar, legend);
  grid.appendChild(latBlock);

  // Evidence meter (0.4 - 0.85 scale, threshold at 0.616)
  const evBlock = document.createElement("div");
  evBlock.className = "proof-block";
  const evRow = document.createElement("div");
  evRow.className = "proof-label-row";
  const evLbl = document.createElement("span");
  evLbl.className = "proof-label";
  evLbl.textContent = "Retrieval confidence (top similarity)";
  const evVal = document.createElement("span");
  evVal.className = "proof-value";
  const score = typeof done.top_dense_score === "number" ? done.top_dense_score : null;
  evVal.textContent = score !== null ? score.toFixed(4) : "N/A";
  evRow.append(evLbl, evVal);

  const minScale = 0.4;
  const maxScale = 0.85;
  const clampPct = (v) => Math.max(0, Math.min(100, ((v - minScale) / (maxScale - minScale)) * 100));

  const track = document.createElement("div");
  track.className = "evidence-track";
  if (score !== null) {
    const fill = document.createElement("div");
    fill.className = `evidence-fill${score < REFUSAL_THRESHOLD ? " is-below" : ""}`;
    fill.style.width = `${clampPct(score)}%`;
    track.appendChild(fill);
  }
  const marker = document.createElement("div");
  marker.className = "evidence-threshold";
  marker.style.left = `${clampPct(REFUSAL_THRESHOLD)}%`;
  marker.title = `Refusal threshold (${REFUSAL_THRESHOLD})`;
  track.appendChild(marker);

  const scale = document.createElement("div");
  scale.className = "evidence-scale";
  const sMin = document.createElement("span");
  sMin.textContent = "0.40";
  const sThr = document.createElement("span");
  sThr.textContent = `Threshold ${REFUSAL_THRESHOLD}`;
  const sMax = document.createElement("span");
  sMax.textContent = "0.85";
  scale.append(sMin, sThr, sMax);

  evBlock.append(evRow, track, scale);
  grid.appendChild(evBlock);

  // Cost & Tokens
  const costBlock = document.createElement("div");
  costBlock.className = "proof-block";
  const costRow = document.createElement("div");
  costRow.className = "proof-label-row";
  const costLbl = document.createElement("span");
  costLbl.className = "proof-label";
  costLbl.textContent = "Cost & tokens";
  const costVal = document.createElement("span");
  costVal.className = "proof-value";
  const costUsd = typeof done.cost_usd === "number" ? done.cost_usd : 0;
  costVal.textContent = `$${costUsd.toFixed(5)}`;
  costRow.append(costLbl, costVal);

  const costMeta = document.createElement("div");
  costMeta.className = "cost-meta";
  const pTok = done.prompt_tokens ?? 0;
  const cTok = done.completion_tokens ?? 0;
  costMeta.textContent = `${pTok} prompt · ${cTok} completion tokens`;

  costBlock.append(costRow, costMeta);
  grid.appendChild(costBlock);

  strip.appendChild(grid);

  // 3. Collapsed Debug section
  const details = document.createElement("details");
  details.className = "debug-details";
  const summary = document.createElement("summary");
  const chunkIds = Array.isArray(done.retrieved_chunk_ids) ? done.retrieved_chunk_ids : [];
  summary.textContent = `Debug (${chunkIds.length} retrieved chunk IDs)`;
  const pre = document.createElement("pre");
  pre.className = "debug-chunk-list";
  pre.textContent = JSON.stringify(chunkIds, null, 2);
  details.append(summary, pre);
  strip.appendChild(details);

  return strip;
}

function renderAnswerArea() {
  els.answerColumn.replaceChildren();
  if (state.status === "idle") return;

  if (state.status === "error") {
    const card = document.createElement("div");
    card.className = "error-card";
    card.setAttribute("role", "alert");

    const title = document.createElement("h3");
    title.className = "error-title";
    title.textContent = "Request failed";

    const msg = document.createElement("p");
    msg.className = "error-message";
    msg.textContent = state.errorMessage || "Something went wrong.";

    const retryBtn = document.createElement("button");
    retryBtn.type = "button";
    retryBtn.className = "btn-secondary";
    retryBtn.textContent = "Retry";
    retryBtn.addEventListener("click", () => runAsk());

    card.append(title, msg, retryBtn);
    els.answerColumn.appendChild(card);
    return;
  }

  if (state.status === "refused" && state.done) {
    els.answerColumn.appendChild(
      createRefusalCard(state.done, state.answerText, state.activeUser)
    );
    els.answerColumn.appendChild(createResultStrip(state.done));
    return;
  }

  const card = document.createElement("div");
  card.className = "answer-card";

  const header = document.createElement("div");
  header.className = "answer-header";

  const statusWrap = document.createElement("div");
  statusWrap.className = "answer-status";

  const isRunning = state.status === "searching" || state.status === "streaming";
  if (isRunning) {
    const spinner = document.createElement("span");
    spinner.className = "status-spinner";
    spinner.setAttribute("aria-hidden", "true");
    statusWrap.appendChild(spinner);
  }

  const statusText = document.createElement("span");
  if (state.status === "searching") {
    statusText.textContent = "Searching documents…";
  } else if (state.status === "streaming") {
    statusText.textContent = "Writing answer…";
  } else if (state.status === "cancelled") {
    statusText.textContent = "Cancelled";
  } else {
    statusText.textContent = `Answered for ${state.activeUser}`;
  }
  statusWrap.appendChild(statusText);

  const timer = document.createElement("span");
  timer.className = "elapsed-timer";
  timer.id = "elapsedTimer";
  const sec = state.done?.latency?.total_s ?? state.elapsedMs / 1000;
  timer.textContent = `${sec.toFixed(1)} s`;

  header.append(statusWrap, timer);
  card.appendChild(header);

  if (state.status === "searching") {
    const skel = document.createElement("div");
    skel.className = "skeleton-stack";
    skel.setAttribute("aria-label", "Searching documents");
    for (const cls of ["w-90", "w-75", "w-55"]) {
      const line = document.createElement("div");
      line.className = `skeleton-line ${cls}`;
      skel.appendChild(line);
    }
    card.appendChild(skel);
  } else {
    const body = document.createElement("div");
    body.className = "answer-body";
    body.setAttribute("aria-live", "polite");
    const validCids = new Set(state.citations.map((c) => c.cid));
    renderAnswerContent(body, state.answerText, validCids, state.status === "streaming", jumpToSource);
    card.appendChild(body);

    if (state.status === "cancelled") {
      const note = document.createElement("div");
      note.className = "cancelled-note";
      note.textContent = "Generation stopped by user.";
      card.appendChild(note);
    }
  }

  els.answerColumn.appendChild(card);

  if (state.status === "done" && state.done) {
    els.answerColumn.appendChild(createResultStrip(state.done));
  }
}

function buildSourceRow(src, citedSet, includeId = true) {
  const card = document.createElement("article");
  card.className = "source-card";
  if (includeId) card.id = `source-card-${src.cid}`;

  if (citedSet) {
    card.classList.add(citedSet.has(src.cid) ? "is-cited" : "is-unused");
  }

  const cidEl = document.createElement("span");
  cidEl.className = "source-cid";
  cidEl.textContent = `[${src.cid}]`;

  const colonIdx = src.doc_id.indexOf(":");
  const dataset = colonIdx > 0 ? src.doc_id.slice(0, colonIdx) : "doc";
  const path = colonIdx > 0 ? src.doc_id.slice(colonIdx + 1) : src.doc_id;
  const pathSegments = path.split("/");
  const filename = pathSegments.pop() || "";

  const metadata = document.createElement("div");
  metadata.className = "source-metadata";

  const docLine = document.createElement("div");
  docLine.className = "source-doc-line";

  const dsBadge = document.createElement("span");
  dsBadge.className = "dataset-badge";
  dsBadge.textContent = dataset;
  docLine.appendChild(dsBadge);

  const docPath = document.createElement("div");
  docPath.className = "source-doc-path";
  docPath.title = src.doc_id;
  if (pathSegments.length > 0) {
    const folder = document.createElement("span");
    folder.className = "source-folder";
    folder.textContent = `${pathSegments.join("/")}/`;
    docPath.appendChild(folder);
  }
  const filenameEl = document.createElement("span");
  filenameEl.className = "source-filename";
  filenameEl.textContent = filename;
  docPath.appendChild(filenameEl);
  docLine.appendChild(docPath);
  metadata.appendChild(docLine);

  if (src.section) {
    const section = document.createElement("div");
    section.className = "source-section";
    section.textContent = src.section;
    section.title = src.section;
    metadata.appendChild(section);
  }

  const actions = document.createElement("div");
  actions.className = "source-actions";
  if (citedSet) {
    const statusTag = document.createElement("span");
    const isCited = citedSet.has(src.cid);
    statusTag.className = `source-status-tag ${isCited ? "cited" : "unused"}`;
    statusTag.textContent = isCited ? "Cited" : "Retrieved";
    actions.appendChild(statusTag);
  }

  if (src.text) {
    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "btn-text-link source-chunk-toggle";
    toggle.textContent = "Show chunk";
    toggle.setAttribute("aria-expanded", "false");
    const snippet = document.createElement("p");
    snippet.className = "source-snippet source-chunk-text";
    snippet.textContent = src.text;
    snippet.hidden = true;
    toggle.addEventListener("click", () => {
      snippet.hidden = !snippet.hidden;
      toggle.setAttribute("aria-expanded", String(!snippet.hidden));
    });
    actions.appendChild(toggle);
    card.append(cidEl, metadata, actions, snippet);
  } else {
    card.append(cidEl, metadata, actions);
  }

  if (Array.isArray(src.also_in) && src.also_in.length > 0) {
    const alsoWrap = document.createElement("div");
    alsoWrap.className = "also-in-wrap";
    const alsoOpen = state.expandedAlsoIn.has(src.cid);
    const n = src.also_in.length;

    const alsoBtn = document.createElement("button");
    alsoBtn.type = "button";
    alsoBtn.className = "btn-text-link";
    alsoBtn.title = src.also_in.join("\n");
    alsoBtn.textContent = `Same text also in ${n} other document${n === 1 ? "" : "s"}`;
    alsoBtn.addEventListener("click", () => {
      if (state.expandedAlsoIn.has(src.cid)) {
        state.expandedAlsoIn.delete(src.cid);
      } else {
        state.expandedAlsoIn.add(src.cid);
      }
      renderSources();
    });
    alsoWrap.appendChild(alsoBtn);

    if (alsoOpen) {
      const ul = document.createElement("ul");
      ul.className = "also-in-list";
      for (const other of src.also_in) {
        const li = document.createElement("li");
        li.textContent = other;
        ul.appendChild(li);
      }
      alsoWrap.appendChild(ul);
    }
    card.appendChild(alsoWrap);
  }

  return card;
}

function renderSources() {
  const sourcesEmptyState = document.getElementById("sourcesEmptyState");
  els.sourcesColumn.replaceChildren();

  if (state.status === "idle" || state.status === "error") {
    if (sourcesEmptyState) {
      sourcesEmptyState.hidden = false;
      els.sourcesColumn.appendChild(sourcesEmptyState);
    }
    return;
  }
  if (sourcesEmptyState) sourcesEmptyState.hidden = true;

  const panel = document.createElement("div");
  panel.className = "sources-panel";

  const header = document.createElement("div");
  header.className = "sources-header";
  const title = document.createElement("h3");
  title.className = "sources-title";
  title.textContent = "Sources";
  const count = document.createElement("span");
  count.className = "sources-count";
  count.textContent =
    state.status === "searching"
      ? "Retrieving…"
      : `${state.citations.length} passage${state.citations.length === 1 ? "" : "s"}`;
  header.append(title, count);
  panel.appendChild(header);

  if (state.citations.length === 0) {
    const empty = document.createElement("p");
    empty.className = "section-caption";
    empty.textContent =
      state.status === "searching"
        ? "Filtering index by user access groups…"
        : "No passages met the retrieval threshold for this user.";
    panel.appendChild(empty);
    els.sourcesColumn.appendChild(panel);
    return;
  }

  const citedSet = state.done ? new Set(state.done.citations || []) : null;
  const list = document.createElement("div");
  list.className = "sources-list";
  const citedSources = citedSet
    ? state.citations.filter((source) => citedSet.has(source.cid))
    : state.citations;
  const otherSources = citedSet
    ? state.citations.filter((source) => !citedSet.has(source.cid))
    : [];

  for (const source of citedSources) {
    list.appendChild(buildSourceRow(source, citedSet));
  }

  if (otherSources.length > 0) {
    const alsoRetrieved = document.createElement("h4");
    alsoRetrieved.className = "also-retrieved-heading";
    alsoRetrieved.textContent = "Also retrieved";
    list.appendChild(alsoRetrieved);
    for (const source of otherSources) {
      list.appendChild(buildSourceRow(source, citedSet));
    }
  }

  panel.appendChild(list);
  els.sourcesColumn.appendChild(panel);
}

function buildComparePane(run, userId, timerId) {
  const pane = document.createElement("article");
  pane.className = "compare-pane";
  if (run.status === "done") pane.classList.add("is-answered");
  if (run.status === "refused") pane.classList.add("is-refused");

  const head = document.createElement("div");
  head.className = "compare-pane-head";

  const userRow = document.createElement("div");
  userRow.className = "compare-user-row";

  const idEl = document.createElement("span");
  idEl.className = "user-id";
  idEl.textContent = userId;

  const outcome = document.createElement("span");
  outcome.className = "compare-outcome";
  if (run.status === "done") {
    outcome.classList.add("is-ok");
    outcome.textContent = "Answered";
  } else if (run.status === "refused") {
    outcome.classList.add("is-refused");
    outcome.textContent = "Refused";
  } else if (run.status === "queued") {
    outcome.classList.add("is-pending");
    outcome.textContent = "Queued (runs next)";
  } else if (run.status === "searching") {
    outcome.classList.add("is-pending");
    outcome.textContent = "Searching…";
  } else if (run.status === "streaming") {
    outcome.classList.add("is-pending");
    outcome.textContent = "Writing…";
  } else if (run.status === "error") {
    outcome.classList.add("is-refused");
    outcome.textContent = "Error";
  } else {
    outcome.classList.add("is-pending");
    outcome.textContent = "Cancelled";
  }

  userRow.append(idEl, outcome);
  head.appendChild(userRow);

  const userObj = state.users.find((u) => u.user_id === userId);
  if (userObj) {
    const chips = document.createElement("div");
    chips.className = "group-chips";
    for (const group of userObj.groups) {
      const chip = document.createElement("span");
      chip.className = `group-chip ${GROUP_CLASS[group] || "chip-everyone"}`;
      chip.textContent = group;
      chips.appendChild(chip);
    }
    head.appendChild(chips);
  }

  pane.appendChild(head);

  if (run.status === "queued") {
    const msg = document.createElement("p");
    msg.className = "section-caption";
    msg.textContent = "Waiting for the first user's request to finish…";
    pane.appendChild(msg);
    return pane;
  }

  if (run.status === "error") {
    const msg = document.createElement("p");
    msg.className = "error-message";
    msg.textContent = run.errorMessage || "Request failed.";
    pane.appendChild(msg);
    return pane;
  }

  if (run.status === "refused" && run.done) {
    pane.appendChild(createRefusalCard(run.done, run.answerText, userId));
    pane.appendChild(createResultStrip(run.done));
  } else {
    const statusBar = document.createElement("div");
    statusBar.className = "answer-header";
    const statusWrap = document.createElement("div");
    statusWrap.className = "answer-status";
    if (run.status === "searching" || run.status === "streaming") {
      const sp = document.createElement("span");
      sp.className = "status-spinner";
      sp.setAttribute("aria-hidden", "true");
      statusWrap.appendChild(sp);
    }
    const st = document.createElement("span");
    st.textContent =
      run.status === "searching"
        ? "Searching documents…"
        : run.status === "streaming"
          ? "Writing answer…"
          : run.status === "cancelled"
            ? "Cancelled"
            : "Answer";
    statusWrap.appendChild(st);

    const timer = document.createElement("span");
    timer.className = "elapsed-timer";
    timer.id = timerId;
    const sec = run.done?.latency?.total_s ?? run.elapsedMs / 1000;
    timer.textContent = `${sec.toFixed(1)} s`;
    statusBar.append(statusWrap, timer);
    pane.appendChild(statusBar);

    if (run.status === "searching") {
      const skel = document.createElement("div");
      skel.className = "skeleton-stack";
      for (const cls of ["w-90", "w-75", "w-55"]) {
        const line = document.createElement("div");
        line.className = `skeleton-line ${cls}`;
        skel.appendChild(line);
      }
      pane.appendChild(skel);
    } else {
      const body = document.createElement("div");
      body.className = "answer-body";
      body.setAttribute("aria-live", "polite");
      const validCids = new Set(run.citations.map((c) => c.cid));
      renderAnswerContent(body, run.answerText, validCids, run.status === "streaming", () => {});
      pane.appendChild(body);
    }

    if (run.status === "done" && run.done) {
      pane.appendChild(createResultStrip(run.done));
    }
  }

  if (run.citations.length > 0) {
    const details = document.createElement("details");
    details.className = "compare-sources-details";
    const summary = document.createElement("summary");
    summary.textContent = `Sources (${run.citations.length} retrieved)`;
    const list = document.createElement("div");
    list.className = "sources-list";
    const citedSet = run.done ? new Set(run.done.citations || []) : null;
    const citedSources = citedSet
      ? run.citations.filter((source) => citedSet.has(source.cid))
      : run.citations;
    const otherSources = citedSet
      ? run.citations.filter((source) => !citedSet.has(source.cid))
      : [];
    for (const source of citedSources) {
      list.appendChild(buildSourceRow(source, citedSet, false));
    }
    if (otherSources.length > 0) {
      const alsoRetrieved = document.createElement("h4");
      alsoRetrieved.className = "also-retrieved-heading";
      alsoRetrieved.textContent = "Also retrieved";
      list.appendChild(alsoRetrieved);
      for (const source of otherSources) {
        list.appendChild(buildSourceRow(source, citedSet, false));
      }
    }
    details.append(summary, list);
    pane.appendChild(details);
  }

  return pane;
}

function renderResults() {
  const isIdle = state.status === "idle";

  // Toggle answer-area empty state
  const answerEmptyState = document.getElementById("answerEmptyState");
  if (answerEmptyState) answerEmptyState.hidden = !isIdle;
  els.resultsSection.hidden = isIdle;

  // Sources empty state
  const sourcesEmptyState = document.getElementById("sourcesEmptyState");

  if (state.compareRun) {
    els.resultsSection.replaceChildren();
    els.sourcesColumn.replaceChildren();
    if (sourcesEmptyState) {
      sourcesEmptyState.hidden = true;
      els.sourcesColumn.appendChild(sourcesEmptyState);
    }
    const grid = document.createElement("div");
    grid.className = "compare-grid";
    grid.appendChild(buildComparePane(state, state.activeUser, "elapsedTimer"));
    grid.appendChild(buildComparePane(state.compareRun, state.compareRun.user, "compareElapsedTimer"));
    els.resultsSection.appendChild(grid);
    if (sourcesEmptyState) sourcesEmptyState.hidden = true;
    return;
  }

  // Single-user mode
  if (!els.resultsSection.contains(els.answerColumn)) {
    els.resultsSection.replaceChildren(els.answerColumn);
  }
  renderAnswerArea();
  renderSources();

  // Hide sources empty state when sources are present
  if (sourcesEmptyState) {
    sourcesEmptyState.hidden = !isIdle && state.citations.length > 0;
    if (isIdle) sourcesEmptyState.hidden = false;
  }
}

function scrollAnswerIntoView() {
  const answer = els.resultsSection.querySelector(".answer-card, .refusal-card, .compare-pane");
  if (!answer) return;
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  answer.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
}

function scheduleAnswerRender() {
  if (rafPending) return;
  rafPending = true;
  requestAnimationFrame(() => {
    rafPending = false;
    if (state.compareRun) {
      renderResults();
    } else {
      renderAnswerArea();
    }
  });
}

function startTimer(target = state, elId = "elapsedTimer") {
  stopTimer();
  target.startedAt = performance.now();
  target.elapsedMs = 0;
  timerInterval = setInterval(() => {
    target.elapsedMs = performance.now() - target.startedAt;
    const el = document.getElementById(elId);
    if (el) {
      el.textContent = `${(target.elapsedMs / 1000).toFixed(1)} s`;
    }
  }, 100);
}

function stopTimer() {
  if (timerInterval !== null) {
    clearInterval(timerInterval);
    timerInterval = null;
  }
}

function cancelActiveRequest() {
  if (state.abortController) {
    state.abortController.abort();
    state.abortController = null;
  }
  stopTimer();
}

async function streamAsk({ question, user, rerank, signal, onEvent }) {
  const res = await fetch("/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, user, rerank }),
    signal,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (res.status === 401) {
        detail = `Unknown user "${user}" (${errBody.detail || "401"}).`;
      } else if (res.status === 422) {
        detail = "Please enter a valid question (1–500 characters).";
      } else if (errBody.detail) {
        detail = String(errBody.detail);
      }
    } catch {
      // keep fallback message
    }
    throw new Error(detail);
  }

  if (!res.body) {
    throw new Error("Streaming response body is unavailable.");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");

    let sepIndex;
    while ((sepIndex = buffer.indexOf("\n\n")) !== -1) {
      const frame = buffer.slice(0, sepIndex);
      buffer = buffer.slice(sepIndex + 2);
      if (!frame.trim()) continue;

      let eventName = "message";
      const dataLines = [];
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trimStart());
        }
      }
      if (dataLines.length > 0) {
        onEvent(eventName, JSON.parse(dataLines.join("\n")));
      }
    }
  }
}

async function executeRun(target, userId, question, controller, timerElId) {
  target.status = "searching";
  target.answerText = "";
  target.citations = [];
  target.done = null;
  target.errorMessage = "";
  startTimer(target, timerElId);
  renderQuestionControls();
  renderResults();
  if (target === state) scrollAnswerIntoView();

  try {
    await streamAsk({
      question,
      user: userId,
      rerank: state.rerank,
      signal: controller.signal,
      onEvent: (eventName, data) => {
        if (eventName === "context") {
          target.citations = Array.isArray(data.citations) ? data.citations : [];
          target.status = "streaming";
          renderResults();
        } else if (eventName === "token") {
          target.status = "streaming";
          target.answerText += data.text || "";
          scheduleAnswerRender();
        } else if (eventName === "done") {
          target.done = data;
          target.status = data.refused ? "refused" : "done";
          stopTimer();
          target.elapsedMs = performance.now() - target.startedAt;
          renderQuestionControls();
          renderResults();
        } else if (eventName === "error") {
          target.status = "error";
          target.errorMessage = data.message || "Something went wrong.";
          stopTimer();
          renderQuestionControls();
          renderResults();
        }
      },
    });
    return true;
  } catch (err) {
    stopTimer();
    if (err && err.name === "AbortError") {
      target.status = "cancelled";
    } else {
      target.status = "error";
      target.errorMessage =
        err instanceof TypeError
          ? "Cannot reach the API. Is `make api` running?"
          : err.message || "Something went wrong.";
    }
    renderQuestionControls();
    renderResults();
    return false;
  }
}

async function runAsk() {
  const question = state.question.trim();
  if (!question) return;

  cancelActiveRequest();

  const controller = new AbortController();
  state.abortController = controller;
  state.expandedAlsoIn.clear();

  if (state.compareUser && state.compareUser !== state.activeUser) {
    state.compareRun = {
      user: state.compareUser,
      status: "queued",
      startedAt: null,
      elapsedMs: 0,
      answerText: "",
      citations: [],
      done: null,
      errorMessage: "",
    };
    const firstOk = await executeRun(state, state.activeUser, question, controller, "elapsedTimer");
    if (firstOk && !controller.signal.aborted && state.compareRun) {
      await executeRun(
        state.compareRun,
        state.compareRun.user,
        question,
        controller,
        "compareElapsedTimer"
      );
    } else if (state.compareRun && state.compareRun.status === "queued") {
      state.compareRun.status = "cancelled";
      renderResults();
    }
  } else {
    state.compareRun = null;
    await executeRun(state, state.activeUser, question, controller, "elapsedTimer");
  }

  if (state.abortController === controller) {
    state.abortController = null;
  }
  renderQuestionControls();
}

function render() {
  renderHealth();
  renderUsers();
  renderQuestionControls();
  renderResults();
  renderModal();
}

async function checkHealth() {
  try {
    const res = await fetch("/health");
    if (!res.ok) throw new Error("unhealthy");
    const data = await res.json();
    state.health = data.status === "ok" ? "ok" : "unreachable";
  } catch {
    state.health = "unreachable";
  }
  renderHealth();
}

async function loadUsers() {
  try {
    const res = await fetch("/users");
    if (!res.ok) throw new Error("failed");
    const users = await res.json();
    state.users = Array.isArray(users) ? users : [];
    let saved = null;
    try {
      saved = localStorage.getItem("enterprise_search_user");
    } catch {
      saved = null;
    }
    if (saved && state.users.some((u) => u.user_id === saved)) {
      state.activeUser = saved;
    } else if (state.users.some((u) => u.user_id === "admin-all")) {
      state.activeUser = "admin-all";
    } else if (state.users.length > 0) {
      state.activeUser = state.users[0].user_id;
    }
  } catch {
    state.health = "unreachable";
    renderHealth();
  }
  renderUsers();
}

function setupEvents() {
  window.addEventListener("resize", updateSidebarDisclosure);
  desktopSidebarQuery.addEventListener("change", updateSidebarDisclosure);

  els.questionInput.addEventListener("input", () => {
    state.question = els.questionInput.value;
    renderQuestionControls();
  });

  els.questionInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (!els.askBtn.disabled) {
        els.askForm.requestSubmit();
      }
    }
  });

  els.rerankToggle.addEventListener("change", () => {
    state.rerank = els.rerankToggle.checked;
  });

  els.compareSelect.addEventListener("change", () => {
    state.compareUser = els.compareSelect.value;
  });

  els.askForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const running =
      state.status === "searching" ||
      state.status === "streaming" ||
      (state.compareRun &&
        (state.compareRun.status === "searching" || state.compareRun.status === "streaming"));
    if (running) {
      cancelActiveRequest();
      if (state.status === "searching" || state.status === "streaming") {
        state.status = "cancelled";
      }
      if (
        state.compareRun &&
        (state.compareRun.status === "queued" ||
          state.compareRun.status === "searching" ||
          state.compareRun.status === "streaming")
      ) {
        state.compareRun.status = "cancelled";
      }
      renderQuestionControls();
      renderResults();
    } else {
      runAsk();
    }
  });

  els.howItWorksBtn.addEventListener("click", () => {
    state.howItWorksOpen = true;
    renderModal();
    els.howCloseBtn.focus();
  });

  els.howCloseBtn.addEventListener("click", () => {
    state.howItWorksOpen = false;
    renderModal();
    els.howItWorksBtn.focus();
  });

  els.howModal.addEventListener("click", (e) => {
    if (e.target === els.howModal) {
      state.howItWorksOpen = false;
      renderModal();
      els.howItWorksBtn.focus();
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && state.howItWorksOpen) {
      state.howItWorksOpen = false;
      renderModal();
      els.howItWorksBtn.focus();
    }
  });
}

renderExamples();
setupEvents();
updateSidebarDisclosure();
render();
checkHealth();
loadUsers();
setInterval(checkHealth, 15000);
