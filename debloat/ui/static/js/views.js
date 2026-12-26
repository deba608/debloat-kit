// Screens. Each function returns { view, bar } and never talks to the server.
// Text from catalogs and tools is only ever added as text nodes.

export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key in node && typeof value !== "string") node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.flat().filter((child) => child !== null && child !== undefined && child !== ""));
  return node;
}

const plural = (count, word = "app") => `${count} ${word}${count === 1 ? "" : "s"}`;

const button = (text, onclick, kind = "", props = {}) => h("button", { type: "button", class: kind, onclick, ...props }, text);

const intro = (title, ...text) =>
  h("div", { class: "intro" }, h("h1", { tabindex: "-1" }, title), text.filter(Boolean).map((line) => h("p", {}, line)));

const note = (title, text, bad = false, ...actions) =>
  h(
    "div",
    { class: bad ? "note bad" : "note", role: bad ? "alert" : undefined },
    h("strong", {}, title),
    text ? h("p", {}, text) : "",
    actions.length ? h("div", { class: "actions" }, actions) : "",
  );

const errorNote = (state) => (state.error ? note("That did not work.", state.error, true) : "");

const group = (title, text, rows) =>
  h("section", { class: "group" }, h("header", {}, h("h2", {}, title), text ? h("p", {}, text) : ""), h("ul", { class: "lines" }, rows));

/** One line of a list that has no checkbox. */
const line = (look, sign, name, id, side = "", about = "", warn = false) =>
  h(
    "li",
    { class: `row flat ${look}` },
    h("span", { class: "sign", "aria-hidden": "true" }, sign),
    h("span", { class: "name" }, name),
    h("span", { class: "id" }, id),
    h("span", { class: "side" }, side),
    about ? h("span", { class: warn ? "about warn" : "about" }, about) : "",
  );

const recordId = (record) => record.package || record.id;
const recordName = (record) => record.name || recordId(record);

function undoText(app, device) {
  if (app.undo === "manual") return "Reinstall from Microsoft Store";
  if (app.undo !== "automatic") return "You may have installed this yourself. Restore may fail.";
  return device.can_restore ? "Can be restored" : "Reinstall by hand (no winget)";
}

export function loading(state) {
  return { view: [intro(state.loading), h("p", { class: "empty" }, "This can take up to a minute.")] };
}

export function closed(state) {
  if (state.quit) return { view: [intro("Debloat Kit has closed.", "You can close this tab.")] };
  if (state.denied) {
    return { view: [intro("This tab is not connected", "Debloat Kit may be open in another tab. Use that one, or quit Debloat Kit and open it again.")] };
  }
  return {
    view: [
      intro(
        "Debloat Kit has closed. Open it again to continue.",
        "If it is still running, this page reconnects by itself. A removal that was running finishes the current app. Check History next time.",
      ),
    ],
  };
}

