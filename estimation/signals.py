from core.signals import register_audit, register_versioning
from estimation.models import ConsumptionRate, Estimate, Machine, MachineProfile, UnitPrice

# EstimateLine is generated in bulk; the parent Estimate is what gets audited.
register_audit(ConsumptionRate, UnitPrice, Machine, MachineProfile, Estimate)
register_versioning(Machine)
register_versioning(MachineProfile, "machine_id", "name")
register_versioning(UnitPrice, "material", "diameter", "effective_from")
register_versioning(ConsumptionRate, "material", "basis", "can_format_id", "diameter",
                    "part_kind", "effective_from")
