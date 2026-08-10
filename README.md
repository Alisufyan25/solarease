<<<<<<< HEAD
# SolarEase — Member 1 Module

Customer, Auth, Calculation Engine, Packages & Sales.

Built and verified: **38/38 route tests pass, 19/19 unit tests pass.**

---

## Quick start

```bash
# 1. Virtual environment
python -m venv venv
venv\Scripts\activate          # Windows
source venv/bin/activate       # Mac / Linux

# 2. Dependencies
pip install -r requirements.txt

# 3. Environment
cp .env.example .env           # then edit DATABASE_URL and SECRET_KEY

# 4. Database
flask db init                  # ONLY the migration owner runs this, once
flask db migrate -m "initial schema"
flask db upgrade

# 5. Seed demo data
python seed.py

# 6. Run
python run.py                  # http://127.0.0.1:5000
```

### Demo accounts (password: `password123`)

| Email | Role |
|---|---|
| `admin@solarease.pk` | Administrator |
| `sales@solarease.pk` | Sales Representative |
| `engineer@solarease.pk` | Solar Engineer |
| `customer1@example.com` … `customer15@example.com` | Customer |

---

## What's in this module

### Auth (`app/auth/`)
Flask-Login with seven roles. Public registration creates **customers only** — a public form that could mint an engineer account would be a real security hole, so staff accounts come from the seed script or an admin.

Import the decorators from `app/auth/decorators.py` rather than writing your own checks:

```python
from app.auth.decorators import admin_required, engineer_required, role_required

@engineer_required
def survey_list(): ...

@role_required(UserRole.ENGINEER, UserRole.TECHNICIAN)
def shared_view(): ...
```

Available: `admin_required`, `customer_required`, `sales_required`, `engineer_required`, `technician_required`, `inventory_required`, `finance_required`, `staff_required`.

### Calculation engine (`app/services/solar_calculator.py`)
Pure functions — no Flask, no database. That's why the tests run in under a second.

Reproduces the document's Section 5 example exactly:

```
900 kWh/month ÷ 30      = 30 kWh/day
30 ÷ 5 peak sun hours   = 6 kW
6 × 1.20 loss factor    = 7.2 kW
rounded to standard     = 8 kW
8000W ÷ 550W            = 14.55 → 15 panels
```

Beyond the base formulas it adds the "additional battery rules" the document invites: depth-of-discharge (80%) and round-trip efficiency (90%), so a 3 kW / 4 hr backup asks for ~16.7 kWh installed rather than a naive 12 kWh.

Two design decisions worth knowing:
- **Panels always round up.** 14.01 becomes 15. Rounding down under-delivers capacity you already sold.
- **Results are stored, not recomputed.** `EnergyRequirement` holds both the inputs and the outputs, so a quotation built last week still shows the numbers it was based on even if someone tunes the loss factor later.

### Customers (`app/customers/`)
Property + address in one form, the Section 4 requirement form with appliance quantities, and a results page that shows the full working (each formula step, not just the answer).

`POST /customer/api/calculate` returns a sizing estimate as JSON without saving anything — it powers the live preview panel that updates as the customer types.

### Packages (`app/packages/`)
Public filterable catalogue, detail pages, three-way comparison table, and admin CRUD. Deactivating a package is a **soft delete** — hard-deleting would orphan any quotation that referenced it.

### Sales (`app/sales/`)
Lead list with search and status filters, lead detail with the calculated requirement and suggested packages, timestamped notes, status updates, and rep assignment. Sales reps see their own leads; admins see everything.

---

## Integration points for Members 2 & 3

Every handoff is marked in the code. Search for `INTEGRATION POINT` and `Member 2` / `Member 3`.

**1. Register your models** — `app/models/__init__.py` has commented sections:
```python
# --- Member 2 adds here ---
# from app.models.survey import SurveyRequest, SurveyReport, SurveyImage
```

**2. Register your blueprints** — `app/__init__.py`, same pattern.

**3. Quotation handoff (Member 2)** — `app/sales/routes.py` → `start_quotation()`. Replace the placeholder with your redirect. Everything you need is already on the customer record:
```python
customer.latest_requirement.recommended_capacity_kw
customer.latest_requirement.estimated_panel_count
customer.latest_requirement.preferred_system_type
customer.default_address
```

**4. Products FK (Member 3)** — `PackageItem.product_id` is a plain integer for now. Once your `products` table exists, change it to `db.ForeignKey("products.id")` and migrate.

**5. Reuse the calculator** — Member 2 can call `calc.calculate_requirement()` from the quotation screen to re-size a system after the survey adjusts the numbers.

---

## Two gotchas that will bite you

**Naming a relationship `property`.** It shadows Python's `@property` decorator inside that class body and throws `'_RelationshipDeclared' object is not callable` — a genuinely confusing error. See the comment in `app/models/property.py`. If you name a relationship after a builtin, alias the builtin first and declare your `@property` methods *before* the relationship.

