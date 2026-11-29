export function matchesTypes(value, selected = []) {
  const values = Array.isArray(selected) ? selected : selected === 'all' ? [] : [selected];
  return !values.length || values.includes(value || '');
}

export function assetList(assets, location = 'all', types = []) {
  return assets.filter(a => (location === 'all' || a.location === location) && matchesTypes(a.category, types));
}
