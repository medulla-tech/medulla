# -*- coding: utf-8; -*-
# SPDX-FileCopyrightText: 2026 Medulla, http://www.medulla-tech.io
# SPDX-License-Identifier: GPL-3.0-or-later

"""
Removal of a selection of machines from Medulla and from GLPI.
"""
import html
import logging
import re
import threading

from mmc.agent import PluginManager
from mmc.plugins.base import user_entity_ids, check_user_entity, getUserAcl
from mmc.plugins.glpi.config import GlpiConfig
from mmc.plugins.glpi.database import Glpi
from mmc.plugins.xmppmaster.master.agentmaster import callrestartbotbymaster
from pulse2.database.xmppmaster import XmppMasterDatabase

logger = logging.getLogger()


def _result(item, status, reason="", hostname="", failed=None):
    kind = ref = ""
    if isinstance(item, dict):
        kind = str(item.get("kind") or "")
        ref = str(item.get("ref") or "")
    return {"kind": kind, "ref": ref, "hostname": hostname or "",
            "status": status, "reason": reason, "failed": list(failed or [])}


def _normalise(selection):
    """One (kind, ref) per requested element, None when it names no machine."""
    keys = []
    for item in selection if isinstance(selection, (list, tuple)) else []:
        key = None
        if isinstance(item, dict):
            kind, ref = item.get("kind"), item.get("ref")
            if isinstance(ref, str) and (
                    (kind == "glpi" and re.fullmatch(r"UUID[0-9]+", ref))
                    or (kind == "xmpp" and re.fullmatch(r"[0-9]+", ref))):
                key = (kind, ref)
        keys.append((item, key))
    return keys


def _login(ctx):
    if ctx is None:
        return "root"
    return str((ctx.get_session_info() or {}).get("userid") or "root")


def _on_premise():
    """True only when the installation is known to be on-premise."""
    try:
        from mmc.plugins.admin import _get_install_type
        return _get_install_type() == "onpremise"
    except Exception:
        logger.exception("Install type not read, uninventoried machines cannot be deleted")
        return False


def _hostname(rows):
    return next((row["hostname"] for row in rows if row["hostname"]), "")


def _glpi_hostname(uuid):
    try:
        machine = Glpi().getMachineByUUID(uuid)
    except Exception as e:
        logger.warning("Name of machine %s not read from GLPI: %s", uuid, e)
        return ""
    return str(getattr(machine, "name", "") or "")


def _glpi_purged(uuid):
    try:
        outcome = Glpi().delMachine(uuid)
    except Exception:
        logger.exception("GLPI purge of machine %s failed", uuid)
        return False
    if isinstance(outcome, dict):
        purged = outcome.get("success") is True
    else:
        purged = outcome is True
    if not purged:
        logger.error("GLPI purge of machine %s refused: %s", uuid, outcome)
    return purged


def _imaging_outcome(results, uuid):
    for success, value in results or []:
        if not success:
            logger.error("Imaging server cleanup of machine %s failed: %s", uuid, value)
    return results


def _imaging(uuid):
    from mmc.plugins.imaging.functions import computersUnregister
    # Not waited for: the imaging server archives in the background
    outcome = computersUnregister([uuid], False)
    if hasattr(outcome, "addCallbacks"):
        outcome.addCallbacks(
            _imaging_outcome,
            lambda failure: logger.error(
                "Imaging server cleanup of machine %s failed: %s", uuid, failure),
            callbackArgs=(uuid,))


def _dyngroup(uuid):
    from mmc.plugins.dyngroup.database import DyngroupDatabase
    DyngroupDatabase().delMachine(uuid)


def _security(uuid):
    from pulse2.database.security import SecurityDatabase
    SecurityDatabase().delete_machines_data([int(uuid[4:])])


def _updates(rows, uuid):
    from pulse2.database.updates import UpdatesDatabase
    UpdatesDatabase().delete_machine_reports(
        [row["jid"].split("/", 1)[0] for row in rows if row["jid"]],
        [uuid] if uuid else [])


