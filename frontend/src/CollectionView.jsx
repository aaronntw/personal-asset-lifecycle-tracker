import React, {useEffect, useRef, useState} from 'react';
import {Icon} from './UI';

function DetailDrawer({title,onClose,children}) {
  const panel = useRef(null);
  useEffect(() => {
    const before = document.activeElement, overflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    panel.current?.querySelector('button')?.focus();
    const escape = e => {if (e.key === 'Escape' && !document.querySelector('.modal')) onClose();};
    window.addEventListener('keydown',escape);
    return () => {document.body.style.overflow=overflow;window.removeEventListener('keydown',escape);before?.focus();};
  },[]);
  return <div className="drawer-overlay" onMouseDown={e => {if(e.target === e.currentTarget) onClose();}}>
    <section className="record-drawer" ref={panel} role="dialog" aria-modal="true" aria-labelledby="record-title" onKeyDown={e => {
      if(e.key !== 'Tab') return;
      const items=[...panel.current.querySelectorAll('button,input,select,textarea,a[href],summary')].filter(el => !el.disabled && el.getClientRects().length);
      if(e.shiftKey && document.activeElement===items[0]) {e.preventDefault();items.at(-1)?.focus();}
      else if(!e.shiftKey && document.activeElement===items.at(-1)) {e.preventDefault();items[0]?.focus();}
    }}>
      <div className="drawer-title"><h2 id="record-title">{title}</h2><button className="ghost" aria-label="Close details" onClick={onClose}>×</button></div>
      <div className="record-body">{children}</div>
    </section>
  </div>;
}

export default function CollectionView({items,kind,getSummary,onLog,renderMenu,renderDetail,renderHistory,groups={}}) {
  const [search,setSearch]=useState(''), [page,setPage]=useState(0),[size,setSize]=useState(25),[group,setGroup]=useState(''),[selected,setSelected]=useState(null);
  const [view,setView]=useState(() => {try{return localStorage.getItem(`lifecycle-${kind}-view`)==='grid'?'grid':'list';}catch{return 'list';}});
  const ids=items.map(i => i.id).join(',');
  useEffect(() => {setPage(0);},[search,size,group,ids]);
  useEffect(() => {if(selected && !items.some(i => i.id===selected)) setSelected(null);},[ids,selected]);
  const words=search.toLocaleLowerCase().trim().split(/\s+/).filter(Boolean);
  const matches=items.map(item => ({item,s:getSummary(item)})).filter(({s}) => words.every(word => `${s.name} ${s.type} ${s.context} ${s.search || ''}`.toLocaleLowerCase().includes(word)));
  const pages=Math.max(1,Math.ceil(matches.length/size)), current=Math.min(page,pages-1);
  const visible=matches.slice(current*size,(current+1)*size);
  const grouped=group ? Object.entries(visible.reduce((result,r) => {const key=groups[group].value(r.item) || 'Unassigned';(result[key] ||= []).push(r);return result;},Object.create(null))).sort(([a],[b]) => a.localeCompare(b)) : [['',visible]];
  const chosen=items.find(i => i.id===selected);
  const toggleView = next => {setView(next);try{localStorage.setItem(`lifecycle-${kind}-view`,next);}catch{}};
  return <>
    <div className="collection-toolbar">
      <label className="collection-search">Search {kind}<div className="search-input"><Icon name="search" size={18}/><input type="search" value={search} placeholder="Name, type, location or notes…" onChange={e => setSearch(e.target.value)}/></div></label>
      <label>Group by<select value={group} onChange={e => setGroup(e.target.value)}><option value="">No grouping</option>{Object.entries(groups).map(([key,g]) => <option key={key} value={key}>{g.label}</option>)}</select></label>
      <div className="view-switch" aria-label="View"><button className="secondary" aria-pressed={view==='list'} onClick={() => toggleView('list')}><Icon name="list" size={17}/>List</button><button className="secondary" aria-pressed={view==='grid'} onClick={() => toggleView('grid')}><Icon name="grid" size={17}/>Photo grid</button></div>
    </div>
    <small className="collection-count" role="status">{matches.length} matching {kind}{matches.length ? ` · ${current*size+1}–${Math.min((current+1)*size,matches.length)} shown` : ''}</small>
    {!matches.length && <p className="empty">No matching records. Add an item or change the filters.</p>}
    {grouped.map(([heading,rows]) => <section key={heading} className="collection-group">{heading && <h2>{heading} <small>{rows.length} on this page</small></h2>}<div className={view==='grid'?'record-grid':'record-list'}>
      {rows.map(({item,s}) => <article className="record-row" key={item.id}>
        <div className="record-primary"><button className="record-open" aria-label={`View ${s.name}`} onClick={() => setSelected(item.id)}>
          {s.picture ? <img className="record-thumb" src={s.picture.thumbnail_url || s.picture.url} alt="" loading="lazy"/> : <span className="record-thumb placeholder" aria-hidden="true"><Icon name={kind==='assets' ? (s.icon || 'asset') : 'component'} size={22}/></span>}
          <span className="record-identity"><b>{s.name}</b><small>{[s.type,s.context].filter(Boolean).join(' · ')}</small></span>
        </button>
        {!!s.children?.length && <details className="sub-components"><summary>{s.children.length} {s.children.length === 1 ? 'sub-component' : 'sub-components'} · {s.children.slice(0,2).map(c => c.name).join(' · ')}{s.children.length > 2 ? ` · +${s.children.length-2} more` : ''}</summary><ul>{s.children.map(c => <li key={c.id}>{c.name}{c.component_type ? ` · ${c.component_type}` : ''}</li>)}</ul></details>}
        </div>
        <div className="record-usage">{s.usage}</div>
        <div className="record-care"><span className={'badge '+s.state.replace(' ','-')}>{s.status}</span><small>{s.next}</small></div>
        <div className="record-actions">{!s.retired && <button className="secondary" onClick={() => onLog(item)}>Log care</button>}
          <details className="record-menu"><summary aria-label={`Actions for ${s.name}`}><Icon name="more" size={20}/></summary><div onClick={e => {if(e.target.closest('button')) e.currentTarget.parentElement.open=false;}}><button className="ghost" onClick={() => setSelected(item.id)}>View details</button>{renderMenu(item)}</div></details>
        </div>
        {renderHistory?.(item)}
      </article>)}
    </div></section>)}
    <div className="pagination"><label>Per page<select value={size} onChange={e => setSize(Number(e.target.value))}>{[10,25,50].map(n => <option key={n}>{n}</option>)}</select></label><button className="secondary" disabled={current===0} onClick={() => setPage(current-1)}>Previous</button><span>Page {current+1} of {pages}</span><button className="secondary" disabled={current>=pages-1} onClick={() => setPage(current+1)}>Next</button></div>
    {chosen && <DetailDrawer title={chosen.name} onClose={() => setSelected(null)}>{renderDetail(chosen)}</DetailDrawer>}
  </>;
}
