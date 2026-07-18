"use strict";

(() => {
  const POLL_DELAY_MS = 750;
  const REQUEST_TIMEOUT_MS = 5000;
  const PERMANENT_POLL_STATUSES = new Set([400, 404, 422]);
  const TERMINAL_STATES = new Set([
    "PASSED",
    "EXHAUSTED",
    "FAILED",
    "CANCELLED",
    "INTERRUPTED",
  ]);
  const POLLING_STATES = new Set(["QUEUED", "RUNNING"]);
  const STATUS_COPY = {
    DRAFT: ["DRAFT", "草稿已保存，尚未进入队列。"],
    QUEUED: ["QUEUED", "已进入本地队列，等待工作器领取。"],
    RUNNING: ["RUNNING", "工作器正在生成候选并执行固定检查。"],
    PASSED: ["PASSED", "候选已通过全部确定性检查。"],
    EXHAUSTED: ["EXHAUSTED", "已用完外层尝试预算，仍有检查未通过。"],
    FAILED: ["FAILED", "生成过程遇到终止错误，请查看尝试收据。"],
    CANCELLED: ["CANCELLED", "运行已取消，不会再发出模型请求。"],
    INTERRUPTED: ["INTERRUPTED", "应用重启时发现未完成运行，已安全终止。"],
  };
  const CHECK_LABELS = {
    contains: "必须包含文本",
    not_contains: "不得包含文本",
    min_chars: "最少字符数",
    max_chars: "最多字符数",
    valid_json: "必须是有效 JSON",
    json_has_keys: "JSON 必须包含键",
  };
  const INVALID_FORM_PHRASE = "表单中有字段未通过检查";
  const ERROR_SUMMARY_PHRASES = [INVALID_FORM_PHRASE,
    "检查设置未通过检查",
    "再次提交表单",
  ];
  const INVALID_FORM_COPY = "表单中有字段未通过检查。请修正标出的字段再提交。";
  const REQUEST_FORM_COPY = "创建或开始运行时发生错误。请检查表单内容和网络连接，然后再次提交表单。";
  const EMPTY_CANDIDATE_COPY = "候选为空字符串";

  class HttpError extends Error {
    constructor(status, code, detail) {
      super(detail);
      this.name = "HttpError";
      this.status = status;
      this.code = code;
    }
  }

  class RequestTimeoutError extends Error {
    constructor() {
      super("请求超时");
      this.name = "RequestTimeoutError";
    }
  }
  const activeControllers = new Set();
  let pollTimer = null;
  let pollInFlight = false;
  let pollingStopped = false;
  let pageClosing = false;
  let pageSuspended = false;
  let lastRunState = null;
  let runMutationInFlight = false;
  let runRequestGeneration = 0;

  const textElement = (tagName, text, className = "") => {
    const element = document.createElement(tagName);
    element.textContent = text;
    if (className) {
      element.className = className;
    }
    return element;
  };

  const setTextIfChanged = (element, text) => {
    if (element.textContent !== text) {
      element.textContent = text;
    }
  };

  const normalizedCodePointLength = (value) => Array.from(value.normalize("NFC")).length;

  const apiRunPath = (runId) => `/api/runs/${encodeURIComponent(runId)}`;

  const requestJson = async (path, options = {}) => {
    const controller = new AbortController();
    activeControllers.add(controller);
    let requestTimedOut = false;
    const timeout = window.setTimeout(() => {
      requestTimedOut = true;
      controller.abort();
    }, REQUEST_TIMEOUT_MS);
    try {
      let response;
      let payload;
      try {
        response = await window.fetch(path, {
          ...options,
          signal: controller.signal,
          headers: {
            Accept: "application/json",
            ...options.headers,
          },
        });
        payload = await response.json();
      } catch (error) {
        if (requestTimedOut
          && error instanceof DOMException
          && error.name === "AbortError") {
          throw new RequestTimeoutError();
        }
        throw error;
      }
      if (!response.ok) {
        const detail = typeof payload.detail === "string"
          ? payload.detail
          : `请求失败，HTTP ${response.status}`;
        const code = typeof payload.code === "string" ? payload.code : "HTTP_ERROR";
        throw new HttpError(response.status, code, detail);
      }
      return payload;
    } finally {
      window.clearTimeout(timeout);
      activeControllers.delete(controller);
    }
  };

  const isRetryableRequestError = (error) => error instanceof RequestTimeoutError
    || error instanceof TypeError
    || (error instanceof HttpError
      && (error.status === 408 || error.status === 429 || error.status >= 500));

  const abortAllRequests = () => {
    activeControllers.forEach((controller) => controller.abort());
  };

  const formatTime = (value) => {
    if (typeof value !== "string" || !value) {
      return "尚未记录";
    }
    const instant = new Date(value);
    if (Number.isNaN(instant.valueOf())) {
      return value;
    }
    return new Intl.DateTimeFormat("zh-CN", {
      dateStyle: "medium",
      timeStyle: "medium",
    }).format(instant);
  };

  const statusDescription = (state) => STATUS_COPY[state] ?? [state, "未知状态。"];

  const summarizeGoal = (goal) => {
    const characters = Array.from(goal);
    return characters.length <= 120
      ? goal
      : `${characters.slice(0, 117).join("")}...`;
  };

  const setFieldError = (input, error, message) => {
    input.setAttribute("aria-invalid", "true");
    error.textContent = message;
    error.hidden = false;
  };

  const clearFieldError = (input, error) => {
    input.removeAttribute("aria-invalid");
    error.textContent = "";
    error.hidden = true;
  };

  const updateCheckValueControl = (row, resetValue = false) => {
    const kind = row.querySelector("[data-check-kind]");
    const block = row.querySelector("[data-check-value-block]");
    const label = row.querySelector("[data-check-value-label]");
    const input = row.querySelector("[data-check-value]");
    const help = row.querySelector("[data-check-help]");
    if (!(kind instanceof HTMLSelectElement)
      || !(block instanceof HTMLElement)
      || !(label instanceof HTMLLabelElement)
      || !(input instanceof HTMLInputElement)
      || !(help instanceof HTMLElement)) {
      return;
    }
    if (resetValue) {
      input.value = "";
    }
    const isValueEmpty = kind.value === "valid_json";
    block.classList.toggle("check-value--empty", isValueEmpty);
    block.setAttribute("aria-hidden", String(isValueEmpty));
    input.disabled = isValueEmpty;
    input.required = !isValueEmpty;
    input.removeAttribute("min");
    input.removeAttribute("max");
    input.removeAttribute("step");
    input.removeAttribute("minlength");
    input.removeAttribute("maxlength");
    input.removeAttribute("inputmode");
    input.type = "text";
    if (kind.value === "contains" || kind.value === "not_contains") {
      label.textContent = kind.value === "contains" ? "需要包含的文本" : "不得出现的文本";
      help.textContent = "必填，1-500 字符，区分大小写。";
      input.minLength = 1;
    } else if (kind.value === "min_chars" || kind.value === "max_chars") {
      label.textContent = kind.value === "min_chars" ? "最少字符数" : "最多字符数";
      help.textContent = "必填，0-20000 的整数。";
      input.type = "number";
      input.min = "0";
      input.max = "20000";
      input.step = "1";
      input.inputMode = "numeric";
    } else if (kind.value === "json_has_keys") {
      label.textContent = "需要存在的 JSON 键";
      help.replaceChildren(
        "必填，用英文逗号分隔 1-20 个键；",
        textElement("span", "每个键限 1-100 字符", "help-text__phrase"),
        "。",
      );
      input.minLength = 1;
    }
  };

  const renumberCheckRows = () => {
    const list = document.querySelector("#check-list");
    const addButton = document.querySelector("#add-check");
    const limitMessage = document.querySelector("#check-limit-message");
    if (!(list instanceof HTMLElement)
      || !(addButton instanceof HTMLButtonElement)
      || !(limitMessage instanceof HTMLElement)) {
      return;
    }
    const rows = [...list.querySelectorAll("[data-check-row]")];
    rows.forEach((row, index) => {
      const position = index + 1;
      const legend = row.querySelector("legend");
      const kind = row.querySelector("[data-check-kind]");
      const kindLabel = row.querySelector("label[for^='check-kind-']");
      const value = row.querySelector("[data-check-value]");
      const valueLabel = row.querySelector("[data-check-value-label]");
      const help = row.querySelector("[data-check-help]");
      const error = row.querySelector("[data-check-error]");
      const remove = row.querySelector("[data-remove-check]");
      if (legend) {
        legend.textContent = `检查 ${position}`;
      }
      if (kind instanceof HTMLSelectElement && kindLabel instanceof HTMLLabelElement) {
        kind.id = `check-kind-${position}`;
        kindLabel.htmlFor = kind.id;
      }
      if (value instanceof HTMLInputElement
        && valueLabel instanceof HTMLLabelElement
        && help instanceof HTMLElement
        && error instanceof HTMLElement) {
        value.id = `check-value-${position}`;
        valueLabel.htmlFor = value.id;
        help.id = `check-help-${position}`;
        error.id = `check-error-${position}`;
        value.setAttribute("aria-describedby", `${help.id} ${error.id}`);
      }
      if (remove instanceof HTMLButtonElement) {
        remove.disabled = rows.length === 1;
        remove.setAttribute("aria-label", `移除检查 ${position}`);
      }
    });
    addButton.disabled = rows.length >= 5;
    addButton.setAttribute(
      "aria-label",
      rows.length >= 5 ? "已达到 5 条检查上限" : "添加检查",
    );
    limitMessage.textContent = rows.length >= 5
      ? "已达到 5 条检查上限。"
      : `还可添加 ${5 - rows.length} 条检查。`;
  };

  const setupCheckRow = (row) => {
    const kind = row.querySelector("[data-check-kind]");
    const value = row.querySelector("[data-check-value]");
    const error = row.querySelector("[data-check-error]");
    const remove = row.querySelector("[data-remove-check]");
    if (kind instanceof HTMLSelectElement) {
      kind.addEventListener("change", () => {
        updateCheckValueControl(row, true);
        if (value instanceof HTMLInputElement && error instanceof HTMLElement) {
          clearFieldError(value, error);
        }
      });
    }
    if (value instanceof HTMLInputElement && error instanceof HTMLElement) {
      value.addEventListener("input", () => clearFieldError(value, error));
    }
    if (remove instanceof HTMLButtonElement) {
      remove.addEventListener("click", () => {
        const parent = row.parentElement;
        const rowIndex = parent
          ? [...parent.querySelectorAll("[data-check-row]")].indexOf(row)
          : 0;
        row.remove();
        clearCheckSummary();
        renumberCheckRows();
        const remainingRows = parent
          ? [...parent.querySelectorAll("[data-check-row]")]
          : [];
        const neighbor = remainingRows[Math.min(rowIndex, remainingRows.length - 1)];
        const focusTarget = neighbor?.querySelector("[data-check-kind]")
          ?? document.querySelector("#add-check");
        focusTarget?.focus();
      });
    }
    updateCheckValueControl(row);
  };

  const addCheckRow = () => {
    const list = document.querySelector("#check-list");
    const first = list?.querySelector("[data-check-row]");
    if (!(list instanceof HTMLElement) || !(first instanceof HTMLFieldSetElement)) {
      return;
    }
    const rows = list.querySelectorAll("[data-check-row]");
    if (rows.length >= 5) {
      return;
    }
    const row = first.cloneNode(true);
    if (!(row instanceof HTMLFieldSetElement)) {
      return;
    }
    const kind = row.querySelector("[data-check-kind]");
    const value = row.querySelector("[data-check-value]");
    const clonedError = row.querySelector("[data-check-error]");
    if (kind instanceof HTMLSelectElement) {
      kind.value = "contains";
    }
    if (value instanceof HTMLInputElement) {
      value.value = "";
      if (clonedError instanceof HTMLElement) {
        clearFieldError(value, clonedError);
      }
    }
    list.append(row);
    clearCheckSummary();
    setupCheckRow(row);
    renumberCheckRows();
    kind?.focus();
  };

  const readCheck = (row, position) => {
    const kindControl = row.querySelector("[data-check-kind]");
    const valueControl = row.querySelector("[data-check-value]");
    const error = row.querySelector("[data-check-error]");
    if (!(kindControl instanceof HTMLSelectElement)
      || !(valueControl instanceof HTMLInputElement)
      || !(error instanceof HTMLElement)) {
      throw new Error(`检查 ${position} 缺少输入控件。`);
    }
    clearFieldError(valueControl, error);
    const reject = (message) => {
      setFieldError(valueControl, error, message);
      throw new Error(message);
    };
    const kind = kindControl.value;
    const value = valueControl.value;
    if (kind === "contains" || kind === "not_contains") {
      const length = normalizedCodePointLength(value);
      if (length < 1 || length > 500) {
        return reject(`检查 ${position} 的文本必须为 1-500 字符。`);
      }
      return { kind, value };
    }
    if (kind === "min_chars" || kind === "max_chars") {
      const number = Number(value);
      if (value === "" || !Number.isInteger(number) || number < 0 || number > 20000) {
        return reject(`检查 ${position} 的字符数必须为 0-20000 的整数。`);
      }
      return { kind, value: number };
    }
    if (kind === "valid_json") {
      return { kind: "valid_json" };
    }
    if (kind === "json_has_keys") {
      const keys = value.split(",").map((key) => key.trim()).filter(Boolean);
      if (keys.length < 1 || keys.length > 20
        || keys.some(
          (key) => normalizedCodePointLength(key) < 1
            || normalizedCodePointLength(key) > 100,
        )) {
        return reject(`检查 ${position} 需要 1-20 个键，每个键 1-100 字符。`);
      }
      return { kind: "json_has_keys", keys };
    }
    return reject(`检查 ${position} 使用了不支持的类型。`);
  };

  const buildTask = () => {
    const goalControl = document.querySelector("#goal");
    const iterationsControl = document.querySelector("#max-iterations");
    const rows = [...document.querySelectorAll("[data-check-row]")];
    if (!(goalControl instanceof HTMLTextAreaElement)
      || !(iterationsControl instanceof HTMLInputElement)) {
      throw new Error("表单尚未准备好，请刷新页面。");
    }
    const goal = goalControl.value;
    const maxIterations = Number(iterationsControl.value);
    const goalLength = normalizedCodePointLength(goal);
    if (goalLength < 1 || goalLength > 4000) {
      throw new Error("目标必须为 1-4000 字符。");
    }
    if (!Number.isInteger(maxIterations) || maxIterations < 1 || maxIterations > 5) {
      throw new Error("外层尝试预算必须为 1-5 的整数。");
    }
    const checks = rows.map((row, index) => readCheck(row, index + 1));
    if (checks.length < 1 || checks.length > 5) {
      throw new Error("必须设置 1-5 条检查。");
    }
    return { goal, checks, max_iterations: maxIterations };
  };

  const showFormError = (message, targetId = "") => {
    const summary = document.querySelector("#form-error-summary");
    if (!(summary instanceof HTMLElement)) {
      return;
    }
    const paragraph = textElement("p", "无法创建运行。");
    const phrase = ERROR_SUMMARY_PHRASES.find((item) => message.includes(item));
    if (phrase) {
      const phraseStart = message.indexOf(phrase);
      paragraph.append(
        document.createTextNode(message.slice(0, phraseStart)),
        textElement("span", phrase, "cjk-phrase"),
        document.createTextNode(message.slice(phraseStart + phrase.length)),
      );
    } else {
      paragraph.append(document.createTextNode(message));
    }
    summary.replaceChildren(paragraph);
    if (targetId) {
      const link = textElement("a", "前往第一个错误字段");
      link.href = `#${targetId}`;
      summary.append(link);
    }
    summary.hidden = false;
    summary.focus();
  };

  const clearFormError = () => {
    const summary = document.querySelector("#form-error-summary");
    if (summary instanceof HTMLElement) {
      summary.replaceChildren();
      summary.hidden = true;
    }
  };

  const clearCheckSummary = () => {
    const checksError = document.querySelector("#checks-error");
    const summary = document.querySelector("#form-error-summary");
    if (checksError instanceof HTMLElement) {
      checksError.textContent = "";
      checksError.hidden = true;
    }
    if (summary instanceof HTMLElement) {
      summary.replaceChildren();
      summary.hidden = true;
    }
  };

  const renderRunList = (page) => {
    const body = document.querySelector("#runs-body");
    const message = document.querySelector("#runs-message");
    if (!(body instanceof HTMLElement) || !(message instanceof HTMLElement)) {
      return;
    }
    body.replaceChildren();
    if (!Array.isArray(page.items) || page.items.length === 0) {
      message.textContent = "账本为空。创建第一个运行后会在这里显示。";
      return;
    }
    page.items.forEach((run) => {
      const row = document.createElement("tr");
      const goalSummary = summarizeGoal(run.goal);
      row.append(textElement("td", run.run_id, "ledger-id ledger-nowrap"));
      row.append(textElement("td", goalSummary, "ledger-goal"));
      const [statusWord, statusText] = statusDescription(run.state);
      row.append(textElement("td", `${statusWord}，${statusText}`, "ledger-status ledger-nowrap"));
      row.append(textElement("td", `${run.attempt_count} / ${run.max_iterations} 次`, "ledger-budget ledger-nowrap"));
      row.append(textElement("td", formatTime(run.created_at), "ledger-time ledger-nowrap"));
      const detailCell = document.createElement("td");
      detailCell.className = "ledger-action ledger-nowrap";
      const link = textElement("a", `查看“${goalSummary}”详情`);
      link.href = `/runs/${encodeURIComponent(run.run_id)}`;
      link.setAttribute("aria-label", `查看“${goalSummary}”运行详情`);
      detailCell.append(link);
      row.append(detailCell);
      body.append(row);
    });
    message.textContent = `共 ${page.total} 个运行，本页显示 ${page.items.length} 个。`;
  };

  const loadRuns = async () => {
    const message = document.querySelector("#runs-message");
    const retry = document.querySelector("#retry-runs");
    if (!(message instanceof HTMLElement) || !(retry instanceof HTMLButtonElement)) {
      return;
    }
    message.textContent = "正在读取本地账本。";
    retry.hidden = true;
    try {
      const page = await requestJson("/api/runs?limit=20&offset=0");
      renderRunList(page);
    } catch (error) {
      if (!pageClosing) {
        message.textContent = error instanceof Error
          ? `无法读取账本。${error.message}`
          : "无法读取账本，请重试。";
        retry.hidden = false;
      }
    }
  };

  const setupIndexPage = () => {
    const form = document.querySelector("#run-form");
    const goal = document.querySelector("#goal");
    const goalCount = document.querySelector("#goal-count");
    const goalError = document.querySelector("#goal-error");
    const iterations = document.querySelector("#max-iterations");
    const iterationsError = document.querySelector("#iterations-error");
    const checksError = document.querySelector("#checks-error");
    const submit = document.querySelector("#submit-run");
    const add = document.querySelector("#add-check");
    const retry = document.querySelector("#retry-runs");
    if (!(form instanceof HTMLFormElement)
      || !(goal instanceof HTMLTextAreaElement)
      || !(goalCount instanceof HTMLOutputElement)
      || !(goalError instanceof HTMLElement)
      || !(iterations instanceof HTMLInputElement)
      || !(iterationsError instanceof HTMLElement)
      || !(checksError instanceof HTMLElement)
      || !(submit instanceof HTMLButtonElement)
      || !(add instanceof HTMLButtonElement)
      || !(retry instanceof HTMLButtonElement)) {
      return;
    }
    document.querySelectorAll("[data-check-row]").forEach(setupCheckRow);
    renumberCheckRows();
    add.addEventListener("click", addCheckRow);
    retry.addEventListener("click", loadRuns);
    goal.addEventListener("input", () => {
      goalCount.textContent = `${normalizedCodePointLength(goal.value)} / 4000 字符`;
      clearFieldError(goal, goalError);
    });
    iterations.addEventListener("input", () => clearFieldError(iterations, iterationsError));
    let pendingSubmission = null;
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      clearFormError();
      clearFieldError(goal, goalError);
      clearFieldError(iterations, iterationsError);
      checksError.textContent = "";
      checksError.hidden = true;
      let invalid = false;
      const goalLength = normalizedCodePointLength(goal.value);
      if (goalLength < 1 || goalLength > 4000) {
        setFieldError(goal, goalError, "目标必须为 1-4000 字符。");
        invalid = true;
      }
      const iterationValue = Number(iterations.value);
      if (!Number.isInteger(iterationValue) || iterationValue < 1 || iterationValue > 5) {
        setFieldError(iterations, iterationsError, "外层尝试预算必须为 1-5 的整数。");
        invalid = true;
      }
      if (invalid) {
        const firstInvalidId = goal.hasAttribute("aria-invalid")
          ? goal.id
          : iterations.id;
        showFormError(INVALID_FORM_COPY, firstInvalidId);
        return;
      }
      let task;
      try {
        task = buildTask();
      } catch (error) {
        const message = error instanceof Error ? error.message : "请检查所有字段。";
        checksError.textContent = message;
        checksError.hidden = false;
        const firstInvalidCheck = document.querySelector("#check-list [aria-invalid='true']");
        const targetId = firstInvalidCheck instanceof HTMLInputElement
          ? firstInvalidCheck.id
          : "check-list";
        showFormError(
          `检查设置未通过检查。${message} 请修正标出的检查，然后再次提交表单。`,
          targetId,
        );
        return;
      }
      const fingerprint = JSON.stringify(task);
      if (!pendingSubmission || pendingSubmission.fingerprint !== fingerprint) {
        pendingSubmission = {
          fingerprint,
          createKey: crypto.randomUUID(),
          startKey: crypto.randomUUID(),
          runId: null,
        };
      }
      submit.disabled = true;
      submit.textContent = "正在创建";
      try {
        if (!pendingSubmission.runId) {
          const created = await requestJson("/api/runs", {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Idempotency-Key": pendingSubmission.createKey,
            },
            body: fingerprint,
          });
          pendingSubmission.runId = created.run.run_id;
        }
        submit.textContent = "正在开始";
        const runId = pendingSubmission.runId;
        await requestJson(`${apiRunPath(runId)}/start`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "Idempotency-Key": pendingSubmission.startKey,
          },
          body: "{}",
        });
        window.location.assign(`/runs/${encodeURIComponent(runId)}`);
      } catch {
        showFormError(REQUEST_FORM_COPY);
        submit.disabled = false;
        submit.textContent = "重试创建并开始";
      }
    });
    loadRuns();
  };

  const appendHeaderRow = (table, labels) => {
    const head = document.createElement("thead");
    const row = document.createElement("tr");
    labels.forEach((label) => {
      const cell = textElement("th", label);
      cell.scope = "col";
      row.append(cell);
    });
    head.append(row);
    table.append(head);
  };

  const buildChecksTable = (attempt) => {
    const scroll = document.createElement("div");
    scroll.className = "table-scroll";
    scroll.tabIndex = 0;
    scroll.setAttribute("aria-label", `第 ${attempt.attempt_no} 次尝试的检查收据，可横向滚动`);
    const table = document.createElement("table");
    table.className = "receipt-table";
    const caption = textElement(
      "caption",
      `第 ${attempt.attempt_no} 次尝试的逐条验证证据。表格过宽时可横向滚动。`,
    );
    table.append(caption);
    appendHeaderRow(table, ["序号", "检查", "期望", "观察", "结论"]);
    const body = document.createElement("tbody");
    attempt.checks.forEach((receipt) => {
      const row = document.createElement("tr");
      row.append(textElement("td", String(receipt.position)));
      row.append(textElement("td", CHECK_LABELS[receipt.kind] ?? receipt.kind));
      row.append(textElement("td", receipt.expected));
      row.append(textElement("td", receipt.observed));
      row.append(textElement(
        "td",
        receipt.passed ? "通过" : "未通过",
        receipt.passed ? "result-pass" : "result-fail",
      ));
      body.append(row);
    });
    table.append(body);
    scroll.append(table);
    return scroll;
  };

  const renderAttempts = (attempts) => {
    const timeline = document.querySelector("#attempt-timeline");
    const empty = document.querySelector("#attempt-empty");
    const candidateOutput = document.querySelector("#candidate-output");
    if (!(timeline instanceof HTMLElement)
      || !(empty instanceof HTMLElement)
      || !(candidateOutput instanceof HTMLElement)) {
      return;
    }
    empty.hidden = attempts.length > 0;
    let latestCandidate = null;
    attempts.forEach((attempt) => {
      const existing = timeline.querySelector(`[data-attempt-no="${attempt.attempt_no}"]`);
      if (attempt.outcome === "GENERATED") {
        latestCandidate = attempt.candidate;
      }
      if (existing) {
        return;
      }
      const article = document.createElement("article");
      article.className = "attempt";
      article.dataset.attemptNo = String(attempt.attempt_no);
      article.append(textElement("h3", `第 ${attempt.attempt_no} 次尝试`));
      article.append(textElement("p", `生成结果：${attempt.outcome}`, "attempt__meta"));
      if (attempt.outcome === "GENERATED") {
        const usage = attempt.usage;
        article.append(textElement(
          "p",
          `令牌用量：输入 ${usage.input_tokens}，输出 ${usage.output_tokens}，合计 ${usage.total_tokens}`,
          "attempt__meta tabular",
        ));
        const candidateText = attempt.candidate === ""
          ? EMPTY_CANDIDATE_COPY
          : attempt.candidate;
        const candidate = textElement("pre", candidateText);
        candidate.setAttribute("aria-label", `第 ${attempt.attempt_no} 次尝试的候选纯文本`);
        if (attempt.candidate === "") {
          candidate.dataset.candidateState = "generated-empty";
        } else {
          candidate.dataset.candidateState = "generated";
        }
        candidate.tabIndex = 0;
        article.append(candidate);
        article.append(buildChecksTable(attempt));
      } else {
        article.append(textElement("p", `生成未完成：${attempt.message}`));
      }
      timeline.append(article);
    });
    if (latestCandidate !== null) {
      const candidateText = latestCandidate === ""
        ? EMPTY_CANDIDATE_COPY
        : latestCandidate;
      setTextIfChanged(candidateOutput, candidateText);
      candidateOutput.dataset.candidateState = latestCandidate === ""
        ? "generated-empty"
        : "generated";
      candidateOutput.tabIndex = 0;
    } else {
      setTextIfChanged(candidateOutput, "尚无候选");
      candidateOutput.dataset.candidateState = "absent";
      candidateOutput.removeAttribute("tabindex");
    }
  };

  const nextStepCopy = (run) => {
    if (run.state === "DRAFT") {
      return "尚未进入队列，可以取消。";
    }
    if (run.state === "QUEUED") {
      return "等待本地工作器，可以取消。";
    }
    if (run.state === "RUNNING") {
      return run.cancel_requested
        ? "取消请求已记录，最终结果可能与完成发生竞争。"
        : "正在生成和验证，可以请求取消。";
    }
    return "此运行已终止，不会再发出模型请求。";
  };

  const renderRunDetail = (detail) => {
    const statusBand = document.querySelector("#status-band");
    const statusWord = document.querySelector("#status-word");
    const description = document.querySelector("#status-description");
    const budget = document.querySelector("#budget-text");
    const nextStep = document.querySelector("#next-step");
    const cancel = document.querySelector("#cancel-run");
    if (!(statusBand instanceof HTMLElement)
      || !(statusWord instanceof HTMLElement)
      || !(description instanceof HTMLElement)
      || !(budget instanceof HTMLElement)
      || !(nextStep instanceof HTMLElement)
      || !(cancel instanceof HTMLButtonElement)) {
      return;
    }
    const run = detail.run;
    const attempts = Array.isArray(detail.attempts) ? detail.attempts : [];
    const [word, copy] = statusDescription(run.state);
    setTextIfChanged(statusWord, word);
    setTextIfChanged(description, copy);
    setTextIfChanged(budget, `已用 ${attempts.length} / ${run.task.max_iterations} 次尝试`);
    setTextIfChanged(nextStep, nextStepCopy(run));
    if (run.state !== lastRunState) {
      statusBand.classList.remove(
        "status--success",
        "status--warning",
        "status--error",
        "status--info",
        "status--neutral",
      );
      if (run.state === "PASSED") {
        statusBand.classList.add("status--success");
      } else if (run.state === "EXHAUSTED") {
        statusBand.classList.add("status--warning");
      } else if (run.state === "FAILED") {
        statusBand.classList.add("status--error");
      } else if (run.state === "CANCELLED") {
        statusBand.classList.add("status--neutral");
      } else {
        statusBand.classList.add("status--info");
      }
    }
    const cancellable = run.state === "DRAFT" || run.state === "QUEUED" || run.state === "RUNNING";
    cancel.hidden = !cancellable;
    cancel.disabled = run.state === "RUNNING" && run.cancel_requested;
    cancel.textContent = cancel.disabled ? "已请求取消" : "取消运行";
    renderAttempts(attempts);
    lastRunState = run.state;
    pollingStopped = TERMINAL_STATES.has(run.state) || !POLLING_STATES.has(run.state);
  };

  const showRunError = () => {
    const error = document.querySelector("#run-error");
    const message = document.querySelector("#run-error-message");
    const action = document.querySelector("#run-error-action");
    if (error instanceof HTMLElement
      && message instanceof HTMLElement
      && action instanceof HTMLAnchorElement) {
      setTextIfChanged(message, "暂时无法更新运行，当前内容可能已过期；系统会自动重试。");
      action.hidden = true;
      error.hidden = false;
    }
  };

  const showCancelError = () => {
    const error = document.querySelector("#run-error");
    const message = document.querySelector("#run-error-message");
    const action = document.querySelector("#run-error-action");
    if (error instanceof HTMLElement
      && message instanceof HTMLElement
      && action instanceof HTMLAnchorElement) {
      setTextIfChanged(message, "取消请求未确认，请选择重试取消；页面状态将继续自动更新。");
      action.hidden = true;
      error.hidden = false;
    }
  };

  const showPermanentRunError = (error) => {
    const statusBand = document.querySelector("#status-band");
    const statusWord = document.querySelector("#status-word");
    const description = document.querySelector("#status-description");
    const budget = document.querySelector("#budget-text");
    const nextStep = document.querySelector("#next-step");
    const cancel = document.querySelector("#cancel-run");
    const errorContainer = document.querySelector("#run-error");
    const errorMessage = document.querySelector("#run-error-message");
    const errorAction = document.querySelector("#run-error-action");
    if (!(statusBand instanceof HTMLElement)
      || !(statusWord instanceof HTMLElement)
      || !(description instanceof HTMLElement)
      || !(budget instanceof HTMLElement)
      || !(nextStep instanceof HTMLElement)
      || !(cancel instanceof HTMLButtonElement)
      || !(errorContainer instanceof HTMLElement)
      || !(errorMessage instanceof HTMLElement)
      || !(errorAction instanceof HTMLAnchorElement)) {
      return;
    }
    const isMissing = error instanceof HttpError && error.status === 404;
    const isInvalid = error instanceof HttpError
      && (error.status === 400 || error.status === 422);
    const word = isMissing ? "运行不存在" : isInvalid ? "运行 ID 无效" : "无法读取运行";
    const copy = isMissing
      ? "本地账本中没有这个运行。"
      : isInvalid
        ? "此运行地址无效，无法读取详情。"
        : "服务器返回了无法继续轮询的响应。";
    setTextIfChanged(statusWord, word);
    setTextIfChanged(description, copy);
    setTextIfChanged(budget, "未读取运行预算");
    setTextIfChanged(nextStep, "请返回新建运行。");
    setTextIfChanged(errorMessage, `${copy} 请返回新建运行。`);
    statusBand.classList.remove(
      "status--success",
      "status--warning",
      "status--info",
      "status--neutral",
    );
    statusBand.classList.add("status--error");
    cancel.hidden = true;
    errorAction.hidden = false;
    errorContainer.hidden = false;
    pollingStopped = true;
    lastRunState = "UNAVAILABLE";
  };

  const clearRunError = () => {
    const error = document.querySelector("#run-error");
    const message = document.querySelector("#run-error-message");
    const action = document.querySelector("#run-error-action");
    if (error instanceof HTMLElement
      && message instanceof HTMLElement
      && action instanceof HTMLAnchorElement) {
      message.textContent = "";
      action.hidden = true;
      error.hidden = true;
    }
  };

  const schedulePoll = (delay = POLL_DELAY_MS) => {
    if (pollingStopped
      || pageClosing
      || pageSuspended
      || runMutationInFlight
      || document.hidden
      || pollTimer !== null) {
      return;
    }
    pollTimer = window.setTimeout(() => {
      pollTimer = null;
      void pollRun();
    }, delay);
  };

  const pollRun = async () => {
    const body = document.body;
    const runId = body.dataset.runId;
    if (!runId
      || pollInFlight
      || pollingStopped
      || pageClosing
      || pageSuspended
      || runMutationInFlight
      || document.hidden) {
      return;
    }
    pollInFlight = true;
    const responseGeneration = runRequestGeneration;
    try {
      const detail = await requestJson(apiRunPath(runId));
      if (responseGeneration !== runRequestGeneration) {
        return;
      }
      clearRunError();
      renderRunDetail(detail);
    } catch (error) {
      if (responseGeneration === runRequestGeneration
        && !document.hidden
        && !pageClosing
        && !pageSuspended) {
        if (error instanceof HttpError && PERMANENT_POLL_STATUSES.has(error.status)) {
          showPermanentRunError(error);
        } else if (isRetryableRequestError(error)) {
          showRunError();
        } else {
          showPermanentRunError(error);
        }
      }
    } finally {
      pollInFlight = false;
      schedulePoll();
    }
  };

  const suspendPolling = () => {
    pageSuspended = true;
    runRequestGeneration += 1;
    if (pollTimer !== null) {
      window.clearTimeout(pollTimer);
      pollTimer = null;
    }
    abortAllRequests();
  };

  const stopForPageExit = () => {
    pageClosing = true;
    suspendPolling();
  };

  const setupRunPage = () => {
    const cancel = document.querySelector("#cancel-run");
    const runId = document.body.dataset.runId;
    if (!(cancel instanceof HTMLButtonElement) || !runId) {
      return;
    }
    cancel.addEventListener("click", async () => {
      runMutationInFlight = true;
      runRequestGeneration += 1;
      if (pollTimer !== null) {
        window.clearTimeout(pollTimer);
        pollTimer = null;
      }
      abortAllRequests();
      cancel.disabled = true;
      cancel.textContent = "正在取消";
      try {
        const detail = await requestJson(`${apiRunPath(runId)}/cancel`, { method: "POST" });
        clearRunError();
        renderRunDetail(detail);
      } catch {
        cancel.disabled = false;
        cancel.textContent = "重试取消";
        showCancelError();
      } finally {
        runMutationInFlight = false;
        schedulePoll();
      }
    });
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) {
        suspendPolling();
      } else if (lastRunState === null || POLLING_STATES.has(lastRunState)) {
        pageSuspended = false;
        schedulePoll(0);
      }
    });
    window.addEventListener("pagehide", (event) => {
      suspendPolling();
      if (!event.persisted) {
        pageClosing = true;
      }
    });
    window.addEventListener("pageshow", (event) => {
      if (!event.persisted) {
        return;
      }
      pageClosing = false;
      pageSuspended = false;
      if (lastRunState === null || POLLING_STATES.has(lastRunState)) {
        schedulePoll(0);
      }
    });
    window.addEventListener("beforeunload", stopForPageExit);
    window.addEventListener("unload", stopForPageExit);
    schedulePoll(0);
  };

  const initialize = () => {
    const page = document.body.dataset.page;
    if (page === "index") {
      setupIndexPage();
    } else if (page === "run") {
      setupRunPage();
    }
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initialize, { once: true });
  } else {
    initialize();
  }
})();