def _reflex(rows):
    from pulse2.database.reflex import ReflexDatabase, jiduser_of
    ReflexDatabase().forget_machines([jiduser_of(row["jid"]) for row in rows])


def _kiosk(rows):
    from pulse2.database.kiosk import KioskDatabase
    KioskDatabase().delete_machines_adgroups([row["id"] for row in rows])


def _xmppmaster(rows):
    XmppMasterDatabase().delete_machines_rows([row["id"] for row in rows])


def _send_restarts(jids):
    for jid in jids:
        try:
            callrestartbotbymaster(jid)
        except Exception as e:
            logger.warning("Agent restart of machine %s not sent: %s", jid, e)


def _restart_agents(rows):
    """Ask the agents that were online to restart, so that they register again."""
    jids = [row["jid"] for row in rows if row["enabled"] and row["jid"]]
    if not jids:
        return
    try:
        # Not waited for: the substitute may be slow to answer
        threading.Thread(target=_send_restarts, args=(jids,), daemon=True).start()
    except Exception as e:
        logger.warning("Agent restart of machine %s not sent: %s", ", ".join(jids), e)


def _cleanup(rows, uuid, with_glpi_data, with_imaging=False):
    """Run every cleanup step of one machine; names of the modules that failed."""
    steps = []
    if uuid and with_glpi_data and with_imaging:
        steps.append(("imaging", lambda: _imaging(uuid)))
    if uuid and with_glpi_data:
        steps.append(("dyngroup", lambda: _dyngroup(uuid)))
        steps.append(("security", lambda: _security(uuid)))
    if rows or uuid:
        steps.append(("updates", lambda: _updates(rows, uuid)))
    if rows:
        steps.append(("reflex", lambda: _reflex(rows)))
        steps.append(("kiosk", lambda: _kiosk(rows)))
        steps.append(("xmppmaster", lambda: _xmppmaster(rows)))
    failed = []
    for module, step in steps:
        if not PluginManager().isEnabled(module):
            continue
        try:
            step()
        except Exception:
            logger.exception("Cleanup of machine %s failed in %s",
                             uuid or _hostname(rows), module)
            failed.append(module)
    if rows and "xmppmaster" not in failed:
        _restart_agents(rows)
    return failed


def _remove_glpi(ctx, item, uuid, rows, locations, readonly, with_imaging):
    location = locations.get(uuid)
    if not rows and location is None:
        return _result(item, "refused", "not_found")
    hostname = _hostname(rows) or (_glpi_hostname(uuid) if location else "")
    if any(row["agenttype"] == "relayserver" for row in rows):
        return _result(item, "refused", "is_relay", hostname)
    if user_entity_ids(ctx) is not None:
        if location is not None:
            entities = [location.get("uuid")]
        else:
            entities = [row["entity_id"] for row in rows]
        for entity in entities:
            if entity is None or not check_user_entity(ctx, entity):
                logger.warning("Deletion of machine %s refused: entity %s is not "
                               "visible to user %s", uuid, entity, _login(ctx))
                return _result(item, "refused", "not_visible", hostname)
    if location is not None and not readonly and not _glpi_purged(uuid):
        return _result(item, "error", "glpi_failed", hostname)
    failed = _cleanup(rows, uuid, not readonly, with_imaging)
    if failed:
        return _result(item, "partial", "cleanup_incomplete", hostname, failed)
    if readonly and location is not None:
        return _result(item, "partial", "glpi_readonly", hostname)
    return _result(item, "deleted", "", hostname)


def _has_uninventoried_right(login):
    """True when the ACL the interface applies to the user holds the page
    deleting uninventoried machines."""
    try:
        acl = getUserAcl(login) or ""
    except Exception:
        logger.exception("Rights of user %s not read", login)
        return False
    pages = acl.split("/", 1)[0].split(":")
    return "base#computers#ajaxDeleteUninventoriedBulk" in pages


