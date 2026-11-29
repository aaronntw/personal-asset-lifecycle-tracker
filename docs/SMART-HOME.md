# Smart devices and standalone asset care

Create a sensor under **Assets**, choose **Smart sensor / IoT device**, and enter its name, location and In use since date. Device details optionally hold its model and battery type. No parent asset or component is needed. Locations are free text with suggestions and an Assets filter.

Use **Add care rule** on the asset to schedule a check every N days, or use Battery level / condition with At or below to flag a low reading. **Record battery level** works manually without Home Assistant. Missing/unknown readings or readings older than 48 hours make condition rules Unknown rather than asserting that a battery is healthy or empty. The card's 20% highlight is a display hint; your configured care rule controls notifications.

Use the rule's Log service / Log replace button to log work and restart that rule's age/usage interval. Other rules retain their baselines. For a battery-level rule, logging replacement does not fabricate a full battery: record the new level manually or receive a fresh state. Direct asset replacement logs describe care on the asset; they retain its identity, original start date and components. Spare inventory and costs can be recorded in either asset or component care logs. A battery may optionally be a separate component when its own installation/replacement history matters.

Templates suggest a category and measurements when creating an asset: Smart sensor starts with age only, Appliance with hours/cycles, Vehicle with km/hours/cycles, and Custom with age only. These values are editable. Changing the template of an existing asset does not overwrite its measurements or category. Hidden measurements and component profiles retain their recorded values. Component hierarchy, prior usage and Garmin profiles are expandable; Garmin profiles appear only for a Garmin-enabled assignment.

## Optional Home Assistant state delivery

In Edit asset → Home Assistant (optional), enter the exact battery and/or availability entity IDs. These are references; the tracker does not discover devices or connect outward to Home Assistant. An HA automation sends state changes to the tracker's authenticated endpoint. No HA long-lived access token is needed in the tracker.

Pass `HA_INGEST_TOKEN` into the tracker container environment (use a dedicated secret). In Home Assistant's `secrets.yaml`, add `asset_tracker_authorization: "Bearer YOUR_HA_INGEST_TOKEN"`. Use the same dedicated token. This differs from the web password, app signing key and Garmin API key. Keep the destination on your trusted network or use your HTTPS reverse proxy.

Merge this REST command into Home Assistant's `configuration.yaml`, replacing the host address:

```yaml
rest_command:
  asset_tracker_state:
    url: "http://YOUR_TRUENAS_IP:4887/api/ha/states"
    method: POST
    headers:
      authorization: !secret asset_tracker_authorization
    content_type: "application/json"
    payload: >-
      {{ {"entity_id": entity_id, "state": state_value | string,
          "occurred_at": observed_at} | to_json }}
```

Merge an automation into your automation configuration, replacing these entity IDs with the same IDs saved on the asset:

```yaml
- alias: Asset tracker hallway device states
  triggers:
    - trigger: state
      entity_id:
        - sensor.hallway_battery
        - binary_sensor.hallway_available
  conditions:
    - condition: template
      value_template: "{{ trigger.to_state is not none }}"
  actions:
    - action: rest_command.asset_tracker_state
      data:
        entity_id: "{{ trigger.entity_id }}"
        state_value: "{{ trigger.to_state.state }}"
        observed_at: "{{ trigger.to_state.last_updated.isoformat() }}"
  mode: queued
  max: 20
```

Use Home Assistant's configuration checks and reload/restart the changed configuration as appropriate. The state-change automation sends future events; it does not automatically backfill existing states. To seed a state, call `rest_command.asset_tracker_state` from Developer Tools → Actions with the entity ID, its state as a string, and its actual timezone-aware observation timestamp. See the official [RESTful Command documentation](https://www.home-assistant.io/integrations/rest_command/) and [trigger data reference](https://www.home-assistant.io/docs/automation/trigger-data/) for configuration details.

The endpoint accepts one JSON event:

```json
{"entity_id":"sensor.hallway_battery","state":"87","occurred_at":"2026-11-29T11:00:00+00:00"}
```

Battery accepts 0–100, `unknown` or `unavailable`. Availability accepts on/off, true/false, online/offline, available/unavailable or unknown, with on/true/online meaning available. Use an availability entity, not a motion/contact entity whose off state has another meaning. Latest states older than 48 hours are marked stale. Last seen is the most recent supplied observation that reported a known battery value or available state; it is not independent network discovery or proof of radio connectivity. Replayed identical events are safe; stale/conflicting events return 409, future/invalid values 422, and unlinked entities 404. Changing an entity reference hides its previous state until the new source reports. States may fan out to multiple assets deliberately linked to the same entity.

Home Assistant and live notification delivery were not tested against a real installation. Automated tests use isolated payloads and authentication fixtures. General connectivity-alert rules are not included; availability is displayed on the device card. Existing `/api/metrics/ingest` remains the endpoint for runtime, cycles, quantity, odometers and condition gauges.
