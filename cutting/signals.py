# Workflow transitions are explicit services (step 3c); signals only audit them.
from core.signals import register_audit
from cutting.models import Approval, CuttingJob, ExecutionRecord, PlanRevision

register_audit(CuttingJob, PlanRevision, Approval, ExecutionRecord)
