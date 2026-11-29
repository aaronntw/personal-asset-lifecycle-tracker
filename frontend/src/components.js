import {matchesTypes} from './filters.js';
// Compare threshold progress rather than inventing a date for km/hour rules.
export function upcomingRank(component, statuses) {
  const rules = statuses.filter(r => r.component_id === component.id &&
    !['inactive', 'unknown'].includes(r.state) && Number.isFinite(r.progress));
  return rules.length ? -Math.max(...rules.map(r => r.progress)) : null;
}

export function componentList(data, {asset = 'all', type = [], status = 'active', sort = 'upcoming', direction = 'asc'} = {}) {
  const assigned = new Map(data.installations.filter(i => !i.ended_at).map(i => [i.component_id, String(i.asset_id)]));
  return data.components.filter(c =>
    (status === 'all' || (status === 'retired' ? c.retired : !c.retired)) &&
    (asset === 'all' || (assigned.get(c.id) || 'unassigned') === asset) &&
    matchesTypes(c.component_type, type)
  ).sort((a, b) => {
    const name = a.name.localeCompare(b.name, undefined, {numeric: true, sensitivity: 'base'}) || a.id - b.id;
    if (sort === 'name') return direction === 'asc' ? name : -name;
    const x = upcomingRank(a, data.statuses), y = upcomingRank(b, data.statuses);
    // Rules with no known threshold progress stay last in either direction.
    if (x === null || y === null) return x === y ? name : x === null ? 1 : -1;
    return (direction === 'asc' ? x - y : y - x) || name;
  });
}

// Current relationships only: assets include all installed levels; components show direct children.
export function assignedComponents(data, item, scope) {
  const installed = new Set(data.installations.filter(i => !i.ended_at && i.asset_id === item.id).map(i => i.component_id));
  return data.components.filter(c => !c.retired && (scope === 'assets' ? installed.has(c.id) : c.parent_id === item.id))
    .sort((a,b) => a.name.localeCompare(b.name, undefined, {numeric:true, sensitivity:'base'}) || a.id-b.id);
}

export function componentHistory(events, componentId) {
  return events.filter(e => e.component_id === componentId).slice()
    .sort((a,b) => new Date(b.created_at)-new Date(a.created_at) || b.id-a.id);
}
