# The one live SAP call

This note records what is actually connected, and what is not.

## What is connected

- **API**: *Maintenance Order* on the SAP Business Accelerator Hub
  (`sap-s4-CE_API_MAINTENANCEORDER_0002`, OData V2, version 2.3.2, ACTIVE). The older
  *Maintenance Order - Read* (`API_MAINTENANCEORDER`) is marked DEPRECATED on the hub and names
  this one as its successor.
- **Sandbox**: `https://sandbox.api.sap.com/s4hanacloud/sap/opu/odata/sap/API_MAINTENANCEORDER`
- **Auth**: the hub's account-level API key, sent as the `APIKey` header. The key lives in `.env`
  (git-ignored, `.env.example` shows the variable names) and is never read from the repository,
  a commit, a log or the interface.

## What the app does with it

`webapp/sap_client.py` sends the `APIKey` header when `ROADGUARD_SAP_APIKEY` is set, and
`SapGateway.maintenance_orders()` reads the `MaintenanceOrder` entity set and compacts each row to
order number, description, type, start, end, plant and work center. The orders page shows those
rows in a *Live maintenance orders from SAP* card, with the backend it came from printed above the
table. `GET /api/sap/live-orders` returns the same thing as JSON, including `backend` and, when it
fails, the reason.

## What is still simulated

The sandbox exposes the Maintenance Order service only. RoadGuard's own `Assets`, `Teams`,
`Materials` and `MaintenanceOrderDrafts` sets are not there, so those stay on the in-memory mock and
the app says so: the orders page badge reads *Live read from SAP, drafts in the mock*, and the
footer keeps *SIMULATED DATA*. Nothing in the app claims a live connection it does not have.

## When the key is absent

With no `ROADGUARD_SAP_BASE_URL`, or a call that fails, `maintenance_orders()` returns
`backend: mock` with a reason (`no base URL configured`, or the HTTP status) and an empty list. The
rest of the app runs exactly as before.

## Evidence

`/api/sap/live-orders` against the sandbox returned HTTP 200 with `backend: odata`, entity set
`MaintenanceOrder`, and real sample orders (4000000 "Mechanical Inspection for Pump", 4000003,
4000020-4000025 ...). `docs/screenshots/sap_live_orders.png` shows the orders page with those rows.
