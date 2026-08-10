"""Seed the database with reference data and demo records.

Run:
    python seed.py            # reference data + demo users/packages
    python seed.py --reset    # drop everything first (destructive)
    python seed.py --demo 30  # also create 30 fake customer leads

Team note: everyone should run this after `flask db upgrade` so we all
develop against the same data instead of empty tables.
"""
import sys
import random
from datetime import date, timedelta

from app import create_app
from app.extensions import db
from app.models import (
    Role, User, Customer, Staff, Address, Property, EnergyRequirement,
    Appliance, CustomerAppliance, SolarSystemType, SolarPackage, PackageItem,
    ProductCategory, Supplier, Product, Inventory, StockTxnType,
)
from app.models.enums import (
    UserRole, PropertyType, SystemType, ConnectionType, LeadStatus,
)
from app.services import solar_calculator as calc

app = create_app()

CITIES = [
    ("Karachi", "Sindh"), ("Lahore", "Punjab"), ("Islamabad", "Islamabad"),
    ("Faisalabad", "Punjab"), ("Multan", "Punjab"), ("Hyderabad", "Sindh"),
    ("Peshawar", "Khyber Pakhtunkhwa"), ("Quetta", "Balochistan"),
]


def seed_roles():
    descriptions = {
        UserRole.CUSTOMER: "End customer requesting solar installation",
        UserRole.SALES_REP: "Handles leads and quotations",
        UserRole.ENGINEER: "Performs site surveys and system design",
        UserRole.TECHNICIAN: "Performs physical installation",
        UserRole.INVENTORY_MANAGER: "Manages stock and suppliers",
        UserRole.FINANCE_OFFICER: "Verifies payments and invoices",
        UserRole.ADMIN: "Full system access",
    }
    for role_enum, desc in descriptions.items():
        if not Role.query.filter_by(name=role_enum).first():
            db.session.add(Role(name=role_enum, description=desc))
    db.session.commit()
    print(f"  roles: {Role.query.count()}")


def seed_system_types():
    data = [
        (SystemType.ON_GRID, "On-Grid System",
         "Connected to the grid, usually without batteries. Best for cutting bills through net metering.",
         False, True),
        (SystemType.OFF_GRID, "Off-Grid System",
         "Runs independently of the grid and needs battery storage. Suits remote sites.",
         True, False),
        (SystemType.HYBRID, "Hybrid System",
         "Grid connected with batteries, so you keep power during outages.",
         True, True),
    ]
    for code, name, desc, battery, grid in data:
        if not SolarSystemType.query.filter_by(code=code).first():
            db.session.add(SolarSystemType(
                code=code, display_name=name, description=desc,
                requires_battery=battery, grid_connected=grid,
            ))
    db.session.commit()
    print(f"  system types: {SolarSystemType.query.count()}")


def seed_appliances():
    data = [
        ("Fan", 80, "Cooling"),
        ("Light (LED)", 15, "Lighting"),
        ("Air Conditioner (1 Ton)", 1200, "Cooling"),
        ("Air Conditioner (1.5 Ton)", 1800, "Cooling"),
        ("Refrigerator", 250, "Kitchen"),
        ("Deep Freezer", 350, "Kitchen"),
        ("Television", 120, "Entertainment"),
        ("Water Pump", 750, "Utility"),
        ("Computer", 200, "Office"),
        ("Washing Machine", 500, "Utility"),
        ("Iron", 1000, "Utility"),
        ("Microwave Oven", 1200, "Kitchen"),
        ("Water Dispenser", 550, "Kitchen"),
        ("Tube Well Motor", 5500, "Agricultural"),
    ]
    for name, watts, category in data:
        if not Appliance.query.filter_by(name=name).first():
            db.session.add(Appliance(name=name, default_watts=watts, category=category))
    db.session.commit()
    print(f"  appliances: {Appliance.query.count()}")


