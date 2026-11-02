"""Register operator maintenance using the application's authenticated tool boundary."""
from .reconciliation import Reconciliation
from .retention import purge_batch


def register_maintenance_tools(safe_tool, subject, store, gateway):
    @safe_tool()
    async def admin_reconcile_job(company: str, job_id: str) -> dict:
        """Operator-admin only: reconcile one quarantined job using read-only provider evidence."""
        return await Reconciliation(store, gateway).reconcile(subject(), company, job_id)

    @safe_tool()
    def admin_retention(company: str, dry_run: bool = True, limit: int = 100) -> dict:
        """Operator-admin only: preview or scrub bounded old terminal evidence for an explicit company; defaults to preview."""
        return purge_batch(store, company=company, dry_run=dry_run, limit=limit,
                           operator_subject=subject()).to_dict()
