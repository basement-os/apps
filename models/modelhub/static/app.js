// SPDX-License-Identifier: Apache-2.0
const DE = {
  "My models": "Meine Modelle", "Discover": "Entdecken", "Language": "Sprache", "Text": "Text", "Text and images": "Text und Bilder",
  "Speech to text": "Sprache erkennen", "Text to speech": "Sprache ausgeben", "Embeddings": "Embeddings",
  "No models yet": "Noch keine Modelle", "Find a model and press Install. Home Assistant offers it right afterwards.": "Suche ein Modell und wähle Installieren. Home Assistant bietet es danach direkt an.",
  "Discover models": "Modelle entdecken", "Disk": "Datenträger", "free": "frei", "Other apps": "Andere Apps", "No GPU. Models run on the processor.": "Keine GPU. Modelle laufen auf dem Prozessor.",
  "stored": "gespeichert", "loading": "wird geladen", "ready": "bereit", "working": "arbeitet", "waiting": "wartet auf Speicher",
  "Load": "Laden", "Unload": "Entladen", "Settings": "Einstellungen", "Remove": "Löschen", "Cancel": "Abbrechen", "Try again": "Erneut versuchen",
  "Delete {0} and its files?": "{0} und die Dateien löschen?", "Save": "Speichern", "Close": "Schließen", "Saved": "Gespeichert", "Install": "Installieren", "Installed": "Installiert",
  "Search": "Suchen", "Search Hugging Face": "Hugging Face durchsuchen", "Trending": "Im Trend", "Most downloads": "Meiste Downloads", "Most likes": "Beliebteste", "Newest": "Neueste",
  "Nothing found.": "Nichts gefunden.", "Searching": "Suche läuft", "Recommended": "Empfohlen", "fits on the GPU": "passt auf die GPU", "slower, partly on the processor": "langsamer, teils auf dem Prozessor", "too large": "zu groß",
  "Other versions": "Weitere Versionen", "Smaller versions are faster and need less memory. Larger ones answer more precisely.": "Kleinere Versionen sind schneller und brauchen weniger Speicher. Größere antworten genauer.",
  "understands images": "versteht Bilder", "controls devices": "steuert Geräte", "turbo model": "Turbo-Modell", "needs a token": "Token nötig", "Downloading": "Download", "Program for this computer": "Programm für diesen Rechner",
  "Priority": "Priorität", "1 lowest": "1 niedrigste", "5 highest": "5 höchste", "When memory is short, low priorities leave first.": "Wird der Speicher knapp, weichen niedrige Prioritäten zuerst.",
  "Always keep loaded": "Immer geladen lassen", "Answers at once, but the memory stays occupied.": "Antwortet sofort, belegt den Speicher aber dauerhaft.",
  "Unload after minutes": "Entladen nach Minuten", "-1: only when memory is needed": "-1: nur, wenn Speicher gebraucht wird", "Offer in Home Assistant": "In Home Assistant anbieten",
  "Run on": "Ausführen auf", "Automatic": "Automatisch", "Processor only": "Nur Prozessor", "Context in tokens": "Kontext in Token", "0: automatic, at present {0}": "0: automatisch, derzeit {0}",
  "Requests at the same time": "Gleichzeitige Anfragen", "Thinking": "Nachdenken", "As requested": "Wie angefragt", "On": "An", "Off": "Aus", "Off answers faster.": "Aus antwortet schneller.",
  "Temperature": "Temperatur", "Maximum answer in tokens": "Längste Antwort in Token", "Repeat penalty": "Strafe für Wiederholungen", "Faster answers by guessing ahead": "Schneller durch Vorausraten",
  "Context memory": "Kontextspeicher", "Exact": "Exakt", "Half the memory": "Halber Speicher", "Empty: default of the model": "Leer: Vorgabe des Modells", "Threads": "Threads", "0: automatic": "0: automatisch",
  "Precision": "Genauigkeit", "Beam size": "Suchbreite", "0: fastest": "0: am schnellsten", "Empty: recognize": "Leer: erkennen", "Speed": "Tempo", "Speaker": "Sprecher", "Everything else": "Weitere Einstellungen",
  "tokens/s": "Token/s", "times real time": "-fache Echtzeit", "context": "Kontext", "loaded in {0} s": "geladen in {0} s", "needs about {0}": "braucht etwa {0}", "Log": "Protokoll", "all languages": "alle Sprachen",
  "Hugging Face does not answer. Check the internet connection.": "Hugging Face antwortet nicht. Prüfe die Internetverbindung.",
  "This model needs a Hugging Face token whose account accepted its terms.": "Dieses Modell braucht ein Hugging-Face-Token, dessen Konto den Bedingungen zugestimmt hat.",
  "There is not enough free disk space for this model.": "Für dieses Modell ist nicht genug Speicherplatz frei.", "This model is already installed.": "Dieses Modell ist bereits installiert.",
  "The model is working. Try again in a moment.": "Das Modell arbeitet gerade. Versuche es gleich noch einmal.", "This repository contains no model in the GGUF format.": "Dieses Repository enthält kein Modell im Format GGUF.",
  "File": "Datei", "default": "Standard", "female": "weiblich", "male": "männlich", "voices": "Stimmen", "your own voice": "eigene Stimme", "Voice": "Stimme", "Listen": "Anhören", "Text to try": "Text zum Ausprobieren", "Name of the voice": "Name der Stimme", "Own voices": "Eigene Stimmen", "Add recording": "Aufnahme hinzufügen",
  "languages": "Sprachen", "Used when Home Assistant names none": "Gilt, wenn Home Assistant keine nennt", "Good morning. It is 21.5 °C in the living room.": "Guten Morgen. Im Wohnzimmer sind es 21,5 °C.",
  "An audio file with 5 to 15 seconds of clear speech. Only use voices of people who agreed.": "Eine Audiodatei mit 5 bis 15 Sekunden klarer Sprache. Verwende nur Stimmen von Personen, die zugestimmt haben.",
  "Fastest answers, also without a GPU.": "Antwortet am schnellsten, auch ohne GPU.", "Needs a recording of a voice.": "Braucht eine Aufnahme einer Stimme.",
  "This model needs a recording of a voice. Add one in its settings.": "Dieses Modell braucht eine Aufnahme einer Stimme. Füge sie in den Einstellungen hinzu.",
  "The recording is too short. 5 to 15 seconds are best.": "Die Aufnahme ist zu kurz. Ideal sind 5 bis 15 Sekunden.", "A name has up to 40 letters, digits and spaces.": "Ein Name hat bis zu 40 Buchstaben, Ziffern und Leerzeichen.",
  "This audio file cannot be read.": "Diese Audiodatei lässt sich nicht lesen.", "Choose a file and a name.": "Wähle eine Datei und einen Namen.", "The text could not be spoken.": "Der Text konnte nicht gesprochen werden.",
  "Other models use the GPU. Try again later or lower their priority.": "Andere Modelle belegen die GPU. Versuche es später oder senke ihre Priorität.",
};
let language = navigator.language;
try { if (parent !== window) language = parent.document.documentElement.lang || language; } catch { /* other origin */ }
document.documentElement.lang = language;
const german = language.startsWith("de");
const t = (text, ...values) => ((german && DE[text]) || text).replace(/\{(\d)\}/g, (_, i) => values[i]);
const number = (value, digits = 0) => value.toLocaleString(language, { maximumFractionDigits: digits });
const size = (bytes) => bytes >= 1e9 ? `${number(bytes / 2 ** 30, 1)} GiB` : `${number(bytes / 2 ** 20)} MiB`;
const $ = (id) => document.getElementById(id);
const h = (tag, props = {}, ...children) => {
  const element = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) element.addEventListener(key.slice(2), value);
    else if (key in element && typeof value !== "string") element[key] = value;
    else if (value != null && value !== false) element.setAttribute(key, value);
  }
  element.append(...children.flat(Infinity).filter((child) => child != null && child !== false && child !== ""));
  return element;
};
const spoken = (code) => { try { return new Intl.DisplayNames([language], { type: "language" }).of(code); } catch { return code; } };
const mine = language.slice(0, 2).toLowerCase();
const named = (license) => license && license !== "other";
const KINDS = { llm: "Text", vision: "Text and images", stt: "Speech to text", tts: "Text to speech", embedding: "Embeddings" };
const SORTS = { recommended: "Recommended", trending: "Trending", downloads: "Most downloads", likes: "Most likes", new: "Newest" };
const FITS = { gpu: ["good", "fits on the GPU"], partly: ["warn", "slower, partly on the processor"], no: ["bad", "too large"] };
const STATES = { stored: "", loading: "warn", ready: "good", working: "good" };
const view = { tab: "models", kind: "llm", sort: "recommended", text: "", language: german ? "de" : "en", found: null };
let state = null;
let searches = 0;

