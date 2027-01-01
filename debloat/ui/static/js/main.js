// State, navigation and server calls. Drawing happens in views.js.

import { ClosedError, DeniedError, RequestError, post, signIn } from "./api.js";
import * as views from "./views.js";

const DONE = "debloat-done-job";
const ticks = () => "debloat-selected:" + JSON.stringify(target());
const find = (id) => document.getElementById(id);

const state = {
  screen: "loading",
  loading: "Starting",
  devices: [],
  phone: false,
  system: "",
  device: null,
  apps: [],
  selected: null, // null until the first list, which starts with the safe defaults
  query: "",
  showLocked: false,
  review: null,
  job: null,
  history: null,
  error: "",
  notice: "", // one-line result of loading a selection file
  loaded: null, // ad setting IDs ticked by a loaded selection file
  quit: false,
  denied: false,
};

let following = 0; // only the newest follow() loop may draw
const MAX_SELECTION_BYTES = 512000; // selection.MAX_BYTES; tests keep the two equal
let visit = 0; // goes up on every move, so a slow reply cannot replace a newer screen

function draw() {
  find("view").dataset.screen = state.screen;
  const { view, bar } = views[state.screen](state, actions);
  const focused = [...find("bar").querySelectorAll("button")].indexOf(document.activeElement);
  find("view").replaceChildren(...view.flat().filter(Boolean));
  find("bar").replaceChildren(...(bar || []));
  find("bar").hidden = !bar;
  if (focused >= 0) {
    // A redraw replaces the focused button, so give focus to its replacement.
    const button = find("bar").querySelectorAll("button")[focused];
    if (button && !button.disabled) button.focus();
    else find("view").querySelector("h1").focus({ preventScroll: true });
  }

  const locked = ["loading", "progress", "closed"].includes(state.screen);
  const inRound = state.screen === "android" && !["review", "confirm", "done", "report"].includes(state.page.kind);
  // The phone app lays the page out like a phone app: tab bar at the bottom, hidden while a task runs.
  // Boolean(): toggle() with undefined flips the class instead of removing it.
  document.documentElement.classList.toggle("phone-app", Boolean(state.phone));
  document.documentElement.classList.toggle("in-task", Boolean(state.phone && (locked || inRound)));
  if (state.phone) {
    find("nav-device").lastChild.textContent = "This phone";
    find("back").lastChild.textContent = "This phone";
    find("back").setAttribute("aria-label", "Back to this phone");
  }
  find("nav-device").disabled = locked || inRound;
  find("back").hidden = locked || inRound || state.screen === "device";
  if (state.screen === "device") find("nav-device").setAttribute("aria-current", "page");
  else find("nav-device").removeAttribute("aria-current");
  const tab = state.screen === "ads" ? "nav-ads" : state.screen === "history" ? "nav-history" : "nav-apps";
  for (const id of ["nav-apps", "nav-history", "nav-ads"]) {
    find(id).disabled = locked || inRound || !state.device;
    if (id === tab && state.device && state.screen !== "device") find(id).setAttribute("aria-current", "page");
    else find(id).removeAttribute("aria-current");
  }
  find("quit").disabled = state.screen === "loading" || state.screen === "progress" || state.screen === "closed";
  find("quit").hidden = state.phone;
  find("device").hidden = !state.device;
  find("device").dataset.platform = state.device ? state.device.platform : "";
  find("device-name").textContent = state.device ? state.device.label : "";
  find("device-detail").textContent = state.device ? state.device.detail : "";
  watchPhone();
}