def _uninventoried_refusal(ctx):
    """Why the user may not delete uninventoried machines, None when he may."""
    login = _login(ctx)
    if user_entity_ids(ctx) is not None and not _has_uninventoried_right(login):
        return "user %s does not have the right" % login
    if not _on_premise():
        return "the installation is not on-premise"
    return None


def _remove_xmpp(item, row, refusal):
    if row is None:
        return _result(item, "refused", "not_found")
    hostname = row["hostname"]
    if row["agenttype"] == "relayserver":
        return _result(item, "refused", "is_relay", hostname)
    if refusal:
        logger.warning("Deletion of uninventoried machine %s refused: %s",
                       hostname or row["id"], refusal)
        return _result(item, "refused", "not_allowed", hostname)
    if row["uuid_inventorymachine"]:
        return _result(item, "refused", "now_inventoried", hostname)
    failed = _cleanup([row], "", False)
    if failed:
        return _result(item, "partial", "cleanup_incomplete", hostname, failed)
    return _result(item, "deleted", "", hostname)


def _trace(login, result, rows):
    name = result["hostname"] or result["ref"]
    ident = result["ref"]
    if result["kind"] == "xmpp" and rows:
        ident = rows[0]["jid"] or ident
    if result["status"] == "deleted":
        message, values = "Machine %s (%s) deleted by %s", (name, ident, login)
    else:
        outcome = ", ".join([result["status"], result["reason"]] + result["failed"])
        message = "Machine %s (%s) not deleted by %s: %s"
        values = (name, ident, login, outcome)
    logger.info(message, *values)
    XmppMasterDatabase().setlogxmpp(
        html.escape(message % values, quote=False), "Inventory", "", 0,
        html.escape(name, quote=False)[:45],
        "Manuel", "", "Inventory | Machine | Deletion", "", "", login[:45])


def delete_machines(selection, with_imaging=False, ctx=None):
    """Remove the selected machines; one result per requested element, in order.

    selection: [{"kind": "glpi", "ref": "UUID<n>"} | {"kind": "xmpp", "ref": "<id>"}]
    with_imaging: also unregister the machine from imaging; honoured for a
    selection of one machine only, and never while GLPI is read-only.
    Returns {"results": [{"kind", "ref", "hostname", "status", "reason", "failed"}]}.
    """
    keys = _normalise(selection)
    with_imaging = with_imaging is True
    if with_imaging and len(keys) != 1:
        logger.warning("Imaging left untouched, %d machines selected", len(keys))
        with_imaging = False
    uuids = sorted({key[1] for _, key in keys if key and key[0] == "glpi"})
    ids = sorted({int(key[1]) for _, key in keys if key and key[0] == "xmpp"})
    by_uuid, by_id = {}, {}
    for row in XmppMasterDatabase().get_machines_for_removal(uuids, ids):
        by_id[row["id"]] = row
        by_uuid.setdefault(row["uuid_inventorymachine"], []).append(row)
    locations = Glpi().getMachinesLocations(uuids) if uuids else {}
    readonly = bool(GlpiConfig("glpi").dbreadonly)
    login = _login(ctx)
    refusal = _uninventoried_refusal(ctx) if ids else None

    results = []
    done = {}
    for item, key in keys:
        rows = []
        if key is None:
            result = _result(item, "refused", "invalid_ref")
        elif key in done:
            result = dict(done[key], failed=list(done[key]["failed"]))
        elif key[0] == "glpi":
            rows = by_uuid.get(key[1], [])
            result = _remove_glpi(ctx, item, key[1], rows, locations, readonly,
                                  with_imaging)
        else:
            row = by_id.get(int(key[1]))
            rows = [row] if row else []
            result = _remove_xmpp(item, row, refusal)
        results.append(result)
        if key in done:
            continue
        if key is not None:
            done[key] = result
        try:
            _trace(login, result, rows)
        except Exception:
            logger.exception("Deletion trace of machine %s not written",
                             result["hostname"] or result["ref"])
    return {"results": results}