export function device(state, actions) {
  const folder = h("input", { id: "adb-folder", type: "text", required: true, autocomplete: "off" });
  const manual = h("form", { class: "setup", onsubmit: (event) => {
    event.preventDefault();
    actions.start(folder.value.trim());
  } },
    h("a", { href: "https://developer.android.com/tools/releases/platform-tools", target: "_blank", rel: "noopener noreferrer" },
      "Download Platform-Tools from Google"),
    h("label", { for: "adb-folder" }, "Extract the ZIP and enter the full path to the folder containing adb or adb.exe."),
    folder, h("button", { type: "submit" }, "Save folder and check"),
  );
  const automatic = state.devices.some((item) => item.automatic);
  const setup = h("section", { class: "setup panel", id: "setup", tabindex: "-1" },
    h("h2", {}, "Set up Android"),
    h("p", {}, "Android Debug Bridge (ADB) lets this computer communicate with your phone."),
    automatic ? h("p", {}, "Download and verify Platform-Tools from Google for this user. By installing, you agree to the ",
      h("a", { href: "https://developer.android.com/studio/terms", target: "_blank", rel: "noopener noreferrer" },
        "Android SDK license agreement"), ".") : "",
    automatic ? button("Agree and install ADB", actions.installAdb, "main") : "",
    h("details", { open: !automatic }, h("summary", {}, "Set up manually"), manual),
  );
  const field = (id, label, hint, props = {}) => {
    const input = h("input", { id, type: "text", autocomplete: "off", spellcheck: "false", ...props });
    return [h("label", { for: id }, label, hint ? h("small", {}, " " + hint) : ""), input];
  };
  const found = state.wireless || { pair: [], connect: [] };
  const only = (list) => (list.length === 1 ? list[0] : "");
  const [pairLabel, pairAddress] = field("pair-address", "Pairing IP address & port", "(leave empty to find it)",
    { value: only(found.pair), placeholder: "Found automatically" });
  const [codeLabel, code] = field("pair-code", "Pairing code", "(only the first time)",
    { inputmode: "numeric", maxlength: "6", pattern: "[0-9]{6}", placeholder: "123456" });
  const [addressLabel, address] = field("wireless-address", "IP address & port", "(leave empty to find it)",
    { value: only(found.connect), placeholder: "Found automatically" });
  const foundText = found.connect.length || found.pair.length
    ? `Found on this network: ${[...new Set([...found.connect, ...found.pair])].join(", ")}`
    : "No phone found on this network yet. Turn on Wireless debugging, then choose Check again.";
  const adbReady = !state.devices.some((item) => item.setup);
  const wireless = h("details", { class: "help panel", id: "wireless" },
    h("summary", {}, "Connect wirelessly (Android 11 or later)"),
    h("ol", {},
      h("li", {}, "Connect the phone and this computer to the same Wi-Fi network."),
      h("li", {}, "In Developer options, turn on Wireless debugging and open it."),
      h("li", {}, "First time only: tap Pair device with pairing code, keep it open and enter the code it shows."),
      h("li", {}, "Addresses are found automatically. If not, enter the one under IP address & Port."),
    ),
    h("p", {}, foundText),
    h("form", { class: "setup", onsubmit: (event) => {
      event.preventDefault();
      actions.wireless({ pair_address: pairAddress.value.trim(), code: code.value.trim(), address: address.value.trim() });
    } },
      pairLabel, pairAddress, codeLabel, code, addressLabel, address,
      h("button", { type: "submit" }, "Pair and connect"),
    ),
  );
  const choice = (item) => {
    const phone = item.platform === "android";
    const title = phone ? "Android phone" : "This PC";
    const titleText = phone && item.ready ? item.label : title;
    const description = phone ? (item.detail || "") : [item.label, item.detail].filter(Boolean).join(" · ");
    const status = item.ready ? (phone ? "Connected" : "Ready") : item.setup ? "Setup required" : "Not connected";
    const setupButton = item.setup && !state.setupOpen;
    return h("section", { class: "choice panel" },
      h("img", { src: phone ? "/phone.svg" : "/laptop.svg", alt: "", width: 220, height: 130 }),
      h("h2", {}, titleText),
      h("span", { class: item.ready ? "status ready" : "status" }, status),
      description ? h("p", {}, description) : "",
      item.problem ? h("p", {}, h("strong", {}, item.problem), item.automatic ? "" : " " + item.fix) : "",
      item.ready ? button(phone ? "Use phone" : "Use this PC", () => actions.choose(item), "main") : "",
      setupButton ? button("Set up Android", actions.setup, "secondary") : "",
    );
  };
  return {
    view: [
      h("div", { class: "heading" },
        intro("Choose a device", "Select a device to review its apps before removing anything."),
        button("Check again", actions.start, "refresh", { "aria-label": "Check again" })),
      errorNote(state),
      h("div", { class: "choices" }, state.devices.map(choice)),
      state.setupOpen && state.devices.some((item) => item.setup) ? setup : "",
      adbReady ? wireless : "",
      h("details", { class: "help panel" },
        h("summary", {}, "How to connect an Android phone"),
        h("ol", {},
          h("li", {}, "In Settings, open About phone and tap Build number seven times."),
          h("li", {}, "Open Developer options and turn on USB debugging."),
          h("li", {}, "Connect with a USB data cable. Unlock your phone and approve debugging only if you trust this computer."),
          h("li", {}, "Choose Check again, then confirm the serial number."),
        ),
      ),
    ],
  };
}

