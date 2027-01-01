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
const noticeNote = (state) => (state.notice ? note("Choices loaded", state.notice) : "");

/** Save and Load buttons for a selection file. Loading only ticks boxes. */
function fileButtons(part, ids, actions) {
  const picker = h("input", { type: "file", accept: ".json,application/json", hidden: true, "aria-label": "Selection file" });
  picker.addEventListener("change", () => {
    if (picker.files.length) actions.loadChoices(part, picker.files[0]);
    picker.value = "";
  });
  return [
    picker,
    button("Load choices", () => picker.click(), "", { title: "Tick the choices saved in a file" }),
    button("Save choices", () => actions.saveChoices(part, ids()), "", { title: "Save what is ticked to a file" }),
  ];
}

export function ads(state, actions) {
  const data = state.ads;
  const lead = data.platform === "android"
    ? "Block ad domains on the whole phone with Private DNS. Undo restores the saved mode and server."
    : "Choose which built-in Windows ads to turn off. Untick one later to turn it back on.";
  const view = [intro("Block ads", lead), errorNote(state), noticeNote(state)];
  if (data.message) view.push(note(data.ok === false ? "Some settings need attention" : "Settings updated", data.message, data.ok === false));
  view.push(note("What this changes", data.note));
  let options = () => ({});
  if (data.platform === "android") {
    view.push(group(data.ours ? "Ad-filtering DNS is on" : data.mode === "hostname" ? "Custom Private DNS" : "Private DNS", "",
      [line("", "", "Current mode", data.mode === null ? "Default (unset)" : data.mode),
        line("", "", "Current server", data.server === null ? "Not set" : data.server)]));
    const server = h("input", { type: "text", value: data.target.server, id: "ads-server", autocomplete: "off", spellcheck: "false" });
    const replace = h("input", { type: "checkbox", id: "ads-replace", class: "switch", role: "switch" });
    view.push(h("section", { class: "panel form" },
      h("div", { class: "field" }, h("label", { for: "ads-server" }, "Private DNS provider hostname"), server),
      h("label", { class: "toggle", for: "ads-replace" },
        h("span", {}, h("strong", {}, "Replace my current custom DNS provider"),
          h("small", {}, "Leave this off to keep a provider you already set.")), replace)));
    options = () => ({ server: server.value, replace: replace.checked });
    if (data.recorded) view.push(note("Original settings saved", "Undo is available. Restore first before choosing a different provider."));
  } else {
    const windows = windowsAds(data, actions, state.loaded);
    view.push(...windows.view);
    const outcomes = (data.results || []).filter((row) => !["kept", "already_off", "will_change", "reverted", ...UNAVAILABLE].includes(row.status));
    if (outcomes.length) view.push(lastOperation(outcomes));
    return { view, bar: windows.bar };
  }
  if (data.results?.length) view.push(lastOperation(data.results));
  return { view, bar: [h("div", { class: "actions" },
    data.recorded ? button("Undo", actions.restoreAds) : "",
    button("Apply", () => actions.applyAds(options()), "main"))] };
}

const lastOperation = (results) => group("Last operation", "", results.map((row) =>
  line(["left", "failed"].includes(row.status) ? "bad" : "ok", "", row.label, row.message,
    row.status.replaceAll("_", " "), "", ["left", "failed"].includes(row.status))));

const UNAVAILABLE = ["not_on_this_windows", "build_unknown"];

const AD_GROUPS = [
  ["start", "Start and Settings"], ["lockscreen", "Lock screen"], ["setup", "Tips and setup"],
  ["explorer", "File Explorer"], ["privacy", "Privacy"],
];

/**
 * Windows ad settings, one checkbox each. A ticked box means "off": ticking a
 * setting that shows ads turns it off, and unticking one Debloat Kit turned off
 * puts its original value back. Settings that were off before have no box.
 * A setting Windows turned back on (status "reverted") starts ticked: ticked
 * turns it off again, unticked leaves it showing.
 * After loading a selection file, only the settings it lists start ticked, plus those already off.
 */