/** While the phone setup steps show, check every few seconds and redraw when something changes. */
function watchPhone() {
  clearTimeout(watchPhone.timer);
  if (state.screen !== "device" || !document.getElementById("phone-guide")) return;
  const mine = visit;
  watchPhone.timer = setTimeout(async () => {
    if (mine !== visit || state.screen !== "device") return;
    if (document.hidden) return watchPhone();
    let reply;
    try {
      reply = await post("/api/devices", {}, 0);
    } catch {
      return watchPhone(); // the heartbeat notices a closed server
    }
    if (mine !== visit || state.screen !== "device") return;
    const sign = (list) => JSON.stringify(list.map((item) => [item.device_id, item.stage, item.ready, item.problem]));
    if (sign(reply.devices) === sign(state.devices)) return watchPhone();
    // Keep what the person typed or opened: a redraw replaces the whole page.
    const typed = [...find("view").querySelectorAll("input[id]")].map((input) => [input.id, input.value]);
    const open = [...find("view").querySelectorAll("details[id]")].map((item) => [item.id, item.open]);
    Object.assign(state, { devices: reply.devices, wireless: reply.wireless, system: reply.system });
    draw();
    for (const [id, value] of typed) if (find(id) && !find(id).value) find(id).value = value;
    for (const [id, isOpen] of open) if (find(id)) find(id).open = isOpen;
  }, 3000);
}

function show(screen, changes = {}) {
  visit += 1;
  Object.assign(state, { error: "", notice: "", loaded: null }, changes, { screen });
  draw();
  // One short entrance per new page, so a change of step is easy to notice.
  const page = find("view");
  page.classList.remove("enter");
  void page.offsetWidth;
  page.classList.add("enter");
  // Drop the class once the page is in, so later redraws (progress updates) do not replay it.
  clearTimeout(show.settle);
  show.settle = setTimeout(() => page.classList.remove("enter"), 700);
  const heading = find("view").querySelector("h1");
  document.title = `${heading.textContent} - Debloat Kit`;
  window.scrollTo(0, 0);
  heading.focus({ preventScroll: true });
}

const wait = (text) => show("loading", { loading: text });

function close(changes = {}) {
  following += 1;
  if (state.screen !== "closed") show("closed", changes);
}

/** Run a step. A closed server ends the session; other errors go to onError. */
async function attempt(step, onError) {
  try {
    await step();
  } catch (error) {
    if (error instanceof ClosedError) close();
    else if (error instanceof DeniedError) close({ denied: true });
    else await attempt(async () => onError(error.message), () => close());
  }
}

const target = () => ({ platform: state.device.platform, device_id: state.device.device_id });

const savedChoices = () => {
  const saved = sessionStorage.getItem(ticks());
  return saved ? new Map(JSON.parse(saved)) : null;
};

async function loadApps(error = "") {
  if (state.device.platform === "android") return androidStep();
  wait("Reading your apps");
  const mine = visit;
  const { apps } = await post("/api/apps", target());
  if (mine !== visit) return;
  const open = apps.filter((app) => app.selectable);
  const saved = savedChoices();
  const ticked = open.filter((app) => (saved ? saved.get(app.id) === app.undo : app.preselected));
  show("apps", { apps, selected: new Set(ticked.map((app) => app.id)), error });
}

/** Show results. Removed apps lose their tick, so bringing one back does not select it again. */
function finish(job) {
  const saved = savedChoices();
  if (saved) {
    for (const event of job.events) {
      if (event.type === "app_done" && event.status === "removed") saved.delete(event.app_id);
    }
    sessionStorage.setItem(ticks(), JSON.stringify([...saved]));
  }
  show("results", { job });
}

/** Follow a job until it ends, starting with every event so far. */
async function follow(job) {
  const t = job.target;
  if (!state.phone && (state.device?.platform !== t.platform || state.device?.device_id !== t.device_id)) {
    state.device = state.devices.find((d) => d.ready && d.platform === t.platform && d.device_id === t.device_id)
      || { ...t, detail: t.device_id };
    state.selected = null;
  }
  const mine = (following += 1);
  if (job.running) show("progress", { job });
  else finish(job);
  while (state.job.running) {
    await new Promise((done) => setTimeout(done, 500));
    const { job: next } = await post("/api/job", { after: state.job.next });
    if (mine !== following) return;
    if (!next || next.job_id !== state.job.job_id) return start();
    const fresh = next.events;
    const changed = fresh.length || next.stopping !== state.job.stopping || !next.running;
    state.job = { ...next, total: next.total || state.job.total, events: [...state.job.events, ...fresh] };
    for (const event of fresh) {
      if (event.type === "app_done") find("live").textContent = `${event.name || event.app_id}: ${event.status.replace("_", " ")}`;
    }
    if (!next.running) finish(state.job);
    else if (changed) draw();
  }
}

