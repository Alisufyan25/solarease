# SolarEase REST API v1

Base URL: `http://127.0.0.1:5000/api/v1`

All responses are JSON. Errors always take the same shape:

```json
{ "error": { "code": "bad_request", "message": "monthly_units_kwh is required." } }
```

## Authentication

Bearer tokens, not session cookies — an API client isn't a browser and
shouldn't need a login form or CSRF token.

```bash
curl -X POST http://127.0.0.1:5000/api/v1/auth/token \
  -H "Content-Type: application/json" \
  -d '{"email":"customer1@example.com","password":"password123"}'
```

```json
{ "token": "eyJ1aWQiOjd9...", "token_type": "Bearer", "expires_in": 86400,
  "user": { "id": 7, "full_name": "…", "role": "customer" } }
```

Then send `Authorization: Bearer <token>` on protected endpoints.

## Endpoints

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/` | — | Endpoint index |
| POST | `/auth/token` | — | Exchange credentials for a token |
| GET | `/me` | token | Current token holder |
| GET | `/system-types` | — | On-grid, off-grid, hybrid |
| GET | `/appliances` | — | Appliance catalogue with default wattage |
| GET | `/packages` | — | List packages |
| GET | `/packages/<id>` | — | One package with bill of materials |
| POST | `/calculate` | — | Size a system (nothing stored) |
| GET | `/requirements` | customer | Your saved sizings |
| GET | `/requirements/<id>` | customer | One saved sizing |
| GET | `/leads` | sales / admin | Sales pipeline |

### GET /packages

Filters: `system_type` (on_grid, off_grid, hybrid), `property_type`,
`min_kw`, `max_kw`, `max_price`, `page`, `per_page` (max 100).

```bash
curl "http://127.0.0.1:5000/api/v1/packages?system_type=hybrid&min_kw=5"
```

### POST /calculate

The core endpoint. Runs the Section 5 formulas and returns every
intermediate value, so a client can show the working rather than just
the answer.

```bash
curl -X POST http://127.0.0.1:5000/api/v1/calculate \
  -H "Content-Type: application/json" \
  -d '{
        "monthly_units_kwh": 900,
        "backup_hours": 4,
        "available_roof_area": 500,
        "system_type": "hybrid",
        "appliances": [{"watts": 1200, "quantity": 2}],
        "include_packages": true
      }'
```

```json
{
  "daily_consumption_kwh": 30.0,
  "peak_sun_hours": 5.0,
  "required_capacity_kw": 6.0,
  "loss_factor": 1.2,
  "adjusted_capacity_kw": 7.2,
  "recommended_capacity_kw": 8,
  "estimated_panel_count": 15,
  "estimated_battery_kwh": 8.0,
  "required_roof_area_sqft": 375,
  "roof_area_sufficient": true,
  "matched_packages": [ … ]
}
```

Optional: `peak_sun_hours`, `loss_factor`, `panel_watts`,
`avg_monthly_bill`, `budget_max`, `include_packages`.

Note that `peak_sun_hours: 0` returns a 400 rather than silently
falling back to the default — a zero there is a data error, and
quietly substituting 5.0 would return a plausible but wrong size.

## Status codes

| Code | Meaning |
|---|---|
| 200 | Fine |
| 400 | `bad_request` — malformed or missing input |
| 401 | `unauthorized` / `token_expired` / `invalid_credentials` |
| 403 | `forbidden` — valid token, wrong role |
| 404 | `not_found` |
| 500 | `server_error` |

Requesting another customer's requirement returns 404, not 403 — a 403
would confirm that the id exists on someone else's account.

## Testing

```bash
python api_test.py     # 29 checks: auth, filters, roles, error handling
```
