"""What is waiting for the Administrator, listed in the side bar."""
from __future__ import annotations

from typing import Any

from django.contrib.auth.models import User
from django.urls import reverse

from core.permissions import is_admin
from cutting.models import CountUnblock, CuttingJob
from cutting.services import count_difference
from refdata.models import CuttingProduct, PsfEntry, RawMaterial, RegisterItem, Sheet


def admin_attention(user: User) -> list[dict[str, Any]]:
    if not is_admin(user):
        return []
    items: list[dict[str, Any]] = []

    def add(label: str, count: int, url: str) -> None:
        if count:
            items.append({"label": label, "count": count, "url": url})

    approved = CuttingJob.objects.filter(status=CuttingJob.Status.APPROVED)
    for job in approved:
        revision = job.current_revision
        if (revision and not CountUnblock.objects.filter(revision=revision).exists()
                and count_difference(revision)):
            add(f"Lancement bloqué : {job}", 1, reverse("cutting:job_detail", args=[job.pk]))
    add("Plans à approuver",
        CuttingJob.objects.filter(status=CuttingJob.Status.SUBMITTED).count(),
        reverse("cutting:job_list") + "?status=submitted")
    for model, label, name in ((RawMaterial, "Matières en brouillon", "refdata:material_list"),
                               (Sheet, "Feuilles en brouillon", "refdata:sheet_list"),
                               (CuttingProduct, "Produits en brouillon", "refdata:product_list"),
                               (PsfEntry, "Articles en brouillon", "cutting:entry_list")):
        add(label, model.objects.filter(status="draft").count(), reverse(name))
    add("Points à valider",
        RegisterItem.objects.filter(status=RegisterItem.Status.OPEN).count(),
        reverse("refdata:register_list"))
    return items
