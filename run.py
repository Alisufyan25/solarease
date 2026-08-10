import os

from app import create_app
from app.extensions import db
from app.models import (
    Role, User, Customer, Staff, Address,
    Property, EnergyRequirement, Appliance, CustomerAppliance,
    SolarSystemType, SolarPackage, PackageItem,
)

app = create_app(os.environ.get("FLASK_CONFIG", "default"))


@app.shell_context_processor
def make_shell_context():
    """`flask shell` gets these preloaded — saves typing imports."""
    return dict(
        db=db, Role=Role, User=User, Customer=Customer, Staff=Staff,
        Address=Address, Property=Property, EnergyRequirement=EnergyRequirement,
        Appliance=Appliance, CustomerAppliance=CustomerAppliance,
        SolarSystemType=SolarSystemType, SolarPackage=SolarPackage,
        PackageItem=PackageItem,
    )


if __name__ == "__main__":
    app.run(debug=True)
