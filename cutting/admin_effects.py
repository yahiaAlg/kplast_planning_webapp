"""What the Administrator is told when editing a record the application writes: what depends
on it, and which former-code notices an edit removes or brings back. Worked out with the
application's own notice and release rules."""
from __future__ import annotations

from django.contrib.auth.models import User
from django.utils.translation import gettext as _

from cutting.models import CountUnblock, DismissedNotice, OrderEntry, PlanRevision
from cutting.notices import CodeNotice, entry_notices, order_notices
from cutting.planning import former_code_on, last_move, same_entry
from refdata.models import CatalogueVersion, FormerCode, LayoutVariant, PsfEntry

LISTED = 10


def _names(places: list[str]) -> str:
    more = len(places) - LISTED
    shown = ", ".join(places[:LISTED])
    return shown if more <= 0 else _("%(list)s et %(more)s autre(s)") % {
        "list": shown, "more": more}


def notice_places(user: User) -> set[str]:
    """Every plan and entry page that shows a former-code notice now."""
    plans = PlanRevision.objects.filter(
        psf_code__in=FormerCode.objects.values_list("code", flat=True)
    ).select_related("job", "product", "sheet")
    found = {_("plan %s") % plan for plan in plans
             if any(isinstance(n, CodeNotice) for n in order_notices(user, plan))}
    moved = PsfEntry.objects.filter(former_codes__isnull=False).distinct()
    return found | {_("entrée %s") % entry for entry in moved if entry_notices(user, entry)}


def notice_changes(before: set[str], after: set[str]) -> list[str]:
    found = []
    if gone := sorted(before - after):
        found.append(_("Avis « ancien code » retiré de : %s.") % _names(gone))
    if back := sorted(after - before):
        found.append(_("Avis « ancien code » désormais affiché sur : %s.") % _names(back))
    return found


def former_code(record: FormerCode) -> list[str]:
    entry, code = record.entry, record.code
    if code == entry.article_code:
        return [_("%s est le code actuel de l'entrée : aucun avis ne s'affiche pour lui.") % code]
    plans = []
    for plan in PlanRevision.objects.filter(psf_code=code).select_related(
            "job", "product", "sheet"):
        carried = former_code_on(plan)
        if carried and carried[0].pk == entry.pk:
            plans.append(str(plan))
    found = [_("La recherche du code %(code)s trouve l'entrée « %(entry)s ».") % {
        "code": code, "entry": entry}]
    found.append(_("Plans portant cet ancien code : %s.") % _names(plans) if plans
                 else _("Aucun plan ne porte cet ancien code."))
    if not CatalogueVersion.objects.filter(
            published_at__isnull=False, number__gt=record.catalogue_version.number).exists():
        found.append(_("Aucune version publiée après %s : aucun avis ne s'affiche.")
                     % record.catalogue_version)
    if hidden := record.dismissals.count():
        found.append(_("%s avis masqué(s) dépendent de cet enregistrement.") % hidden)
    return found


def dismissal(record: DismissedNotice) -> list[str]:
    former, plan = record.former_code, record.revision
    place = _("le plan %s") % plan if plan else _("la fiche de l'entrée « %s »") % former.entry
    found = [_("Masque l'avis « ancien code %(code)s » sur %(place)s.") % {
        "code": former.code, "place": place}]
    if plan and plan.psf_code != former.code:
        found.append(_("Ce plan ne porte pas le code %s : rien n'y est masqué.") % former.code)
    latest = last_move(former.entry)
    if latest and latest.pk != former.pk:
        found.append(_("Un changement de code plus récent existe (%s) : ce masquage est sans "
                       "effet.") % latest)
    return found


def order_entry(record: OrderEntry) -> list[str]:
    plan, entry = record.revision, record.entry
    found = [_("Le contrôle de lancement et l'avis « ancien code » du plan %s suivent cette "
               "entrée.") % plan]
    if plan.released_at:
        found.append(_("Plan lancé : son contenu figé ne change pas, seul le lien change."))
    if not same_entry(entry, plan.product, plan.sheet):
        found.append(_("La pièce ou les dimensions de l'entrée ne sont pas celles du plan."))
    if plan.psf_code and plan.psf_code != entry.article_code:
        found.append(_("Le plan porte le code %(plan)s, l'entrée le code %(entry)s.") % {
            "plan": plan.psf_code, "entry": entry.article_code})
    if not plan.released_at and entry.status != PsfEntry.Status.ACTIVE:
        found.append(_("Entrée non active (%s) : le lancement sera refusé.")
                     % entry.get_status_display())
    return found


def unblock(record: CountUnblock) -> list[str]:
    found = [_("Le motif, le nom et la date sont imprimés sur le plan %s, sa fiche de synthèse "
               "et le CSV.") % record.revision]
    if record.revision.released_at:
        found.append(_("Plan lancé : une réimpression montrera le motif modifié. L'ancien reste "
                       "dans le journal d'audit."))
    return found


def variant(record: LayoutVariant) -> list[str]:
    found = [_("Les prochains calculs de l'entrée sur « %s » utilisent ce gabarit.")
             % record.raw_material]
    calculated = PlanRevision.objects.filter(
        entry_link__entry=record.entry, sheet__raw_material=record.raw_material,
        snapshot__isnull=False).count()
    if calculated:
        found.append(_("%s plan(s) déjà calculé(s) sur cet article ne changent pas.")
                     % calculated)
    status = record.template.status
    if status == record.template.Status.DRAFT:
        found.append(_("Gabarit à valider : le lancement sera refusé."))
    elif status == record.template.Status.ARCHIVED:
        found.append(_("Gabarit archivé : les calculs sur cet article seront refusés."))
    return found