async function currentJob() {
  const { job } = await post("/api/job", { after: 0 });
  return job;
}

async function startJob(route, body, onError) {
  const before = await currentJob();
  try {
    await post(route, body);
  } catch (error) {
    if (!(error instanceof RequestError)) throw error;
    const job = await currentJob();
    // It may have started anyway: from another tab, or before a dropped reply was sent again.
    const started = job && (job.running || job.job_id !== before?.job_id);
    if (!started) return onError(error.message);
  }
  return follow(await currentJob());
}

async function start(folder, attach = false) {
  await attempt(
    async () => {
      wait("Checking devices");
      if (typeof folder === "string") await post("/api/adb-folder", { folder });
      const { devices, wireless, system, phone, pending, page, page_device: pageDevice, warning } = await post("/api/devices");
      const device = phone ? devices.find((item) => item.ready) : null;
      Object.assign(state, { devices, wireless, system, phone, device, selected: null, query: "", showLocked: false });
      const job = await currentJob();
      if (device && !job?.running) {
        if (pending) return androidStep();
        if (attach && page) return show("android", { page });
      }
      if (!phone && attach && page && !job?.running) {
        // The page was reloaded in the middle of a round: go back to its restart, check or undo.
        state.device = devices.find((item) => item.platform === "android" && item.device_id === pageDevice)
          || { platform: "android", device_id: pageDevice, label: "Android phone", detail: "" };
        return show("android", { page });
      }
      if (job && (job.running || job.job_id !== sessionStorage.getItem(DONE))) return follow(job);
      return show("device", { error: warning || "" });
    },
    (error) => show("device", { device: null, error }),
  );
}

async function androidStep(reply) {
  const step = state.page?.step;
  wait(reply === undefined ? "Checking Android roles, inventory and storage" :
    reply === "restart" ? "Waiting for Android to restart" :
    reply === "ok" ? "Verifying changes and measuring results" : "Checking your selection");
  const page = await post("/api/android", { ...target(), step, reply }, 0);
  show("android", { page });
}

