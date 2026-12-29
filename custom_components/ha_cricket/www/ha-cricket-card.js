/* HA Cricket: the dashboard card, and the Cricket page in the sidebar. */
const STYLE = `
  .title { padding: 16px 16px 0; font-size: 1.25em; font-weight: 500; }
  .match { padding: 14px 16px; }
  .match + .match { border-top: 1px solid var(--divider-color); }
  .top { display: flex; justify-content: space-between; gap: 12px; align-items: baseline;
         font-size: .85em; color: var(--secondary-text-color); margin-bottom: 8px; }
  .top .where { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .status { flex: none; font-weight: 500; }
  .status.live { color: var(--error-color); }
  .status.live::before { content: ""; display: inline-block; width: .55em; height: .55em;
         margin-right: .4em; border-radius: 50%; background: currentColor; }
  .side { display: flex; align-items: center; gap: 10px; min-height: 30px; }
  .side img, .side .badge { flex: none; width: 24px; height: 24px; object-fit: contain; }
  .side .badge { display: grid; place-items: center; border-radius: 50%; font-size: .6em;
         background: var(--secondary-background-color); color: var(--secondary-text-color); }
  .name { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .score { text-align: right; font-variant-numeric: tabular-nums; }
  .strong { font-weight: 600; }
  .note { margin-top: 6px; font-size: .9em; color: var(--secondary-text-color); }
  .empty { padding: 16px; color: var(--secondary-text-color); }
  .match { cursor: pointer; }
  .match:hover { background: rgba(127, 127, 127, .08); }
  .match:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; }
  ha-card { overflow: hidden; }
`;

const el = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
};

class HaCricketCard extends HTMLElement {
  static getConfigForm() {
    return {
      schema: [
        {
          name: "entity",
          required: true,
          selector: { entity: { filter: { integration: "ha_cricket", domain: "sensor" } } },
        },
        { name: "title", selector: { text: {} } },
        { name: "limit", selector: { number: { min: 1, max: 50, mode: "box" } } },
      ],
      computeLabel: ({ name }) =>
        ({ entity: "Score, Next match or match list sensor", title: "Title", limit: "Most matches to show" })[name],
    };
  }

  static getStubConfig(hass) {
    const ids = Object.keys(hass.states).filter((id) => {
      const { attributes } = hass.states[id];
      return hass.entities?.[id]?.platform === "ha_cricket" && (attributes.teams || attributes.matches);
    });
    return { entity: ids.find((id) => hass.states[id].attributes.teams) || ids[0] || "" };
  }