function windowsAds(data, actions, loaded) {
  const boxes = []; // [box, row, side]
  const reverted = (row) => row.status === "reverted";
  const sideText = (row, on) => reverted(row) ? (on ? "Will turn off again" : "Keeps showing")
    : row.ours ? (on ? "Stays off" : "Will turn back on") : (on ? "Will turn off" : "Keeps showing");
  const willChange = (row, on) => reverted(row) ? on : on !== row.ours;
  const settingRow = (row) => {
    if (UNAVAILABLE.includes(row.status)) {
      const side = row.status === "build_unknown" ? "Could not check this Windows version" : "Not on this Windows version";
      const about = row.ours ? `Turned off by Debloat Kit. To put it back, run: debloat windows ads restore --only ${row.id}` : "";
      return line("", "", row.label, "", side, about);
    }
    if (row.status === "already_off" && !row.ours) return line("", "", row.label, "", "Off already");
    if (row.status === "will_change" && row.ours) return line("", "", row.label, "", "Left as is", "Changed outside Debloat Kit. Change it in Windows Settings.");
    // Before the first apply, everything showing ads starts ticked; after that, keep what you chose to keep.
    const checked = loaded ? (row.ours && !reverted(row)) || loaded.has(row.id) : row.ours || !data.recorded;
    const box = h("input", { type: "checkbox", checked, "aria-label": row.label });
    const side = h("span", { class: "side" });
    const node = h("label", { class: "row" }, box, h("span", { class: "name" }, row.label),
      h("span", { class: "about" }, reverted(row) ? "Turned back on" : row.ours ? "Off by Debloat Kit" :
        `Current: ${row.current ?? "unset"} · Off: ${row.off}`), side);
    box.addEventListener("change", update);
    boxes.push([box, row, side, node]);
    return h("li", {}, node);
  };

  const toggles = [];
  const toggle = (list) => {
    const link = button("Select all", () => {
      const on = !list.every((box) => box.checked);
      list.forEach((box) => { box.checked = on; });
      update();
    }, "link");
    toggles.push([link, list]);
    return link;
  };

  const view = [];
  const back = data.rows.filter(reverted).length;
  if (back) view.push(note(`${plural(back, "setting")} turned back on`,
    "Debloat Kit turned these off, and Windows turned them back on, often after an update. Apply turns them off again."));
  for (const [key, heading] of AD_GROUPS) {
    const rows = data.rows.filter((row) => row.group === key);
    if (!rows.length) continue;
    const items = rows.map(settingRow);
    const mine = boxes.filter(([, row]) => row.group === key).map(([box]) => box);
    view.push(h("section", { class: "group" },
      h("header", { class: "group-head" }, h("div", {}, h("h2", {}, heading)), mine.length ? toggle(mine) : ""),
      h("ul", { class: "lines" }, items)));
  }

  const count = h("p", { class: "count", role: "status" });
  const go = button("Apply changes", () => {
    const ids = boxes.filter(([box, row]) => box.checked && (!row.ours || reverted(row))).map(([, row]) => row.id);
    const undo = boxes.filter(([box, row]) => !box.checked && row.ours && !reverted(row)).map(([, row]) => row.id);
    actions.applyAds({ ids, undo });
  }, "main");

  function update() {
    let changes = 0;
    for (const [box, row, side, node] of boxes) {
      side.textContent = sideText(row, box.checked);
      const changing = willChange(row, box.checked);
      node.classList.toggle("picked", changing);
      if (changing) changes += 1;
    }
    for (const [link, list] of toggles) link.textContent = list.every((box) => box.checked) ? "Clear" : "Select all";
    count.textContent = changes ? `${plural(changes, "change")} ready` : boxes.length ? "No changes" : "Nothing to change";
    go.textContent = changes ? `Apply ${plural(changes, "change")}` : "Apply changes";
    go.disabled = !changes;
  }
  update();
  const ticked = () => boxes.filter(([box]) => box.checked).map(([, row]) => row.id);
  return { view, bar: [count, h("div", { class: "actions" }, ...fileButtons("ads", ticked, actions), go)] };
}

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
  if (app.kind === "win32" && !device.can_restore) return "Install WinGet to remove or reinstall";
  if (app.undo === "manual") return "Reinstall from Microsoft Store";
  if (app.undo !== "automatic") return "You may have installed this yourself. Restore may fail.";
  return device.can_restore ? "Automatic reinstall available" : "Reinstall by hand (no winget)";
}