const toast = (text) => { const box = $("toast"); box.textContent = text; box.className = "show"; clearTimeout(box.timer); box.timer = setTimeout(() => { box.className = ""; }, 4500); };
const api = async (path, body) => {
  const response = await fetch(`api/${path}`, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  const data = await response.json().catch(() => ({ error: `Error ${response.status}` }));
  if (!response.ok) throw new Error(t(data.error));
  return data;
};
const run = (action) => async (event) => {
  const button = event?.currentTarget;
  if (button?.tagName === "BUTTON") button.disabled = true;
  try { await action(event); } catch (error) { toast(error.message); } finally { if (button) button.disabled = false; }
};
const chip = (text, kind = "") => h("span", { class: `chip ${kind}` }, text);
const bar = (percent) => h("div", { class: "bar", role: "progressbar", "aria-valuenow": String(Math.round(percent)) }, h("span", { class: "p", style: `width:${percent}%` }));

function memory() {
  const { gpu, ram, disk, models } = state;
  const loaded = models.filter((model) => model.memory);
  const total = gpu.total || ram.total;
  const other = gpu.total - gpu.free - loaded.reduce((sum, model) => sum + model.memory, 0);
  return h("div", { class: "card" },
    h("div", { class: "row" }, h("h3", { class: "grow" }, gpu.name), h("span", { class: "muted" }, gpu.vendor ? `${size(gpu.free)} ${t("free")} / ${size(total)}${gpu.load == null ? "" : `, ${number(gpu.load)} %`}` : t("No GPU. Models run on the processor."))),
    gpu.vendor && h("div", { class: "bar" }, loaded.map((model) => h("span", { title: `${model.title}: ${size(model.memory)}`, style: `width:${model.memory * 100 / total}%` })),
      other > 3e8 && h("span", { class: "other", title: `${t("Other apps")}: ${size(other)}`, style: `width:${other * 100 / total}%` })),
    h("div", { class: "muted" }, `RAM: ${size(ram.free)} ${t("free")} · ${t("Disk")}: ${size(disk.free)} ${t("free")}`));
}

function modelCard(model) {
  const act = (action) => run(() => api(`models/${encodeURIComponent(model.id)}/${action}`, {}));
  const name = model.waiting && model.state === "stored" ? "waiting" : model.state;
  const facts = [
    model.context ? `${number(model.context)} ${t("context")}` : "", model.memory ? size(model.memory) : model.gpu && t("needs about {0}", size(model.need)),
    model.speed && (["stt", "tts"].includes(model.kind) ? `${number(model.speed)}${german ? "" : " "}${t("times real time")}` : `${number(model.speed)} ${t("tokens/s")}`), model.load_time && t("loaded in {0} s", number(model.load_time, 1)),
  ].filter(Boolean).join(" · ");
  const loaded = ["ready", "working"].includes(model.state);
  return h("div", { class: "card" },
    h("div", {}, h("h3", {}, model.title), h("div", { class: "muted" }, t(KINDS[model.kind]), ", ", size(model.size))),
    h("div", { class: "row" }, chip(t(name), STATES[model.state] || (name === "waiting" ? "warn" : "")), chip(`${t("Priority")} ${model.settings.priority}`), model.settings.pinned && chip(t("Always keep loaded")),
      model.encoder && chip(t("understands images")), model.meta.tools && chip(t("controls devices")), model.draft && model.settings.draft && chip(t("turbo model"))),
    h("div", { class: "muted" }, facts), model.error && h("div", { class: "bad" }, t(model.error)),
    h("div", { class: "row end" }, h("button", { onclick: () => settings(model) }, t("Settings")),
      h("button", { disabled: model.state === "loading", onclick: act(loaded ? "unload" : "load") }, t(loaded ? "Unload" : "Load"))));
}

function models() {
  const loads = state.downloads.map((item) => h("div", { class: "card" }, h("h3", {}, item.title),
    item.error ? h("div", { class: "bad" }, t(item.error)) : [bar(item.done * 100 / (item.total || 1)), h("div", { class: "muted" }, `${t("Downloading")}: ${size(item.done)} / ${size(item.total)}`)],
    h("div", { class: "row end" }, item.error && h("button", { onclick: run(() => api(`models/${encodeURIComponent(item.id)}/retry`, {})) }, t("Try again")),
      h("button", { class: "danger", onclick: run(() => api(`models/${encodeURIComponent(item.id)}/cancel`, {})) }, t("Cancel")))));
  const programs = Object.values(state.engines).map((percent) => h("div", { class: "card" }, h("h3", {}, t("Program for this computer")), bar(percent)));
  const list = [...state.models].sort((a, b) => b.settings.priority - a.settings.priority || a.title.localeCompare(b.title));
  return [memory(), (loads.length || programs.length) && h("div", { class: "grid" }, programs, loads),
    list.length ? h("div", { class: "grid" }, list.map(modelCard))
      : !loads.length && h("div", { class: "card" }, h("h3", {}, t("No models yet")), h("p", { class: "muted" }, t("Find a model and press Install. Home Assistant offers it right afterwards.")),
        h("div", { class: "row" }, h("button", { class: "main", onclick: () => open("discover") }, t("Discover models"))))];
}

async function search() {
  const mine = ++searches;
  view.found = null;
  draw();
  try {
    const found = await api(`search?${new URLSearchParams({ kind: view.kind, text: view.text, sort: view.sort, language: view.kind === "tts" ? view.language : "" })}`);
    if (mine === searches) view.found = found;
  } catch (error) { if (mine === searches) { view.found = []; toast(error.message); } }
  if (mine === searches) draw();
}

const install = (data) => run(async () => { await api("models", { language: view.kind === "tts" && view.language || mine, ...data }); $("dialog").close(); open("models"); });

function foundCard(item) {
  if (item.voice) {
    return h("div", { class: "card" }, h("div", {}, h("h3", {}, item.name), h("div", { class: "muted" }, `${item.language_name}, ${item.quality}, ${size(item.size)}`)),
      h("div", { class: "row end" }, item.installed ? chip(t("Installed"), "good") : h("button", { class: "main", onclick: install({ kind: "tts", voice: item.voice }) }, t("Install"))));
  }
  if (item.speaker) {
    return h("div", { class: "card" }, h("div", {}, h("h3", {}, item.name), h("div", { class: "muted" }, `${item.repo.split("/")[0]}, ${size(item.size)}`)),
      h("div", { class: "row" }, chip(item.languages.length > 1 ? `${item.languages.length} ${t("languages")}` : spoken(item.languages[0])), item.voices > 1 && chip(`${item.voices} ${t("voices")}`), item.clone && chip(t("your own voice")), named(item.license) && chip(item.license)),
      item.note && h("div", { class: "muted" }, t(item.note)),
      h("div", { class: "row end" }, item.installed ? chip(t("Installed"), "good") : h("button", { class: "main", onclick: install({ kind: "tts", repo: item.repo }) }, t("Install"))));
  }
  return h("div", { class: "card" }, h("div", {}, h("h3", {}, item.repo.split("/")[1]), h("div", { class: "muted" }, item.repo.split("/")[0])),
    h("div", { class: "row" }, chip(`↓ ${number(item.downloads)}`), chip(`♥ ${number(item.likes)}`), item.tools && chip(t("controls devices")), named(item.license) && chip(item.license), item.gated && chip(t("needs a token"), "warn"), item.installed && chip(t("Installed"), "good")),
    h("div", { class: "row end" }, h("button", { onclick: run(() => details(item.repo)) }, t("Install"))));
}

async function details(repo) {
  const found = await api(`details?${new URLSearchParams({ repo, kind: view.kind, language: mine })}`);
  const single = found.variants.length === 1;
  const first = found.variants.filter((variant) => variant.name === found.recommended);
  // Some repositories have a folder per language. The own language comes first.
  const folder = (variant) => /^[a-z]{2}\//.test(variant.path) ? variant.path.slice(0, 2) : "";
  const others = found.variants.filter((variant) => variant.name !== found.recommended);
  others.sort((a, b) => (folder(b) === mine) - (folder(a) === mine) || folder(a).localeCompare(folder(b)));
  const line = (variant) => h("tr", {},
    h("td", {}, h("div", {}, [variant.quant || variant.name, folder(variant) && spoken(folder(variant))].filter(Boolean).join(", "), " ", !single && first.includes(variant) && chip(t("Recommended"), "good")), variant.path && h("div", { class: "muted file" }, variant.path)), h("td", {}, size(variant.size)),
    h("td", {}, state.gpu.vendor && chip(t(FITS[variant.fit][1]), FITS[variant.fit][0])),
    h("td", {}, h("button", { class: first.includes(variant) ? "main" : "", onclick: install({ kind: view.kind, repo, variant: variant.name }) }, t("Install"))));
  show(h("h2", {}, repo), h("div", { class: "row" }, found.encoder && chip(t("understands images"), "good"), found.draft && chip(t("turbo model"), "good"), named(found.license) && chip(found.license), h("a", { href: found.url, target: "_blank", rel: "noreferrer" }, "Hugging Face")),
    !single && h("p", { class: "muted" }, t("Smaller versions are faster and need less memory. Larger ones answer more precisely.")),
    h("table", {}, first.map(line)), others.length > 0 && h("details", {}, h("summary", {}, t("Other versions")), h("table", {}, others.map(line))),
    h("div", { class: "row end" }, h("button", { onclick: () => $("dialog").close() }, t("Close"))));
}

function discover() {
  const select = (name, options) => h("select", { "aria-label": name, onchange: (event) => { view[name] = event.target.value; view.text = event.target.form.elements.text.value; search(); } }, Object.entries(options).map(([value, text]) => h("option", { value, selected: view[name] === value }, t(text))));
  const languages = { "": "all languages", de: "Deutsch", en: "English", fr: "Français", es: "Español", it: "Italiano", nl: "Nederlands", pl: "Polski", pt: "Português", sv: "Svenska", da: "Dansk", cs: "Čeština", uk: "Українська", tr: "Türkçe" };
  return [h("form", { class: "row", onsubmit: (event) => { event.preventDefault(); view.text = event.target.elements.text.value; search(); } },
    h("div", { class: "grow" }, h("input", { name: "text", type: "search", placeholder: t("Search Hugging Face"), "aria-label": t("Search Hugging Face"), value: view.text })),
    h("div", {}, select("kind", KINDS)), h("div", {}, view.kind === "tts" ? select("language", languages) : select("sort", SORTS)), h("button", { class: "main" }, t("Search"))),
  view.found == null ? h("p", { class: "muted" }, `${t("Searching")} …`) : view.found.length ? h("div", { class: "grid" }, view.found.map(foundCard)) : h("p", { class: "muted" }, t("Nothing found."))];
}

function listen(model, inputs) {
  const text = h("input", { value: t("Good morning. It is 21.5 °C in the living room."), maxlength: "500" });
  const player = h("audio", { controls: true, hidden: true });
  return h("div", { class: "form", style: "margin-top:12px" }, h("label", {}, t("Text to try"), text), h("div", { class: "row" }, h("button", { onclick: run(async () => {
    const body = JSON.stringify({ text: text.value, voice: inputs.voice?.value, language: inputs.language?.value });
    const response = await fetch(`api/models/${encodeURIComponent(model.id)}/listen`, { method: "POST", headers: { "Content-Type": "application/json" }, body });
    if (!response.ok) throw new Error(t((await response.json()).error));
    if (player.src) URL.revokeObjectURL(player.src);
    player.src = URL.createObjectURL(await response.blob());
    player.hidden = false;
    await player.play().catch(() => {}); // some phones only play after a tap on the player
  }) }, t("Listen")), player));
}

function recordings(model) {
  const file = h("input", { type: "file", accept: "audio/*", "aria-label": t("File") });
  const name = h("input", { maxlength: "40" });
  // The dialog opens again with the new list as soon as the state has it.
  const change = async (path, options) => {
    const response = await fetch(`api/recordings/${encodeURIComponent(path)}`, options);
    if (!response.ok) throw new Error(t((await response.json()).error));
    state = await api("state");
    settings(state.models.find((other) => other.id === model.id));
  };
  return h("details", { open: !state.recordings.length && !model.meta.voices.length }, h("summary", {}, t("Own voices")),
    h("p", { class: "muted" }, t("An audio file with 5 to 15 seconds of clear speech. Only use voices of people who agreed.")),
    state.recordings.map((own) => h("div", { class: "row" }, h("span", { class: "grow" }, own), h("button", { class: "danger", onclick: run(async () => { if (confirm(t("Delete {0} and its files?", own))) await change(own, { method: "DELETE" }); }) }, t("Remove")))),
    h("div", { class: "form" }, h("label", {}, t("Name of the voice"), name), file,
      h("div", { class: "row" }, h("button", { onclick: run(async () => {
        if (!file.files[0] || !name.value.trim()) throw new Error(t("Choose a file and a name."));
        await change(name.value.trim(), { method: "POST", body: file.files[0] });
      }) }, t("Add recording")))));
}

function settings(model) {
  const s = model.settings;
  const inputs = {};
  const field = (name, label, hint, props = {}) => h("label", {}, t(label), inputs[name] = h("input", { type: "number", value: s[name] ?? "", ...props }), hint && h("span", { class: "muted" }, hint));
  const check = (name, label, hint) => h("label", { class: "check" }, inputs[name] = h("input", { type: "checkbox", checked: s[name] }), t(label), hint && h("span", { class: "muted" }, t(hint)));
  const choose = (name, label, options, hint) => h("label", {}, t(label), inputs[name] = h("select", {}, Object.entries(options).map(([value, text]) => h("option", { value, selected: String(s[name]) === value }, t(text)))), hint && h("span", { class: "muted" }, t(hint)));
  const chat = ["llm", "vision"].includes(model.kind);
  const empty = t("Empty: default of the model");
  const log = h("pre");
  const talks = Boolean(model.meta.engine);
  const voices = [...(model.meta.voices || []), ...(model.meta.clone ? state.recordings : [])];
  show(h("h2", {}, model.title), h("div", { class: "form" },
    choose("priority", "Priority", { 1: "1 lowest", 2: "2", 3: "3", 4: "4", 5: "5 highest" }, "When memory is short, low priorities leave first."),
    field("keep_alive", "Unload after minutes", t("-1: only when memory is needed"), { min: "-1" }),
    check("pinned", "Always keep loaded", "Answers at once, but the memory stays occupied."), check("exposed", "Offer in Home Assistant"),
    chat && field("context", "Context in tokens", t("0: automatic, at present {0}", number(model.context)), { min: "0", step: "1024" }),
    chat && choose("thinking", "Thinking", { auto: "As requested", on: "On", off: "Off" }, "Off answers faster."),
    model.kind === "stt" && h("label", {}, t("Language"), inputs.language = h("input", { value: s.language, placeholder: "de", maxlength: "3" }), h("span", { class: "muted" }, t("Empty: recognize"))),
    model.kind === "stt" && field("beam_size", "Beam size", t("0: fastest"), { min: "0", max: "10" }),
    talks && h("label", {}, t("Language"), inputs.language = h("select", {}, model.meta.languages.map((value) => h("option", { value, selected: s.language === value }, spoken(value)))), h("span", { class: "muted" }, t("Used when Home Assistant names none"))),
    talks && voices.length > 0 && h("label", {}, t("Voice"), inputs.voice = h("select", {}, voices.map((value) => h("option", { value, selected: s.voice === value }, t(value))))),
    model.kind === "tts" && !talks && field("speed", "Speed", "", { min: "0.25", max: "4", step: "0.05" }), model.meta.speakers > 1 && field("speaker", "Speaker", `0 – ${model.meta.speakers - 1}`, { min: "0" })),
  h("details", {}, h("summary", {}, t("Everything else")), h("div", { class: "form", style: "margin-top:12px" },
    chat && [field("temperature", "Temperature", empty, { min: "0", max: "2", step: "0.05" }), field("top_p", "Top P", empty, { min: "0", max: "1", step: "0.05" }), field("top_k", "Top K", empty, { min: "0" }), field("min_p", "Min P", empty, { min: "0", max: "1", step: "0.01" }),
      field("repeat_penalty", "Repeat penalty", empty, { min: "0.5", max: "2", step: "0.05" }), field("max_tokens", "Maximum answer in tokens", empty, { min: "1" }), field("parallel", "Requests at the same time", "", { min: "1", max: "16" }),
      choose("cache_type", "Context memory", { f16: "Exact", q8_0: "Half the memory" }), check("draft", "Faster answers by guessing ahead")],
    model.kind === "stt" && choose("compute", "Precision", { auto: "Automatic", float16: "float16", int8_float16: "int8_float16", int8: "int8" }),
    (model.kind !== "tts" || talks) && choose("device", "Run on", { auto: "Automatic", cpu: "Processor only" }), (model.kind !== "tts" || talks) && field("threads", "Threads", t("0: automatic"), { min: "0" }))),
  model.kind === "tts" && listen(model, inputs),
  model.meta.clone && recordings(model),
  h("details", { ontoggle: run(async () => { log.textContent = await (await fetch(`api/models/${encodeURIComponent(model.id)}/log`)).text() || "–"; }) }, h("summary", {}, t("Log")), log),
  h("div", { class: "row end" }, h("button", { class: "danger", onclick: run(async () => { if (confirm(t("Delete {0} and its files?", model.title))) { await api(`models/${encodeURIComponent(model.id)}/remove`, {}); $("dialog").close(); } }) }, t("Remove")),
    h("button", { onclick: () => $("dialog").close() }, t("Close")),
    h("button", { class: "main", onclick: run(async () => {
      const data = {};
      for (const [name, input] of Object.entries(inputs)) data[name] = input.type === "checkbox" ? input.checked : input.type === "number" || name === "priority" ? (input.value === "" ? null : Number(input.value)) : input.value;
      await api(`models/${encodeURIComponent(model.id)}/settings`, data);
      $("dialog").close();
      toast(t("Saved"));
    }) }, t("Save"))));
}

const show = (...content) => { $("dialog").replaceChildren(h("div", {}, content)); if (!$("dialog").open) $("dialog").showModal(); };
function draw() {
  $("tabs").replaceChildren(...[["models", "My models"], ["discover", "Discover"]].map(([id, text]) => h("button", { role: "tab", "aria-selected": String(view.tab === id), onclick: () => open(id) }, t(text))));
  if (state) $("main").replaceChildren(...(view.tab === "models" ? models() : discover()).filter(Boolean));
}
function open(tab) { view.tab = tab; draw(); if (tab === "discover" && !view.found) search(); }
$("dialog").addEventListener("click", (event) => { if (event.target === $("dialog")) $("dialog").close(); });
const source = new EventSource("api/events");
source.onmessage = (event) => { const first = !state; state = JSON.parse(event.data); if (first || view.tab === "models") update(); };
// A redraw between pressing and releasing would swallow the click.
let pressed = false;
let late = false;
const update = () => { if (pressed) late = true; else draw(); };
addEventListener("pointerdown", () => { pressed = true; });
for (const name of ["pointerup", "pointercancel"]) addEventListener(name, () => setTimeout(() => { pressed = false; if (late) { late = false; draw(); } }));
draw();
