import React from 'react';
import {componentHistory} from './components.js';
import {fmt} from './api.js';

const labels={inspect:'Inspection',replace:'Replacement',service:'Maintenance',remove:'Removal'};
export const careLabel = action => labels[action] || action;

export default function ComponentHistory({componentId,events,date,onEdit}) {
  const history=componentHistory(events,componentId);
  return <details className="record-history">
    <summary>Care history ({history.length})</summary>
    {!history.length ? <p className="muted">No care logged for this component yet.</p> : <ol>
      {history.map(event => <li key={event.id}>
        <div><b>{event.title || careLabel(event.action)}</b>{event.title && <span>{careLabel(event.action)}</span>}<time dateTime={event.created_at}>{date(event.created_at)}</time>{event.cost > 0 && <span>MYR {fmt(event.cost)}</span>}</div>
        <button className="ghost" onClick={() => onEdit(event)}>Edit</button>
        {event.note && <p className="component-notes">{event.note}</p>}
      </li>)}
    </ol>}
  </details>;
}
