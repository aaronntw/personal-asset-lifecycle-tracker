// Extract the JSON data embedded by Garmin's official Swagger page, without executing it.
const fs = require('node:fs');
(async () => {
  const page = await (await fetch('https://developer.garmin.com/gc-developer-program/personal/swagger-docs/')).text();
  const path = [...page.matchAll(/src="([^"]+\.js)"/g)].map(x=>x[1]).find(x=>x.includes('personal-swagger-docs'));
  if (!path) throw Error('Garmin page no longer contains the expected Swagger bundle');
  const bundle = await (await fetch(new URL(path, 'https://developer.garmin.com'))).text();
  const match = bundle.match(/JSON\.parse\('((?:\\.|[^'\\])*)'\)/g)?.find(x=>x.includes('Garmin Connect Personal API'));
  if (!match) throw Error('Official schema could not be extracted');
  const raw = match.slice(12,-2).replace(/\\'/g, "'").replace(/\\\\/g,'\\');
  const schema = JSON.parse(raw);
  fs.mkdirSync('docs', {recursive:true});
  const activityPath = '/activitylist-service/activities/search/activities';
  const operation = schema.paths[activityPath].get;
  const names = ['start', 'limit', 'startDate', 'endDate', 'sortOrder', 'excludeChildren'];
  const paths = {[activityPath]: {get: {parameters: operation.parameters.filter(p=>names.includes(p.name)).map(({name, schema, in: location})=>({name, in: location, schema})), response: {type:'array', items: {$ref:'#/components/schemas/SummarizedActivityDTO'}}}}};
  const fields = ['activityId','activityName','startTimeGMT','startTimeLocal','activityType','distance','duration','movingDuration'];
  const source = schema.components.schemas.SummarizedActivityDTO;
  const components = {schemas:{SummarizedActivityDTO:{type:source.type,properties:Object.fromEntries(Object.entries(source.properties).filter(([key])=>fields.includes(key)))}, ActivityTypeDTO:schema.components.schemas.ActivityTypeDTO}};
  fs.writeFileSync('docs/garmin-contract.json', JSON.stringify({source:'https://developer.garmin.com/gc-developer-program/personal/swagger-docs/',retrieved:new Date().toISOString().slice(0,10),note:'Projection of the fields consumed by this app; not the complete Garmin OpenAPI document.',servers:schema.servers,paths,components},null,2));
  console.log('Saved verified activity contract projection');
})();
