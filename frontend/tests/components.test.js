import {test} from 'node:test';
import assert from 'node:assert/strict';
import {componentList, assignedComponents, componentHistory} from '../src/components.js';
const data = {
  components: [
    {id:1,name:'Chain',component_type:'Drivetrain',retired:false},
    {id:2,name:'Brake',component_type:'Brakes',retired:false},
    {id:3,name:'Cable',component_type:'Brakes',retired:true},
    {id:4,name:'Saddle',component_type:'',retired:false},
  ],
  installations:[{component_id:1,asset_id:10,ended_at:null},{component_id:2,asset_id:11,ended_at:null},{component_id:3,asset_id:10,ended_at:'2025-01-01'}],
  statuses:[{component_id:1,progress:120,state:'overdue'},{component_id:2,progress:60,state:'healthy'},{component_id:4,progress:200,state:'inactive'}],
};
const ids = options => componentList(data,options).map(c => c.id);
test('component filters combine current asset, type and retirement', () => {
  assert.deepEqual(ids({asset:'10',type:'Drivetrain'}),[1]);
  assert.deepEqual(ids({asset:'unassigned',status:'all'}),[3,4]);
  assert.deepEqual(ids({asset:'10',type:'Brakes',status:'all'}),[]);
  assert.deepEqual(ids({type:''}),[4]);
});
test('sorts names in both directions and upcoming by urgency, with no rules last', () => {
  assert.deepEqual(ids({sort:'name'}),[2,1,4]);
  assert.deepEqual(ids({sort:'name',direction:'desc'}),[4,1,2]);
  assert.deepEqual(ids({sort:'upcoming'}),[1,2,4]);
  assert.deepEqual(ids({sort:'upcoming',direction:'desc'}),[2,1,4]);
});

test('multiple component types use OR within the asset and status filters', () => {
  assert.deepEqual(ids({type:['Drivetrain','Brakes']}),[1,2]);
  assert.deepEqual(ids({type:['Drivetrain','Brakes'],asset:'11'}),[2]);
  assert.deepEqual(ids({type:['Brakes',''],status:'all'}),[2,3,4]);
  assert.deepEqual(ids({type:[]}),[1,2,4]);
});

test('sub-components follow current installations and direct parent relationships', () => {
  const relationships = {
    components:[
      {id:1,name:'Sensor',parent_id:null,retired:false},
      {id:2,name:'Battery',parent_id:1,retired:false},
      {id:3,name:'Retired battery',parent_id:1,retired:true},
      {id:4,name:'Contact',parent_id:2,retired:false},
      {id:5,name:'Spare battery',parent_id:1,retired:false},
    ],
    installations:[
      {component_id:1,asset_id:10,ended_at:null},
      {component_id:2,asset_id:10,ended_at:null},
      {component_id:2,asset_id:11,ended_at:'2026-01-01'},
      {component_id:3,asset_id:10,ended_at:null},
      {component_id:4,asset_id:10,ended_at:null},
      {component_id:5,asset_id:10,ended_at:'2026-01-01'},
    ],
  };
  const children = (id,scope) => assignedComponents(relationships,{id},scope).map(c => c.id);
  assert.deepEqual(children(10,'assets'),[2,4,1]);
  assert.deepEqual(children(11,'assets'),[]);
  assert.deepEqual(children(1,'components'),[2,5]);
  assert.deepEqual(children(2,'components'),[4]);
  assert.deepEqual(children(4,'components'),[]);
});

test('component care history includes only its own dated events, newest first', () => {
  const events=[
    {id:1,component_id:1,action:'inspect',created_at:'2025-01-02T08:00:00+08:00'},
    {id:2,component_id:2,action:'replace',created_at:'2026-01-01T00:00:00Z'},
    {id:3,component_id:1,action:'replace',created_at:'2025-01-02T00:00:00Z'},
    {id:4,component_id:1,action:'service',created_at:'2024-01-01T00:00:00Z'},
    {id:5,component_id:1,action:'remove',created_at:'2025-02-01T00:00:00Z'},
  ];
  assert.deepEqual(componentHistory(events,1).map(e => e.id),[5,3,1,4]);
  assert.deepEqual(componentHistory(events,2).map(e => e.id),[2]);
  assert.deepEqual(componentHistory(events,999),[]);
  assert.deepEqual(events.map(e => e.id),[1,2,3,4,5]);
});