export function apps(state, actions) {
  const { device: target, selected } = state;
  const rows = [];

  const row = (app) => {
    const box = h("input", { type: "checkbox", checked: selected.has(app.id), "aria-label": app.name });
    const sign = h("span", { class: "sign", "aria-hidden": "true" });
    const node = h(
      "label",
      { class: "row" },
      sign,
      box,
      h("span", { class: "name" }, app.name),
      h("span", { class: "id" }, app.id),
      h("span", { class: "side" }, undoText(app, target)),
      h("span", { class: "about" }, app.kind === "win32" ? `Classic desktop app. ${app.reason}` : app.reason),
      app.data_warning ? h("span", { class: "about warn" }, app.data_warning) : "",
    );
    const paint = () => {
      node.classList.toggle("gone", box.checked);
      sign.textContent = box.checked ? "-" : "";
    };
    box.addEventListener("change", () => {
      if (box.checked) selected.add(app.id);
      else selected.delete(app.id);
      paint();
      update();
    });
    paint();
    const item = h("li", {}, node);
    rows.push({ app, item, box, paint });
    return item;
  };

  const open = state.apps.filter((app) => app.selectable);
  const safe = open.filter((app) => app.rating === "safe");
  const optional = open.filter((app) => app.rating !== "safe");
  const locked = state.apps.filter((app) => !app.selectable);
  const groups = [];
  if (safe.length) groups.push(group(`Safe to remove (${safe.length})`, target.platform === "android" ? "Only system apps start selected." : "Preinstalled Store apps start selected.", safe.map(row)));
  if (optional.length) groups.push(group(`Optional (${optional.length})`, "Keep these if you use them.", optional.map(row)));
  if (locked.length) {
    const lines = locked.map((app) => {
      const item = line("", "", app.name, app.id, "Protected", app.locked_reason ? `${app.reason} (${app.locked_reason})` : app.reason);
      rows.push({ app, item });
      return item;
    });
    groups.push(
      h(
        "details",
        { class: "group", open: state.showLocked, ontoggle: (event) => (state.showLocked = event.target.open) },
        h("summary", {}, h("h2", {}, `Protected (${locked.length})`), h("span", {}, "Needed by the device. Cannot be removed.")),
        h("ul", { class: "lines" }, lines),
      ),
    );
  }

  const nothing = h("p", { class: "empty", hidden: true });
  const count = h("p", { class: "count", role: "status" });
  const clear = button("Clear", () => {
    selected.clear();
    for (const { box, paint } of rows) {
      if (!box) continue;
      box.checked = false;
      paint();
    }
    update();
  });
  const review = button("Review removal", actions.review, "main");
  const search = h("input", {
    type: "search",
    id: "search",
    placeholder: "Search by name, maker or ID",
    "aria-label": "Search apps",
    oninput: () => {
      state.query = search.value;
      update();
    },
  });
  search.value = state.query;

  function update() {
    const query = state.query.trim().toLowerCase();
    let hidden = 0;
    let shown = 0;
    for (const { app, item } of rows) {
      const match = !query || [app.name, app.vendor, app.id].some((text) => text.toLowerCase().includes(query));
      item.hidden = !match;
      if (match) shown += 1;
      else if (selected.has(app.id)) hidden += 1;
    }
    for (const node of groups) {
      node.hidden = !node.querySelector("li:not([hidden])");
      if (query && node.localName === "details" && !node.hidden) node.open = true;
    }
    nothing.hidden = shown > 0;
    nothing.textContent = `No installed app matches "${state.query.trim()}".`;
    count.replaceChildren(`${selected.size} selected`, hidden ? h("span", {}, ` (${hidden} hidden by search)`) : "");
    review.disabled = clear.disabled = selected.size === 0;
    actions.remember();
  }
  update();

  if (!state.apps.length) {
    return {
      view: [
        intro("No known apps found", "None of the apps that Debloat Kit knows about are installed, so there is nothing to remove."),
        errorNote(state),
        h("div", { class: "actions" }, button("Check again", actions.start)),
      ],
    };
  }
  return {
    view: [
      intro("Choose apps to remove", "Nothing is removed until you confirm on the next screen."),
      errorNote(state),
      target.problem ? note(target.problem, target.fix, false, button("Check again", actions.start)) : "",
      search,
      groups,
      nothing,
    ],
    bar: [
      count,
      h("p", { class: "hints" }, h("kbd", {}, "/"), " search  ", h("kbd", {}, "\u2191"), h("kbd", {}, "\u2193"), " move  ", h("kbd", {}, "Space"), " select"),
      h("div", { class: "actions" }, clear, review),
    ],
  };
}