def make_user(full_name, email, phone, role_enum, password="password123"):
    existing = User.query.filter_by(email=email).first()
    if existing:
        return existing
    role = Role.query.filter_by(name=role_enum).first()
    user = User(
        role_id=role.id, full_name=full_name, email=email,
        phone=phone, email_verified=True,
    )
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    return user


def seed_staff_accounts():
    accounts = [
        ("System Administrator", "admin@solarease.pk", "03001234567", UserRole.ADMIN, "Administrator"),
        ("Ayesha Khan", "sales@solarease.pk", "03001234568", UserRole.SALES_REP, "Sales Representative"),
        ("Bilal Ahmed", "engineer@solarease.pk", "03001234569", UserRole.ENGINEER, "Solar Engineer"),
        ("Usman Tariq", "technician@solarease.pk", "03001234570", UserRole.TECHNICIAN, "Installation Technician"),
        ("Sana Malik", "inventory@solarease.pk", "03001234571", UserRole.INVENTORY_MANAGER, "Inventory Manager"),
        ("Hamza Sheikh", "finance@solarease.pk", "03001234572", UserRole.FINANCE_OFFICER, "Finance Officer"),
    ]
    for i, (name, email, phone, role_enum, designation) in enumerate(accounts, start=1):
        user = make_user(name, email, phone, role_enum)
        if not Staff.query.filter_by(user_id=user.id).first():
            db.session.add(Staff(
                user_id=user.id,
                employee_code=f"EMP-{i:03d}",
                designation=designation,
                joining_date=date.today() - timedelta(days=random.randint(90, 900)),
            ))
    db.session.commit()
    print(f"  staff accounts: {Staff.query.count()}")


def seed_packages():
    on_grid = SolarSystemType.query.filter_by(code=SystemType.ON_GRID).first()
    off_grid = SolarSystemType.query.filter_by(code=SystemType.OFF_GRID).first()
    hybrid = SolarSystemType.query.filter_by(code=SystemType.HYBRID).first()

    data = [
        ("Residential 3 kW On-Grid System", on_grid, 3, PropertyType.RESIDENTIAL,
         6, 550, "3 kW On-Grid Inverter", None, 10, 650000,
         "Entry-level system for small homes wanting to cut their bill through net metering."),
        ("Residential 5 kW Hybrid System", hybrid, 5, PropertyType.RESIDENTIAL,
         10, 550, "5 kW Hybrid Inverter", "2 x Lithium Batteries (5 kWh)", 10, 1250000,
         "Our most popular home package. Runs essentials through load shedding."),
        ("Residential 8 kW Hybrid System", hybrid, 8, PropertyType.RESIDENTIAL,
         15, 550, "8 kW Hybrid Inverter", "3 x Lithium Batteries (7.5 kWh)", 10, 1850000,
         "For larger homes running two or more air conditioners."),
        ("Residential 10 kW On-Grid System", on_grid, 10, PropertyType.RESIDENTIAL,
         19, 550, "10 kW On-Grid Inverter", None, 12, 1650000,
         "Maximum bill offset for large homes with net metering."),
        ("Commercial 20 kW On-Grid System", on_grid, 20, PropertyType.COMMERCIAL,
         37, 550, "20 kW Three-Phase On-Grid Inverter", None, 12, 3200000,
         "Shops, offices and small commercial buildings on a three-phase connection."),
        ("Commercial 50 kW Hybrid System", hybrid, 50, PropertyType.COMMERCIAL,
         91, 550, "50 kW Three-Phase Hybrid Inverter", "10 x Lithium Batteries (25 kWh)", 12, 8500000,
         "Larger commercial sites that cannot afford downtime."),
        ("Industrial 100 kW On-Grid System", on_grid, 100, PropertyType.INDUSTRIAL,
         182, 550, "100 kW Industrial Inverter", None, 15, 15500000,
         "Factory-scale installation with full monitoring."),
        ("Agricultural Tube-Well 15 kW Off-Grid", off_grid, 15, PropertyType.AGRICULTURAL,
         28, 550, "15 kW Solar Pump Inverter (VFD)", None, 10, 2400000,
         "Direct solar pumping for tube wells with no grid connection needed."),
        ("Off-Grid 5 kW Remote System", off_grid, 5, PropertyType.RESIDENTIAL,
         10, 550, "5 kW Off-Grid Inverter", "4 x Lithium Batteries (10 kWh)", 10, 1650000,
         "Full independence for homes with no grid access."),
    ]

    for (name, stype, cap, suitable, panels, watts, inverter,
         battery, warranty, price, desc) in data:
        if SolarPackage.query.filter_by(name=name).first():
            continue
        pkg = SolarPackage(
            name=name, system_type_id=stype.id, capacity_kw=cap,
            suitable_for=suitable, panel_count=panels, panel_watts=watts,
            inverter_spec=inverter, battery_spec=battery,
            warranty_years=warranty, estimated_price=price, description=desc,
        )
        db.session.add(pkg)
        db.session.flush()

        db.session.add(PackageItem(
            package_id=pkg.id, item_name=f"{watts}W Solar Panel",
            quantity=panels, unit="pcs",
        ))
        db.session.add(PackageItem(
            package_id=pkg.id, item_name=inverter, quantity=1, unit="pcs",
        ))
        if battery:
            db.session.add(PackageItem(
                package_id=pkg.id, item_name=battery, quantity=1, unit="set",
            ))
        db.session.add(PackageItem(
            package_id=pkg.id, item_name="Mounting Structure",
            quantity=panels, unit="set",
        ))

    db.session.commit()
    print(f"  packages: {SolarPackage.query.count()}")