**SQLite won't auto-increment `BigInteger` primary keys.** PostgreSQL maps them to BIGSERIAL and it works fine; SQLite silently fails with a NOT NULL error. `app/models/types.py` defines a `BigInt` that's BIGINT on Postgres and INTEGER on SQLite. Use it for every PK and FK.

**`psycopg2-binary` fails to build on Windows.** If you see *"Microsoft Visual C++ 14.0 or greater is required"*, your Python version is newer than the pinned psycopg2 release, so pip tried to compile it from C source. Bump to `psycopg2-binary==2.9.12` (has Python 3.14 wheels). If you're on an even newer Python with no wheel yet, switch to psycopg 3:

```
pip install "psycopg[binary]"
```

and change the URL scheme in your `.env` to `postgresql+psycopg://...` — psycopg 3 is a different driver, so SQLAlchemy needs telling.

**Migration conflicts.** Never have two people run `flask db migrate` at the same time. Pick one migration owner; everyone else sends model changes to them, or takes turns pulling `dev` first.

---

## Testing

```bash
pytest tests/ -v          # 19 unit tests, no database needed
python smoke_test.py      # 38 route checks across all four roles
```

`smoke_test.py` hits every route as anonymous, customer, sales rep, and admin, and asserts the permission boundaries hold (customers get 403 on sales pages, sales reps get 403 on admin pages).

---

## Structure

```
solar_ease/
├── app/
│   ├── auth/           login, register, profile, role decorators
│   ├── customers/      property, requirement form, calculation results
│   ├── packages/       catalogue, compare, admin CRUD
│   ├── sales/          leads, notes, status, quotation handoff
│   ├── main/           landing page, role-based dashboard router
│   ├── models/         Role, User, Customer, Staff, Address, Property,
│   │                   EnergyRequirement, Appliance, SolarPackage, ...
│   ├── services/       solar_calculator.py  ← the engine
│   ├── templates/
│   └── static/
├── tests/
├── config.py
├── run.py
├── seed.py
└── smoke_test.py
```

---

# Full system (all modules)

The project now covers the complete flow from the document, not just the
customer-facing module.

**35 tables · 89 routes · 13 blueprints · 121 automated checks passing.**

## The flow it implements

```
Register → size the system → book a survey → engineer files report
   → sales raises quotation (PDF) → customer approves
   → contract + payment schedule + installation project created automatically
   → inventory reserves stock → crew assigned → 15-point checklist
   → stages tracked → completion → warranties issued
   → service requests and warranty claims
```

## Blueprints

| Blueprint | URL | Who uses it |
|---|---|---|
| `auth` | `/auth` | everyone |
| `customers` | `/customer` | customer |
| `packages` | `/packages` | public + admin |
| `sales` | `/sales` | sales rep, admin |
| `surveys` | `/surveys` | customer, engineer, admin |
| `quotations` | `/quotations` | sales, customer |
| `installations` | `/installations` | technician, engineer, customer |
| `payments` | `/payments` | finance, customer |
| `inventory` | `/inventory` | inventory manager |
| `warranties` | `/warranties` | customer, support staff |
| `admin` | `/admin` | admin |
| `api` | `/api/v1` | API clients |

## Design decisions worth knowing

**Unverified payments don't count.** A customer recording a bank transfer
sets the payment to *Verification required*, not *Paid*. Only a finance
officer clicking Verify moves money into `amount_paid`. Uploading a slip
isn't the same as the money landing.

**Stock refuses to go negative.** `move_stock()` raises rather than
allowing a negative level, and project allocation is all-or-nothing — a
half-allocated project is worse than one that hasn't started. If a line
is short, nothing moves and the shortfall is reported.

**Approval fans out in one transaction.** Approving a quotation creates
the contract, the 30/50/20 payment schedule, the installation project,
the 15-point checklist and the equipment plan together. Any failure rolls
all of it back.

**Warranties start at handover, not at sale.** They're issued when the
project hits Completed, so the clock reflects when the customer actually
got a working system. On-grid systems skip the battery warranty.

**Money is Decimal end to end.** Form input arrives as float and columns
return Decimal; mixing them raises `TypeError`. Both `recalculate()`
methods coerce to `Decimal` first.

## Test suites

```bash
python flow_test.py     # 35 checks — the whole business flow through real routes
python route_test.py    # every GET route as all 7 roles
python smoke_test.py    # 38 checks — customer module routes and permissions
python api_test.py      # 29 checks — REST API
pytest tests/ -q        # 19 unit tests — the calculation engine
```

`flow_test.py` is the one to run before a demo. It registers a survey,
files a report, raises and approves a quotation, verifies a payment,
allocates stock, completes an installation and issues warranties — then
asserts each step actually changed the database.
=======
# solar_ease
This is a project made on Flask API. This project is developed by Python Legends. This project is based on Solar Company where customer comes and order and x,y,z.
>>>>>>> 6732af04d8bc81d861fa315768786d16ed1ce556
