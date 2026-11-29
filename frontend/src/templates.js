export const assetTemplates = {
  custom: {label:'Custom',defaults:{category:'Equipment',tracked_metrics:[],garmin_enabled:false}},
  smart_sensor: {label:'Smart sensor / IoT device',defaults:{category:'Smart sensor',tracked_metrics:[],garmin_enabled:false}},
  appliance: {label:'Household appliance',defaults:{category:'Appliance',tracked_metrics:['hours','cycles'],garmin_enabled:false}},
  vehicle: {label:'Vehicle / bicycle',defaults:{category:'Vehicle',tracked_metrics:['km','hours','cycles'],garmin_enabled:false}},
};