def seed_catalogue():
    """Product categories, suppliers, products and opening stock.

    Package items get linked to real products so quotations can price
    from the catalogue and installations can draw stock.
    """
    from app.services.operations import move_stock

    categories = [
        "Solar Panels", "Inverters", "Batteries", "Mounting Structures",
        "DC Cables", "AC Cables", "Breakers", "Distribution Boxes",
        "Earthing Rods", "Connectors", "Safety Equipment", "Monitoring Devices",
    ]
    for name in categories:
        if not ProductCategory.query.filter_by(name=name).first():
            db.session.add(ProductCategory(name=name))
    db.session.commit()

    suppliers = [
        ("Zenith Solar Traders", "Imran Qureshi", "sales@zenithsolar.pk", "02134567890", "Karachi"),
        ("Bright Power Distributors", "Nadia Aslam", "info@brightpower.pk", "04235567788", "Lahore"),
        ("Green Volt Supplies", "Kashif Raza", "orders@greenvolt.pk", "05112233445", "Islamabad"),
    ]
    for name, person, email, phone, city in suppliers:
        if not Supplier.query.filter_by(name=name).first():
            db.session.add(Supplier(name=name, contact_person=person, email=email,
                                    phone=phone, city=city, rating=round(random.uniform(3.5, 5), 1),
                                    warranty_terms="Manufacturer warranty passed through to customer."))
    db.session.commit()
    print(f"  suppliers: {Supplier.query.count()}")

    def cat(name):
        return ProductCategory.query.filter_by(name=name).first()

    catalogue = [
        # (name, category, brand, model, watts, purchase, selling, warranty_m, opening, reorder)
        ("Canadian Solar 550W Panel", "Solar Panels", "Canadian Solar", "CS7L-550MS", 550, 15800, 22000, 144, 240, 40),
        ("Jinko Tiger Neo 580W Panel", "Solar Panels", "Jinko", "JKM580N", 580, 17200, 24000, 144, 120, 30),
        ("Growatt 5kW Hybrid Inverter", "Inverters", "Growatt", "SPH5000", 5000, 185000, 265000, 60, 18, 5),
        ("Growatt 8kW Hybrid Inverter", "Inverters", "Growatt", "SPH8000", 8000, 235000, 330000, 60, 12, 4),
        ("Solis 20kW Three-Phase Inverter", "Inverters", "Solis", "S5-GC20K", 20000, 410000, 560000, 60, 6, 2),
        ("Pylontech 5kWh Lithium Battery", "Batteries", "Pylontech", "US5000", None, 178000, 245000, 36, 26, 8),
        ("Dyness 10kWh Lithium Battery", "Batteries", "Dyness", "PowerBox", None, 330000, 445000, 36, 10, 3),
        ("Aluminium Mounting Rail Set", "Mounting Structures", "LocalFab", "L2-Rail", None, 3200, 4800, 24, 400, 60),
        ("DC Cable 6mm (per metre)", "DC Cables", "Pakistan Cables", "PV1-F", None, 140, 220, 12, 3000, 400),
        ("AC Cable 10mm (per metre)", "AC Cables", "Pakistan Cables", "AC10", None, 210, 320, 12, 2000, 300),
        ("DC Isolator Breaker 32A", "Breakers", "Schneider", "DC32", None, 2400, 3600, 24, 60, 15),
        ("Distribution Box 8-Way", "Distribution Boxes", "Clipsal", "DB8", None, 5200, 7800, 24, 30, 8),
        ("Copper Earthing Rod", "Earthing Rods", "LocalFab", "ER-8", None, 1800, 2900, 12, 45, 12),
        ("MC4 Connector Pair", "Connectors", "Stäubli", "MC4", None, 320, 550, 12, 500, 100),
        ("Smart Monitoring Gateway", "Monitoring Devices", "Growatt", "ShineWiFi", None, 8500, 13000, 24, 22, 6),
    ]

    sups = Supplier.query.all()
    created = 0
    for (name, cname, brand, model, watts, buy, sell, warranty, opening, reorder) in catalogue:
        if Product.query.filter_by(name=name).first():
            continue
        p = Product(
            category_id=cat(cname).id,
            supplier_id=random.choice(sups).id,
            name=name, brand=brand, model=model,
            sku=f"{brand[:3].upper()}-{model.replace(' ', '')[:8].upper()}",
            wattage=watts, purchase_price=buy, selling_price=sell,
            warranty_months=warranty,
            unit="m" if "per metre" in name else "pcs",
        )
        db.session.add(p)
        db.session.flush()
        db.session.add(Inventory(product_id=p.id, minimum_stock_level=reorder))
        db.session.flush()
        move_stock(p, opening, StockTxnType.PURCHASE,
                   supplier_id=p.supplier_id, unit_price=buy,
                   reference="OPENING", notes="Opening stock")
        created += 1
    db.session.commit()
    print(f"  products: {Product.query.count()} ({created} new)")

    # Link package items to real products so quotations price properly
    linked = 0
    for pkg in SolarPackage.query.all():
        for item in pkg.items:
            if item.product_id:
                continue
            n = item.item_name.lower()
            match = None
            if "panel" in n:
                match = Product.query.filter(Product.name.like("%550W Panel%")).first()
            elif "inverter" in n:
                match = (Product.query.filter(Product.name.like("%Inverter%"))
                         .order_by(db.func.abs(Product.wattage - float(pkg.capacity_kw) * 1000)).first())
            elif "batter" in n:
                match = Product.query.filter(Product.name.like("%5kWh%")).first()
            elif "structure" in n or "mounting" in n:
                match = Product.query.filter(Product.name.like("%Mounting Rail%")).first()
            if match:
                item.product_id = match.id
                linked += 1
    db.session.commit()
    print(f"  package items linked to products: {linked}")