/** Hand a selection file to the browser's own download. Nothing leaves this PC. */
function download(text, name) {
  const url = URL.createObjectURL(new Blob([text], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const skippedText = (skipped) => skipped.length
  ? ` Skipped ${skipped.length} unavailable here: ${skipped.join(", ")}.`
  : "";

/** Show a file problem without a redraw, so the live checkboxes keep every manual edit. */
function fileError(error) {
  find("selection-error")?.remove();
  const alert = views.h("div", { id: "selection-error", class: "note bad", role: "alert" }, error);
  find("view").querySelector("h1").after(alert);
  alert.scrollIntoView({ block: "nearest" });
}

const actions = {
  saveChoices: (part, ids) => attempt(async () => {
    const reply = await post("/api/selection/save", { ...target(), apps: part === "apps" ? ids : [], ads: part === "ads" ? ids : [] });
    download(reply.text, reply.filename);
  }, fileError),

  /** Tick what a saved file lists. Nothing changes until Review or Apply. */
  loadChoices: (part, file) => {
    const mine = ++visit;
    return attempt(async () => {
      if (file.size > MAX_SELECTION_BYTES) throw new Error(`Selection file exceeds ${MAX_SELECTION_BYTES} bytes.`);
      const bytes = await file.arrayBuffer();
      if (mine !== visit) return;
      let text;
      try {
        text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes);
      } catch {
        throw new Error("Choose a UTF-8 selection file.");
      }
      const reply = await post("/api/selection/load", { ...target(), part, text });
      if (mine !== visit) return;
      const notice = `Ticked ${reply.ids.length} from ${file.name}. Nothing changes until you confirm.${skippedText(reply.skipped)}`;
      if (state.screen === "android") show("android", { loaded: new Set(reply.ids), notice });
      else if (part === "apps") {
        show("apps", { selected: new Set(reply.ids), notice });
        actions.remember();
      } else show("ads", { loaded: new Set(reply.ids), notice });
    }, (error) => {
      if (mine === visit) fileError(error);
    });
  },

  applyAds: (options) => mutateAds("/api/ads/apply", options),
  restoreAds: () => mutateAds("/api/ads/restore", {}),
  answer: (reply) => attempt(() => androidStep(reply), (error) => show("device", { device: null, error })),
  start,
  setup: () => {
    const guide = find("phone-guide");
    guide.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
    guide.focus({ preventScroll: true });
  },
  wireless: (body) => attempt(async () => {
    wait("Connecting over Wi-Fi");
    await post("/api/adb-wireless", body, 0);
    await start();
  }, (error) => show("device", { device: null, error })),
  installAdb: () => attempt(async () => {
    wait("Downloading and verifying Platform-Tools");
    await post("/api/adb-install", { accepted: true }, 0);
    await start();
  }, (error) => show("device", { device: null, error })),

  choose: (device) => {
    Object.assign(state, { device, selected: null, query: "", showLocked: false });
    return attempt(() => loadApps(), (error) => show("device", { device: null, error }));
  },

  review: () =>
    attempt(
      async () => {
        const ids = [...state.selected];
        wait("Checking your selection");
        const mine = visit;
        const review = await post("/api/review", { ...target(), ids });
        if (mine !== visit) return;
        const shown = new Map(state.apps.map((app) => [app.id, app.undo]));
        if (review.apps.some((app) => app.undo !== shown.get(app.id))) {
          return loadApps("Restore options changed. Check your choices again before removing apps.");
        }
        show("review", { review });
      },
      (error) => attempt(() => loadApps(error), (message) => show("device", { device: null, error: message })),
    ),

  remember: () => {
    const choices = state.apps.filter((app) => state.selected.has(app.id)).map((app) => [app.id, app.undo]);
    sessionStorage.setItem(ticks(), JSON.stringify(choices));
  },

  backToApps: () => show("apps"),

  apply: () =>
    attempt(
      () => {
        // Leave the review at once: from here, going back would not cancel anything.
        wait("Starting the removal");
        return startJob("/api/apply", { review_id: state.review.review_id }, (error) => loadApps(error));
      },
      (error) => show("device", { device: null, error }),
    ),

  stop: () =>
    attempt(
      async () => {
        await post("/api/job/stop");
        state.job.stopping = true;
        draw();
      },
      (error) => {
        state.error = error;
        draw();
      },
    ),

  restore: (ids) => {
    const restore = () => attempt(
      () => {
        wait("Starting the restore");
        return startJob("/api/restore", { ...target(), ids, confirmed: true }, (error) => openHistory(error));
      },
      (error) => show("device", { device: null, error }),
    );
    if (!state.phone) return restore();
    show("confirmChange", { change: {
      title: ids.length === 1 ? "Restore this app?" : "Restore these apps?",
      details: ids, label: "Restore", confirm: restore, cancel: () => show("history"),
    } });
  },

  undoChanges: (ids) => {
    const undo = () => attempt(
      () => {
        wait("Undoing the changes");
        return startJob("/api/undo", { ...target(), ids, confirmed: true }, (error) => openHistory(error));
      },
      (error) => show("device", { device: null, error }),
    );
    if (!state.phone) return undo();
    show("confirmChange", { change: {
      title: "Undo the changes to this app?",
      details: ids, label: "Undo", confirm: undo, cancel: () => show("history"),
    } });
  },

  done: () => {
    sessionStorage.setItem(DONE, state.job.job_id);
    return attempt(() => loadApps(), (error) => show("device", { device: null, error }));
  },
};

async function openHistory(error = "") {
  wait("Reading your history");
  const mine = visit;
  const history = await post("/api/history", target());
  if (mine === visit) show("history", { history, error });
}

async function openAds(error = "") {
  wait("Reading ad settings");
  const mine = visit;
  const ads = await post("/api/ads", target());
  if (mine === visit) show("ads", { ads, error });
}

function mutateAds(route, options) {
  if (state.screen !== "ads") return;
  const apply = () => attempt(async () => {
    wait("Updating ad settings");
    const ads = await post(route, { ...target(), ...options, confirmed: true }, 0);
    show("ads", { ads });
  }, async (error) => {
    await attempt(() => openAds(error), (refreshError) => show("ads", { error: `${error} ${refreshError}` }));
  });
  if (!state.phone) return apply();
  const undo = route === "/api/ads/restore";
  show("confirmChange", { change: {
    title: undo ? "Restore Private DNS?" : "Change Private DNS?",
    details: [undo ? "Put back the Private DNS settings saved for this phone."
      : `This phone will send DNS queries to ${options.server}.`],
    label: undo ? "Restore" : "Apply", confirm: apply, cancel: () => show("ads"),
  } });
}

const leaveResults = () => {
  if (state.screen === "results") sessionStorage.setItem(DONE, state.job.job_id);
};

find("nav-device").addEventListener("click", () => {
  leaveResults();
  start();
});

find("back").addEventListener("click", () => {
  leaveResults();
  start();
});

find("nav-apps").addEventListener("click", () => {
  if (state.screen === "apps") return;
  leaveResults();
  attempt(() => loadApps(), (error) => show("device", { device: null, error }));
});

find("nav-history").addEventListener("click", () => {
  leaveResults();
  attempt(() => openHistory(), (error) => show("device", { device: null, error }));
});

find("nav-ads").addEventListener("click", () => {
  leaveResults();
  attempt(() => openAds(), (error) => show("device", { device: null, error }));
});

const systemDark = matchMedia("(prefers-color-scheme: dark)");
const systemTheme = () => (systemDark.matches ? "dark" : "light");

function setTheme(next) {
  const root = document.documentElement;
  const swap = () => { root.dataset.theme = next; };
  if (document.startViewTransition && !matchMedia("(prefers-reduced-motion: reduce)").matches) document.startViewTransition(swap);
  else swap();
  nameThemeButton(next);
}

function nameThemeButton(theme) {
  find("theme").querySelector("span").textContent = theme === "dark" ? "Light theme" : "Dark theme";
}

// theme.js reads this cookie. Choosing the system's own theme forgets the choice, so the page follows the system again.
find("theme").addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  const age = next === systemTheme() ? 0 : 31536000;
  document.cookie = `debloat-theme=${next}; path=/; max-age=${age}; SameSite=Strict`;
  setTheme(next);
});