export function review(state, actions) {
  const { apps: list } = state.review;
  const automatic = (app) => app.undo === "automatic" && state.device.can_restore;
  const show = (app) => {
    const text = [app.data_warning, app.kind === "win32" ? "Windows may ask for permission. Look for its prompt." : ""];
    return line("gone", "-", app.name, app.id, undoText(app, state.device), text.filter(Boolean).join(" "), Boolean(app.data_warning));
  };
  const risky = list.filter((app) => app.data_warning);
  const byHand = list.filter((app) => !app.data_warning && !automatic(app));
  const rest = list.filter((app) => !app.data_warning && automatic(app));
  const remove = button(`Remove ${plural(list.length)}`, () => {
    remove.disabled = back.disabled = true;
    actions.apply();
  }, "remove");
  const back = button("Back", actions.backToApps);
  return {
    view: [
      intro("Review removal", `${plural(list.length)} will be removed from ${state.device.label}${state.device.platform === "android" ? " / " + state.device.device_id : ""}.`),
      errorNote(state),
      risky.length ? group("Save your data first", "Removing these can delete your data.", risky.map(show)) : "",
      byHand.length ? group("Cannot be restored automatically", "You would have to reinstall these yourself.", byHand.map(show)) : "",
      rest.length ? group("Can be restored", "Use History to bring these back.", rest.map(show)) : "",
    ],
    bar: [h("p", { class: "count" }, `${plural(list.length)} to remove`), h("div", { class: "actions" }, back, remove)],
  };
}

const OUTCOMES = {
  removed: ["gone", "-", "Removed"],
  restored: ["back", "+", "Restored"],
  already_installed: ["back", "+", "Already installed"],
  manual: ["hand", "!", "Reinstall by hand"],
  failed: ["bad", "!", "Failed"],
};

function outcome(event) {
  const [look, sign, text] = OUTCOMES[event.status] || OUTCOMES.failed;
  const failed = event.status === "failed" || event.status === "manual";
  const side = event.link ? h("a", { href: event.link, target: "_blank", rel: "noopener noreferrer" }, "Open in Microsoft Store") : text;
  const byVendor = event.status === "manual" && !event.link ? "Reinstall it from the maker's website. " : "";
  return line(look, sign, event.name || event.app_id, event.app_id, side, failed ? byVendor + event.message : "");
}

const finished = (job) => job.events.filter((event) => event.type === "app_done");

export function progress(state, actions) {
  const { job } = state;
  const done = finished(job);
  const last = job.events.at(-1);
  const current = last && last.type === "app_started" ? last : null;
  const verb = job.kind === "apply" ? "Removing" : "Restoring";
  const title = current ? `${verb} ${current.index + 1} of ${job.total}: ${current.name || current.app_id}` : `${verb} ${plural(job.total)}`;
  const rows = done.map(outcome);
  if (current) rows.push(line("", "~", current.name || current.app_id, current.app_id, `${verb} now`));
  return {
    view: [
      intro(title, state.device.platform === "android" ? "Keep the phone connected." : "Keep this device on. Windows may ask for permission."),
      errorNote(state),
      h("progress", { max: job.total || 1, value: done.length, "aria-label": `${done.length} of ${job.total} finished` }),
      h("ul", { class: "lines" }, rows),
    ],
    bar: [
      h("p", { class: "count" }, `${done.length} of ${job.total} finished`),
      h("div", { class: "actions" }, button(job.stopping ? "Stopping after this app" : "Stop after this app", actions.stop, "", { disabled: job.stopping })),
    ],
  };
}

export function results(state, actions) {
  const { job } = state;
  const done = finished(job);
  const pick = (...statuses) => done.filter((event) => statuses.includes(event.status));
  const removed = pick("removed");
  const restored = pick("restored", "already_installed");
  const manual = pick("manual");
  const failed = pick("failed");
  const good = job.kind === "apply" ? removed : restored;
  const word = job.kind === "apply" ? "Removed" : "Restored";
  const stopped = { user: "You stopped the run.", disconnected: "The device was disconnected. Reconnect it, then try again." }[job.stopped];
  return {
    view: [
      intro(`${word} ${good.length} of ${plural(job.total)}`, stopped),
      errorNote(state),
      removed.length && state.device.platform === "android"
        ? note("Restart the phone", "After restarting, test calls and messages.") : "",
      job.error ? note("The run ended early.", job.error, true) : "",
      failed.length ? group(`Failed (${failed.length})`, "", failed.map(outcome)) : "",
      manual.length ? group(`Reinstall by hand (${manual.length})`, "These could not be restored automatically.", manual.map(outcome)) : "",
      removed.length ? group(`Removed (${removed.length})`, "", removed.map(outcome)) : "",
      restored.length ? group(`Restored (${restored.length})`, "", restored.map(outcome)) : "",
      job.not_attempted.length
        ? group(`Not attempted (${job.not_attempted.length})`, "Nothing happened to these.", job.not_attempted.map((record) => line("", "", recordName(record), recordId(record), "Not attempted")))
        : "",
    ],
    bar: [
      h("p", { class: "count" }, `${good.length} ${word.toLowerCase()}, ${failed.length + manual.length} to check`),
      h(
        "div",
        { class: "actions" },
        removed.length ? button("Restore removed apps", () => actions.restore(removed.map((event) => event.app_id))) : "",
        button("Done", actions.done, "main"),
      ),
    ],
  };
}