export function loading(state) {
  return {
    view: [
      h("div", { class: "loader", role: "status", "aria-live": "polite" },
        h("span", { class: "spinner", "aria-hidden": "true" }),
        h("h1", { tabindex: "-1" }, state.loading),
        h("p", {}, !state.phone && state.device?.platform === "android" ? "This can take up to a minute. Keep the phone connected." : "This can take up to a minute."),
        h("div", { class: "loader-bar", "aria-hidden": "true" }, h("span", {}))),
      h("div", { class: "skeleton", "aria-hidden": "true" }, ...[0, 1, 2, 3].map(() => h("span", {}))),
    ],
  };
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

const SDK_LICENSE = "https://developer.android.com/studio/terms";
const PLATFORM_TOOLS = "https://developer.android.com/tools/releases/platform-tools";
const external = (href, text) => h("a", { href, target: "_blank", rel: "noopener noreferrer" }, text);

// Package manager commands that install ADB, for people who prefer them.
const ADB_PACKAGES = {
  mac: [["Homebrew", "brew install android-platform-tools"]],
  linux: [["Debian, Ubuntu", "sudo apt install adb"], ["Fedora", "sudo dnf install android-tools"], ["Arch", "sudo pacman -S android-tools"]],
  windows: [],
};

/** Steps from "no ADB" to "phone ready", marked from what the computer can see. */
function phoneGuide(state, actions) {
  const phones = state.devices.filter((item) => item.platform === "android");
  const stages = new Set(phones.map((item) => item.stage));
  const missing = stages.has("adb-missing");
  const automatic = phones.some((item) => item.automatic);
  const waiting = stages.has("unauthorized") ? "unauthorized" : stages.has("offline") ? "offline" : "no-phone";
  // 0: install ADB, 1: phone settings, 2: connect and allow
  const current = missing ? 0 : waiting === "no-phone" ? 1 : 2;
  const mark = (index) => (index < current ? "done" : index === current ? "current" : "next");

  const step = (index, title, status, ...body) => {
    const kind = mark(index);
    return h("li", { class: `step ${kind}`, "aria-current": kind === "current" ? "step" : undefined },
      h("span", { class: "step-mark", "aria-hidden": "true" }, kind === "done" ? "" : String(index + 1)),
      h("div", { class: "step-head" },
        h("h3", {}, title),
        h("span", { class: "step-status" }, kind === "done" ? "Done" : status)),
      kind === "done" ? "" : h("div", { class: "step-body" }, ...body.flat(Infinity)));
  };

  const folder = h("input", { id: "adb-folder", type: "text", required: true, autocomplete: "off", spellcheck: "false" });
  const packages = ADB_PACKAGES[state.system] || [];
  const manual = h("details", { id: "adb-manual", open: !automatic },
    h("summary", {}, automatic ? "I already have ADB, or want to install it myself" : "Point Debloat Kit to ADB"),
    packages.length ? h("div", { class: "commands" },
      h("p", {}, "Install it with your package manager:"),
      packages.map(([name, command]) => h("p", { class: "command" }, h("span", {}, name), h("code", {}, command))),
    ) : "",
    h("form", { class: "setup", onsubmit: (event) => {
      event.preventDefault();
      actions.start(folder.value.trim());
    } },
      h("p", {}, packages.length ? "Or " : "", external(PLATFORM_TOOLS, packages.length ? "download Platform-Tools from Google" : "Download Platform-Tools from Google"),
        ", extract the ZIP and enter the folder that contains adb", state.system === "windows" ? ".exe" : "", "."),
      h("label", { for: "adb-folder" }, "Platform-Tools folder"),
      folder,
      h("div", { class: "actions" },
        h("button", { type: "submit" }, "Save folder and check"),
        button("I installed it, check again", () => actions.start())),
    ),
  );

  const install = [
    h("p", {}, "ADB is a small, free tool from Google that lets this computer talk to your phone. ",
      automatic ? "Debloat Kit can download it for you, check it against Google's checksum and keep it in its own folder." : ""),
    automatic ? h("div", { class: "step-action" },
      button("Agree and install ADB", actions.installAdb, "main"),
      h("small", {}, "By installing, you agree to the ", external(SDK_LICENSE, "Android SDK license agreement"), "."))
      : h("p", { class: "warn" }, "The ADB environment variable points to a program that does not work. Correct or clear it and restart Debloat Kit, or choose a folder below."),
    manual,
  ];

  const settings = [
    h("ol", { class: "how" },
      h("li", {}, "On the phone, open Settings, then About phone, and tap Build number seven times."),
      h("li", {}, "Go back, open Developer options (often under System) and turn on USB debugging."),
    ),
  ];

  const found = state.wireless || { pair: [], connect: [] };
  const connectStatus = {
    "no-phone": "Waiting for your phone",
    unauthorized: "Tap Allow on your phone",
    offline: "Phone is offline",
  }[waiting];
  const connect = [
    waiting === "unauthorized"
      ? h("p", { class: "callout", role: "status" }, h("strong", {}, "Your phone is asking for permission. "),
        "Unlock it and tap Allow on Allow USB debugging. Tick Always allow from this computer to skip this next time.")
      : waiting === "offline"
        ? h("p", { class: "callout", role: "status" }, h("strong", {}, "The phone stopped answering. "),
          "Unplug the cable and plug it back in, or turn USB debugging off and on again.")
        : h("ol", { class: "how" },
          h("li", {}, "Connect the phone to this computer with a USB data cable. Some cables only charge."),
          h("li", {}, "Unlock the phone and tap Allow when it asks to allow USB debugging."),
        ),
    current < 1 ? "" : h("p", { class: "watching", role: "status" },
      h("span", { class: "pulse", "aria-hidden": "true" }), "This page updates by itself when the phone connects."),
    current < 1 ? "" : wirelessHelp(state, actions, found),
  ];

  return h("section", { class: "guide panel", id: "phone-guide", tabindex: "-1", "aria-labelledby": "phone-guide-title" },
    h("header", {},
      h("h2", { id: "phone-guide-title" }, "Connect your Android phone"),
      h("p", {}, "A one-time setup. Nothing on the phone changes until you choose apps and confirm.")),
    h("ol", { class: "steps" },
      step(0, "Install ADB", "Needed once", install),
      step(1, "Turn on USB debugging", "On the phone", settings),
      step(2, "Connect and allow", current >= 1 ? connectStatus : "Then plug in the phone", connect)),
  );
}

function wirelessHelp(state, actions, found, standalone = false) {
  const field = (id, label, hint, props = {}) => {
    const input = h("input", { id, type: "text", autocomplete: "off", spellcheck: "false", ...props });
    return [h("label", { for: id }, label, hint ? h("small", {}, " " + hint) : ""), input];
  };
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
  return h("details", { class: standalone ? "help panel" : "wifi", id: "wireless" },
    h("summary", {}, standalone ? "Connect wirelessly (Android 11 or later)" : "No cable? Connect over Wi-Fi (Android 11 or later)"),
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
}

export function device(state, actions) {
  if (state.phone) {
    const item = state.devices[0];
    const ready = Boolean(item?.ready);
    const fact = (label, value, kind = "") => h("li", { class: "fact" }, h("span", {}, label), h("strong", { class: kind }, value));
    return {
      view: [
        h("div", { class: "hero" },
          h("img", { src: "/phone.svg", alt: "", width: 220, height: 130 }),
          intro("This phone", ready ? "Review its apps before removing anything." : "")),
        errorNote(state),
        item?.problem ? note("Phone unavailable", item.problem) : "",
        item ? h("ul", { class: "lines facts", "aria-label": "Phone" },
          fact("Status", ready ? "Ready" : "Not available", ready ? "status ready" : "status"),
          item.detail ? fact("System", item.detail) : "") : "",
        ready ? h("p", { class: "quiet" }, "Nothing is removed until you confirm. Use History to try reinstalling removed apps.") : "",
      ],
      bar: [h("div", { class: "actions" }, item?.ready
        ? button("Review apps", () => actions.choose(item), "main")
        : button("Check again", actions.start))],
    };
  }
  const phoneReady = state.devices.some((item) => item.platform === "android" && item.ready);
  const adbReady = !state.devices.some((item) => item.stage === "adb-missing");
  const PHONE_STATUS = { "adb-missing": "Setup needed", "no-phone": "Not connected", unauthorized: "Waiting for you", offline: "Offline" };
  const choice = (item) => {
    const phone = item.platform === "android";
    const title = phone ? "Android phone" : "This PC";
    const titleText = phone && item.ready ? item.label : title;
    const description = phone ? (item.ready ? item.detail || "" : "") : [item.label, item.detail].filter(Boolean).join(" · ");
    const status = item.ready ? (phone ? "Connected" : "Ready") : phone ? PHONE_STATUS[item.stage] || "Not connected" : "Not available";
    return h("section", { class: "choice panel" },
      h("img", { src: phone ? "/phone.svg" : "/laptop.svg", alt: "", width: 220, height: 130 }),
      h("h2", {}, titleText),
      h("span", { class: item.ready ? "status ready" : "status" }, status),
      description ? h("p", {}, description) : "",
      item.problem ? h("p", {}, h("strong", {}, item.problem), phone && !item.ready ? "" : " " + item.fix) : "",
      item.ready ? button(phone ? "Use phone" : "Use this PC", () => actions.choose(item), "main") : "",
      phone && !item.ready && !phoneReady ? button("Show setup steps", actions.setup, "secondary") : "",
    );
  };
  return {
    view: [
      h("div", { class: "heading" },
        intro("Choose a device", "Select a device to review its apps before removing anything."),
        button("Check again", actions.start, "refresh", { "aria-label": "Check again" })),
      errorNote(state),
      h("div", { class: "choices" }, state.devices.map(choice)),
      phoneReady ? "" : phoneGuide(state, actions),
      phoneReady && adbReady ? wirelessHelp(state, actions, state.wireless || { pair: [], connect: [] }, true) : "",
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
      app.back ? h("span", { class: "about warn" }, `Came back after Debloat Kit removed it${app.removed_at ? ` on ${app.removed_at.slice(0, 10)}` : ""}.`) : "",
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

  // Apps that came back start unticked: someone may have reinstalled them on purpose.
  const back = rows.filter(({ app, box }) => box && app.back);
  const tickBack = button("Tick these", () => {
    for (const { app, box, paint } of back) {
      selected.add(app.id);
      box.checked = true;
      paint();
    }
    update();
  });
  const backNote = back.length
    ? note(
        `${back.length} ${back.length === 1 ? "app" : "apps"} came back`,
        `Debloat Kit removed ${back.length === 1 ? "this app" : "these apps"} before: ${back.map(({ app }) => app.name).join(", ")}. ` +
          "Windows updates and other programs can reinstall apps, and so can you. They start unticked.",
        false,
        tickBack,
      )
    : "";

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
    tickBack.disabled = back.every(({ app }) => selected.has(app.id));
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
      noticeNote(state),
      backNote,
      target.problem ? note(target.problem, target.fix, false, button("Check again", actions.start)) : "",
      search,
      groups,
      nothing,
    ],
    bar: [
      count,
      h("p", { class: "hints" }, h("kbd", {}, "/"), " search  ", h("kbd", {}, "\u2191"), h("kbd", {}, "\u2193"), " move  ", h("kbd", {}, "Space"), " select"),
      h("div", { class: "actions" }, ...fileButtons("apps", () => [...selected], actions), clear, review),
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
      h("p", {}, "Removal can erase local data. Recovery records contain no app data. Back up important files first."),
      errorNote(state),
      risky.length ? group("Save your data first", "Removing these can delete your data.", risky.map(show)) : "",
      byHand.length ? group("Cannot be restored automatically", "You would have to reinstall these yourself.", byHand.map(show)) : "",
      rest.length ? group("Automatic reinstall available", "Use History to try reinstalling these apps.", rest.map(show)) : "",
    ],
    bar: [h("p", { class: "count" }, `${plural(list.length)} to remove`), h("div", { class: "actions" }, back, remove)],
  };
}

const OUTCOMES = {
  removed: ["gone", "-", "Removed"],
  restored: ["back", "+", "Restored"],
  undone: ["back", "+", "Undone"],
  already_installed: ["back", "+", "Already installed"],
  manual: ["hand", "!", "Reinstall by hand"],
  uncertain: ["hand", "?", "Could not verify"],
  failed: ["bad", "!", "Failed"],
};

function outcome(event) {
  const [look, sign, text] = OUTCOMES[event.status] || OUTCOMES.failed;
  const failed = ["failed", "manual", "uncertain"].includes(event.status);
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
  const verb = { apply: "Removing", undo: "Undoing" }[job.kind] || "Restoring";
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
  const restored = pick("restored", "already_installed", "undone");
  const manual = pick("manual");
  const uncertain = pick("uncertain");
  const failed = pick("failed");
  const good = job.kind === "apply" ? removed : restored;
  const word = { apply: "Removed", undo: "Undone" }[job.kind] || "Restored";
  const stopped = { user: "You stopped the run.", disconnected: "The device was disconnected. Reconnect it, then try again." }[job.stopped];
  return {
    view: [
      intro(`${job.kind === "undo" ? "Changes undone for" : word} ${good.length} of ${plural(job.total)}`, stopped),
      errorNote(state),
      removed.length && state.device.platform === "android"
        ? note("Restart the phone", "After restarting, test calls and messages.") : "",
      job.error ? note("The run ended early.", job.error, true) : "",
      failed.length ? group(`Failed (${failed.length})`, "", failed.map(outcome)) : "",
      uncertain.length ? group("Could not verify", "Check the phone before retrying.", uncertain.map(outcome)) : "",
      manual.length ? group(`Reinstall by hand (${manual.length})`, "These could not be restored automatically.", manual.map(outcome)) : "",
      removed.length ? group(`Removed (${removed.length})`, "", removed.map(outcome)) : "",
      restored.length ? group(`${word} (${restored.length})`, "", restored.map(outcome)) : "",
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
  const changes = { disable: "Turned off", hide: "Hidden", mute: "Notifications off", background: "Background limited", restrict: "Pop-ups limited" };
  const changedLine = (record) => {
    const what = changes[record.action] || `Applied: ${record.action}`;
    if (!record.undoable) return line("", "", recordName(record), recordId(record), record.undone_at ? "Undone" : what, record.undone_at ? what : "");
    const undo = button("Undo", () => actions.undoChanges([recordId(record)]), "", { "aria-label": `Undo changes to ${recordName(record)}` });
    return line("", "", recordName(record), recordId(record), undo, what);
  };
  const plain = (text, look = "", sign = "") => (record) => line(look, sign, recordName(record), recordId(record), text, record.error || "");
  const sections = runs.map((run) => {
    const date = new Date(run.created_at);
    const title = Number.isNaN(date.getTime()) ? "Other recorded removals" : date.toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
    const rows = [
      ...run.removed.map(removedLine),
      ...run.failed.map(plain("Failed", "bad", "!")),
      ...run.changed.map(changedLine),
      ...run.unknown.map((record) => {
        const now = record.installed == null ? "Reconnect and check the device" :
          record.installed ? "Installed now" : "Missing now. Review recovery options before reinstalling";
        return line("hand", "?", recordName(record), recordId(record), "Outcome unknown", now);
      }),
      ...run.not_attempted.map(plain("Not attempted")),
    ];
    const counts = [run.removed.length || !run.changed.length ? `${run.removed.length} removed` : "",
      run.changed.length ? `${run.changed.length} changed` : ""].filter(Boolean).join(", ");
    return rows.length ? group(title, counts, rows) : "";
  });
  const restorable = [...gone];
  const view = [
    runs.length
      ? intro("History", state.device.platform === "android" ? "Apps that Debloat Kit removed or changed on this phone."
        : "Apps that Debloat Kit removed from this device.")
      : intro("Nothing removed yet", "Apps you remove will be listed here, so you can bring them back."),
    errorNote(state),
    state.history.note ? h("p", { class: "quiet" }, state.history.note) : "",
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

export function confirmChange({ change }) {
  return {
    view: [intro(change.title), h("ul", { class: "plain-list" }, change.details.map((text) => h("li", {}, text)))],
    bar: [h("div", { class: "actions" }, button("Cancel", change.cancel),
      button(change.label, change.confirm, "main"))],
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

// A step is issued once by the server. Never persist Android choices across reviews; only a file the person loads may tick them.
export function android({ page, phone, loaded, notice }, actions) {
  const titles = { retry: "Check disabled apps", optimize: "Optimize apps", review: "Review Android apps", confirm: "Remove apps?", refused: "Some apps declined changes",
    restart: "Restart your phone", health: "Check your phone", manual: "Finish in Settings",
    report: "Your Android report", done: "Session ended" };
  const labels = { retry: "Retry once", apply: "Apply", "delete data": "Remove and delete data", cancel: "Cancel",
    restart: "Restart now", check: "Check without restarting", more: "Remove more apps first", stop: "Restart later", ok: "Everything works", "undo tier": "Undo latest group", undo: "Undo this round", done: "Done", yes: "Remove more apps", no: "Finish" };
  const view = [intro(titles[page.kind])];
  const bar = [];
  const prose = (text) => h("div", {}, guideText(text));
  const choiceButtons = () => page.choices.map((choice) => {
    const label = page.kind === "optimize" ? (choice === "yes" ? "Yes" : "No") : labels[choice] || choice;
    return button(label, () => actions.answer(choice), choice === page.choices[0] ? "main" : "");
  });
  /** A checkable app line, built like the Windows list. */
  const appRow = (box, title, id, side, ...about) => {
    const node = h("label", { class: "row" }, box, h("span", { class: "name" }, title), h("span", { class: "id" }, id),
      h("span", { class: "side" }, side), about.filter(Boolean).map((text) => h("span", { class: "about" }, text)));
    const paint = () => node.classList.toggle("picked", box.checked);
    box.addEventListener("change", paint);
    paint();
    return h("li", {}, node);
  };
  const action = (name) => ({ uninstall: "Uninstall", disable: "Turn off", hide: "Hide", background: "Limit background", keep: "Keep" }[name] || name);

  if (page.kind === "review") {
    const head = page.header;
    if (head) {
      view[0].append(h("p", { class: "phone" }, h("strong", {}, head.device), ...head.facts.map((fact) => h("span", {}, fact))));
      view.push(h("ul", { class: "note checklist-note" },
        h("li", {}, "Charge above 50% and back up important data first."),
        h("li", {}, "App data is kept unless you choose to delete it."),
        head.downloaded ? h("li", {}, "Apps tagged ", h("span", { class: "tag warn-tag" }, "Downloaded"), " cannot be restored by undo. Reinstall them from Play Store.") : "",
        ...head.notes.map((text) => h("li", {}, text))));
    } else view.push(prose(page.intro));
    if (page.waiting) {
      const rounds = page.waiting === 1 ? "Your last round is" : `Your last ${page.waiting} rounds are`;
      view.push(note(`${rounds} applied and waiting for a restart`, "Add more apps here, or cancel. One restart and one check will cover everything."));
    }
    if (page.issue) view.push(note("Check your choices", page.issue, true));
    if (notice) view.push(noticeNote({ notice }));
    const removing = (r) => ["uninstall", "disable", "hide"].includes(r.action);
    const boxes = [];
    const count = h("p", { class: "count" });
    const go = button("", () => {}, "main");
    const entries = []; // { r, li, box, section }
    const sections = [];
    const groups = { A: ["Ads, lock-screen feeds and stores", "Selected for you. Safe to remove."],
      R: ["Recommended", "Phone-maker and partner extras most people do not need."],
      V: ["Advanced", "Remove only if you know what they do."], E: ["Expert", "May break features."],
      P: ["Probably yours", "Apps you may use. Not suggested."], C: ["Background limits", "Notifications may arrive late."],
      K: ["Kept for safety", "Needed by Android or your phone. These cannot be selected."] };
    const tag = (text, kind = "") => h("span", { class: `tag ${kind}` }, text);
    const title = (r) => h("span", {}, r.name, r.downloaded ? tag("Downloaded", "warn-tag") : "", r.disabled ? tag("Already off") : "");

    // Search and filters work on what is shown. Selections are never changed by filtering.
    const search = h("input", { type: "search", placeholder: "Search by app name or package", "aria-label": "Search apps",
      autocomplete: "off", spellcheck: "false" });
    const filters = { all: "All", system: "Preinstalled", downloaded: "Downloaded", selected: "Selected" };
    let filter = "all";
    const chips = Object.entries(filters).map(([key, text]) => {
      const chip = h("button", { type: "button", class: "chip", "aria-pressed": String(key === filter), onclick: () => {
        filter = key;
        chips.forEach(([k, c]) => c.setAttribute("aria-pressed", String(k === key)));
        refresh();
      } }, text, h("span", { class: "chip-count" }));
      return [key, chip];
    });
    const shown = h("p", { class: "shown", "aria-live": "polite" });
    const empty = h("div", { class: "empty-state", hidden: true }, h("strong", {}, "No apps match"),
      h("p", {}, "Try another name, or clear the search and filters."),
      button("Clear filters", () => { search.value = ""; chips[0][1].click(); search.focus(); }, "secondary"));
    const matches = (e, key = filter, text = search.value.trim().toLowerCase()) =>
      (key === "all" || (key === "system" && !e.r.downloaded) || (key === "downloaded" && e.r.downloaded) ||
        (key === "selected" && e.box?.checked)) &&
      (!text || `${e.r.name} ${e.r.package} ${e.r.reason || ""}`.toLowerCase().includes(text));
    const refresh = () => {
      let visible = 0;
      for (const e of entries) {
        const on = matches(e);
        e.li.hidden = !on;
        if (on) visible++;
      }
      for (const { section, subs, kept } of sections) {
        for (const [sub, items] of subs) sub.hidden = items.every((li) => li.hidden);
        const any = [...section.querySelectorAll(".lines > li:not(.guide-sub)")].some((li) => !li.hidden);
        section.hidden = !any;
        if (kept) kept.open = Boolean(search.value.trim()) && any;
      }
      for (const [key, chip] of chips) chip.lastChild.textContent = entries.filter((e) => matches(e, key)).length;
      const filtering = filter !== "all" || search.value.trim();
      shown.textContent = filtering ? `Showing ${visible} of ${entries.length} apps` : `${entries.length} apps on this phone`;
      empty.hidden = visible > 0;
      syncToggles();
    };
    search.addEventListener("input", refresh);
    search.addEventListener("keydown", (event) => { if (event.key === "Escape") { search.value = ""; refresh(); } });
    view.push(h("div", { class: "finder", role: "search" },
      h("label", { class: "search" }, h("span", { class: "search-icon", "aria-hidden": "true" }), search),
      h("div", { class: "chips", role: "group", "aria-label": "Show" }, chips.map(([, chip]) => chip)), shown));
    view.push(empty);

    const update = () => {
      // Removing an app already covers its background limit, so that limit cannot be picked too.
      for (const [box, li, pkg] of limits) {
        const covered = (removals.get(pkg) || []).some((other) => other.checked);
        if (covered) box.checked = false;
        box.disabled = covered;
        li.classList.toggle("covered", covered);
      }
      const total = boxes.filter(([box]) => box.checked).length;
      count.textContent = total ? `${plural(total)} selected` : "Nothing selected";
      go.textContent = total ? `Continue with ${plural(total)}` : "Continue";
      const optimizing = optimizeValue();
      go.disabled = !total && !optimizing;
      summarize();
      syncToggles();
      if (filter === "selected") refresh();
      else for (const [key, chip] of chips) chip.lastChild.textContent = entries.filter((e) => matches(e, key)).length;
    };

    // "Select all" links for groups and subheadings act on the apps shown, and stay in sync with the boxes.
    const toggles = [];
    const usable = (list) => list.filter((box) => !box.closest("li").hidden && !box.disabled);
    const toggle = (list) => {
      const link = button("Select all", () => {
        const shownBoxes = usable(list);
        const on = !shownBoxes.every((box) => box.checked);
        shownBoxes.forEach((box) => { box.checked = on; });
        update();
      }, "link");
      toggles.push([link, list]);
      return link;
    };
    const syncToggles = () => {
      for (const [link, list] of toggles) {
        const shownBoxes = usable(list);
        link.hidden = !shownBoxes.length;
        link.textContent = shownBoxes.length && shownBoxes.every((box) => box.checked) ? "Clear" : "Select all";
      }
    };
    const removals = new Map(); // package -> boxes that remove it
    const limits = []; // [box, li, package] background limits

    for (const [key, [heading, about]] of Object.entries(groups)) {
      const rows = page.rows.filter((row) => row.code.startsWith(key));
      if (!rows.length) continue;
      const mine = [];
      const list = [];
      const subs = [];
      let current = null;
      const sorted = "ARVE".includes(key) ? [...rows].sort((a, b) => (a.subgroup || "").localeCompare(b.subgroup || "")) : rows;
      for (const r of sorted) {
        if ("ARVE".includes(key) && r.subgroup && r.subgroup !== current?.name) {
          const subBoxes = [];
          current = { name: r.subgroup, items: [], boxes: subBoxes };
          current.li = h("li", { class: "guide-sub" }, h("span", {}, r.subgroup), toggle(subBoxes));
          subs.push([current.li, current.items]);
          list.push(current.li);
        }
        let li;
        let box = null;
        if (key === "K") {
          li = line("", "", r.name, r.package, "Kept");
        } else {
          box = h("input", { type: "checkbox", checked: loaded ? removing(r) && loaded.has(r.package) : key === "A", "aria-label": r.name, onchange: update });
          boxes.push([box, r.code, r]);
          mine.push(box);
          current?.boxes.push(box);
          li = appRow(box, title(r), r.package, action(r.action), r.reason, r.check ? "Check this one first." : "");
          if (key === "C") limits.push([box, li, r.package]);
          else if (removing(r)) {
            removals.set(r.package, [...(removals.get(r.package) || []), box]);
          }
        }
        current?.items.push(li);
        entries.push({ r, li, box });
        list.push(li);
      }
      const ul = h("ul", { class: "lines" }, list);
      if (key === "K") {
        const kept = h("details", { class: "kept" }, h("summary", {}, `${heading} (${rows.length})`, h("span", {}, about)), ul);
        const section = h("section", { class: "group" }, kept);
        sections.push({ section, subs, kept });
        view.push(section);
        continue;
      }
      const section = h("section", { class: "group" },
        h("header", { class: "group-head" }, h("div", {}, h("h2", {}, `${heading} (${rows.length})`), about ? h("p", {}, about) : ""),
          toggle(mine)),
        ul);
      sections.push({ section, subs });
      view.push(section);
    }

    // More options: plain choices instead of codes.
    const choice = (name, value, label, hint, checked = false) => h("label", { class: "option" },
      h("input", { type: "radio", name, value, checked, onchange: update }),
      h("span", {}, h("strong", {}, label), hint ? h("small", {}, hint) : ""));
    const refusedChoices = h("div", { class: "options-group", role: "radiogroup", "aria-label": "If the phone refuses a change" },
      choice("refused", "ask", "Ask me each time", "", true),
      choice("refused", "disable", "Turn the app off instead", "Hidden and stopped, easy to undo."),
      choice("refused", "restrict", "Limit it in the background", "Keeps the app, cuts pop-ups and battery use."),
      choice("refused", "leave", "Leave the app as it is"));
    const appsToSpeed = h("input", { type: "text", placeholder: "For example com.whatsapp com.instagram.android",
      "aria-label": "Package names to speed up", spellcheck: "false", autocomplete: "off", oninput: update });
    const speedBox = h("div", { class: "option-extra", hidden: true }, appsToSpeed,
      h("small", {}, "Up to ten package names, separated by spaces. Uses extra storage."));
    const optimizeChoices = h("div", { class: "options-group", role: "radiogroup", "aria-label": "Optimize after the restart" },
      choice("optimize", "", "Don't optimize", "", true),
      choice("optimize", "O1", "Optimize all apps", "Takes 5 to 20 minutes. The phone may get warm."),
      choice("optimize", "O2", "Speed up chosen apps", "Makes a few apps open faster."), speedBox);
    const optimizeValue = () => {
      const value = optimizeChoices.querySelector("input:checked")?.value || "";
      speedBox.hidden = value !== "O2";
      if (value === "O2") return appsToSpeed.value.trim() ? `O2 ${appsToSpeed.value.trim()}` : "";
      return value;
    };
    const refusedValue = () => refusedChoices.querySelector("input:checked")?.value || "ask";
    const settings = h("p", { class: "options-summary" });
    const summarize = () => {
      const parts = [];
      const r = refusedValue();
      if (r !== "ask") parts.push({ disable: "turn off if refused", restrict: "limit if refused", leave: "leave if refused" }[r]);
      const o = optimizeChoices.querySelector("input:checked")?.value;
      if (o) parts.push(o === "O1" ? "optimize all apps" : "speed up chosen apps");
      settings.textContent = parts.length ? parts.join(", ") : "";
    };
    view.push(h("details", { class: "panel options" },
      h("summary", {}, h("span", {}, "More options"), settings),
      h("fieldset", {}, h("legend", {}, "If the phone refuses a change"), refusedChoices),
      page.sdk >= 24 ? h("fieldset", {}, h("legend", {}, "After the restart"), optimizeChoices) : "",
      h("details", { class: "full-text" }, h("summary", {}, "Show the full review as text"), prose(page.text))));

    go.onclick = () => {
      const ids = boxes.filter(([box]) => box.checked).map(([, id]) => id);
      if (optimizeValue()) ids.push(optimizeValue());
      if (!ids.length) return;
      actions.answer(ids.join(" + ") + (refusedValue() === "ask" ? "" : ", if refused: " + refusedValue()));
    };
    update();
    refresh();
    // A file lists apps to remove, so ticked background limits are left out. The phone app cannot open or save files.
    const ticked = () => boxes.filter(([box, , r]) => box.checked && removing(r)).map(([, , r]) => r.package);
    const files = phone ? [] : fileButtons("apps", ticked, actions);
    bar.push(count, h("div", { class: "actions" }, ...files, button("Cancel", () => actions.answer("cancel")), go));
    return { view, bar };
  }

  if (page.kind === "report" && page.changes) {
    const verbs = { uninstall: "Removed", hide: "Hidden", disable: "Turned off", restrict: "Pop-ups limited",
      background: "Background limited", mute: "Notifications off", enable: "Turned on", restore: "Restored" };
    const good = (c) => ["Success", "Already off"].includes(c.result);
    const ok = page.changes.filter(good);
    const failed = page.changes.filter((c) => !good(c));
    const number = (n, unit) => (n === null || n === undefined ? "—" : `${Math.round(n).toLocaleString()}${unit}`);
    const delta = (m) => {
      if (m.before === null || m.after === null || m.before === undefined || m.after === undefined) return "";
      const d = Math.round(m.after - m.before);
      return d ? `${d > 0 ? "+" : "−"}${Math.abs(d).toLocaleString()}${m.unit}` : "No change";
    };
    view.push(h("p", { class: "lead" }, failed.length
      ? `${plural(ok.length, "change")} worked, ${failed.length} did not.`
      : `All ${plural(ok.length, "change")} worked and your phone passed the check.`));
    view.push(h("div", { class: "stats" }, page.measures.map((m) => h("div", { class: "stat" },
      h("span", { class: "stat-label" }, m.label),
      h("strong", {}, number(m.after, m.unit)),
      h("span", { class: "stat-delta" }, delta(m) ? `${delta(m)} (was ${number(m.before, m.unit)})` : "")))));
    const changeRow = (c) => line(good(c) ? "ok" : "bad", good(c) ? "✓" : "!", c.name, c.package,
      good(c) ? (c.result === "Already off" ? "Already off" : verbs[c.action] || c.action) : "Phone refused",
      good(c) ? "" : c.result, !good(c));
    if (failed.length) view.push(h("section", { class: "group" }, h("h2", {}, `Did not change (${failed.length})`),
      h("ul", { class: "lines" }, failed.map(changeRow))));
    view.push(h("section", { class: "group" }, h("h2", {}, `What changed (${ok.length})`),
      ok.length ? h("ul", { class: "lines" }, ok.map(changeRow)) : h("p", { class: "quiet" }, "Nothing was changed this time.")));
    view.push(h("details", { class: "panel options" }, h("summary", {}, h("span", {}, "Full report and tips")),
      page.folder && !phone ? h("p", { class: "quiet" }, `Saved in ${page.folder}`) : "", prose(page.text)));
    bar.push(h("p", { class: "count" }, page.remaining ? `${plural(page.remaining)} left you could review` : ""),
      h("div", { class: "actions" }, button("Finish", () => actions.answer("no")),
        page.remaining ? button("Remove more apps", () => actions.answer("yes"), "main") : ""));
    return { view, bar };
  }

  if (page.kind === "confirm" && page.items) {
    if (page.issue) view.push(note("Some apps were left out", page.issue));
    const uninstalls = page.items.filter((item) => item.action === "uninstall").length;
    // Say plainly that confirming removes: the earlier steps only chose.
    view[0].querySelector("h1, h2").textContent = uninstalls === page.items.length
      ? `Remove ${plural(page.items.length)}?` : `Change ${plural(page.items.length)}?`;
    view[0].append(h("p", {}, uninstalls === page.items.length
      ? `${plural(page.items.length)} will be uninstalled for your user.`
      : `${plural(page.items.length, "change")} will be made.`, " Next, restart now or remove more apps first."));
    view.push(h("ul", { class: "lines" }, page.items.map((item) =>
      line("gone", "-", item.downloaded ? `${item.name} (downloaded)` : item.name, item.package, action(item.action), item.recovery))));
    const notes = [...page.notes, uninstalls ? "Changes apply to user 0. Recovery records contain no app data." : ""].filter(Boolean);
    if (notes.length) view.push(h("ul", { class: "plain-list" }, notes.map((text) => h("li", {}, text))));
    view.push(h("p", { class: "quiet" }, phone ? "Keep the phone unlocked." : "Keep the phone unlocked and connected."));
    const choices = page.choices;
    if (!choices.includes("delete data")) return { view, bar: [h("div", { class: "actions" }, button("Cancel", () => actions.answer("cancel")), button("Apply", () => actions.answer("apply"), "main"))] };
    const removeData = h("input", { type: "checkbox" });
    const apply = button("Remove, keep data", () => actions.answer(removeData.checked ? "delete data" : "apply"), "main");
    const panel = h("label", { class: "danger-toggle" }, removeData,
      h("span", {}, h("strong", {}, "Also delete app data and cache"),
        h("small", {}, "Deleted data cannot be recovered by Debloat Kit.")));
    removeData.addEventListener("change", () => {
      panel.classList.toggle("on", removeData.checked);
      apply.textContent = removeData.checked ? "Remove and delete data" : "Remove, keep data";
      apply.className = removeData.checked ? "remove" : "main";
    });
    view.push(panel);
    return { view, bar: [h("div", { class: "actions" }, button("Cancel", () => actions.answer("cancel")), apply)] };
  }

  if (page.kind === "refused" && page.items) {
    view[0].append(h("p", {}, `${plural(page.succeeded, "change")} worked. The phone refused these. Pick any to turn off or limit instead. They keep their storage.`));
    const boxes = page.items.map(() => h("input", { type: "checkbox", checked: true }));
    view.push(h("ul", { class: "lines" }, page.items.map((item, i) => appRow(boxes[i], item.name, "", action(item.action), page.errors[i] || ""))));
    const send = () => {
      const picked = boxes.map((box, i) => (box.checked ? String(i + 1) : "")).filter(Boolean);
      actions.answer(picked.length === boxes.length ? "all" : picked.length ? picked.join(" ") : "none");
    };
    return { view, bar: [h("div", { class: "actions" }, button("Leave unchanged", () => actions.answer("none")), button("Apply alternatives", send, "main"))] };
  }

  if (page.kind === "restart" && page.folder) {
    const rounds = (page.waiting || 0) + 1;
    view[0].append(h("p", {}, rounds > 1
      ? `Changes are done. ${rounds} rounds are waiting. One restart and one check cover them all.`
      : "Changes are done. Restart once, then check the phone."));
    const path = (title, text, choice, kind) => h("button", { type: "button", class: `path ${kind}`, onclick: () => actions.answer(choice) },
      h("strong", {}, title), h("span", {}, text));
    view.push(h("div", { class: "paths" },
      path("Restart and check", rounds > 1 ? "Restart once, then confirm calls, messages and notifications still work. Undo covers every waiting round."
        : "Restart once, then confirm calls, messages and notifications still work. Undo is offered if anything broke.", "restart", "primary"),
      path("Remove more apps first", "Removed apps stay removed. Restart once at the end.", "more", "")));
    view.push(h("details", { class: "panel options" }, h("summary", {}, "If something goes wrong"),
      h("p", {}, page.rollback), h("p", { class: "id" }, page.folder)));
    return { view, bar: [h("p", { class: "count" }, "Not now?"), h("div", { class: "actions" }, button("Stop without checking", () => actions.answer("stop")))] };
  }

  if (page.kind === "health" && page.checks) {
    view[0].append(h("p", {}, "Unlock the phone and tick each item once it works."));
    const boxes = page.checks.map(() => h("input", { type: "checkbox" }));
    const ok = button(labels.ok, () => actions.answer("ok"), "main");
    const sync = () => { ok.disabled = !boxes.every((box) => box.checked); };
    boxes.forEach((box) => box.addEventListener("change", sync));
    view.push(h("ul", { class: "lines checks" }, page.checks.map((text, i) =>
      h("li", {}, h("label", { class: "row" }, boxes[i], h("span", { class: "name" }, text))))));
    if (page.tier) view.push(h("p", { class: "quiet" }, `Undo latest group restores only ${page.tier.packages.join(", ")}.`));
    sync();
    const rest = page.choices.filter((choice) => choice !== "ok").map((choice) => button(labels[choice], () => actions.answer(choice)));
    return { view, bar: [h("p", { class: "count" }, "Something broken? Undo it."), h("div", { class: "actions" }, rest, ok)] };
  }

  view.push(prose(page.text));
  if (page.kind === "refused") {
    const answer = h("input", { type: "text", "aria-label": "Fallback numbers", placeholder: "all, none or numbers" });
    view.push(answer);
    bar.push(button("Leave unchanged", () => actions.answer("none")), button("Continue", () => actions.answer(answer.value), "main"));
  }
  if (page.kind === "done") bar.push(button(phone ? "This phone" : "Devices", actions.start, "main"));
  bar.push(...choiceButtons());
  return { view, bar: bar.length ? [h("div", { class: "actions" }, bar)] : undefined };
}
