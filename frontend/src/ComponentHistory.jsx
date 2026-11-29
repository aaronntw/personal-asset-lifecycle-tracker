import React from 'react';
import {componentHistory} from './components.js';
import {fmt} from './api.js';

export default function ComponentHistory({componentId,events,date}) {
  const history=componentHistory(events,componentId);
  const labels={inspect:'Inspection',replace:'Replacement',service:'Service',remove:'Removal'};
  return <details className="record-history">
    <summary>Inspection / replacement history ({history.length})</summary>
    {!history.length ? <p className="muted">No care logged for this component yet.</p> : <ol>
      {history.map(event => <li key={event.id}>
        <div><b>{labels[event.action] || event.action}</b><time dateTime={event.created_at}>{date(event.created_at)}</time>{event.cost > 0 && <span>MYR {fmt(event.cost)}</span>}</div>
        {event.note && <p className="component-notes">{event.note}</p>}
      </li>)}
    </ol>}
  </details>;
}