export function history(state, actions) {
  const { runs, warning } = state.history;
  if (warning) for (const run of runs) for (const record of run.removed) record.restorable = false;
  const gone = new Set(runs.flatMap((run) => run.removed.filter((record) => record.restorable).map(recordId)));
  const status = (record) => {
    if (gone.has(recordId(record))) return "Removed again later";
    if (record.installed) return "Installed now";
    return record.installed === false ? "Removed" : "Not known if installed";
  };
  const removedLine = (record) => {
    const id = recordId(record);
    if (!record.restorable) return line("", "", recordName(record), id, status(record));
    const restore = button("Restore", () => actions.restore([id]), "", { "aria-label": `Restore ${recordName(record)}` });
    return line("gone", "-", recordName(record), id, restore);
  };
  const plain = (text, look = "", sign = "") => (record) => line(look, sign, recordName(record), recordId(record), text, record.error || "");
  const sections = runs.map((run) => {
    const date = new Date(run.created_at);
    const title = Number.isNaN(date.getTime()) ? "Other recorded removals" : date.toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
    const rows = [
      ...run.removed.map(removedLine),
      ...run.failed.map(plain("Failed", "bad", "!")),
      ...run.unknown.map(plain("Not known: the run was cut off", "hand", "?")),
      ...run.not_attempted.map(plain("Not attempted")),
    ];
    return rows.length ? group(title, `${run.removed.length} removed`, rows) : "";
  });
  const restorable = [...gone];
  const view = [
    runs.length
      ? intro("History", "Apps that Debloat Kit removed from this device.")
      : intro("Nothing removed yet", "Apps you remove will be listed here, so you can bring them back."),
    errorNote(state),
    warning ? note("Restore is not available.", warning, true) : "",
    sections,
  ];
  if (!restorable.length) return { view };
  return {
    view,
    bar: [
      h("p", { class: "count" }, `${plural(restorable.length)} available for restore`),
      h("div", { class: "actions" }, button(`Restore all ${restorable.length}`, () => actions.restore(restorable), "main")),
    ],
  };
}

// Report text holds Markdown tables. Draw them as tables and keep everything else as plain text.
function guideText(text) {
  const out = [];
  let prose = [];
  let table = [];
  const flushProse = () => {
    if (prose.length) out.push(h("div", { class: "guide-copy" }, prose.join("\n")));
    prose = [];
  };
  const flushTable = () => {
    if (!table.length) return;
    const cells = (row) => row.replace(/^\s*\|/, "").replace(/\|\s*$/, "").split("|").map((c) => c.trim());
    const rows = table.filter((row) => !/^\s*\|[\s:|-]+\|\s*$/.test(row)).map(cells);
    const [head, ...body] = rows;
    out.push(h("div", { class: "guide-table" }, h("table", {},
      h("thead", {}, h("tr", {}, head.map((c) => h("th", { scope: "col" }, c)))),
      h("tbody", {}, body.map((row) => h("tr", {}, row.map((c, i) => (i ? h("td", {}, c) : h("th", { scope: "row" }, c)))))))));
    table = [];
  };
  for (const row of String(text || "").split("\n")) {
    if (/^\s*\|.*\|\s*$/.test(row)) {
      flushProse();
      table.push(row);
    } else {
      flushTable();
      prose.push(row);
    }
  }
  flushTable();
  flushProse();
  return out;
}