def seed_demo_customers(count=15):
    """Fake leads at various stages, so every screen has data to show."""
    try:
        from faker import Faker
    except ImportError:
        print("  (install Faker to generate demo leads: pip install Faker)")
        return

    fake = Faker()
    sales_rep = User.query.join(Role).filter(Role.name == UserRole.SALES_REP).first()
    appliances = Appliance.query.limit(8).all()

    created = 0
    for i in range(count):
        email = f"customer{i + 1}@example.com"
        if User.query.filter_by(email=email).first():
            continue

        user = make_user(fake.name(), email, f"03{random.randint(10, 99)}{random.randint(1000000, 9999999)}",
                         UserRole.CUSTOMER)
        city, province = random.choice(CITIES)

        customer = Customer(
            user_id=user.id,
            lead_source=random.choice(["website", "referral", "walk-in", "meta_ad"]),
            lead_status=random.choice(list(LeadStatus)),
            assigned_sales_rep_id=sales_rep.id if sales_rep and random.random() > 0.3 else None,
        )
        db.session.add(customer)
        db.session.flush()

        address = Address(
            customer_id=customer.id, label="Home",
            street=fake.street_address(), city=city, province=province,
            is_default=True,
        )
        db.session.add(address)
        db.session.flush()

        prop_type = random.choice(list(PropertyType))
        prop = Property(
            customer_id=customer.id, address_id=address.id,
            property_type=prop_type,
            number_of_floors=random.randint(1, 3),
            roof_area_sqft=random.randint(400, 3000),
            roof_material=random.choice(["RCC / Concrete", "Metal Sheet", "Tiles"]),
        )
        db.session.add(prop)
        db.session.flush()

        monthly_units = random.choice([300, 450, 600, 900, 1200, 1800, 2500])
        backup_hours = random.choice([0, 0, 2, 4, 6])
        system_type = random.choice(list(SystemType))

        req = EnergyRequirement(
            customer_id=customer.id, property_id=prop.id,
            monthly_units_kwh=monthly_units,
            avg_monthly_bill=monthly_units * random.randint(45, 65),
            available_roof_area=prop.roof_area_sqft,
            required_backup_hours=backup_hours,
            preferred_system_type=system_type,
            connection_type=random.choice(list(ConnectionType)),
            budget_min=random.choice([500000, 800000, 1200000]),
            budget_max=random.choice([1500000, 2500000, 4000000]),
            preferred_install_date=date.today() + timedelta(days=random.randint(7, 90)),
        )
        db.session.add(req)
        db.session.flush()

        appliance_rows = []
        for appliance in random.sample(appliances, k=min(5, len(appliances))):
            qty = random.randint(1, 8)
            db.session.add(CustomerAppliance(
                energy_requirement_id=req.id,
                appliance_id=appliance.id,
                quantity=qty,
            ))
            appliance_rows.append({"watts": appliance.default_watts, "quantity": qty})

        result = calc.calculate_requirement(
            monthly_units_kwh=monthly_units,
            backup_hours=backup_hours,
            appliance_rows=appliance_rows,
            available_roof_area=prop.roof_area_sqft,
            avg_monthly_bill=req.avg_monthly_bill,
            system_type=system_type.value,
        )
        calc.apply_to_requirement(req, result)
        created += 1

    db.session.commit()
    print(f"  demo customers created: {created}")


def main():
    reset = "--reset" in sys.argv
    demo_count = 15
    if "--demo" in sys.argv:
        idx = sys.argv.index("--demo")
        if idx + 1 < len(sys.argv):
            demo_count = int(sys.argv[idx + 1])

    with app.app_context():
        if reset:
            confirm = input("This drops ALL tables. Type 'yes' to continue: ")
            if confirm.strip().lower() != "yes":
                print("Cancelled.")
                return
            db.drop_all()
            print("Tables dropped.")

        db.create_all()
        print("Seeding reference data...")
        seed_roles()
        seed_system_types()
        seed_appliances()
        seed_staff_accounts()
        seed_packages()
        seed_catalogue()
        seed_demo_customers(demo_count)

        print("\nDone. Sign in with any of these (password: password123):")
        print("  admin@solarease.pk       — Administrator")
        print("  sales@solarease.pk       — Sales Representative")
        print("  engineer@solarease.pk    — Solar Engineer")
        print("  customer1@example.com    — Customer")


if __name__ == "__main__":
    main()