  setConfig(config) {
    if (config.entity === undefined) throw new Error("Choose a HA Cricket sensor");
    this._config = { limit: 5, ...config };
    this._shown = undefined;
    if (this._hass) this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  /* The Cricket page uses this to leave matches out. */
  set filter(filter) {
    this._filter = filter;
    this._shown = undefined;
    if (this._hass) this._render();
  }

  getCardSize() {
    return 3;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  _render() {
    if (!this._config) return;
    const state = this._hass.states[this._config.entity];
    if (this._card && state && state === this._shown) return;
    this._shown = state;
    if (!this._card) {
      const root = this.attachShadow({ mode: "open" });
      this._card = document.createElement("ha-card");
      root.append(el("style", "", STYLE), this._card);
    }
    const parts = [];
    if (this._config.title) parts.push(el("div", "title", this._config.title));
    const { matches: all, empty: none } = this._read(state);
    const matches = this._filter ? all.filter(this._filter) : all;
    const empty = all.length ? "No matches for these filters." : none;
    parts.push(...matches.slice(0, this._config.limit).map((match) => this._match(match)));
    if (!matches.length) parts.push(el("div", "empty", empty));
    this._card.replaceChildren(...parts);
  }

  _read(state) {
    if (!state) return { matches: [], empty: "Choose a HA Cricket sensor in the card settings." };
    if (state.state === "unavailable") return { matches: [], empty: "Scores are unavailable right now." };
    const { matches, teams } = state.attributes;
    if (matches) return { matches, empty: "No matches right now." };
    if (teams) return { matches: [state.attributes], empty: "" };
    return {
      matches: [],
      empty: /_(runs|wickets|overs|run_rate|status)$/.test(this._config.entity)
        ? "This sensor has no match details. Choose the team's Score sensor."
        : "No match to show right now.",
    };
  }

  _match(match) {
    const node = el("div", "match");
    node.tabIndex = 0;
    node.setAttribute("role", "button");
    const open = () => openDetails(this.shadowRoot, () => this._hass, match);
    node.addEventListener("click", open);
    node.addEventListener("keydown", (event) => {
      if (event.key !== "Enter" && event.key !== " ") return;
      event.preventDefault();
      open();
    });
    node.append(...this._summary(match));
    return node;
  }

  _summary(match) {
    const top = el("div", "top");
    top.append(
      el("span", "where", [match.title, match.competition].filter(Boolean).join(" · ")),
      el("span", `status ${match.status}`, this._status(match))
    );
    const parts = [top, ...match.teams.map((team) => this._side(team))];
    const note = match.status === "scheduled" ? match.venue : match.summary;
    if (note) parts.push(el("div", "note", note));
    return parts;
  }

  _status(match) {
    if (match.status !== "scheduled")
      return { live: "Live", break: "Break", stumps: "Stumps", finished: "Result" }[match.status];
    return new Intl.DateTimeFormat(this._hass.locale?.language, {
      weekday: "short",
      day: "numeric",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    }).format(new Date(match.start));
  }

  _side(team) {
    const node = el("div", "side");
    const badge = el("span", "badge", (team.abbreviation || team.name).replace(/[^\p{L}\p{N}]/gu, "").slice(0, 3).toUpperCase());
    if (team.logo?.startsWith("https://")) {
      const logo = el("img");
      logo.alt = "";
      logo.addEventListener("error", () => logo.replaceWith(badge));
      logo.src = team.logo;
      node.append(logo);
    } else {
      node.append(badge);
    }
    const strong = team.batting || team.winner ? " strong" : "";
    node.append(el("span", `name${strong}`, team.name), el("span", `score${strong}`, team.score || ""));
    return node;
  }
}

const DETAILS_STYLE = `
  dialog { box-sizing: border-box; width: min(720px, calc(100vw - 32px)); max-width: none;
           max-height: min(860px, calc(100dvh - 48px)); padding: 0; border: 0; overflow: auto;
           border-radius: var(--ha-card-border-radius, 12px); color: var(--primary-text-color);
           background: var(--card-background-color, var(--primary-background-color));
           font-size: 14px; }
  dialog::backdrop { background: rgba(0, 0, 0, .5); }
  dialog .bar { position: sticky; top: 0; z-index: 1; display: flex; align-items: center; gap: 12px;
           padding: 12px 12px 12px 20px; border-bottom: 1px solid var(--divider-color);
           background: inherit; }
  dialog .bar h2 { flex: 1; margin: 0; font-size: 1.2em; font-weight: 500; }
  dialog button { min-width: 40px; height: 40px; border: 0; border-radius: 20px; background: none;
           color: inherit; font: inherit; font-size: 1.3em; cursor: pointer; }
  dialog button:hover { background: rgba(127, 127, 127, .15); }
  dialog .now { padding: 16px 20px; }
  dialog .body { padding: 0 20px 20px; }
  dialog details { border-top: 1px solid var(--divider-color); }
  dialog summary { display: flex; justify-content: space-between; gap: 12px; padding: 14px 0;
           font-weight: 600; cursor: pointer; list-style: none; }
  dialog summary::-webkit-details-marker { display: none; }
  dialog summary span:first-child::before { content: "\\25B8"; display: inline-block; width: 1.2em; }
  dialog details[open] summary span:first-child::before { content: "\\25BE"; }
  dialog table { width: 100%; border-collapse: collapse; margin-bottom: 14px;
           font-variant-numeric: tabular-nums; }
  dialog th { font-size: .85em; font-weight: 500; color: var(--secondary-text-color); }
  dialog th, dialog td { padding: 6px 0 6px 10px; text-align: right; vertical-align: top;
           border-bottom: 1px solid var(--divider-color); }
  dialog th:first-child, dialog td:first-child { padding-left: 0; text-align: left; }
  dialog td:first-child { width: 100%; }
  dialog td small, dialog .muted { color: var(--secondary-text-color); }
  dialog td small { display: block; }
  dialog p { margin: 0 0 12px; line-height: 1.5; }
  dialog dl { display: grid; grid-template-columns: auto 1fr; gap: 8px 16px; margin: 0;
           padding-top: 16px; border-top: 1px solid var(--divider-color); }
  dialog dt { color: var(--secondary-text-color); }
  dialog dd { margin: 0; }
  dialog a { color: var(--primary-color); }
  @media (max-width: 600px) {
    dialog { width: 100vw; height: 100dvh; max-height: none; margin: 0; border-radius: 0; }
  }
`;
const DETAILS_REFRESH = 60000;

const table = (headings, rows) => {
  const node = el("table");
  const head = el("tr");
  head.append(...headings.map((heading) => el("th", "", heading)));
  node.append(
    head,
    ...rows.map((cells) => {
      const row = el("tr");
      row.append(
        ...cells.map((cell) => {
          const td = el("td");
          td.append(cell ?? "");
          return td;
        })
      );
      return row;
    })
  );
  return node;
};

const labelled = (label, text) => {
  const node = el("p");
  node.append(el("span", "muted", `${label}: `), text);
  return node;
};

/* Show the scorecard of one match over the page, and keep it up to date. */
const openDetails = (root, getHass, match) => {
  const dialog = el("dialog");
  dialog.setAttribute("aria-label", match.match);
  const bar = el("div", "bar");
  const close = el("button", "", "\u2715");
  close.setAttribute("aria-label", "Close");
  close.addEventListener("click", () => dialog.close());
  bar.append(el("h2", "", match.match), close);
  const now = el("div", "now");
  const body = el("div", "body");
  body.append(el("p", "muted", "Loading the scorecard\u2026"));
  dialog.append(el("style", "", DETAILS_STYLE), bar, now, body);

  const renderer = new HaCricketCard();
  const showNow = () => {
    renderer._hass = getHass();
    now.replaceChildren(...renderer._summary(match));
  };
  showNow();

  let loaded = false;
  const load = async () => {
    match = findMatch(getHass(), match.match_id) || match;
    showNow();
    try {
      const details = await getHass().callWS({
        type: "ha_cricket/match_details",
        match_id: match.match_id,
      });
      const opened = new Map(
        [...body.querySelectorAll("details")].map((node) => [node.dataset.innings, node.open])
      );
      body.replaceChildren(...renderDetails(details, match, opened));
      loaded = true;
    } catch (error) {
      // Keep showing the last scorecard if a refresh fails.
      if (!loaded)
        body.replaceChildren(
          el("p", "muted", `The scorecard isn't available right now. ${error.message || ""}`)
        );
    }
  };
  const timer = setInterval(() => {
    if (["live", "break"].includes(match.status) && !document.hidden) load();
  }, DETAILS_REFRESH);
  dialog.addEventListener("click", (event) => event.target === dialog && dialog.close());
  dialog.addEventListener("close", () => {
    clearInterval(timer);
    dialog.remove();
  });
  root.append(dialog);
  dialog.showModal();
  load();
};

const findMatch = (hass, id) => {
  for (const [entity, { platform }] of Object.entries(hass.entities)) {
    if (platform !== "ha_cricket") continue;
    const found = hass.states[entity]?.attributes.matches?.find((m) => m.match_id === id);
    if (found) return found;
  }
  return undefined;
};

const renderDetails = ({ innings, facts, squads }, match, opened) => {
  const parts = [];
  const latest = innings.at(-1)?.number;
  for (const item of [...innings].reverse()) {
    const node = el("details");
    node.dataset.innings = item.number;
    node.open = opened.get(String(item.number)) ?? item.number === latest;
    const heading = el("summary");
    const count = innings.filter(({ team }) => team === item.team).length;
    const nth = innings.filter(({ team, number }) => team === item.team && number <= item.number).length;
    heading.append(
      el("span", "", count > 1 ? `${item.team}, ${nth === 1 ? "1st" : "2nd"} innings` : item.team),
      el("span", "", item.score)
    );
    node.append(heading);
    if (item.batting.length)
      node.append(
        table(
          ["Batting", "R", "B", "4s", "6s", "SR"],
          item.batting.map((b) => {
            const name = el("span", b.out ? "" : "strong", b.name);
            if (b.captain) name.append(" (c)");
            if (b.on_strike) name.append(" *");
            name.append(el("small", "", b.how_out));
            return [name, el("span", "strong", b.runs), b.balls, b.fours, b.sixes, b.strike_rate];
          })
        )
      );
    const totals = [
      item.extras && `Extras ${item.extras}`,
      item.run_rate && `Run rate ${item.run_rate}`,
    ].filter(Boolean);
    if (totals.length) node.append(el("p", "", totals.join(" \u00b7 ")));
    if (item.yet_to_bat.length && item.batting.length)
      node.append(
        labelled(
          item.current && match.status !== "finished" ? "Yet to bat" : "Did not bat",
          item.yet_to_bat.join(", ")
        )
      );
    if (item.wickets.length)
      node.append(
        labelled(
          "Fall of wickets",
          item.wickets.map((w) => `${w.runs}/${w.wicket} (${w.name}, ${w.overs} ov)`).join(", ")
        )
      );
    if (item.bowling.length)
      node.append(
        table(
          ["Bowling", "O", "M", "R", "W", "Econ"],
          item.bowling.map((b) => [b.name, b.overs, b.maidens, b.runs, el("span", "strong", b.wickets), b.economy])
        )
      );
    parts.push(node);
  }
  if (!innings.length && match.status !== "scheduled")
    parts.push(el("p", "muted", "There is no scorecard for this match yet."));
  parts.push(...squads.map(({ team, players }) => labelled(`${team} squad`, players.join(", "))));
  const list = el("dl");
  for (const { label, value } of facts) list.append(el("dt", "", label), el("dd", "", value));
  if (match.url?.startsWith("https://")) {
    const link = el("a", "", "Open match page");
    link.href = match.url;
    link.target = "_blank";
    link.rel = "noreferrer";
    const value = el("dd");
    value.append(link);
    list.append(el("dt", "", "More"), value);
  }
  if (list.childElementCount) parts.push(list);
  return parts;
};

const PANEL_STYLE = `
  :host { display: block; min-height: 100vh; background: var(--primary-background-color);
          color: var(--primary-text-color); }
  header { display: flex; align-items: center; height: var(--header-height, 56px); padding: 0 12px;
           font-size: 1.25em; border-bottom: 1px solid var(--divider-color);
           background: var(--app-header-background-color, var(--primary-background-color));
           color: var(--app-header-text-color, var(--primary-text-color)); }
  header span { padding: 0 12px; }
  .page { display: flex; align-items: flex-start; gap: 16px; padding: 16px; max-width: 1700px;
         margin: 0 auto; }
  main { flex: 1; min-width: 0; display: grid; gap: 16px; align-items: start;
         grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr)); }
  aside { flex: none; width: 240px; position: sticky; top: 16px; box-sizing: border-box;
         border: 1px solid var(--divider-color); border-radius: var(--ha-card-border-radius, 12px);
         background: var(--card-background-color); overflow: hidden; }
  aside.closed { width: auto; }
  aside .toggle { display: flex; justify-content: space-between; gap: 10px; margin: 0;
         padding: 14px 16px; color: inherit; text-align: left; }
  aside .toggle b { font-weight: 500; }
  aside .count { color: var(--primary-color); }
  aside .options { padding: 0 16px 8px; }
  aside.closed .options { display: none; }
  aside .group { border-top: 1px solid var(--divider-color); padding: 6px 0; }
  aside .head { display: flex; align-items: center; }
  aside .head label { flex: 1; font-weight: 500; }
  aside .head button { width: 40px; margin: 0; padding: 8px; color: var(--secondary-text-color); }
  aside label { display: flex; align-items: center; gap: 10px; min-height: 40px; cursor: pointer; }
  aside label span:last-child { margin-left: auto; color: var(--secondary-text-color);
         font-variant-numeric: tabular-nums; }
  aside .formats { padding-left: 26px; }
  aside input { width: 18px; height: 18px; margin: 0; accent-color: var(--primary-color); }
  :host([narrow]) .page { flex-direction: column; align-items: stretch; }
  :host([narrow]) aside { position: static; width: auto; order: -1; }
  button { display: block; width: 100%; margin-top: 8px; padding: 12px; border: 0; background: none;
           color: var(--primary-color); font: inherit; font-weight: 500; cursor: pointer; }
  button[hidden] { display: none; }
  p { padding: 16px; }
`;
const PANEL_LIMIT = 10;
const FILTERS_KEY = "ha_cricket_filters";
const GROUPS = [
  ["international", "International"],
  ["domestic", "Domestic"],
];
const FORMATS = [
  ["test", "Test"],
  ["50_over", "50 overs"],
  ["t20", "T20"],
  ["t10", "T10"],
  ["other", "Other"],
];
const filterOf = (match) => `${match.international ? "international" : "domestic"}.${match.format}`;

class HaCricketPanel extends HTMLElement {
  constructor() {
    super();
    // Only what is switched off is stored, so new kinds of match show up.
    this._filters = { hidden: [], folded: [], open: true, openNarrow: false };
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._loading) this._loading = this._loadFilters();
    this._render();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    this.toggleAttribute("narrow", narrow);
    if (!this._menu) return;
    this._menu.narrow = narrow;
    this._renderFilters();
  }

  /* Filters are saved to the user's Home Assistant account, so they are the
     same on every device. */
  async _loadFilters() {
    try {
      const { value } = await this._hass.callWS({ type: "frontend/get_user_data", key: FILTERS_KEY });
      if (value && !this._changed) this._filters = { ...this._filters, ...value };
    } catch (error) {
      console.warn("HA Cricket could not load your filters", error);
    }
    this._render();
  }

  _change(changes) {
    this._changed = true;
    this._filters = { ...this._filters, ...changes };
    this._render();
    this._hass
      .callWS({ type: "frontend/set_user_data", key: FILTERS_KEY, value: this._filters })
      .catch((error) => console.warn("HA Cricket could not save your filters", error));
  }

  _render() {
    if (!this._main) this._build();
    this._menu.hass = this._hass;
    const ids = this._entities();
    if (ids.join() !== this._ids?.join()) {
      this._ids = ids;
      this._sections = ids.map((id, index) => this._section(id, ["Live", "Upcoming", "Results"][index]));
      this._main.replaceChildren(
        ...(ids.length ? this._sections.map(({ node }) => node) : [el("p", "", "Waiting for cricket scores\u2026")])
      );
    }
    const hidden = this._filters.hidden.join();
    for (const section of this._sections) {
      const { card, more, id } = section;
      if (section.hidden !== hidden) {
        section.hidden = hidden;
        card.filter = (match) => !this._filters.hidden.includes(filterOf(match));
      }
      card.hass = this._hass;
      const total = this._matches(id).filter((m) => !this._filters.hidden.includes(filterOf(m))).length;
      more.hidden = total <= PANEL_LIMIT;
      more.textContent = more.expanded ? "Show fewer" : `Show all ${total}`;
    }
    this._renderFilters();
  }

  _matches(id) {
    return this._hass.states[id]?.attributes.matches || [];
  }

  _build() {
    const root = this.attachShadow({ mode: "open" });
    const header = el("header");
    this._menu = document.createElement("ha-menu-button");
    this._menu.narrow = this._narrow;
    header.append(this._menu, el("span", "", "Cricket"));
    this._main = el("main");
    this._aside = el("aside");
    this._aside.setAttribute("aria-label", "Filters");
    const page = el("div", "page");
    page.append(this._main, this._aside);
    root.append(el("style", "", PANEL_STYLE), header, page);
  }

  _renderFilters() {
    if (!this._hass || !this._ids) return;
    const counts = {};
    for (const match of this._ids.flatMap((id) => this._matches(id)))
      counts[filterOf(match)] = (counts[filterOf(match)] || 0) + 1;
    const openKey = this._narrow ? "openNarrow" : "open";
    const open = this._filters[openKey];
    // Rebuilding loses keyboard focus, so skip it when nothing changed.
    const drawn = JSON.stringify([counts, this._filters, openKey]);
    if (drawn === this._drawn) return;
    this._drawn = drawn;
    const focused = this.shadowRoot.activeElement?.dataset.key;

    const { hidden, folded } = this._filters;
    this._aside.className = open ? "" : "closed";
    const toggle = el("button", "toggle");
    toggle.dataset.key = "toggle";
    toggle.setAttribute("aria-expanded", open);
    const title = el("b", "", "Filters");
    if (hidden.length) title.append(el("span", "count", ` (${hidden.length} off)`));
    toggle.append(title, el("span", "", open ? "\u25BE" : "\u25C2"));
    toggle.addEventListener("click", () => this._change({ [openKey]: !open }));

    const options = el("div", "options");
    for (const [group, groupLabel] of GROUPS) {
      const formats = FORMATS.filter(([format]) => format !== "other" || counts[`${group}.other`]);
      const keys = formats.map(([format]) => `${group}.${format}`);
      const off = keys.filter((key) => hidden.includes(key)).length;
      const isFolded = folded.includes(group);
      const head = el("div", "head");
      const fold = el("button", "", isFolded ? "\u25B8" : "\u25BE");
      fold.dataset.key = `fold.${group}`;
      fold.setAttribute("aria-label", `${isFolded ? "Show" : "Hide"} ${groupLabel} formats`);
      fold.setAttribute("aria-expanded", !isFolded);
      fold.addEventListener("click", () =>
        this._change({ folded: isFolded ? folded.filter((g) => g !== group) : [...folded, group] })
      );
      const total = keys.reduce((sum, key) => sum + (counts[key] || 0), 0);
      head.append(this._option(group, groupLabel, total, keys, off), fold);
      const node = el("div", "group");
      node.append(head);
      if (!isFolded) {
        const list = el("div", "formats");
        list.append(
          ...formats.map(([format, label], index) =>
            this._option(
              keys[index],
              group === "domestic" && format === "test" ? "Test (multi-day)" : label,
              counts[keys[index]] || 0,
              [keys[index]],
              hidden.includes(keys[index]) ? 1 : 0
            )
          )
        );
        node.append(list);
      }
      options.append(node);
    }
    if (hidden.length) {
      const reset = el("button", "", "Show everything");
      reset.addEventListener("click", () => this._change({ hidden: [] }));
      options.append(reset);
    }
    this._aside.replaceChildren(toggle, options);
    if (focused) this._aside.querySelector(`[data-key="${focused}"]`)?.focus();
  }

  /* A checkbox for one format, or for a whole group. */
  _option(key, label, count, keys, off) {
    const node = el("label");
    const box = el("input");
    box.type = "checkbox";
    box.dataset.key = key;
    box.checked = off < keys.length;
    box.indeterminate = off > 0 && off < keys.length;
    box.addEventListener("change", () => {
      const rest = this._filters.hidden.filter((k) => !keys.includes(k));
      // A partly ticked group becomes fully ticked first.
      this._change({ hidden: off ? rest : [...rest, ...keys] });
    });
    node.append(box, el("span", "", label), el("span", "", String(count)));
    return node;
  }

  /* Entities can be renamed, so find them by what they are. Only the main
     Cricket device has an upcoming matches sensor. */
  _entities() {
    const ours = Object.values(this._hass.entities).filter((e) => e.platform === "ha_cricket");
    const device = ours.find((e) => e.translation_key === "upcoming_matches")?.device_id;
    return ["live_matches", "upcoming_matches", "recent_results"]
      .map((key) => ours.find((e) => e.device_id === device && e.translation_key === key)?.entity_id)
      .filter(Boolean);
  }

  _section(id, title) {
    const node = el("section");
    const card = document.createElement("ha-cricket-card");
    const more = el("button");
    const configure = () =>
      card.setConfig({ entity: id, title, limit: more.expanded ? Infinity : PANEL_LIMIT });
    more.addEventListener("click", () => {
      more.expanded = !more.expanded;
      configure();
      this._render();
    });
    configure();
    node.append(card, more);
    return { node, card, more, id };
  }
}

/* Home Assistant replaces the element registry while it starts. Anything
   registered before that is lost, so wait for its own root element. */
customElements.whenDefined("home-assistant").then(() => {
  if (window.customElements.get("ha-cricket-card")) return;
  window.customElements.define("ha-cricket-card", HaCricketCard);
  window.customElements.define("ha-cricket-panel", HaCricketPanel);
});

window.customCards = window.customCards || [];
if (!window.customCards.some(({ type }) => type === "ha-cricket-card"))
  window.customCards.push({
    type: "ha-cricket-card",
    name: "HA Cricket",
    description: "Live scores, results and fixtures",
    preview: true,
    documentationURL: "https://github.com/ajayaldo/ha-cricket",
  });