// A step is issued once by the server. Never persist Android choices across reviews.
export function android({ page }, actions) {
  const titles = { retry: "Check disabled apps", optimize: "Optimize apps", review: "Review Android apps", confirm: "Confirm changes", refused: "Apps that declined changes",
    restart: "Restart your phone", health: "Check your phone", manual: "Finish in Settings",
    report: "Your Android report", done: "Session ended" };
  const labels = { retry: "Retry once", apply: "Apply", "delete data": "Delete data and apply", cancel: "Cancel",
    restart: "Restart now", stop: "Stop here", ok: "Checks passed", "undo tier": "Undo latest group", undo: "Undo this round", done: "Done", yes: "Review more apps", no: "Finish" };
  const view = [intro(titles[page.kind])];
  const bar = [];
  const prose = (text) => h("div", {}, guideText(text));
  if (page.kind === "review") {
    view.push(prose(page.intro));
    if (page.issue) view.push(note("Check your choices", page.issue, true));
    const boxes = [];
    const groups = { A: "Lock-screen feeds, ads and stores", R: "Recommended", V: "Advanced",
      E: "Expert", P: "Probably yours · not suggested", C: "Background restrictions", K: "Kept for safety" };
    for (const [key, title] of Object.entries(groups)) {
      const rows = page.rows.filter((row) => row.code.startsWith(key));
      if (!rows.length) continue;
      const list = [];
      let heading = "";
      const sorted = "ARVE".includes(key) ? [...rows].sort((a, b) => (a.subgroup || "").localeCompare(b.subgroup || "")) : rows;
      for (const r of sorted) {
        if ("ARVE".includes(key) && r.subgroup && r.subgroup !== heading) {
          heading = r.subgroup;
          list.push(h("li", { class: "guide-sub" }, heading));
        }
        list.push(appLine(r));
      }
      function appLine(r) {
        const box = h("input", { type: "checkbox", checked: key === "A", disabled: key === "K" });
        boxes.push([box, r.code]);
        const flags = (r.downloaded ? " †" : "") + (r.disabled ? " · already off" : "");
        return h("li", {}, h("label", { class: "guide-app" }, box, h("span", {},
          h("strong", {}, r.code + "  " + r.name + flags + " · " + r.action),
          h("small", {}, r.reason), h("small", {}, r.package + " · " + r.source))));
      }
      const first = rows.filter((r) => r.check).map((r) => r.code).join(", ");
      const content = group(title + " (" + rows.length + ")", key === "R" ? "Check these first · " + (first || "none") : "", list);
      view.push(key === "K" ? h("details", {}, h("summary", {}, "Kept for safety (" + rows.length + ")"), content) : content);
    }
    view.push(h("details", {}, h("summary", {}, "Full review and optimization options"), prose(page.text)));
    const extra = h("input", { type: "text", placeholder: "O1 or O2 followed by package names", "aria-label": "Optional optimization" });
    if (page.sdk >= 24) view.push(h("label", {}, "Optional optimization", extra));
    const fallback = h("select", {}, ...["ask", "leave", "disable", "restrict"].map((x) => h("option", { value: x }, x)));
    view.push(h("label", {}, "If the phone refuses a change ", fallback));
    bar.push(button("Cancel", () => actions.answer("cancel")), button("Review changes", () => {
      const ids = boxes.filter(([box]) => box.checked).map(([, id]) => id);
      if (extra.value.trim()) ids.push(extra.value.trim());
      if (!ids.length) return extra.focus();
      actions.answer(ids.join(" + ") + (fallback.value === "ask" ? "" : ", if refused: " + fallback.value));
    }, "main"));
  } else {
    view.push(prose(page.text));
    if (page.kind === "refused") {
      const answer = h("input", { type: "text", "aria-label": "Fallback numbers", placeholder: "all, none or numbers" });
      view.push(answer);
      bar.push(button("Leave unchanged", () => actions.answer("none")), button("Continue", () => actions.answer(answer.value), "main"));
    }
    if (page.kind === "confirm" && page.choices.includes("delete data")) {
      const removeData = h("input", { type: "checkbox" });
      const apply = button("Apply and keep data", () => actions.answer(removeData.checked ? "delete data" : "apply"), "main");
      removeData.addEventListener("change", () => {
        apply.textContent = removeData.checked ? "Delete data and apply" : "Apply and keep data";
      });
      view.push(h("label", { class: "guide-app" }, removeData,
        h("span", {}, h("strong", {}, "Permanently delete data and cache"),
          h("small", {}, "For every uninstall this round. Rollback cannot recover this data."))));
      return { view, bar: [button("Cancel", () => actions.answer("cancel")), apply] };
    }
    if (page.kind === "done") bar.push(button("Devices", actions.start, "main"));
    for (const choice of page.choices) {
      const label = page.kind === "optimize" ? (choice === "yes" ? "Yes" : "No") : choice === "apply" && page.choices.includes("delete data") ? "Apply and keep data" : labels[choice];
      bar.push(button(label, () => actions.answer(choice), choice === page.choices[0] ? "main" : ""));
    }
  }
  return { view, bar };
}
