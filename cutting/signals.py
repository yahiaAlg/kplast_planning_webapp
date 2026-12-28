# Workflow transitions are explicit services (step 3c); signals only audit them.
from core.signals import register_audit
from cutting.models import (Approval, CountUnblock, CuttingJob, DismissedNotice, ExecutionRecord,
                            OrderEntry, PlanRevision)

register_audit(CuttingJob, PlanRevision, Approval, ExecutionRecord, OrderEntry, CountUnblock,
               DismissedNotice)
