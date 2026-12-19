import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, fmt, number, totals } from "./api";
import "./styles.css";
import { componentList, assignedComponents } from "./components";
import { assetTemplates } from "./templates";
import { assetList } from "./filters";
import CollectionView from "./CollectionView";
import ComponentHistory, {careLabel} from "./ComponentHistory";
import {Icon, ThemeToggle} from "./UI";
import {initialTheme, applyTheme, saveTheme} from "./theme";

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
  const [theme,setTheme] = useState(initialTheme);
  useEffect(() => applyTheme(theme),[theme]);
  const toggleTheme = () => {const next=theme === "dark" ? "light" : "dark";setTheme(next);saveTheme(next);};
  const [data, setData] = useState(null),
    [page, setPage] = useState("Overview"),
    [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [dialog, setDialog] = useState(null),
    [busy, setBusy] = useState(false),
    [signed, setSigned] = useState(false),
    [ready, setReady] = useState(false),
    [online, setOnline] = useState(navigator.onLine),
    [assetStatus, setAssetStatus] = useState("active"),
    [assetLocation, setAssetLocation] = useState("all"),
    [assetTypes,setAssetTypes] = useState([]),
    [componentFilters, setComponentFilters] = useState({asset: "all", type: [], status: "active", sort: "upcoming", direction: "asc"});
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
      setNotice(result?.sync_report ? `Imported ${result.imported} activities. ${result.sync_report.unassigned} active activities remain unassigned.` : result?.deleted_picture ? (result.cleanup_pending ? "Picture removed; storage cleanup will retry" : "Picture removed") : result?.deleted_id ? (result.deleted_type === "asset" ? "Asset permanently deleted" : "Component permanently deleted") : message);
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
  function recordSummary(item,scope) {
    const rules=data.statuses.filter(r => scope === "assets" ? r.scope === "asset" && r.asset_id === item.id : r.component_id === item.id);
    const priority={overdue:4,"due soon":3,unknown:2,healthy:1,inactive:0};
    const next=rules.slice().sort((a,b) => (priority[b.state]-priority[a.state]) || b.progress-a.progress)[0];
    const owner=scope === "assets" ? item : data.assets.find(a => a.id === activeInstall(item.id)?.asset_id);
    const selected=owner?.tracked_metrics || [];
    return {icon:{smart_sensor:"sensor",appliance:"appliance",vehicle:"vehicle"}[item.template],children:assignedComponents(data,item,scope),name:item.name,type:scope === "assets" ? item.category : item.component_type,
      context:scope === "assets" ? item.location : assetName(activeInstall(item.id)?.asset_id),
      usage:selected.length ? selected.slice(0,2).map(m => `${fmt(item.metrics[m])} ${m}`).join(" · ") : `${fmt(Math.floor(item.metrics.days || 0))} days in use`,
      state:item.retired ? "inactive" : next?.state || "none", retired:item.retired,
      status:item.retired ? "Retired" : ({healthy:"On track",overdue:"Overdue","due soon":"Due soon",unknown:"Needs reading",inactive:"Inactive"}[next?.state] || "No rules"),
      next:next ? `${next.name} · ${fmt(next.value)} / ${fmt(next.threshold)} ${next.metric}` : "",picture:data.pictures.find(p => (scope === "assets" ? p.asset_id : p.component_id) === item.id),
      search:[item.notes,item.model,item.battery_type,item.parent_id && componentName(item.parent_id)].filter(Boolean).join(" ")};
  }
  function pictureGallery(item,scope) {
    return <PictureGallery pictures={data.pictures.filter(p => (scope === "assets" ? p.asset_id : p.component_id) === item.id)} settings={data.settings.pictures} busy={busy} error={error}
      onUpload={file => {
        if(file.size > data.settings.pictures.max_bytes) {setError("Choose a picture no larger than 8 MiB");return;}
        run(() => {const body=new FormData();body.append("file",file);return api(`/${scope}/${item.id}/pictures`,"POST",body);},"Picture added");
      }} onRemove={picture => form(`Permanently remove picture: ${picture.filename}`,[],() => api(`/pictures/${picture.id}`,"DELETE"),{},"Remove picture")}/>;
  }
  function addAsset(existing) {
    form(
      existing ? "Edit asset" : "Add an asset",
      [
        field("template", "Setup template", "select", {options: Object.entries(assetTemplates).map(([value,t]) => ({value,label:t.label})), defaults: existing ? null : Object.fromEntries(Object.entries(assetTemplates).map(([key,t]) => [key,t.defaults])), help: "Templates suggest fields and measurements; you can change them."}),
        field("name", "Name"),
        field("location", "Location (optional)", "text", {optional:true, suggestions:[...new Set(data.assets.map(a => a.location).filter(Boolean))].sort()}),
        field("category", "Category", "text", {
          suggestions: [...new Set(data.assets.map((a) => a.category))].sort(),
        }),
        field("in_use_since", "In use since", "datetime-local"),
        field("purchase_date", "Purchase date", "date", {optional:true, group:"Ownership"}),
        field("purchase_price", "Purchase price (MYR)", "number", {optional:true, group:"Ownership", min:0}),
        field("warranty_expiry", "Warranty expiry", "date", {optional:true, group:"Ownership"}),
        field("disposal_date", "Disposal date", "date", {optional:true, group:"Ownership"}),
        field("disposal_method", "Disposal method", "text", {optional:true, group:"Ownership"}),
        field("disposal_proceeds", "Disposal proceeds (MYR)", "number", {optional:true, group:"Ownership", min:0}),
        field("model", "Model (optional)", "text", {optional:true, group:"Device details"}),
        field("battery_type", "Battery type (optional)", "text", {optional:true, group:"Device details"}),
        field("ha_battery_entity", "Battery entity (optional)", "text", {optional:true, group:"Home Assistant (optional)", help:"For example sensor.hallway_battery. An HA automation sends states to /api/ha/states."}),
        field("ha_availability_entity", "Availability entity (optional)", "text", {optional:true, group:"Home Assistant (optional)", help:"Use an entity that reports on/off, available/unavailable or online/offline. No HA connection is required for manual care."}),
        field("garmin_enabled", "Use Garmin activity import", "checkbox", {group:"Garmin (optional)", help: "Optional. Leave off for household appliances, IoT devices and assets tracked manually or through Home Assistant."}),
        field("tracked_metrics", "Measurements to display", "choices", {options: [{value:"km",label:"Distance · km"},{value:"hours",label:"Runtime · hours"},{value:"cycles",label:"Usage cycles"},{value:"quantity",label:"Quantity"}], help: "Choose what applies. Leave all unchecked for age-based care only. Hidden measurements keep their recorded history."}),
        field("time_basis", "Garmin usage time", "select", {group:"Garmin (optional)", showWhen: v => v.garmin_enabled, options: [{value:"timer",label:"Timer duration"},{value:"moving",label:"Moving time"},{value:"elapsed",label:"Elapsed time"}]}),
        field("km", "Opening distance · km", "number", { group:"Opening usage (optional)", min: 0, showWhen: v => v.tracked_metrics.includes("km") }),
        field("hours", "Opening runtime · hours", "number", { group:"Opening usage (optional)", min: 0, showWhen: v => v.tracked_metrics.includes("hours") }),
        field("cycles", "Opening usage cycles", "number", { group:"Opening usage (optional)", min: 0, optional: true, showWhen: v => v.tracked_metrics.includes("cycles") }),
        field("quantity", "Opening quantity", "number", { group:"Opening usage (optional)", min: 0, optional: true, showWhen: v => v.tracked_metrics.includes("quantity") }),
        field("notes", "Notes", "textarea"),
      ],
      (v) =>
        api(
          "/assets" + (existing ? "/" + existing.id : ""),
          existing ? "PUT" : "POST",
          {
            name: v.name,
            purchase_date: v.purchase_date || null,
            purchase_price: v.purchase_price === "" ? null : Number(v.purchase_price),
            warranty_expiry: v.warranty_expiry || null,
            disposal_date: v.disposal_date || null,
            disposal_method: v.disposal_method || null,
            disposal_proceeds: v.disposal_proceeds === "" ? null : Number(v.disposal_proceeds),
            category: v.category || "Equipment",
            template:v.template, location:(v.location || "").trim(), model:v.model || "", battery_type:v.battery_type || "",
            ha_battery_entity:(v.ha_battery_entity || "").trim(), ha_availability_entity:(v.ha_availability_entity || "").trim(),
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
        : {template:"custom",garmin_enabled: false, tracked_metrics: []},
    );
  }
  function changeArchive(asset) {
    if (asset.archived) {
      form("Restore " + asset.name, [], () => api(`/assets/${asset.id}/restore`, "POST"), {}, "Restore asset");
      return;
    }
    const parts = data.installations.filter(i => i.asset_id === asset.id && !i.ended_at);
    const fields = [field("effective_at", "Archive effective at", "datetime-local", {max:localDateTime(new Date())})];
    if (parts.length) fields.push(field("close_installations", "End all current installations", "checkbox", {
      help: "Installed: " + parts.map(i => componentName(i.component_id)).join(", ") + ". Leave unchecked to keep these parts attached."
    }));
    form("Archive " + asset.name, fields, v => api(`/assets/${asset.id}/archive`, "POST", {
      effective_at:new Date(v.effective_at).toISOString(), close_installations:!!v.close_installations
    }), {}, "Archive asset");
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
        field("asset_id", "Asset (optional)", "select", {
          options: options(data.assets, true),
          inheritedDates: Object.fromEntries(
            data.assets.map((a) => [a.id, localDateTime(a.in_use_since)]),
          ),
          help: "Defaults In use since to the selected asset’s date unless you edit it.",
        }),
        field("in_use_since", "In use since", "datetime-local"),
        field("notes", "Notes (optional)", "textarea", {maxLength:4000}),
        field("parent_id", "Parent component", "select", {
          group:"Advanced hierarchy", options: options(
            active.filter((c) => c.id !== existing?.id),
            true,
          ),
        }),
        field("profiles", "Garmin usage profiles", "profiles", {group:"Garmin usage (optional)", showWhen:v => !!data.assets.find(a => a.id === Number(v.asset_id))?.garmin_enabled}),
        field("km", "Prior component usage · km", "number", { group:"Opening usage (optional)", min: 0, showWhen: v => !!v.asset_id && data.assets.find(a => a.id === Number(v.asset_id))?.tracked_metrics.includes("km") }),
        field("hours", "Prior component usage · hours", "number", { group:"Opening usage (optional)", min: 0, showWhen: v => !!v.asset_id && data.assets.find(a => a.id === Number(v.asset_id))?.tracked_metrics.includes("hours") }),
        field("cycles", "Prior component usage · cycles", "number", { group:"Opening usage (optional)", min: 0, optional: true, showWhen: v => !!v.asset_id && data.assets.find(a => a.id === Number(v.asset_id))?.tracked_metrics.includes("cycles") }),
        field("quantity", "Prior component usage · quantity", "number", { group:"Opening usage (optional)", min: 0, optional: true, showWhen: v => !!v.asset_id && data.assets.find(a => a.id === Number(v.asset_id))?.tracked_metrics.includes("quantity") }),
      ],
      (v) =>
        api(
          "/components" + (editing ? "/" + existing.id : ""),
          editing ? "PUT" : "POST",
          {
            name: v.name,
            component_type: (v.component_type || "").trim(),
            notes:v.notes || "",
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
  function rule(c, existing, scope = "component") {
    const target = scope === "asset" ? "asset" : "component";
    const owner = target === "asset" ? c : data.assets.find(a => a.id === activeInstall(c?.id)?.asset_id);
    const ruleMetrics = [...new Set([...(owner?.tracked_metrics || []), "days", "condition", ...(existing ? [existing.metric] : [])])];
    form(
      existing ? "Edit maintenance rule" : "Add a maintenance rule",
      [
        field("name", "Rule name"),
        field(target + "_id", target === "asset" ? "Asset / device" : "Component", "select", {
          options: options(target === "asset" ? data.assets : active),
        }),
        field("action", "Action", "select", {
          options: ["service", "replace"],
        }),
        field("metric", "Metric", "select", { options: ruleMetrics.map(m => ({value:m,label:m === "condition" ? "Battery level / condition" : m === "days" ? "Days since start / last care" : m})) }),
        field("threshold", "Interval or threshold", "number", {
          min: 0.001,
          step: "any",
        }),
        field("warning_percent", "Warn at percentage of interval", "number", {
          min: 0,
          max: 100,
        }),
        field("enabled", "Rule enabled", "checkbox"),
        field("direction", "Trigger direction", "select", {
          options: [
            { value: "gte", label: "At or above threshold" },
            { value: "lte", label: "At or below (condition only)" },
          ],
        }),
      ],
      (v) =>
        api(
          (target === "asset" ? "/asset-rules" : "/rules") + (existing ? "/" + existing.id : ""),
          existing ? "PUT" : "POST",
          {
            ...v,
            [target + "_id"]: Number(v[target + "_id"]),
            threshold: number(v.threshold),
            warning_percent: number(v.warning_percent),
            enabled: v.enabled,
          },
        ),
      existing || { [target + "_id"]: c?.id || "", warning_percent: 80, enabled:true },
    );
  }
  function editCare(scope, event) {
    const asset = scope === "assets";
    const owner = asset ? event.asset_id : event.component_id;
    const originalDate = localDateTime(event.created_at);
    const fixedDate = !asset && ["replace", "remove"].includes(event.action);
    form(`Edit ${careLabel(event.action)} · ${asset ? assetName(owner) : componentName(owner)}`, [
      field("title", "Title", "text", {maxLength:200}),
      ...(fixedDate ? [] : [field("occurred_at", "Performed at", "datetime-local", {max:localDateTime(new Date())})]),
      ...(event.action === "remove" ? [] : [field("cost", "Cost · MYR", "number", {min:0})]),
      field("note", "Notes", "textarea"),
    ], v => api(`/${scope}/${owner}/maintenance/${event.id}`, "PUT", {
      title:v.title.trim(), note:v.note || "", cost:number(v.cost),
      occurred_at:fixedDate || v.occurred_at === originalDate ? null : new Date(v.occurred_at).toISOString()
    }), {...event, title:event.title || careLabel(event.action), occurred_at:originalDate});
  }
  function log(c, ruleState, initialAction) {
    const defaultPerformed = localDateTime(new Date());
    const action = initialAction || ruleState?.action || "inspect";
    form(
      action === "replace" ? "Replace " + c.name : "Log care for " + c.name,
      [
        field("action", "Action", "select", {
          options: ruleState ? [{value:action,label:careLabel(action)}] : c.retired ? [{value: "delete", label: "Delete permanently"}] : [
            {value: "inspect", label: "Inspection"}, {value:"service",label:"Maintenance"}, {value: "replace", label: "Replacement"},
            {value: "remove", label: "Remove from asset (keep history)"}, {value: "delete", label: "Delete permanently"}],
        }),
        field("title", "Title", "text", {maxLength:200, showWhen:v => v.action !== "delete"}),
        field("occurred_at", "Performed at", "datetime-local", {showWhen:v => v.action !== "delete", max:localDateTime(new Date()), help:"Defaults to now. For replacement, this is when the old component stopped and the replacement started."}),
        field("inventory_id", "Consume spare stock", "select", {
          showWhen: v => ["service", "replace"].includes(v.action),
          options: [{value:"",label:"Do not use inventory"}, ...options(data.inventory)],
        }),
        field("quantity", "Quantity used", "number", {
          showWhen: v => ["service", "replace"].includes(v.action) && !!v.inventory_id,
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
          ...(v.action !== "delete" && {title:v.title.trim()}),
          occurred_at: v.action === "delete" || v.occurred_at === defaultPerformed ? null : new Date(v.occurred_at).toISOString(),
          confirm_name: v.action === "delete" ? v.confirm_name : null,
          rule_id: ruleState?.id || null,
          inventory_id: ["service", "replace"].includes(v.action) && v.inventory_id ? Number(v.inventory_id) : null,
          quantity: number(v.quantity),
          replacement_name: v.replacement_name || null,
          cost: ["remove", "delete"].includes(v.action) ? 0 : number(v.cost),
          note: v.note || "",
        }),
      { action, quantity: 1, occurred_at:defaultPerformed },
    );
  }
  function recordBattery(a) {
    form("Record battery level for " + a.name,[field("value","Battery level · %","number",{min:0,max:100}),field("occurred_at","Measured at","datetime-local")],v => api("/readings","POST",{asset_id:a.id,source:"manual-battery",external_id:crypto.randomUUID(),metric:"condition",mode:"gauge",profile:"manual",value:number(v.value),occurred_at:new Date(v.occurred_at).toISOString()}));
  }
  function logAsset(a, r, initialAction) {
    const defaultPerformed = localDateTime(new Date());
    const linked = [...new Set(data.installations.filter(i => i.asset_id === a.id).map(i => i.component_id))];
    const deletionHelp = linked.length
      ? `This asset has installation history for ${linked.length} component(s), including removed/retired parts: ${linked.slice(0,10).map(componentName).join(", ")}${linked.length > 10 ? ", …" : ""}. Delete those linked components first, or keep the asset to preserve their histories. Removing a component from the asset alone keeps its historical reference.`
      : "Permanently deletes this asset, its care rules, maintenance history, sensor readings, device states and gear mappings. Imported Garmin activities are kept as unassigned. Inventory and stock records are kept.";
    form("Log care for " + a.name, [
      field("action","Action","select",{options:r ? [{value:r.action,label:careLabel(r.action)}] : [{value:"inspect",label:"Inspection"},{value:"service",label:"Maintenance"},{value:"replace",label:"Replacement"},{value:"delete",label:"Delete permanently"}]}),
      field("confirm_name","Confirm permanent deletion: type " + a.name,"text",{showWhen:v => v.action === "delete",help:deletionHelp}),
      field("title", "Title", "text", {maxLength:200, showWhen:v => v.action !== "delete"}),
      field("occurred_at","Performed at","datetime-local",{showWhen:v => v.action !== "delete",max:localDateTime(new Date()),help:"Choose when this care was actually performed. The selected rule uses this date as its baseline."}),
      field("inventory_id","Consume spare stock","select",{showWhen:v => ["service","replace"].includes(v.action),options:[{value:"",label:"Do not use inventory"},...options(data.inventory)]}),
      field("quantity","Quantity used","number",{showWhen:v => ["service","replace"].includes(v.action) && !!v.inventory_id,min:.001}),
      field("cost","Cost · MYR","number",{showWhen:v => v.action !== "delete",min:0}),
      field("note","Notes","textarea",{showWhen:v => v.action !== "delete",help:"This records care for the asset. Its original In use since date and installed components are retained. A selected care rule restarts its interval."}),
    ],v => api(`/assets/${a.id}/maintenance`,"POST",{
      action:v.action, ...(v.action !== "delete" && {title:v.title.trim()}), confirm_name:v.action === "delete" ? v.confirm_name : null,
      occurred_at:v.action === "delete" || v.occurred_at === defaultPerformed ? null : new Date(v.occurred_at).toISOString(),
      rule_id:r?.id || null, inventory_id:["service","replace"].includes(v.action) && v.inventory_id ? Number(v.inventory_id) : null,
      quantity:number(v.quantity),cost:v.action === "delete" ? 0 : number(v.cost),note:v.note || "",
    }),{action:initialAction || r?.action || "inspect",quantity:1,occurred_at:defaultPerformed});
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
        <div className="login-tools"><ThemeToggle theme={theme} onToggle={toggleTheme}/></div>
        <div className="brand"><img src="/icon.svg" alt=""/><div>Asset Tracker<small>Personal lifecycle workspace</small></div></div>
        <span className="login-symbol"><Icon name="asset" size={36}/></span>
        <h1>Good things deserve<br/>a longer life.</h1>
        <p>Sign in to care for your home, equipment and everyday essentials.</p>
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
      <a className="skip-link" href="#main-content">Skip to content</a>
      <header className="app-header">
        <div className="header-inner">
          <div className="topbar">
            <div className="brand"><img src="/icon.svg" alt=""/><div>Asset Tracker<small>Personal lifecycle workspace</small></div></div>
            <div className="header-actions">
              <ThemeToggle theme={theme} onToggle={toggleTheme}/>
              <button className="secondary icon-button" aria-label="Refresh data" title="Refresh data" disabled={busy} onClick={load}><Icon name="refresh" size={18}/></button>
              <button className="ghost sign-out" aria-label="Sign out" onClick={() => run(async () => {await api("/auth/logout","POST");setSigned(false);setData(null);},"Signed out")}><Icon name="logout" size={18}/><span>Sign out</span></button>
            </div>
          </div>
          <nav aria-label="Main navigation">{pages.map((p,i) => <button key={p} className={page === p ? "selected" : ""} aria-current={page === p ? "page" : undefined} onClick={() => {setPage(p);setError("");window.scrollTo({top:0,behavior:"instant"});}}><Icon name={["overview","asset","component","inventory","activity","integration","history"][i]} size={18}/>{p}</button>)}</nav>
        </div>
      </header>
      <div className="workspace">
        <main id="main-content" tabIndex={-1}>
          <div className="page-title">
            <div>
              <p className="eyebrow">YOUR PERSONAL WORKSPACE</p>
              <h1>{page === "Overview" ? "Your assets, at a glance." : page}</h1>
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
            <button className="primary page-action"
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
                            field("initial_quantity", "Initial quantity", "number", {min:0,step:"any",help:"Stock already on hand. Recorded as an Initial stock entry in History."}),
                            field("minimum", "Low stock threshold", "number", {
                              min: 0,
                            }),
                            field("unit", "Unit"),
                          ],
                          (v) =>
                            api("/inventory", "POST", {
                              ...v,
                              minimum: number(v.minimum),
                              initial_quantity: number(v.initial_quantity),
                            }),
                          { initial_quantity:0, minimum: 1, unit: "pcs" },
                        )
                      : addReading()
              }
              disabled={busy}
            >
              <Icon name="plus" size={18}/>{page === "Assets"
                ? "Add asset"
                : page === "Components"
                  ? "Add component"
                  : page === "Inventory"
                    ? "Add stock item"
                    : "Record measurement"}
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
              <section className="stats" aria-label="Workspace summary">
                <Stat label="Assets" value={data.assets.length} sub="Equipment & everyday essentials" icon="asset" tone="blue" onClick={() => setPage("Assets")}/>
                <Stat label="Active components" value={active.length} sub="Parts in your care" icon="component" tone="violet" onClick={() => setPage("Components")}/>
                <Stat label="Due soon" value={counts.soon} sub="Plan your next service" icon="clock" tone="amber"/>
                <Stat label="Overdue" value={counts.overdue} sub="Ready for your attention" icon="alert" tone="red"/>
                <Stat label="Low stock" value={data.inventory.filter(i => i.quantity <= i.minimum).length} sub="Spares to replenish" icon="inventory" tone="amber" onClick={() => setPage("Inventory")}/>
                <Stat label="Care records" value={data.maintenance.length + data.asset_maintenance.length} sub="Inspections, services & replacements" icon="history" tone="green" onClick={() => setPage("History")}/>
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
                    r.scope === "asset" ? logAsset(data.assets.find(a => a.id === r.asset_id),r) : log(data.components.find(c => c.id === r.component_id),r)
                  }
                  empty="Nothing needs attention right now. Add care rules to an asset or component to start tracking."
                />
              </section>
              <div className="section-title overview-assets-title"><div><p className="eyebrow">YOUR COLLECTION</p><h2>Everything in your care</h2></div><button className="secondary" onClick={() => setPage("Assets")}>View all assets</button></div>
              <AssetCards
                assets={data.assets}
                getChildren={a => assignedComponents(data,a,"assets")}
                onSelect={() => setPage("Assets")}
              />
            </>
          )}
          {page === "Assets" && (
            <>
              <div className="component-filters">
              <label>Status<select value={assetStatus} onChange={e => setAssetStatus(e.target.value)}><option value="active">Active</option><option value="archived">Archived</option><option value="all">All assets</option></select></label>
              <MultiFilter label="Asset type / category" choices={[...new Set(data.assets.map(a => a.category))].sort().map(t => ({value:t,label:t || "No category"}))} selected={assetTypes} onChange={setAssetTypes}/>
              <label className="location-filter">Location<select value={assetLocation} onChange={e => setAssetLocation(e.target.value)}><option value="all">All locations</option><option value="">No location</option>{[...new Set(data.assets.map(a => a.location).filter(Boolean))].sort().map(l => <option key={l} value={l}>{l}</option>)}</select></label>
              <button className="ghost" onClick={() => {setAssetTypes([]);setAssetLocation("all");setAssetStatus("active");}}>Reset filters</button>
              </div>
              <CollectionView key="assets" items={assetList(data.assets.filter(a => assetStatus === "all" || a.archived === (assetStatus === "archived")),assetLocation,assetTypes)} kind="assets" getSummary={a => recordSummary(a,"assets")} onLog={a => logAsset(a)} groups={{location:{label:"Location",value:a => a.location},type:{label:"Type / category",value:a => a.category}}}
                renderMenu={a => <><button className="ghost" onClick={() => addAsset(a)}>Edit asset</button><button className="ghost" onClick={() => rule(a,null,"asset")}>Add care rule</button><button className="ghost" onClick={() => logAsset(a,null,"delete")}>Delete asset</button></>}
                renderDetail={a => (
                <section className="panel" key={a.id}>
                  <div className="section-title">
                    <h2>{a.name}</h2>
                    <button className="ghost" onClick={() => addAsset(a)}>
                      Edit details
                    </button>
                  </div>
                  <p>{a.archived ? "Archived" : "Active"} <button className="ghost" onClick={() => changeArchive(a)}>{a.archived ? "Restore asset" : "Archive asset"}</button></p>
                  {a.archive_periods.map(p => <small key={p.start}>Archived {date(p.start)}{p.end && ` · Restored ${date(p.end)}`}</small>)}
                  <p>{[a.purchase_date && "Purchased "+a.purchase_date, a.purchase_price != null && "Purchase MYR "+fmt(a.purchase_price), a.warranty_expiry && "Warranty until "+a.warranty_expiry, a.disposal_date && "Disposed "+a.disposal_date, a.disposal_method, a.disposal_proceeds != null && "Proceeds MYR "+fmt(a.disposal_proceeds)].filter(Boolean).join(" · ")}</p>
                  {pictureGallery(a,"assets")}
                  <small>{[a.location,a.model,a.battery_type && `Battery: ${a.battery_type}`].filter(Boolean).join(" · ")}</small>
                  <DeviceStatus asset={a} date={date}/>
                  <p>{a.notes || "No notes yet."}</p>
                  <div className="actions"><button className="secondary" onClick={() => rule(a,null,"asset")}>Add care rule</button><button className="secondary" onClick={() => logAsset(a)}>Log care</button><button className="ghost" onClick={() => logAsset(a,null,"delete")}>Delete asset</button>{(a.template === "smart_sensor" || a.battery_type || a.ha_battery_entity) && <button className="secondary" onClick={() => recordBattery(a)}>Record battery level</button>}</div>
                  <RuleList statuses={data.statuses.filter(r => r.scope === "asset" && r.asset_id === a.id)} onLog={r => logAsset(a,r)} onEdit={r => rule(a,data.asset_rules.find(x => x.id === r.id),"asset")} empty="Add a care rule directly to this asset; components are optional."/>
                  <details className="component-rules"><summary>Care history ({data.asset_maintenance.filter(m => m.asset_id === a.id).length})</summary>{data.asset_maintenance.filter(m => m.asset_id === a.id).slice().sort((a,b) => b.created_at.localeCompare(a.created_at) || b.id-a.id).map(m => <p key={m.id}><b>{m.title || careLabel(m.action)}</b> · {careLabel(m.action)} · {date(m.created_at)} · MYR {fmt(m.cost)}<small>{m.note}</small><button className="ghost" onClick={() => editCare("assets",m)}>Edit</button></p>)}</details>
                  <p className="muted">In use since {date(a.in_use_since)}</p>
                  {a.garmin_enabled && <>
                  <small>Garmin: {a.garmin.activities} activities · {fmt(a.garmin.km)} km · {fmt(a.garmin.hours)} hours ({a.time_basis} time). Opening usage is added separately.</small>
                  {!!a.garmin.fallback_durations && <small>{a.garmin.fallback_durations} activities lack the selected duration. Resync their dates to retrieve available timer/moving/elapsed data.</small>}
                  <button className="ghost" disabled={busy} onClick={() => run(() => api(`/assets/${a.id}/garmin/sync`, "POST"))}>Resync Garmin history from In use since</button>
                  </>}
                  {!a.garmin_enabled && <small>Record usage manually or send measurements from Home Assistant. Age-based care uses In use since.</small>}
                  <SubComponents items={assignedComponents(data,a,"assets")} label="Installed components"/>
                </section>
                )} />
            </>
          )}
          {page === "Components" && (
            <>
              <div className="component-filters" aria-label="Component filters">
                {[
                  ["asset", "Assigned asset", [{value: "all", label: "All assets"}, {value: "unassigned", label: "Unassigned"}, ...options(data.assets)]],
                  ["type", "Component type", [{value: "", label: "No type"}, ...[...new Set(data.components.map(c => c.component_type).filter(Boolean))].sort().map(t => ({value:t, label:t}))]],
                  ["status", "Status", [{value:"active",label:"Active"},{value:"all",label:"All components"},{value:"retired",label:"Retired"}]],
                  ["sort", "Sort by", [{value:"upcoming",label:"Next upcoming"},{value:"name",label:"Name"}]],
                  ["direction", "Order", [{value:"asc",label:"Ascending"},{value:"desc",label:"Descending"}]],
                ].map(([key, label, choices]) => key === "type" ? <MultiFilter key={key} label={label} choices={choices} selected={componentFilters.type} onChange={type => setComponentFilters({...componentFilters,type})}/> : <label key={key}>{label}<select value={componentFilters[key]} onChange={e => setComponentFilters({...componentFilters, [key]:e.target.value})}>{choices.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select></label>)}
                <button className="ghost" onClick={() => setComponentFilters({asset:"all",type:[],status:"active",sort:"upcoming",direction:"asc"})}>Reset</button>
              </div>
              <small className="component-count">{componentList(data, componentFilters).length} of {data.components.length} components · Next upcoming uses care-rule progress; ascending shows the most urgent first. No known due rule stays last.</small>
              <CollectionView renderHistory={c => <ComponentHistory componentId={c.id} events={data.maintenance} date={date} onEdit={m => editCare("components",m)}/>} key="components" items={componentList(data,componentFilters)} kind="components" getSummary={c => recordSummary(c,"components")} onLog={c => log(c)} groups={{asset:{label:"Assigned asset",value:c => assetName(activeInstall(c.id)?.asset_id)},type:{label:"Component type",value:c => c.component_type}}}
                renderMenu={c => <>{!c.retired && <><button className="ghost" onClick={() => addComponent(c)}>Edit component</button><button className="ghost" onClick={() => addComponent(c,true)}>Duplicate</button><button className="ghost" onClick={() => install(c)}>Install / transfer</button><button className="ghost" onClick={() => rule(c)}>Add rule</button></>}<button className="ghost" onClick={() => log(c,null,"delete")}>Delete component</button></>}
                renderDetail={c => (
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
                    <span className="badge">{c.component_type || "No type"}{data.assets.find(a => a.id === activeInstall(c.id)?.asset_id)?.garmin_enabled ? " · " + c.profiles.join(" + ") : ""}</span>
                  </div>
                  {pictureGallery(c,"components")}
                  <SubComponents items={assignedComponents(data,c,"components")} label="Sub-components"/>
                  <ComponentHistory componentId={c.id} events={data.maintenance} date={date} onEdit={m => editCare("components",m)}/>
                  {c.notes && <details className="component-rules"><summary>Notes</summary><p className="component-notes">{c.notes}</p></details>}
                  <div className="component-metrics">
                    {[...new Set([...(data.assets.find(a => a.id === activeInstall(c.id)?.asset_id)?.tracked_metrics || []), "days"])].map((m) => (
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
                )} />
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
                  <Empty text="No activities imported. Sync a date range to load Garmin activities." />
                )}
              </section>
            </>
          )}
          {page === "Integrations" && (
            <>
              <section className="panel"><h2>Picture storage</h2><p>{data.settings.pictures.configured ? "S3-compatible storage configured" : "Picture storage is not configured"}</p><small>Configure your private S3/MinIO bucket and endpoint on the server. Pictures upload and display through this app.</small>{!!data.settings.pictures.cleanup_pending && <p>{data.settings.pictures.cleanup_pending} picture deletions pending storage cleanup. <button className="secondary" disabled={busy} onClick={() => run(() => api("/pictures/cleanup","POST"),"Picture cleanup checked")}>Retry cleanup</button></p>}<a href="https://github.com/aaronntw/personal-asset-lifecycle-tracker/blob/main/docs/PICTURES.md" target="_blank" rel="noreferrer">Storage setup guide</a></section>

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
                            "Garmin activity type", "text", {
                              suggestions: [...new Set([...data.garmin_import.activity_types, ...data.mappings.map(m => m.activity_type)])].sort(),
                              help: "Choose an imported type or enter an exact Garmin type key.",
                            },
                          ),
                          field("profile", "Profile", "select", {
                            options: profiles,
                          }),
                          field("asset_id", "Default gear (optional)", "select", {
                            options: options(data.assets, true),
                          }),
                        ],
                        (v) =>
                          api("/mappings", "POST", {
                            ...v,
                            activity_type: v.activity_type.trim(),
                            asset_id: v.asset_id ? Number(v.asset_id) : null,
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
                {[...data.maintenance.map(m => ({...m,scope:"component"})),...data.asset_maintenance.map(m => ({...m,scope:"asset"}))].sort((a,b) => a.created_at.localeCompare(b.created_at))
                  .slice()
                  .reverse()
                  .map((m) => (
                    <div className="history" key={m.scope + m.id}>
                      <span className="badge">{careLabel(m.action)}</span>
                      <div>
                        <b>{m.title || careLabel(m.action)}</b> · {m.scope === "asset" ? assetName(m.asset_id) : componentName(m.component_id)}
                        <p>{m.note || "No notes"}</p>
                        <small>
                          {date(m.created_at)} · MYR {fmt(m.cost)}
                        </small><button className="ghost" onClick={() => editCare(m.scope === "asset" ? "assets" : "components",m)}>Edit</button>
                      </div>
                    </div>
                  ))}
                {!data.maintenance.length && !data.asset_maintenance.length && (
                  <Empty text="Your service and replacement records will appear here." />
                )}
              </section>
              <section className="panel">
                <h2>Stock movement & purchases</h2>
                {data.stock_moves
                  .slice()
                  .sort((a,b) => b.created_at.localeCompare(a.created_at) || b.id-a.id)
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
          <span>Personal Asset Lifecycle Tracker <b>v0.7.0</b></span>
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

function PictureGallery({pictures,settings,busy,error,onUpload,onRemove}) {
  return <section className="picture-gallery"><div className="section-title"><b>Pictures</b>{settings.configured && pictures.length < settings.max_pictures && <label className="picture-upload">+ Add picture<input type="file" accept="image/jpeg,image/png,image/webp" disabled={busy} onChange={e => {const file=e.target.files?.[0];if(file) onUpload(file);e.target.value="";}}/></label>}</div>
    {!settings.configured && <small>Configure S3-compatible storage in your server settings to add pictures.</small>}
    {error && <p className="error" role="alert">{error}</p>}
    <div className="picture-grid">{pictures.map(p => <figure key={p.id}><a href={p.url} target="_blank" rel="noreferrer"><img src={p.thumbnail_url || p.url} alt={p.filename} loading="lazy"/></a><figcaption title={p.filename}>{p.filename}</figcaption><button className="ghost" aria-label={`Remove picture ${p.filename}`} disabled={busy} onClick={() => onRemove(p)}>Remove</button></figure>)}</div>
    {!pictures.length && settings.configured && <small>No pictures yet. JPEG, PNG or WebP, up to 8 MiB each.</small>}
  </section>;
}
function MultiFilter({label,choices,selected,onChange}) {
  return <div className="multi-filter"><span>{label}</span><details><summary>{selected.length ? `${selected.length} selected` : "All types"}</summary><fieldset><legend>{label}</legend>{choices.map(o => <label key={o.value}><input type="checkbox" checked={selected.includes(o.value)} onChange={e => onChange(e.target.checked ? [...selected,o.value] : selected.filter(v => v !== o.value))}/>{o.label}</label>)}{!choices.length && <small>No types recorded yet.</small>}<button type="button" className="ghost" onClick={() => onChange([])}>Clear selection</button></fieldset></details></div>;
}
function Stat({label,value,sub,icon,tone,onClick}) {
  const content=<><div className="stat-label"><p>{label}</p><span className={"stat-icon " + tone}><Icon name={icon}/></span></div><strong>{value}</strong><small>{sub}</small></>;
  return onClick ? <button className="stat" onClick={onClick}>{content}</button> : <article className="stat">{content}</article>;
}
function Empty({ text }) {
  return (
    <div className="empty">
      <span aria-hidden="true"><Icon name="check" size={30}/></span>
      <p>{text}</p>
    </div>
  );
}
function DeviceStatus({asset, date}) {
  const {battery,availability,last_seen} = asset.device;
  if (asset.template !== 'smart_sensor' && !asset.ha_battery_entity && !asset.ha_availability_entity && !asset.battery_type) return null;
  return <div className="device-status">
    <span className={"badge " + (!battery || battery.stale || battery.value == null ? "unknown" : battery.value <= 20 ? "due-soon" : "healthy")}>Battery: {battery?.value != null ? fmt(battery.value) + "%" : "No reading"}{battery?.stale ? " · stale" : ""}</span>
    <span className={"badge " + (!availability || availability.stale || availability.state === 'unknown' ? "unknown" : availability.state === 'available' ? "healthy" : "overdue")}>{availability?.state || "Availability not reported"}{availability?.stale ? " · stale" : ""}</span>
    {last_seen && <small>Last seen (reported) {date(last_seen)}</small>}
    {battery && <small>Battery reported {date(battery.occurred_at)}</small>}
    {availability && <small>Availability reported {date(availability.occurred_at)}</small>}
  </div>;
}
function SubComponents({items,label}) {
  if (!items.length) return null;
  return <details className="sub-components"><summary>{label} ({items.length}) · {items.slice(0,2).map(c => c.name).join(" · ")}{items.length > 2 ? ` · +${items.length-2} more` : ""}</summary><ul>{items.map(c => <li key={c.id}>{c.name}{c.component_type ? ` · ${c.component_type}` : ""}</li>)}</ul></details>;
}
function AssetCards({ assets, onSelect, getChildren }) {
  return (
    <section className="asset-grid">
      {assets.map((a) => (
        <button className="asset-card" key={a.id} onClick={() => onSelect(a)}>
          <div className="asset-card-top"><span className={"asset-symbol " + (a.template || "custom")}><Icon name={{smart_sensor:"sensor",appliance:"appliance",vehicle:"vehicle"}[a.template] || "asset"} size={24}/></span><span className="badge">{a.category}</span></div>
          <p className="eyebrow">{a.location || "No location"}</p>
          <h2>{a.name}</h2>
          {a.tracked_metrics.length ? <>
            <strong>{fmt(a.metrics[a.tracked_metrics[0]])} <small>{a.tracked_metrics[0]}</small></strong>
            <p>{a.tracked_metrics.slice(1).map(m => `${fmt(a.metrics[m])} ${m}`).join(" · ") || "Usage tracked"}</p>
          </> : <><strong>{fmt(Math.max(0, (Date.now() - new Date(a.in_use_since).getTime()) / 86400000))} <small>days</small></strong><p>In use · age-based care</p></>}
          {!!getChildren(a).length && <p>{getChildren(a).length} installed component{getChildren(a).length === 1 ? "" : "s"}</p>}
          <span>View asset</span>
        </button>
      ))}
      {!assets.length && (
        <Empty text="No assets in this view. Add an asset or change the filters." />
      )}
    </section>
  );
}
function RuleList({ statuses, onLog, onEdit, empty }) {
  return (
    <div>
      {statuses.map((r) => (
        <div className="rule" key={(r.scope || "component") + r.id}>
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
  const [expanded,setExpanded] = useState({});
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
  const visibleFields = fields.filter(f => !f.showWhen || f.showWhen(value));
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
            ].filter((el) => !el.disabled && el.getClientRects().length);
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
                  (f) => ["datetime-local", "date", "password"].includes(f.type) && submitted.has(f.name),
                )
                .map((f) => [f.name, submitted.get(f.name)]),
            );
            onSubmit({ ...value, ...dates });
          }}
        >
          {visibleFields.map((f,index) => <React.Fragment key={f.name}>
            {f.group && visibleFields.findIndex(x => x.group === f.group) === index && <button type="button" className="form-section" aria-expanded={!!expanded[f.group]} onClick={() => setExpanded({...expanded,[f.group]:!expanded[f.group]})}>{expanded[f.group] ? "▾" : "▸"} {f.group}</button>}
            {(!f.group || expanded[f.group]) && <label>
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
                      ...(f.defaults?.[e.target.value] || {}),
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
                  maxLength={f.maxLength}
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
            </label>}
          </React.Fragment>)}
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