systemDark.addEventListener("change", () => {
  if (!document.cookie.includes("debloat-theme=")) setTheme(systemTheme());
});

find("quit").addEventListener("click", () =>
  attempt(
    async () => {
      await post("/api/quit");
      show("closed", { quit: true });
    },
    (error) => {
      state.error = error;
      draw();
    },
  ),
);

// Shortcuts never remove or restore anything.
document.addEventListener("keydown", (event) => {
  if (event.ctrlKey || event.altKey || event.metaKey) return;
  if (state.screen === "review" && event.key === "Escape") return actions.backToApps();
  if (state.screen !== "apps" || !state.apps.length) return;
  const search = find("search");
  const boxes = [...find("view").querySelectorAll("li:not([hidden]) input[type=checkbox]")];
  const at = boxes.indexOf(document.activeElement);
  if (event.key === "/" && document.activeElement !== search) {
    event.preventDefault();
    search.focus();
  } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    const next = boxes[event.key === "ArrowDown" ? at + 1 : at - 1];
    if (next) next.focus();
    else if (event.key === "ArrowUp") search.focus();
    event.preventDefault();
  }
});

setInterval(() => {
  if (state.screen !== "closed") attempt(() => post("/api/heartbeat"), () => {});
}, 15000);

// The server may only have been out of reach, for example while the PC slept.
setInterval(async () => {
  if (state.screen !== "closed" || state.quit || state.denied) return;
  try {
    await post("/api/heartbeat", {}, 0);
  } catch {
    return;
  }
  if (state.screen === "closed") start();
}, 5000);

nameThemeButton(document.documentElement.dataset.theme);
draw();
attempt(async () => {
  await signIn();
  await start(undefined, true);
}, () => close());
