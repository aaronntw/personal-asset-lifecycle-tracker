import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, fmt, number, totals } from "./api";
import "./styles.css";
import { componentList } from "./components";

const pages = [
  "Overview",
  "Assets",
  "Components",
  "Inventory",
  "Activities",
  "Integrations",
  "History",
];
const metrics = ["km", "hours", "days", "cycles", "quantity", "condition"];
const localDateTime = (value) => {
  const d = new Date(value);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
};
const profiles = ["outdoor", "indoor", "manual"];
const field = (name, label, type = "text", extra = {}) => ({
  name,
  label,
  type,
  ...extra,
});

function App() {
  const [data, setData] = useState(null),
    [page, setPage] = useState("Overview"),
    [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [dialog, setDialog] = useState(null),
    [busy, setBusy] = useState(false),
    [signed, setSigned] = useState(false),
    [ready, setReady] = useState(false),
    [online, setOnline] = useState(navigator.onLine),
    [componentFilters, setComponentFilters] = useState({asset: "all", type: "all", status: "active", sort: "upcoming", direction: "asc"});
  async function load() {
    try {
      setData(await api("/state"));
      setSigned(true);
    } catch (e) {
      if (e.status === 401) setSigned(false);
      else setError(e.message);
    } finally {
      setReady(true);
    }
  }
  useEffect(() => {
    load();
    const changed = () => setOnline(navigator.onLine);
    window.addEventListener("online", changed);
    window.addEventListener("offline", changed);
    return () => {
      window.removeEventListener("online", changed);
      window.removeEventListener("offline", changed);
    };
  }, []);
  async function run(fn, message = "Saved") {
    setBusy(true);
    setError("");
    try {
      const result = await fn();
      setDialog(null);
      setNotice(result?.sync_report ? `Imported ${result.imported} activities. ${result.sync_report.unassigned} active activities remain unassigned.` : result?.deleted_id ? "Component permanently deleted" : message);
      await load();
    } catch (e) {
      setError(e.message);
      if (e.status === 401) setSigned(false);
    } finally {
      setBusy(false);
    }
  }
  function form(title, fields, submit, values = {}, submitLabel = "Save") {
    setError("");
    setDialog({ title, fields, submit, values, submitLabel });
  }
  const options = (rows, includeEmpty = false) => [
    ...(includeEmpty ? [{ value: "", label: "Unassigned" }] : []),
    ...rows.map((r) => ({ value: r.id, label: r.name })),
  ];
  const assetName = (id) =>
    data?.assets.find((a) => a.id === id)?.name || "Unassigned";
  const componentName = (id) =>
    data?.components.find((a) => a.id === id)?.name || "Unknown";
  const activeInstall = (id) =>
    data.installations.find((i) => i.component_id === id && !i.ended_at);
  const date = (value) =>
    new Date(value).toLocaleString(undefined, {
      timeZone: data?.settings.timezone || "Asia/Kuala_Lumpur",
    });
  const active = data?.components.filter((c) => !c.retired) || [];
  function addAsset(existing) {
    form(
      existing ? "Edit asset" : "Add an asset",
      [
        field("name", "Name"),
        field("category", "Category", "text", {
          suggestions: [...new Set(data.assets.map((a) => a.category))].sort(),
        }),
        field("in_use_since", "In use since", "datetime-local"),
        field("garmin_enabled", "Use Garmin activity import", "checkbox", {help: "Optional. Leave off for household appliances, IoT devices and assets tracked manually or through Home Assistant."}),
        field("tracked_metrics", "Measurements to display", "choices", {options: [{value:"km",label:"Distance · km"},{value:"hours",label:"Runtime · hours"},{value:"cycles",label:"Usage cycles"},{value:"quantity",label:"Quantity"}], help: "Choose what applies. Leave all unchecked for age-based care only. Hidden measurements keep their recorded history."}),
        field("time_basis", "Garmin usage time", "select", {showWhen: v => v.garmin_enabled, options: [{value:"timer",label:"Timer duration"},{value:"moving",label:"Moving time"},{value:"elapsed",label:"Elapsed time"}]}),
        field("km", "Opening distance · km", "number", { min: 0, showWhen: v => v.tracked_metrics.includes("km") }),
        field("hours", "Opening runtime · hours", "number", { min: 0, showWhen: v => v.tracked_metrics.includes("hours") }),
        field("cycles", "Opening usage cycles", "number", { min: 0, optional: true, showWhen: v => v.tracked_metrics.includes("cycles") }),
        field("quantity", "Opening quantity", "number", { min: 0, optional: true, showWhen: v => v.tracked_metrics.includes("quantity") }),
        field("notes", "Notes", "textarea"),
      ],
      (v) =>
        api(
          "/assets" + (existing ? "/" + existing.id : ""),
          existing ? "PUT" : "POST",
          {
            name: v.name,
            category: v.category || "Equipment",
            time_basis: v.time_basis || "timer",
            garmin_enabled: v.garmin_enabled,
            tracked_metrics: v.tracked_metrics,
            in_use_since: new Date(v.in_use_since).toISOString(),
            offsets: {
              ...(existing?.offsets || {}),
              ...Object.fromEntries(v.tracked_metrics.map(m => [m, number(v[m])])),
            },
            notes: v.notes || "",
          },
        ),
      existing
        ? {
            ...existing,
            km: existing.offsets.km,
            hours: existing.offsets.hours,
            cycles: existing.offsets.cycles,
            quantity: existing.offsets.quantity,
            in_use_since: localDateTime(existing.in_use_since),
          }
        : {garmin_enabled: false, tracked_metrics: ["hours", "cycles"]},
    );
  }
  function addComponent(existing, duplicate = false) {
    const editing = !!existing && !duplicate;
    form(
      duplicate
        ? "Duplicate component"
        : editing
          ? "Edit component"
          : "Add a component",
      [
        field("name", "Name"),
        field("component_type", "Component type (optional)", "text", {
          optional: true,
          suggestions: [...new Set(data.components.map(c => c.component_type).filter(Boolean))].sort(),
        }),
        field("parent_id", "Parent component", "select", {
          options: options(
            active.filter((c) => c.id !== existing?.id),
            true,
          ),
        }),
        field("asset_id", "Asset (optional)", "select", {
          options: options(data.assets, true),
          inheritedDates: Object.fromEntries(
            data.assets.map((a) => [a.id, localDateTime(a.in_use_since)]),
          ),
          help: "Defaults In use since to the selected asset’s date unless you edit it.",
        }),
        field("profiles", "Usage profiles", "profiles"),
        field("km", "Prior component usage · km", "number", { min: 0, showWhen: v => !v.asset_id || data.assets.find(a => a.id === Number(v.asset_id))?.tracked_metrics.includes("km") }),
        field("hours", "Prior component usage · hours", "number", { min: 0, showWhen: v => !v.asset_id || data.assets.find(a => a.id === Number(v.asset_id))?.tracked_metrics.includes("hours") }),
        field("cycles", "Prior component usage · cycles", "number", { min: 0, optional: true, showWhen: v => !v.asset_id || data.assets.find(a => a.id === Number(v.asset_id))?.tracked_metrics.includes("cycles") }),
        field("quantity", "Prior component usage · quantity", "number", { min: 0, optional: true, showWhen: v => !v.asset_id || data.assets.find(a => a.id === Number(v.asset_id))?.tracked_metrics.includes("quantity") }),
        field("in_use_since", "In use since", "datetime-local"),
      ],
      (v) =>
        api(
          "/components" + (editing ? "/" + existing.id : ""),
          editing ? "PUT" : "POST",
          {
            name: v.name,
            component_type: (v.component_type || "").trim(),
            parent_id: v.parent_id ? Number(v.parent_id) : null,
            asset_id: v.asset_id ? Number(v.asset_id) : null,
            profiles: v.profiles || profiles,
            offsets: {
              ...(existing?.offsets || {}),
              ...Object.fromEntries(["km", "hours", "cycles", "quantity"].filter(m => v[m] !== "" && v[m] != null).map(m => [m, number(v[m])])),
            },
            in_use_since:
              editing &&
              v.in_use_since ===
                localDateTime(existing.in_use_since || existing.created_at)
                ? existing.in_use_since || existing.created_at
                : new Date(v.in_use_since).toISOString(),
          },
        ),
      existing
        ? {
            ...existing,
            km: existing.offsets.km,
            hours: existing.offsets.hours,
            cycles: existing.offsets.cycles,
            quantity: existing.offsets.quantity,
            name: duplicate ? existing.name + " (copy)" : existing.name,
            asset_id: activeInstall(existing.id)?.asset_id || "",
            in_use_since: localDateTime(
              existing.in_use_since || existing.created_at,
            ),
          }
        : {},
    );
  }
  function install(c) {
    form(
      "Install or transfer " + c.name,
      [
        field("asset_id", "Asset", "select", { options: options(data.assets) }),
        field("started_at", "In use since", "datetime-local"),
      ],
      (v) =>
        api("/components/" + c.id + "/install", "POST", {
          asset_id: Number(v.asset_id),
          started_at: new Date(v.started_at).toISOString(),
        }),
    );
  }
  function rule(c, existing) {
    form(
      existing ? "Edit maintenance rule" : "Add a maintenance rule",
      [
        field("name", "Rule name"),
        field("component_id", "Component", "select", {
          options: options(active),
        }),
        field("action", "Action", "select", {
          options: ["service", "replace"],
        }),
        field("metric", "Metric", "select", { options: metrics }),
        field("threshold", "Interval or threshold", "number", {
          min: 0.001,
          step: "any",
        }),
        field("warning_percent", "Warn at percentage of interval", "number", {
          min: 0,
          max: 100,
        }),
        field("direction", "Trigger direction", "select", {
          options: [
            { value: "gte", label: "At or above threshold" },
            { value: "lte", label: "At or below (condition only)" },
          ],
        }),
      ],
      (v) =>
        api(
          "/rules" + (existing ? "/" + existing.id : ""),
          existing ? "PUT" : "POST",
          {
            ...v,
            component_id: Number(v.component_id),
            threshold: number(v.threshold),
            warning_percent: number(v.warning_percent),
            enabled: true,
          },
        ),
      existing || { component_id: c?.id || "", warning_percent: 80 },
    );
  }
  function log(c, ruleState, initialAction) {
    const action = initialAction || ruleState?.action || "inspect";
    form(
      action === "replace" ? "Replace " + c.name : "Log care for " + c.name,
      [
        field("action", "Action", "select", {
          options: ruleState ? [action] : c.retired ? [{value: "delete", label: "Delete permanently"}] : [
            {value: "inspect", label: "Inspection"}, {value: "replace", label: "Replacement"},
            {value: "remove", label: "Remove from asset (keep history)"}, {value: "delete", label: "Delete permanently"}],
        }),
        field("inventory_id", "Consume spare stock", "select", {
          showWhen: v => !["remove", "delete"].includes(v.action),
          options: options(data.inventory, true),
        }),
        field("quantity", "Quantity used", "number", {
          showWhen: v => !["remove", "delete"].includes(v.action),
          min: 0.001,
          step: "any",
        }),
        field("replacement_name", "Replacement component name (optional)", "text", {showWhen: v => v.action === "replace"}),
        field("confirm_name", "Confirm permanent deletion: type " + c.name, "text", {
          showWhen: v => v.action === "delete",
          help: "Permanently deletes this component, its installations, care rules, maintenance history and notifications. Asset usage and stock records are kept. Remove from asset instead to keep component history.",
        }),
        field("cost", "Service cost · MYR", "number", { min: 0, step: "any", showWhen: v => !["remove", "delete"].includes(v.action) }),
        field("note", "Notes", "textarea"),
      ],
      (v) =>
        api("/components/" + c.id + "/maintenance", "POST", {
          action: v.action,
          confirm_name: v.action === "delete" ? v.confirm_name : null,
          rule_id: ruleState?.id || null,
          inventory_id: !["remove", "delete"].includes(v.action) && v.inventory_id ? Number(v.inventory_id) : null,
          quantity: number(v.quantity),
          replacement_name: v.replacement_name || null,
          cost: ["remove", "delete"].includes(v.action) ? 0 : number(v.cost),
          note: v.note || "",
        }),
      { action, quantity: 1 },
    );
  }
  function addReading() {
    form(
      "Record a measurement",
      [
        field("asset_id", "Asset", "select", { options: options(data.assets) }),
        field("source", "Source identifier"),
        field("metric", "Metric", "select", {
          options: metrics.filter((m) => m !== "days"),
        }),
        field("mode", "Reading type", "select", {
          options: ["counter", "delta", "gauge"],
        }),
        field("value", "Value", "number", { min: 0, step: "any" }),
        field("profile", "Usage profile", "select", { options: profiles }),
        field("occurred_at", "Measured at", "datetime-local"),
      ],
      (v) =>
        api("/readings", "POST", {
          ...v,
          asset_id: Number(v.asset_id),
          value: number(v.value),
          external_id: crypto.randomUUID(),
          occurred_at: new Date(v.occurred_at).toISOString(),
        }),
      { source: "manual", profile: "manual" },
    );
  }
  async function exportData() {
    try {
      const backup = await api("/export");
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(backup, null, 2)], {
          type: "application/json",
        }),
      );
      const link = document.createElement("a");
      link.href = url;
      link.download =
        "lifecycle-backup-" + new Date().toISOString().slice(0, 10) + ".json";
      link.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e.message);
    }
  }
  if (!ready)
    return (
      <main className="login">
        <p>Loading your workspace…</p>
      </main>
    );
  if (!signed)
    return (
      <main className="login">
        <div className="brand">
          <img src="/icon.svg" alt="" /> Lifecycle
        </div>
        <h1>
          Care for what
          <br />
          keeps you moving.
        </h1>
        <p>Sign in to your Personal Asset Lifecycle Tracker.</p>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            run(async () => {
              await api("/auth/login", "POST", Object.fromEntries(f));
            }, "Signed in");
          }}
        >
          <label>
            Username
            <input name="username" autoComplete="username" required />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              required
            />
          </label>
          <button disabled={busy}>Sign in</button>
        </form>
        <small>Your equipment. Your data. Self hosted.</small>
      </main>
    );
  const counts = totals(data.statuses);
  return (
    <div className="shell">
      <aside>
        <div className="brand">
          <img src="/icon.svg" alt="" /> Lifecycle
        </div>
        <p className="eyebrow">ASSET WORKSPACE</p>
        <nav>
          {pages.map((p, i) => (
            <button
              key={p}
              className={page === p ? "selected" : ""}
              onClick={() => {
                setPage(p);
                setError("");
              }}
            >
              <span aria-hidden="true">
                {["◈", "▣", "⚙", "▤", "◎", "⌘", "◷"][i]}
              </span>
              {p}
            </button>
          ))}
        </nav>
        <div className="sidebar-footer">
          <span>Personal Asset Lifecycle Tracker</span>
          <small>v0.3.1 · {data.settings.timezone}</small>
          <button
            className="ghost"
            onClick={() =>
              run(async () => {
                await api("/auth/logout", "POST");
                setSigned(false);
                setData(null);
              }, "Signed out")
            }
          >
            Sign out
          </button>
        </div>
      </aside>
      <div className="workspace">
        <header>
          <span>YOUR EQUIPMENT, WELL CARED FOR</span>
          <button className="ghost" disabled={busy} onClick={load}>
            Refresh
          </button>
        </header>
        <main>
          <div className="page-title">
            <div>
              <p className="eyebrow">LIFECYCLE / {page.toUpperCase()}</p>
              <h1>{page === "Overview" ? "Keep good things going." : page}</h1>
              <p>
                {
                  {
                    Overview:
                      "A clear view of what needs care across your home, equipment and devices.",
                    Assets:
                      "Care for vehicles, appliances, household items and connected devices.",
                    Components:
                      "Track each physical part, through every install, service and replacement.",
                    Inventory:
                      "Keep the right spares on hand. Record purchases and usage.",
                    Activities:
                      "Your Garmin activities, assigned to your own bikes and shoes.",
                    Integrations:
                      "Connect usage sources and your Home Assistant notification gateway.",
                    History: "A lasting record of the care you put in.",
                  }[page]
                }
              </p>
            </div>
            <button
              onClick={() =>
                page === "Assets"
                  ? addAsset()
                  : page === "Components"
                    ? addComponent()
                    : page === "Inventory"
                      ? form(
                          "Add spare stock",
                          [
                            field("name", "Item name"),
                            field("sku", "SKU / specification"),
                            field("minimum", "Low stock threshold", "number", {
                              min: 0,
                            }),
                            field("unit", "Unit"),
                          ],
                          (v) =>
                            api("/inventory", "POST", {
                              ...v,
                              minimum: number(v.minimum),
                            }),
                          { minimum: 1, unit: "pcs" },
                        )
                      : addReading()
              }
              disabled={busy}
            >
              {page === "Assets"
                ? "+ Add asset"
                : page === "Components"
                  ? "+ Add component"
                  : page === "Inventory"
                    ? "+ Add stock item"
                    : "+ Record measurement"}
            </button>
          </div>
          {!online && (
            <p className="error" role="status">
              You’re offline. Reconnect before saving changes.
            </p>
          )}
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          {notice && (
            <p className="notice" role="status">
              {notice}
              <button
                aria-label="Dismiss message"
                onClick={() => setNotice("")}
              >
                ×
              </button>
            </p>
          )}
          {page === "Overview" && (
            <>
              <section className="stats">
                <Stat
                  label="Assets in your care"
                  value={data.assets.length}
                  sub={`${active.length} active components`}
                />
                <Stat
                  label="Due soon"
                  value={counts.soon}
                  sub="Plan your next service"
                />
                <Stat
                  label="Overdue"
                  value={counts.overdue}
                  sub="Ready for your attention"
                  accent
                />
                <Stat
                  label="Low stock"
                  value={
                    data.inventory.filter((i) => i.quantity <= i.minimum).length
                  }
                  sub="Spare items to replenish"
                />
              </section>
              <section className="panel">
                <div className="section-title">
                  <div>
                    <p className="eyebrow">UP NEXT</p>
                    <h2>Your care queue</h2>
                  </div>
                  <button
                    className="ghost"
                    onClick={() =>
                      run(
                        () => api("/notifications/evaluate", "POST"),
                        "Notifications queued",
                      )
                    }
                  >
                    Queue notifications
                  </button>
                </div>
                <RuleList
                  statuses={data.statuses.filter((s) =>
                    ["overdue", "due soon", "unknown"].includes(s.state),
                  )}
                  onLog={(r) =>
                    log(
                      data.components.find((c) => c.id === r.component_id),
                      r,
                    )
                  }
                  empty="Nothing needs attention right now. Add components and rules to start tracking."
                />
              </section>
              <h2>Your assets</h2>
              <AssetCards
                assets={data.assets}
                onSelect={() => setPage("Assets")}
              />
            </>
          )}
          {page === "Assets" && (
            <>
              <AssetCards assets={data.assets} onSelect={addAsset} />
              {data.assets.map((a) => (
                <section className="panel" key={a.id}>
                  <div className="section-title">
                    <h2>{a.name}</h2>
                    <button className="ghost" onClick={() => addAsset(a)}>
                      Edit details
                    </button>
                  </div>
                  <p>{a.notes || "No notes yet."}</p>
                  <p className="muted">In use since {date(a.in_use_since)}</p>
                  {a.garmin_enabled && <>
                  <small>Garmin: {a.garmin.activities} activities · {fmt(a.garmin.km)} km · {fmt(a.garmin.hours)} hours ({a.time_basis} time). Opening usage is added separately.</small>
                  {!!a.garmin.fallback_durations && <small>{a.garmin.fallback_durations} activities lack the selected duration. Resync their dates to retrieve available timer/moving/elapsed data.</small>}
                  <button className="ghost" disabled={busy} onClick={() => run(() => api(`/assets/${a.id}/garmin/sync`, "POST"))}>Resync Garmin history from In use since</button>
                  </>}
                  {!a.garmin_enabled && <small>Record usage manually or send measurements from Home Assistant. Age-based care uses In use since.</small>}
                  <p className="muted">Installed components</p>
                  <div className="chips">
                    {active
                      .filter((c) => activeInstall(c.id)?.asset_id === a.id)
                      .map((c) => (
                        <span key={c.id}>{c.name}</span>
                      ))}
                  </div>
                </section>
              ))}
            </>
          )}
          {page === "Components" && (
            <>
              <div className="component-filters" aria-label="Component filters">
                {[
                  ["asset", "Assigned asset", [{value: "all", label: "All assets"}, {value: "unassigned", label: "Unassigned"}, ...options(data.assets)]],
                  ["type", "Component type", [{value: "all", label: "All types"}, {value: "", label: "No type"}, ...[...new Set(data.components.map(c => c.component_type).filter(Boolean))].sort().map(t => ({value:t, label:t}))]],
                  ["status", "Status", [{value:"active",label:"Active"},{value:"all",label:"All components"},{value:"retired",label:"Retired"}]],
                  ["sort", "Sort by", [{value:"upcoming",label:"Next upcoming"},{value:"name",label:"Name"}]],
                  ["direction", "Order", [{value:"asc",label:"Ascending"},{value:"desc",label:"Descending"}]],
                ].map(([key, label, choices]) => <label key={key}>{label}<select value={componentFilters[key]} onChange={e => setComponentFilters({...componentFilters, [key]:e.target.value})}>{choices.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select></label>)}
                <button className="ghost" onClick={() => setComponentFilters({asset:"all",type:"all",status:"active",sort:"upcoming",direction:"asc"})}>Reset</button>
              </div>
              <small className="component-count">{componentList(data, componentFilters).length} of {data.components.length} components · Next upcoming uses care-rule progress; ascending shows the most urgent first. No known due rule stays last.</small>
              {!componentList(data, componentFilters).length && <Empty text="No components match these filters." />}
              {componentList(data, componentFilters).map((c) => (
                <section
                  className={"panel component-card " + (c.retired ? "retired" : "")}
                  key={c.id}
                >
                  <div className="section-title">
                    <div>
                      <p className="eyebrow">
                        {c.retired
                          ? "RETIRED"
                          : assetName(activeInstall(c.id)?.asset_id)}
                        {c.parent_id ? " / " + componentName(c.parent_id) : ""}
                      </p>
                      <h2>{c.name}</h2>
                    </div>
                    <span className="badge">{c.component_type || "No type"} · {c.profiles.join(" + ")}</span>
                  </div>
                  <div className="component-metrics">
                    {[...new Set([...(data.assets.find(a => a.id === activeInstall(c.id)?.asset_id)?.tracked_metrics || ["hours", "cycles"]), "days"])].map((m) => (
                      <span key={m}>
                        <b>{fmt(c.metrics[m])}</b> {m}
                      </span>
                    ))}
                  </div>
                  {!c.retired && (
                    <div className="actions">
                      <button
                        className="secondary"
                        onClick={() => addComponent(c)}
                      >
                        Edit component
                      </button>
                      <button
                        className="secondary"
                        onClick={() => addComponent(c, true)}
                      >
                        Duplicate
                      </button>
                      <button className="secondary" onClick={() => install(c)}>
                        Install / transfer
                      </button>
                      <button className="secondary" onClick={() => rule(c)}>
                        Add rule
                      </button>
                      <button className="ghost" onClick={() => log(c)}>
                        Log inspection / replacement / removal
                      </button>
                    </div>
                  )}
                  {c.retired && <button className="ghost" onClick={() => log(c, null, "delete")}>Delete permanently</button>}
                  <details className="component-rules">
                    <summary>{data.statuses.filter(r => r.component_id === c.id).length} care rules{(() => {const states = data.statuses.filter(r => r.component_id === c.id); return states.some(r => r.state === "overdue") ? " · Overdue" : states.some(r => r.state === "due soon") ? " · Due soon" : "";})()}</summary>
                  <RuleList
                    statuses={data.statuses.filter(
                      (r) => r.component_id === c.id,
                    )}
                    onLog={(r) => log(c, r)}
                    onEdit={(r) =>
                      rule(
                        c,
                        data.rules.find((x) => x.id === r.id),
                      )
                    }
                    empty="No care rules configured."
                  />
                  </details>
                </section>
              ))}
            </>
          )}
          {page === "Inventory" && (
            <section className="panel">
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Item</th>
                      <th>On hand</th>
                      <th>Minimum</th>
                      <th>Stock status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.inventory.map((i) => (
                      <tr key={i.id}>
                        <td>
                          <b>{i.name}</b>
                          <small>{i.sku}</small>
                        </td>
                        <td>
                          {fmt(i.quantity)} {i.unit}
                        </td>
                        <td>{fmt(i.minimum)}</td>
                        <td>
                          <span
                            className={
                              "badge " +
                              (i.quantity <= i.minimum ? "due-soon" : "healthy")
                            }
                          >
                            {i.quantity <= i.minimum ? "Replenish" : "In stock"}
                          </span>
                        </td>
                        <td>
                          <button
                            className="secondary"
                            onClick={() =>
                              form(
                                "Adjust " + i.name,
                                [
                                  field(
                                    "delta",
                                    "Quantity change (+ purchase / − use)",
                                    "number",
                                    { step: "any" },
                                  ),
                                  field(
                                    "cost",
                                    "Purchase cost · MYR",
                                    "number",
                                    { min: 0, step: "any" },
                                  ),
                                  field(
                                    "note",
                                    "Reason or purchase details",
                                    "textarea",
                                  ),
                                ],
                                (v) =>
                                  api(
                                    "/inventory/" + i.id + "/adjust",
                                    "POST",
                                    {
                                      delta: number(v.delta),
                                      cost: number(v.cost),
                                      note: v.note || "",
                                    },
                                  ),
                              )
                            }
                          >
                            Adjust stock
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {!data.inventory.length && (
                <Empty text="Add spare parts and consumables, then record a purchase to add stock." />
              )}
            </section>
          )}
          {page === "Activities" && (
            <>
              <section className="panel">
                <b>Import coverage</b>
                <p>{data.garmin_import.active} active · {data.garmin_import.unassigned} unassigned · {data.garmin_import.missing} missing upstream · {data.garmin_import.ignored} ignored</p>
                <div className="chips">{data.garmin_import.by_type.map(g => <span key={g.activity_type + g.profile}>{g.activity_type} / {g.profile}: {g.count} ({g.unassigned} unassigned)</span>)}</div>
                <small>Configure each activity type separately in Integrations. Mapping changes recalculate existing activities and component usage.</small>
              </section>
              <div className="toolbar">
                <button
                  className="secondary"
                  onClick={() =>
                    form(
                      "Import official Garmin activity JSON",
                      [
                        field(
                          "rows",
                          "Activity array from the official Personal API",
                          "textarea",
                        ),
                      ],
                      (v) => api("/garmin/import", "POST", JSON.parse(v.rows)),
                    )
                  }
                >
                  Import activity JSON
                </button>
                <button
                  className="secondary"
                  onClick={() =>
                    form(
                      "Sync Garmin activities",
                      [
                        field("start", "From", "date"),
                        field("end", "Through", "date"),
                      ],
                      (v) =>
                        api(
                          "/garmin/sync?start_date=" +
                            v.start +
                            "&end_date=" +
                            v.end,
                          "POST",
                        ),
                    )
                  }
                >
                  Sync date range
                </button>
              </div>
              <p className="muted">
                Showing the latest 1,000 activities. Use Export backup for all
                records. Local assignments survive reimports; ignore an activity
                to remove its usage.
              </p>
              <section className="panel table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Activity</th>
                      <th>Usage</th>
                      <th>Assigned gear</th>
                      <th>Profile</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.activities.map((a) => (
                      <tr key={a.id}>
                        <td>
                          <b>{a.name}</b>
                          <small>
                            {date(a.occurred_at)} · {a.activity_type}
                          </small>
                        </td>
                        <td>
                          {fmt(a.distance)} km
                          <small>{fmt(a.hours)} hours</small>
                        </td>
                        <td>
                          {assetName(a.asset_id)}
                          {a.ignored
                            ? " · Ignored"
                            : a.missing
                              ? " · Missing upstream"
                              : ""}
                        </td>
                        <td>{a.profile}</td>
                        <td>
                          <button
                            className="secondary"
                            onClick={() =>
                              form(
                                "Assign " + a.name,
                                [
                                  field("asset_id", "Gear", "select", {
                                    options: options(data.assets, true),
                                  }),
                                  field("profile", "Profile", "select", {
                                    options: profiles,
                                  }),
                                  field(
                                    "ignored",
                                    "Exclude from usage",
                                    "checkbox",
                                  ),
                                ],
                                (v) =>
                                  api("/activities/" + a.id, "PUT", {
                                    asset_id: v.asset_id
                                      ? Number(v.asset_id)
                                      : null,
                                    profile: v.profile,
                                    ignored: !!v.ignored,
                                  }),
                                a,
                              )
                            }
                          >
                            Assign / correct
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {!data.activities.length && (
                  <Empty text="No activities imported. Set a default gear mapping, then import a date range." />
                )}
              </section>
            </>
          )}
          {page === "Integrations" && (
            <>
              <section className="integration-grid">
                <article className="panel">
                  <p className="eyebrow">ACTIVITY IMPORT</p>
                  <h2>Garmin Connect</h2>
                  <span className="badge">
                    {data.settings.garmin.authenticated
                      ? "Authentication verified"
                      : data.settings.garmin_configured
                        ? "Key configured · authenticate to verify"
                        : "Key not configured"}
                  </span>
                  <p>
                    Official Personal API only. Activities provide distance and
                    runtime; gear assignments live here.
                  </p>
                  <div className="actions">
                    <button
                      disabled={busy}
                      onClick={() =>
                        form(
                          "Save and authenticate Garmin key",
                          [field("api_key", "Personal API key", "password")],
                          (v) =>
                            api("/garmin/credentials", "POST", {
                              api_key: v.api_key,
                            }),
                          {},
                          "Save and authenticate",
                        )
                      }
                    >
                      Add / replace key
                    </button>
                    {data.settings.garmin_configured && (
                      <button
                        className="secondary"
                        disabled={busy}
                        onClick={() =>
                          run(
                            () => api("/garmin/credentials", "POST", {}),
                            "Garmin authentication verified",
                          )
                        }
                      >
                        Authenticate saved key
                      </button>
                    )}
                    {data.settings.garmin.source === "web" && (
                      <button
                        className="ghost"
                        disabled={busy}
                        onClick={() =>
                          form("Remove saved Garmin key", [], () =>
                            api("/garmin/credentials", "DELETE"),
                          )
                        }
                      >
                        Remove saved key
                      </button>
                    )}
                  </div>
                  {data.settings.garmin.verified_at && (
                    <small>
                      Last authenticated:{" "}
                      {date(data.settings.garmin.verified_at)}
                    </small>
                  )}
                  {data.settings.garmin.error && (
                    <p role="alert" className="error">
                      {data.settings.garmin.error}
                    </p>
                  )}
                  <p className="muted">
                    {data.settings.garmin.source === "web"
                      ? "Using the encrypted key saved here."
                      : "Container deployments must pass GARMIN_API_KEY to the running container, or save a key here."}
                  </p>
                  <a
                    href="https://developer.garmin.com/gc-developer-program/personal/personal-api/"
                    target="_blank"
                    rel="noreferrer"
                  >
                    Official Garmin documentation
                  </a>
                  {data.job_state.map((j) => (
                    <p key={j.name}>
                      Last success:{" "}
                      {j.last_success ? date(j.last_success) : "Never"}
                      <small>{j.last_error}</small>
                    </p>
                  ))}
                </article>
                <article className="panel">
                  <p className="eyebrow">SENSORS & NOTIFICATIONS</p>
                  <h2>Home Assistant</h2>
                  <span className="badge">
                    {data.settings.ha_notifications_configured
                      ? "Webhook configured"
                      : "Webhook not configured"}
                  </span>
                  <p>
                    Send odometer readings to <code>/api/metrics/ingest</code>{" "}
                    with your dedicated Bearer token. Use km, hours, cycles,
                    quantity or condition.
                  </p>
                  <p>
                    Telegram and email are delivered by your HA automation.
                    “Accepted” means HA accepted the webhook.
                  </p>
                </article>
              </section>
              <section className="panel">
                <div className="section-title">
                  <h2>Default gear mapping</h2>
                  <button
                    onClick={() =>
                      form(
                        "Map an activity type",
                        [
                          field(
                            "activity_type",
                            "Official activity type key (e.g. road_cycling)",
                          ),
                          field("profile", "Profile", "select", {
                            options: profiles,
                          }),
                          field("asset_id", "Default gear", "select", {
                            options: options(data.assets),
                          }),
                        ],
                        (v) =>
                          api("/mappings", "POST", {
                            ...v,
                            asset_id: Number(v.asset_id),
                          }),
                      )
                    }
                  >
                    Add / update mapping
                  </button>
                </div>
                <p>
                  Mappings apply on import to activities without a manual
                  assignment. Changes also update existing activities without a manual assignment.
                </p>
                {data.mappings.map((m) => (
                  <p key={m.id}>
                    <b>{m.activity_type}</b> · {m.profile} ·{" "}
                    {assetName(m.asset_id)}
                  </p>
                ))}
              </section>
              <section className="panel">
                <h2>Notification outbox</h2>
                {data.notifications
                  .slice()
                  .reverse()
                  .slice(0, 50)
                  .map((n) => (
                    <div className="outbox" key={n.id}>
                      <span>
                        {n.payload.name || n.payload.item || n.payload.event}
                        <small>
                          {n.last_error || `${n.attempts} delivery attempts`}
                        </small>
                      </span>
                      <span className="badge">{n.status}</span>
                      {n.status === "failed" && (
                        <button
                          className="secondary"
                          onClick={() =>
                            run(() =>
                              api("/notifications/" + n.id + "/retry", "POST"),
                            )
                          }
                        >
                          Retry
                        </button>
                      )}
                    </div>
                  ))}
                {!data.notifications.length && (
                  <p className="muted">
                    No notifications queued yet. Rules are checked every five
                    minutes.
                  </p>
                )}
              </section>
            </>
          )}
          {page === "History" && (
            <>
              <div className="toolbar">
                <button className="secondary" onClick={exportData}>
                  Export full backup
                </button>
              </div>
              <section className="panel">
                <h2>Maintenance log</h2>
                {data.maintenance
                  .slice()
                  .reverse()
                  .map((m) => (
                    <div className="history" key={m.id}>
                      <span className="badge">{m.action}</span>
                      <div>
                        <b>{componentName(m.component_id)}</b>
                        <p>{m.note || "No notes"}</p>
                        <small>
                          {date(m.created_at)} · MYR {fmt(m.cost)}
                        </small>
                      </div>
                    </div>
                  ))}
                {!data.maintenance.length && (
                  <Empty text="Your service and replacement records will appear here." />
                )}
              </section>
              <section className="panel">
                <h2>Stock movement & purchases</h2>
                {data.stock_moves
                  .slice()
                  .reverse()
                  .map((m) => (
                    <p key={m.id}>
                      <b>
                        {
                          data.inventory.find((i) => i.id === m.inventory_id)
                            ?.name
                        }
                      </b>{" "}
                      · {m.delta > 0 ? "+" : ""}
                      {fmt(m.delta)} · MYR {fmt(m.cost)}
                      <small>
                        {date(m.created_at)} · {m.note}
                      </small>
                    </p>
                  ))}
              </section>
              <section className="panel">
                <h2>Recent measurements</h2>
                {data.readings.map((r) => (
                  <p key={r.id}>
                    <b>{assetName(r.asset_id)}</b> · {fmt(r.value)} {r.metric} ·{" "}
                    {r.mode}
                    <small>
                      {r.source} · {date(r.occurred_at)}
                    </small>
                  </p>
                ))}
              </section>
            </>
          )}
        </main>
        <footer>
          Built for a longer useful life.{" "}
          <span>
            {online ? "Online" : "Offline"} · MYR · {data.settings.timezone}
          </span>
        </footer>
      </div>
      {dialog && (
        <FormDialog
          {...dialog}
          busy={busy}
          error={error}
          onClose={() => setDialog(null)}
          onSubmit={(v) => run(() => dialog.submit(v))}
        />
      )}
    </div>
  );
}

function Stat({ label, value, sub, accent }) {
  return (
    <article className={"stat " + (accent ? "accent" : "")}>
      <p>{label}</p>
      <strong>{value}</strong>
      <small>{sub}</small>
    </article>
  );
}
function Empty({ text }) {
  return (
    <div className="empty">
      <span aria-hidden="true">◇</span>
      <p>{text}</p>
    </div>
  );
}
function AssetCards({ assets, onSelect }) {
  return (
    <section className="asset-grid">
      {assets.map((a) => (
        <button className="asset-card" key={a.id} onClick={() => onSelect(a)}>
          <p className="eyebrow">{a.category}</p>
          <h2>{a.name}</h2>
          {a.tracked_metrics.length ? <>
            <strong>{fmt(a.metrics[a.tracked_metrics[0]])} <small>{a.tracked_metrics[0]}</small></strong>
            <p>{a.tracked_metrics.slice(1).map(m => `${fmt(a.metrics[m])} ${m}`).join(" · ") || "Usage tracked"}</p>
          </> : <><strong>{fmt(Math.max(0, (Date.now() - new Date(a.in_use_since).getTime()) / 86400000))} <small>days</small></strong><p>In use · age-based care</p></>}
          <span>View asset</span>
        </button>
      ))}
      {!assets.length && (
        <Empty text="Add your first bike, vehicle, pair of shoes or household appliance." />
      )}
    </section>
  );
}
function RuleList({ statuses, onLog, onEdit, empty }) {
  return (
    <div>
      {statuses.map((r) => (
        <div className="rule" key={r.id}>
          <div>
            <b>{r.name}</b>
            <small>
              {r.component} · {r.action}
            </small>
          </div>
          <div className="rule-progress">
            <span>
              {fmt(r.value)} / {fmt(r.threshold)} {r.metric}
            </span>
            <progress
              max="100"
              value={Math.min(100, r.progress)}
              aria-label={r.name + " interval usage"}
            />
          </div>
          <span className={"badge " + r.state.replace(" ", "-")}>
            {r.state}
          </span>
          {r.state !== "inactive" && (
            <button className="secondary" onClick={() => onLog(r)}>
              Log {r.action}
            </button>
          )}
          {onEdit && r.state !== "inactive" && (
            <button className="ghost" onClick={() => onEdit(r)}>
              Edit
            </button>
          )}
        </div>
      ))}
      {!statuses.length && <Empty text={empty} />}
    </div>
  );
}
function FormDialog({
  title,
  fields,
  values,
  onClose,
  onSubmit,
  busy,
  error,
  submitLabel = "Save",
}) {
  const [dateEdited, setDateEdited] = useState(false);
  const [value, setValue] = useState(() =>
    Object.fromEntries(
      fields.map((f) => [
        f.name,
        values[f.name] ??
          (f.type === "choices" ? [] : f.type === "profiles"
            ? profiles
            : f.type === "checkbox"
              ? false
              : f.type === "datetime-local"
                ? new Date(Date.now() - new Date().getTimezoneOffset() * 60000)
                    .toISOString()
                    .slice(0, 16)
                : f.type === "select"
                  ? (f.options?.[0]?.value ?? f.options?.[0] ?? "")
                  : ""),
      ]),
    ),
  );
  useEffect(() => {
    const handle = (e) => {
      if (e.key === "Escape" && !busy) onClose();
    };
    window.addEventListener("keydown", handle);
    const before = document.activeElement;
    document
      .querySelector(".modal input,.modal select,.modal textarea,.modal button")
      ?.focus();
    return () => {
      window.removeEventListener("keydown", handle);
      before?.focus();
    };
  }, []);
  return (
    <div
      className="overlay"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget && !busy) onClose();
      }}
    >
      <section
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="dialog-title"
        onKeyDown={(e) => {
          if (e.key === "Tab") {
            const items = [
              ...e.currentTarget.querySelectorAll(
                "input,select,textarea,button",
              ),
            ].filter((el) => !el.disabled);
            if (e.shiftKey && document.activeElement === items[0]) {
              e.preventDefault();
              items.at(-1)?.focus();
            } else if (!e.shiftKey && document.activeElement === items.at(-1)) {
              e.preventDefault();
              items[0]?.focus();
            }
          }
        }}
      >
        <div className="section-title">
          <h2 id="dialog-title">{title}</h2>
          <button
            className="ghost"
            aria-label="Close dialog"
            disabled={busy}
            onClick={onClose}
          >
            ×
          </button>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const submitted = new FormData(e.currentTarget);
            // Native date pickers and password managers may update controls
            // without a React change event. Read their current submitted values.
            const dates = Object.fromEntries(
              fields
                .filter(
                  (f) => ["datetime-local", "date", "password"].includes(f.type),
                )
                .map((f) => [f.name, submitted.get(f.name)]),
            );
            onSubmit({ ...value, ...dates });
          }}
        >
          {fields.filter(f => !f.showWhen || f.showWhen(value)).map((f) => (
            <label key={f.name}>
              {f.label}
              {f.type === "choices" ? <div className="chips">{f.options.map(o => <label key={o.value}><input type="checkbox" checked={value[f.name].includes(o.value)} onChange={e => setValue({...value, [f.name]:e.target.checked ? [...value[f.name], o.value] : value[f.name].filter(m => m !== o.value)})}/>{o.label}</label>)}</div> : f.type === "profiles" ? (
                <div className="chips">
                  {profiles.map((p) => (
                    <label key={p}>
                      <input
                        type="checkbox"
                        checked={value[f.name].includes(p)}
                        onChange={(e) =>
                          setValue({
                            ...value,
                            [f.name]: e.target.checked
                              ? [...value[f.name], p]
                              : value[f.name].filter((x) => x !== p),
                          })
                        }
                      />
                      {p}
                    </label>
                  ))}
                </div>
              ) : f.type === "select" ? (
                <select
                  name={f.name}
                  required={!f.options.some((o) => o.value === "")}
                  value={value[f.name]}
                  onChange={(e) =>
                    setValue({
                      ...value,
                      [f.name]: e.target.value,
                      ...(f.inheritedDates &&
                      !dateEdited &&
                      f.inheritedDates[e.target.value]
                        ? { in_use_since: f.inheritedDates[e.target.value] }
                        : {}),
                    })
                  }
                >
                  {f.options.map((o) => (
                    <option key={o.value ?? o} value={o.value ?? o}>
                      {o.label ?? o}
                    </option>
                  ))}
                </select>
              ) : f.type === "textarea" ? (
                <textarea
                  name={f.name}
                  value={value[f.name]}
                  rows={5}
                  onChange={(e) =>
                    setValue({
                      ...value,
                      [f.name]: e.target.value,
                      ...(f.inheritedDates &&
                      !dateEdited &&
                      f.inheritedDates[e.target.value]
                        ? { in_use_since: f.inheritedDates[e.target.value] }
                        : {}),
                    })
                  }
                />
              ) : (
                <input
                  name={f.name}
                  type={f.type}
                  onInput={
                    f.type === "datetime-local"
                      ? (e) => {
                          if (f.name === "in_use_since") setDateEdited(true);
                          const inputValue = e.currentTarget.value;
                          setValue((previous) => ({
                            ...previous,
                            [f.name]: inputValue,
                          }));
                        }
                      : undefined
                  }
                  autoComplete={
                    f.type === "password" ? "new-password" : undefined
                  }
                  list={f.suggestions ? "suggestions-" + f.name : undefined}
                  value={f.type === "checkbox" ? undefined : value[f.name]}
                  checked={f.type === "checkbox" ? value[f.name] : undefined}
                  min={f.min}
                  max={f.max}
                  step={f.step || "any"}
                  required={
                    ![
                      "replacement_name",
                      "notes",
                      "note",
                      "sku",
                      "km",
                      "hours",
                      "cost",
                    ].includes(f.name) &&
                    f.type !== "checkbox" &&
                    !f.optional
                  }
                  onChange={(e) => {
                    if (f.name === "in_use_since") setDateEdited(true);
                    setValue({
                      ...value,
                      [f.name]:
                        f.type === "checkbox"
                          ? e.target.checked
                          : e.target.value,
                    });
                  }}
                />
              )}
              {f.suggestions && (
                <datalist id={"suggestions-" + f.name}>
                  {f.suggestions.map((s) => (
                    <option key={s} value={s} />
                  ))}
                </datalist>
              )}
              {f.help && <small>{f.help}</small>}
            </label>
          ))}
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <div className="actions">
            <button disabled={busy}>{busy ? "Saving…" : value.action === "delete" ? "Delete permanently" : value.action === "remove" ? "Remove from asset" : submitLabel}</button>
            <button
              type="button"
              className="ghost"
              disabled={busy}
              onClick={onClose}
            >
              Cancel
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
createRoot(document.getElementById("root")).render(<App />);
if ("serviceWorker" in navigator)
  window.addEventListener("load", () =>
    navigator.serviceWorker.register("/sw.js").catch(() => {}),
  );
