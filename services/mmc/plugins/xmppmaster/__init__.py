# -*- coding: utf-8; -*-
# SPDX-FileCopyrightText: 2016-2023 Siveo <support@siveo.net>
# SPDX-License-Identifier: GPL-3.0-or-later
# file : services/mmc/plugins/xmppmaster/__init__.py

"""
Plugin to manage the interface with xmppmaster
"""

import logging
import os
import re
from mmc.plugins.xmppmaster.config import xmppMasterConfig
from .master.lib.managepackage import apimanagepackagemsc
from mmc.core.version import getMedullaVersion as getVersion, getMedullaRevision as getRevision
import hashlib
import hmac
import json
import secrets
import time
from urllib.parse import urlencode
# gestion context.
from mmc.support.mmctools import (RpcProxyI,
                                  ContextMakerI,
                                  SecurityContext,
                                  EnhancedSecurityContext,
                                  update_filter)

from mmc.plugins.base import (with_xmpp_context,
                              with_optional_xmpp_context,
                              Contexte_XmlRpc_surcharge_info_Glpi)
from pulse2.database.xmppmaster import XmppMasterDatabase
from mmc.plugins.xmppmaster import machine_removal
from pulse2.database.pkgs import PkgsDatabase
from mmc.plugins.msc.database import MscDatabase
from mmc.plugins.glpi.database import Glpi
from pulse2.managers.location import ComputerLocationManager


# from pulse2.database.admin import AdminDatabase

from pulse2.utils import xmlrpcCleanup
import threading
import zlib
import base64
from .master.lib.utils import name_random, file_get_contents
from .xmppmaster import *
from mmc.plugins.xmppmaster.master.agentmaster import (
    XmppSimpleCommand,
    getXmppConfiguration,
    callXmppFunction,
    ObjectXmpp,
    callXmppPlugin,
    callInventory,
    callrestartbymaster,
    callrestartbotbymaster,
    callshutdownbymaster,
    send_message_json,
    callvncchangepermsbymaster,
    callInstallKey,
    callremotecommandshell,
    calllistremotefileedit,
    callscreenlayout,
    callremotecontrolnotify,
    callremotefileeditaction,
    callremoteXmppMonitoring,
)
import inspect


VERSION = "1.0.0"
APIVERSION = "4:1:3"


logger = logging.getLogger()

JID_MACHINE_RE = re.compile(r"[A-Za-z0-9._-]+@[A-Za-z0-9._-]+(/[^\s/@]+)?")

REMOTE_TOKEN_LIFETIME = 60
REMOTE_SCREEN_MAX_COUNT = 16
REMOTE_SCREEN_MAX_SIZE = 16384


def _has_machine_access(ctx, uuidmachine="", jid=""):
    if ctx is None:
        return False
    try:
        target_uuid = str(uuidmachine or "").strip()
        target_jid = str(jid or "").strip()
        if target_uuid and "@" in target_uuid and not target_jid:
            target_jid = target_uuid
            target_uuid = ""
        if not target_uuid and target_jid:
            machine = XmppMasterDatabase().getMachinefromjid(target_jid)
            target_uuid = str(machine.get("uuid_inventorymachine") or "").strip()
        if not target_uuid:
            return False
        if target_uuid[:4].upper() == "UUID":
            target_uuid = "UUID" + target_uuid[4:]
        else:
            target_uuid = "UUID" + target_uuid
        return ComputerLocationManager().doesUserHaveAccessToMachine(ctx, target_uuid)
    except Exception as e:
        logger.error("Unable to verify machine access: %s", e)
        return False


def _normalize_machine_uuid(uuid):
    target_uuid = str(uuid).strip()
    if target_uuid[:4].upper() == "UUID":
        return "UUID" + target_uuid[4:]
    return "UUID" + target_uuid


def _sign_remote_payload(secret, fields):
    payload = {
        "exp": int(time.time()) + REMOTE_TOKEN_LIFETIME,
        "jti": secrets.token_hex(16),
    }
    payload.update(fields)
    b = base64.urlsafe_b64encode(urlencode(payload).encode("utf-8")).decode()
    sig = base64.urlsafe_b64encode(
        hmac.new(secret.encode("utf-8"), b.encode("ascii"), hashlib.sha256).digest()
    ).decode()
    return b + "." + sig


def _sign_remote_token(secret, cid, proto, mid, user, relay):
    return _sign_remote_payload(
        secret,
        {"cid": cid, "proto": proto, "mid": mid, "user": user, "relay": relay},
    )


def _sign_remote_mode_token(secret, mid, user, mode, relay):
    return _sign_remote_payload(
        secret, {"mid": mid, "user": user, "mode": mode, "relay": relay}
    )


def _relay_jid_parts(groupdeploy):
    """XMPP domain and resource of the relay of a machine, None if unreadable."""
    found = re.fullmatch(
        r"[^@/]+@([A-Za-z0-9._-]+)(?:/(.*))?", str(groupdeploy or "")
    )
    if found is None:
        return None
    return found.group(1), found.group(2)


def _guacamole_machine_for_hostname(ctx, hostname):
    """Machine of this hostname if the user may access it, None otherwise."""
    if not isinstance(hostname, str) or not hostname:
        return None
    machine = XmppMasterDatabase().getGuacamoleRelayServerMachineHostname(hostname)
    if not _has_machine_access(
        ctx, uuidmachine=machine.get("uuid_inventorymachine")
    ):
        return None
    return machine


def _notify_remote_control(target_uuid, event):
    """Tells the machine about a remote control event, never raises."""
    try:
        if re.fullmatch(r"UUID[0-9]+", target_uuid) is None:
            return
        jid = XmppMasterDatabase().getjidMachinefromuuid(target_uuid)
        if not jid:
            logger.debug("No jid to notify remote control on %s", target_uuid)
            return
        callremotecontrolnotify(jid, event)
    except Exception as e:
        logger.debug(
            "Remote control notification %s failed for %s: %s", event, target_uuid, e
        )


def _parse_screen_layout(raw):
    """Liste d'ecrans validee a partir de la reponse brute de l'agent, [] sinon."""
    if not raw or not isinstance(raw, (str, bytes)):
        return []
    try:
        answer = json.loads(raw)
    except ValueError:
        return []
    if not isinstance(answer, dict) or "error" in answer:
        return []
    data = answer.get("data")
    if not isinstance(data, dict):
        return []
    screens = data.get("screens")
    if not isinstance(screens, list) or len(screens) > REMOTE_SCREEN_MAX_COUNT:
        return []
    result = []
    for screen in screens:
        if not isinstance(screen, dict):
            return []
        values = [screen.get(key) for key in ("x", "y", "width", "height")]
        if any(type(value) is not int for value in values):
            return []
        x, y, width, height = values
        if x < 0 or y < 0:
            return []
        if not (1 <= width <= REMOTE_SCREEN_MAX_SIZE and 1 <= height <= REMOTE_SCREEN_MAX_SIZE):
            return []
        result.append({"x": x, "y": y, "width": width, "height": height})
    return result


# #############################################################
# PLUGIN GENERAL FUNCTIONS
# #############################################################


def getApiVersion():
    return APIVERSION


def activate():
    """
    Read the plugin configuration, initialize it, and run some tests to ensure
    it is ready to operate.
    """
    logger = logging.getLogger()
    config = xmppMasterConfig("xmppmaster")
    if config.disable:
        logger.warning("Plugin xmppmaster: disabled by configuration.")
        return False
    if not XmppMasterDatabase().activate(config):
        logger.error(
            "Plugin xmppmaster: an error occurred during the database initialization"
        )
        return False
    return True

class ContextMaker(ContextMakerI):
    """
    Fabrique de contextes personnalisés pour XMPP, héritée de ContextMakerI.
    Sert à créer et initialiser un objet de type `EnhancedSecurityContext`.

    Méthodes
    --------
    getContext() :
        Crée et retourne un contexte sécurisé enrichi contenant les informations
        de l'utilisateur et de la requête courante.
    """

    def getContext(self):
        """
        Crée un contexte de type `EnhancedSecurityContext` pour l'utilisateur courant.

        Retourne
        --------
        EnhancedSecurityContext
            Contexte initialisé avec :
              - `userid` : l'identifiant de l'utilisateur courant
              - `request` : la requête associée
              - `session` : la session courante

        Effets de bord
        --------------
        - Écrit des logs de niveau `error` lors de la création du contexte.
        """
        s = EnhancedSecurityContext()
        s.userid = self.userid
        s.request = self.request
        s.session = self.session
        return s

# #############################################################
# xmppmaster MAIN FUNCTIONS [HTTP INTERFACE]
# #############################################################

class RpcProxy(RpcProxyI):
    """
    Proxy RPC pour le module xmppmaster.
    Hérite de RpcProxyI → accès direct à self.request, self.session,
    self.userid et self.currentContext si besoin.
    """
    def getlinelogssession(self, sessionxmpp):
        return XmppMasterDatabase().getlinelogssession(sessionxmpp)

    def getListPackages(self):
        resultnamepackage = []
        base_path = "/var/lib/pulse2/packages/"

        for d in os.listdir(base_path):
            package_path = os.path.join(base_path, d)

            # Vérifie que c'est un dossier
            if not os.path.isdir(package_path):
                continue

            json_path = os.path.join(package_path, "xmppdeploy.json")

            # Vérifie que le fichier existe
            if not os.path.isfile(json_path):
                continue

            # Lecture du JSON
            try:
                with open(json_path, "r") as fichier:
                    session = json.load(fichier)
                    resultnamepackage.append(session["info"]["name"])
            except Exception as e:
                print(f"Erreur avec {json_path}: {e}")

        return resultnamepackage


    def set_simple_log(self, textinfo, sessionxmppmessage, typelog, priority, who):
        return XmppMasterDatabase().logtext(
            textinfo,
            sessionname=sessionxmppmessage,
            type=typelog,
            priority=priority,
            who=who,
        )


    def updatedeploystate(self, sessionxmppmessage, status):
        return XmppMasterDatabase().updatedeploystate(sessionxmppmessage, status)


    def adddeployabort(self,
        idcommand,
        jidmachine,
        jidrelay,
        host,
        inventoryuuid,
        uuidpackage,
        state,
        sessionid,
        user,
        login,
        title,
        group_uuid,
        startcmd,
        endcmd,
        macadress,
    ):
        return XmppMasterDatabase().adddeploy(
            idcommand,
            jidmachine,
            jidrelay,
            host,
            inventoryuuid,
            uuidpackage,
            state,
            sessionid,
            user,
            login,
            title,
            group_uuid,
            startcmd,
            endcmd,
            macadress,
        )



    @with_optional_xmpp_context
    def get_list_ars_from_sharing(self, sharings, start, limit, userlogin, filter,ctx=None):
        """
        Récupère la liste des ARS (Administrations Régionales/Serveurs) accessibles
        à partir des droits de partage et des règles de cluster pour un utilisateur donné.

        Cette fonction combine plusieurs sources pour déterminer les ARS :
        - Les ARS provenant directement des partages (`sharings`) où l'utilisateur a
        un droit de lecture ('r').
        - Les ARS étendus via les règles globales du cluster pour le login utilisateur.

        Pour chaque ARS identifié, des statistiques sont récupérées concernant les machines
        associées (inventoriées, non inventoriées, types de machines, etc.).

        Paramètres
        ----------
        sharings : list of dict
            Liste des partages contenant au minimum les clés 'ars_id' et 'permission'.
        start : int
            Offset pour la pagination des ARS.
        limit : int
            Nombre maximal de ARS à retourner.
        userlogin : str
            Login de l'utilisateur pour lequel les ARS étendus doivent être recherchés.
        filter : str
            Filtre optionnel sur le nom ou d'autres critères d'ARS.
        ctx : optional
            Contexte XMPP (non utilisé directement ici, mais conservé pour compatibilité).

        Retourne
        -------
        dict
            Dictionnaire contenant :
            - 'total' : nombre total d'ARS après filtrage
            - 'datas' : dictionnaire des ARS avec les statistiques par ARS
            - 'partielcount' : nombre d'ARS réellement retournés après la pagination
    """
        # logger.error("CTX %s" % ctx.get_session_info())
        # logger.error("CTX DIR %s" % dir(ctx))
        # logger.error("CTX ctx.__dict__ %s" % ctx.__dict__)
        # session_info = ctx.get_session_info()
        # ctxa = session_info['contexts']['xmppmaster']
        # logger.error(vars(ctxa))   # ou ctxa.__dict__

        listidars = []
        arslistextend = []
        objsearch = {}
        if userlogin != "":
            objsearch["login"] = userlogin
            arslistextend = PkgsDatabase().pkgs_search_ars_list_from_cluster_rules(
                objsearch
            )
            # on utilise la table rules global pour etendre ou diminuer les droits d'admins sur les ars.

        for share in sharings:
            if "r" in share["permission"]:
                listidars.append(share["ars_id"])
        if arslistextend:
            listidars.extend([x[0] for x in arslistextend])
        ars_list = {}
        ars_list = XmppMasterDatabase().get_ars_list_belongs_cluster(
            listidars, start, limit, filter
        )
        if not ars_list or ars_list["count"] == 0:
            res = {"total": 0, "datas": {}, "partielcount": 0}
            return res

        stat_ars_machine = XmppMasterDatabase(
        ).get_stat_ars_machine(ars_list["jid_from_relayserver"])
        ars_list["total_machines"] = []
        ars_list["uninventoried"] = []
        ars_list["publicclass"] = []
        ars_list["nblinuxmachine"] = []
        ars_list["inventoried_online"] = []
        ars_list["mach_on"] = []
        ars_list["uninventoried_online"] = []
        ars_list["nbmachinereconf"] = []
        ars_list["kioskon"] = []
        ars_list["inventoried"] = []
        ars_list["nbdarwin"] = []
        ars_list["kioskoff"] = []
        ars_list["bothclass"] = []
        ars_list["privateclass"] = []
        ars_list["mach_off"] = []
        ars_list["inventoried_offline"] = []
        ars_list["with_uuid_serial"] = []
        ars_list["nb_OU_mach"] = []
        ars_list["uninventoried_offline"] = []
        ars_list["nbwindows"] = []
        ars_list["nb_ou_user"] = []
        for jid in ars_list["jid_from_relayserver"]:
            if jid in stat_ars_machine:
                ars_list["total_machines"].append(
                    stat_ars_machine[jid]["nbmachine"])
                ars_list["uninventoried"].append(
                    stat_ars_machine[jid]["uninventoried"])
                ars_list["publicclass"].append(
                    stat_ars_machine[jid]["publicclass"])
                ars_list["nblinuxmachine"].append(
                    stat_ars_machine[jid]["nblinuxmachine"])
                ars_list["inventoried_online"].append(
                    stat_ars_machine[jid]["inventoried_online"]
                )
                ars_list["mach_on"].append(stat_ars_machine[jid]["mach_on"])
                ars_list["uninventoried_online"].append(
                    stat_ars_machine[jid]["uninventoried_online"]
                )
                ars_list["nbmachinereconf"].append(
                    stat_ars_machine[jid]["nbmachinereconf"])
                ars_list["kioskon"].append(stat_ars_machine[jid]["kioskon"])
                ars_list["inventoried"].append(
                    stat_ars_machine[jid]["inventoried"])
                ars_list["nbdarwin"].append(stat_ars_machine[jid]["nbdarwin"])
                ars_list["kioskoff"].append(stat_ars_machine[jid]["kioskoff"])
                ars_list["bothclass"].append(stat_ars_machine[jid]["bothclass"])
                ars_list["privateclass"].append(
                    stat_ars_machine[jid]["privateclass"])
                ars_list["mach_off"].append(stat_ars_machine[jid]["mach_off"])
                ars_list["inventoried_offline"].append(
                    stat_ars_machine[jid]["inventoried_offline"]
                )
                ars_list["with_uuid_serial"].append(
                    stat_ars_machine[jid]["with_uuid_serial"]
                )
                ars_list["nb_OU_mach"].append(stat_ars_machine[jid]["nb_OU_mach"])
                ars_list["uninventoried_offline"].append(
                    stat_ars_machine[jid]["uninventoried_offline"]
                )
                ars_list["nbwindows"].append(stat_ars_machine[jid]["nbwindows"])
                ars_list["nb_ou_user"].append(stat_ars_machine[jid]["nb_ou_user"])
            else:
                ars_list["total_machines"].append(0)
                ars_list["uninventoried"].append(0)
                ars_list["publicclass"].append(0)
                ars_list["nblinuxmachine"].append(0)
                ars_list["inventoried_online"].append(0)
                ars_list["mach_on"].append(0)
                ars_list["uninventoried_online"].append(0)
                ars_list["nbmachinereconf"].append(0)
                ars_list["kioskon"].append(0)
                ars_list["inventoried"].append(0)
                ars_list["nbdarwin"].append(0)
                ars_list["kioskoff"].append(0)
                ars_list["bothclass"].append(0)
                ars_list["privateclass"].append(0)
                ars_list["mach_off"].append(0)
                ars_list["inventoried_offline"].append(0)
                ars_list["with_uuid_serial"].append(0)
                ars_list["nb_OU_mach"].append(0)
                ars_list["uninventoried_offline"].append(0)
                ars_list["nbwindows"].append(0)
                ars_list["nb_ou_user"].append(0)

        res = {
            "total": ars_list["count"],
            "datas": ars_list,
            "partielcount": len(ars_list["jid"]),
        }
        return res


    def updatedeploystate1(self, sessionxmppmessage, status):
        return XmppMasterDatabase().updatedeploystate1(sessionxmppmessage, status)


    def getstepdeployinsession(self,sessionname):
        return XmppMasterDatabase().getstepdeployinsession(sessionname)

    #
    # def setlogxmpp(self,
    #     text, type, sessionname, priority, who,
    #     how, why, module, action, touser, fromuser
    # ):
    #     if sessionname.startswith("update"):
    #         type = "update"
    #     return XmppMasterDatabase().setlogxmpp(
    #         text,
    #         type,
    #         sessionname,
    #         priority,
    #         who,
    #         how,
    #         why,
    #         module,
    #         action,
    #         touser,
    #         fromuser,
    #     )


    def setlogxmpp(self,
        text, type, sessionname, priority, who, how, why, module, action, touser, fromuser
    ):
        return XmppMasterDatabase().setlogxmpp(
            text,
            type,
            sessionname,
            priority,
            who,
            how,
            why,
            module,
            action,
            touser,
            fromuser,
        )


    @with_optional_xmpp_context
    def getLogxmpp(
        self,
        start_date,
        end_date,
        typelog,
        action,
        module,
        user,
        how,
        who,
        why,
        headercolumn,
        ctx=None,
    ):
        if typelog == "None" and action == "None" and module == "None" and start_date == "":
            return []
        if typelog == "None":
            typelog == ""
        if module == "None":
            module == ""
        if action == "None":
            action == ""
        if ctx is None:
            return {"data": []}
        if getattr(ctx, "userid", None) == "root":
            entity_ids = None
        else:
            session_info = ctx.get_session_info()
            entity_ids = session_info.get("mondict", {}).get("liste_entities_user", [])
            if not entity_ids:
                return {"data": []}
        return XmppMasterDatabase().getLogxmpp(
            start_date,
            end_date,
            typelog,
            action,
            module,
            user,
            how,
            who,
            why,
            headercolumn,
            entity_ids,
        )

    @with_optional_xmpp_context
    def get_machines_list(self, start, end, filter, ctx=None):
        filter = update_filter(filter, ctx.get_session_info()['mondict']['liste_entities_user'])
        return XmppMasterDatabase().get_machines_list(start,
                                                      end, filter)



    @with_optional_xmpp_context
    def callInventoryinterface(self, uuid, ctx=None):
        if not _has_machine_access(ctx, uuidmachine=uuid):
            return "access denied"
        jid = XmppMasterDatabase().getjidMachinefromuuid(uuid)
        if jid != "":
            callInventory(jid)
            return jid
        else:
            logging.getLogger().error("for machine %s : jid xmpp missing" % uuid)
            return "jid missing"

    @with_optional_xmpp_context
    def get_computer_count_for_dashboard(self, ctx=None):
        """Get the count of inventoried/uninventoried machines for dashboard

        Params:
            - self RpcProxy : Object Instance
            - ctx Contexte_XmlRpc_surcharge_info_Glpi (default=None) : The user context to get his entities list

        Return dict containing the machines counts.
        """
        entities = []
        infos=ctx.get_session_info()['mondict']
        if 'liste_entities_user' in infos:
            entities = infos['liste_entities_user']
        return xmlrpcCleanup(XmppMasterDatabase().get_computer_count_for_dashboard(entities))

    @with_optional_xmpp_context
    def get_count_success_rate_for_dashboard(self, ctx=None):
        infos=ctx.get_session_info()['mondict']
        entities = []
        if 'liste_entities_user' in infos:
            entities = infos['liste_entities_user']

        result = XmppMasterDatabase().get_count_success_rate_for_dashboard(entities)
        return result

    @with_optional_xmpp_context
    def get_count_total_deploy_for_dashboard(self, ctx=None):
        infos=ctx.get_session_info()['mondict']
        entities = []
        if 'liste_entities_user' in infos:
            entities = infos['liste_entities_user']
        result = XmppMasterDatabase().get_count_total_deploy_for_dashboard(entities)
        return result

    @with_optional_xmpp_context
    def get_count_agent_for_dashboard(self, ctx=None):
        infos=ctx.get_session_info()['mondict']
        entities = []
        if 'liste_entities_user' in infos:
            entities = infos['liste_entities_user']
        result = XmppMasterDatabase().get_count_agent_for_dashboard(entities)
        return result

    @with_optional_xmpp_context
    def getCommand_action_time(self, during_the_last_seconds, start, stop, filt, ctx=None):
        infos = ctx.get_session_info()['mondict']
        entities = infos.get('liste_entities_user', [])
        return XmppMasterDatabase().getCommand_action_time(
            during_the_last_seconds, start, stop, filt, entities
        )



    def getPresenceuuid(self, uuid):
        return XmppMasterDatabase().getPresenceuuid(uuid)


    def getPresenceuuids(self, uuids):
        return XmppMasterDatabase().getPresenceuuids(uuids)


    # topology


    def topologypulse(self):
        return XmppMasterDatabase().topologypulse()


    def getMachinefromjid(self, jid):
        return XmppMasterDatabase().getMachinefromjid(jid)


    def getMachinefromuuid(self, uuid):
        return XmppMasterDatabase().getMachinefromuuid(uuid)


    def getRelayServerfromjid(self, jid):
        return XmppMasterDatabase().getRelayServerfromjid(jid)


    def getlistcommandforuserbyos(self,
        login, osname=None, min=None, max=None, filt=None, edit=None
    ):
        if osname == "":
            osname = None
        if min == "":
            min = None
        if max == "":
            max = None
        if filt == "":
            filt = None
        if edit == "":
            edit = None

        return XmppMasterDatabase().getlistcommandforuserbyos(
            login, osname=osname, min=min, max=max, filt=filt, edit=edit
        )


    def delQa_custom_command(self, login, name, osname):
        return XmppMasterDatabase().delQa_custom_command(login, name, osname)


    def create_Qa_custom_command(self, login, osname, namecmd, customcmd, description):
        return XmppMasterDatabase().create_Qa_custom_command(
            login, osname, namecmd, customcmd, description
        )


    def updateName_Qa_custom_command(self, login, osname, namecmd, customcmd, description, old_namecmd=""):
        if not old_namecmd:
            old_namecmd = namecmd
        return XmppMasterDatabase().updateName_Qa_custom_command(
            login, osname, namecmd, customcmd, description, old_namecmd
        )


    def getGuacamoleRelayServerMachineUuid(self, uuid):
        return XmppMasterDatabase().getGuacamoleRelayServerMachineUuid(uuid)


    @with_optional_xmpp_context
    def getRemoteControlToken(self, uuid, cux_type, ctx=None):
        if not _has_machine_access(ctx, uuidmachine=uuid):
            return False
        secret = xmppMasterConfig("xmppmaster").remote_token_secret
        if not secret:
            return {"token": "", "tunnel": ""}
        proto = str(cux_type or "").strip().lower()
        if proto not in ("vnc", "rdp", "ssh"):
            return False
        target_uuid = _normalize_machine_uuid(uuid)
        machine = XmppMasterDatabase().getGuacamoleConnectionMachine(
            target_uuid, proto
        )
        if not machine:
            return False
        try:
            cid = int(machine["idguacamole"])
        except (TypeError, ValueError):
            return False
        relay = _relay_jid_parts(machine["groupdeploy"])
        if relay is None:
            return False
        token = _sign_remote_token(
            secret, cid, proto, machine["id"], ctx.userid, relay[0]
        )
        logger.info(
            "Remote control token issued to %s for machine %s (%s)",
            ctx.userid,
            target_uuid,
            proto,
        )
        if proto == "vnc":
            _notify_remote_control(target_uuid, "observe")
        if relay[1] == "mainrelay":
            return {"token": token, "tunnel": "/medulla-remote/tunnel"}
        return {"token": token, "tunnel": "/medulla-remote-%s/tunnel" % relay[0]}


    @with_optional_xmpp_context
    def setRemoteControlMode(self, uuid, mode, ctx=None):
        if mode not in ("observe", "control", "end"):
            return False
        if not _has_machine_access(ctx, uuidmachine=uuid):
            return False
        target_uuid = _normalize_machine_uuid(uuid)
        machine = XmppMasterDatabase().getGuacamoleConnectionMachine(
            target_uuid, "vnc"
        )
        if not machine:
            return False
        secret = xmppMasterConfig("xmppmaster").remote_token_secret
        signed = mode != "end" and bool(secret)
        relay = _relay_jid_parts(machine["groupdeploy"])
        if signed and relay is None:
            return False
        _notify_remote_control(target_uuid, mode)
        logger.info(
            "Remote control mode %s set by %s for machine %s",
            mode,
            ctx.userid,
            target_uuid,
        )
        if not signed:
            return {"token": ""}
        return {
            "token": _sign_remote_mode_token(
                secret, machine["id"], ctx.userid, mode, relay[0]
            )
        }


    @with_optional_xmpp_context
    def getRemoteScreenLayout(self, uuid, ctx=None):
        if not _has_machine_access(ctx, uuidmachine=uuid):
            return []
        target_uuid = _normalize_machine_uuid(uuid)
        if re.fullmatch(r"UUID[0-9]+", target_uuid) is None:
            return []
        jid = XmppMasterDatabase().getjidMachinefromuuid(target_uuid)
        if not jid:
            return []
        try:
            answer = callscreenlayout(jid)
        except Exception as e:
            logger.debug("Screen layout request failed for %s: %s", target_uuid, e)
            return []
        screens = _parse_screen_layout(answer)
        if not screens:
            logger.debug("No screen layout from machine %s", target_uuid)
        return screens


    @with_optional_xmpp_context
    def getGuacamoleRelayServerMachineHostnameProto(self, hostname, ctx=None):
        machine = _guacamole_machine_for_hostname(ctx, hostname)
        if machine is None:
            return False
        result = {
            "machine": machine,
            "proto": XmppMasterDatabase().getGuacamoleIdForHostname(hostname),
        }
        return result


    @with_optional_xmpp_context
    def getGuacamoleRelayServerMachineHostname(self, hostname, ctx=None):
        machine = _guacamole_machine_for_hostname(ctx, hostname)
        if machine is None:
            return False
        return machine


    def getGuacamoleidforUuid(self, uuid):
        return XmppMasterDatabase().getGuacamoleidforUuid(uuid)


    @with_optional_xmpp_context
    def getGuacamoleIdForHostname(self, hostname, ctx=None):
        if _guacamole_machine_for_hostname(ctx, hostname) is None:
            return False
        return XmppMasterDatabase().getGuacamoleIdForHostname(hostname)


    def getListPresenceAgent(self):
        return json.dumps(ObjectXmpp().presencedeployment, encoding="latin1")


    def getListPresenceMachine(self):
        return XmppMasterDatabase().getListPresenceMachine()


    def getCountPresenceMachine(self):
        return XmppMasterDatabase().getCountPresenceMachine()


    def getjidMachinefromuuid(self, uuid):
        return XmppMasterDatabase().getjidMachinefromuuid(uuid)


    def getListPresenceRelay(self):
        return XmppMasterDatabase().getListPresenceRelay()


    def deploylog(self, uuidinventory, nblastline):
        return XmppMasterDatabase().deploylog(uuidinventory, nblastline)


    def addlogincommand(self,
        login,
        commandid,
        grpid,
        nb_machine_in_grp,
        instructions_nb_machine_for_exec,
        instructions_datetime_for_exec,
        parameterspackage,
        rebootrequired,
        shutdownrequired,
        limit_rate_ko,
        params,
    ):
        return XmppMasterDatabase().addlogincommand(
            login,
            commandid,
            grpid,
            nb_machine_in_grp,
            instructions_nb_machine_for_exec,
            instructions_datetime_for_exec,
            parameterspackage,
            rebootrequired,
            shutdownrequired,
            limit_rate_ko,
            params,
        )


    def update_login_command(self,
        login,
        commandid,
        grpid,
        nb_machine_in_grp,
        instructions_nb_machine_for_exec,
        instructions_datetime_for_exec,
        parameterspackage,
        rebootrequired,
        shutdownrequired,
        limit_rate_ko,
        params,
    ):
        return XmppMasterDatabase().update_login_command(
            login,
            commandid,
            grpid,
            nb_machine_in_grp,
            instructions_nb_machine_for_exec,
            instructions_datetime_for_exec,
            parameterspackage,
            rebootrequired,
            shutdownrequired,
            limit_rate_ko,
            params,
        )


    def loginbycommand(self, commandid):
        return XmppMasterDatabase().loginbycommand(commandid)


    def getdeployfromcommandid(self, command_id, uuid):
        return XmppMasterDatabase().getdeployfromcommandid(command_id, uuid)


    def getdeployfromcommandid_for_convergence(self, command_id, uuid):
        return XmppMasterDatabase().getdeployfromcommandid_for_convergence(command_id, uuid)


    def getdeployment_cmd_and_title(self, command_id, title, search_filter="", start=0, limit=-1):
        """
        Get the list of deploys based on the command_id and title of the packages.

        Arg:
            sesion: The SQL Alchemy session
            command_id: The id the package
            title: Name of the package
            search_filter: Used filters in the web page
            start: Number of the first package to show.
            limit: Maximum number of deploys sent at once.

        Return:
            It returns the list of the deploys

        """
        return XmppMasterDatabase().getdeployment_cmd_and_title(
            command_id, title, search_filter, start, limit
        )


    def getdeployment_cmd_and_title_for_convergence(self, command_id,
                                                    title, search_filter="", start=0, limit=-1):
        """
        Get the list of deploys based on the command_id and title of the packages for convergence.

        Arg:
            sesion: The SQL Alchemy session
            command_id: The id the package
            title: Name of the package
            search_filter: Used filters in the web page
            start: Number of the first package to show.
            limit: Maximum number of deploys sent at once.

        Return:
            It returns the list of the deploys

        """
        return XmppMasterDatabase().getdeployment_cmd_and_title_for_convergence(
            command_id, title, search_filter, start, limit
        )


    def getstatdeploy_from_command_id_and_title(self, command_id, title):
        """
        Retrieve the deploy statistics based on the command_id and name
        Args:
            session: The SQL Alchemy session
            command_id: id of the deploy
            title: The name of deploy
        Return:
            It returns the number of machines per status.
        """
        return XmppMasterDatabase().getstatdeploy_from_command_id_and_title(
            command_id, title
        )


    def getstatdeploy_from_command_id_and_title_for_convergence(self, command_id, title):
        """
        Retrieve the deploy statistics based on the command_id and name for convergence
        Args:
            session: The SQL Alchemy session
            command_id: id of the deploy
            title: The name of deploy
        Return:
            It returns the number of machines per status.
        """
        return XmppMasterDatabase().getstatdeploy_from_command_id_and_title_for_convergence(
            command_id, title
        )


    def getdeployment(self, command_id, filter="", start=0, limit=-1):
        return XmppMasterDatabase().getdeployment(command_id, filter, start, limit)


    def getstatdeployfromcommandidstartdate(self, command_id, datestart):
        return XmppMasterDatabase().getstatdeployfromcommandidstartdate(
            command_id, datestart
        )


    def get_machine_stop_deploy(self, cmdid, uuid):
        result = XmppMasterDatabase().get_machine_stop_deploy(cmdid, uuid)
        if result:
            msg_stop_deploy = {
                "action": "enddeploy",
                "sessionid": result["sessionid"],
                "data": {"typerequest": "bansessionid"},
                "ret": 0,
                "base64": False,
            }
            self.updatedeploystate(result["sessionid"],
                            "ABORT DEPLOYMENT CANCELLED BY USER")
            if "jid_relay" in result and result["jid_relay"] != "fake_jidrelay":
                send_message_json(result["jid_relay"], msg_stop_deploy)
            if "jidmachine" in result and result["jidmachine"] != "fake_jidmachine":
                send_message_json(result["jidmachine"], msg_stop_deploy)
            return True
        return False


    def get_group_stop_deploy(self, grpid, cmdid):
        result = XmppMasterDatabase().get_group_stop_deploy(grpid, cmdid)
        msg_stop_deploy = {
            "action": "enddeploy",
            "sessionid": "",
            "data": {"typerequest": "bansessionid"},
            "ret": 0,
            "base64": False,
        }
        # filtre: on ignore les machines déjà en succès
        for machine in (m for m in result.get("objectdeploy", [])
                        if str(m.get("state", "")).strip().upper() != "DEPLOYMENT SUCCESS"):
            msg_stop_deploy["sessionid"] = machine["sessionid"]
            self.updatedeploystate1(machine["sessionid"], "ABORT DEPLOYMENT CANCELLED BY USER")
            if "jidmachine" in machine and machine["jidmachine"] != "fake_jidmachine":
                send_message_json(machine["jidmachine"], msg_stop_deploy)
            if "jid_relay" in machine and machine["jid_relay"] != "fake_jidrelay":
                arscluster = XmppMasterDatabase().getRelayServerofclusterFromjidars(machine["jid_relay"])
                for t in arscluster:
                    send_message_json(t, msg_stop_deploy)
        return True


    def getlinelogswolcmd(self, idcommand, uuid):
        return XmppMasterDatabase().getlinelogswolcmd(idcommand, uuid)


    def getdeploybyuserlen(self, login, typedeploy="command"):
        if not login:
            login = None
        return XmppMasterDatabase().getdeploybyuserlen(login, typedeploy)


    def get_deploy_for_machine(self,
        uuidinventory, state, intervalsearch, minimum, maximum, filt, typedeploy="command"
    ):
        """
        This function is used to retrieve the deploy of a user.
        Args:
            uuidinventory: The login of the user
            state: The state of the deploy. (Started, Error, etc. ).
            intervalsearch: The interval on which we search the deploys.
            minimum: Minimum value ( for pagination )
            maximum: Maximum value ( for pagination )
            filt: Filter of the search
        Returns:
            It returns all the deployement for a machine.
        """
        return XmppMasterDatabase().get_deploy_for_machine(
            uuidinventory, state, intervalsearch, minimum, maximum, filt, typedeploy
        )


    def get_deploy_from_group(self,
        gid, state, intervalsearch, minimum, maximum, filt, typedeploy="command"
    ):
        """
        This function is used to retrieve the deploy of a machine's group.
        Args:
            session: The SQL Alchemy session
            group_uuid: The login of the user
            state: The state of the deploy. (Started, Error, etc. ).
            intervalsearch: The interval on which we search the deploys.
            minimum: Minimum value ( for pagination )
            maximum: Maximum value ( for pagination )
            filt: Filter of the search
        Returns:
            It returns all the deployement of a group.
        """
        return XmppMasterDatabase().get_deploy_from_group(
            gid, state, intervalsearch, minimum, maximum, filt, typedeploy
        )


    def delDeploybygroup(self, numgrp):
        return XmppMasterDatabase().delDeploybygroup(numgrp)


    def get_deploy_by_team_member(self,
        login,
        state,
        intervalsearch,
        minimum=None,
        maximum=None,
        filt=None,
        typedeploy="command",
    ):
        """
        This function is used to retrieve the deployements of a team.
        This team is found based on the login of a member.

        Args:
            session: The SQL Alchemy session
            login: The login of the user
            state: State of the deployment (Started, Error, etc.)
            intervalsearch: The interval on which we search the deploys.
            minimum: Minimum value ( for pagination )
            maximum: Maximum value ( for pagination )
            filt: Filter of the search
            Returns:
                It returns all the deployement done by a specific team.
                It can be done by time search too.
        """

        if minimum == "":
            minimum = None
        if maximum == "":
            maximum = None
        if filt == "":
            filt = None
        return XmppMasterDatabase().get_deploy_by_team_member(
            login, state, intervalsearch, minimum, maximum, filt, typedeploy
        )


    def get_deploy_by_team_member_for_convergence(self,
        login,
        state,
        intervalsearch,
        minimum=None,
        maximum=None,
        filt=None,
        typedeploy="command",
    ):
        """
        This function is used to retrieve the deployements of a team.
        This team is found based on the login of a member.

        Args:
            session: The SQL Alchemy session
            login: The login of the user
            state: State of the deployment (Started, Error, etc.)
            intervalsearch: The interval on which we search the deploys.
            minimum: Minimum value ( for pagination )
            maximum: Maximum value ( for pagination )
            filt: Filter of the search
            Returns:
                It returns all the deployement done by a specific team.
                It can be done by time search too.
        """

        if minimum == "":
            minimum = None
        if maximum == "":
            maximum = None
        if filt == "":
            filt = None
        return XmppMasterDatabase().get_deploy_by_team_member_for_convergence(
            login, state, intervalsearch, minimum, maximum, filt, typedeploy
        )


    def get_deploy_inprogress_by_team_member(self,
        login, intervalsearch, minimum=None, maximum=None, filt=None, typedeploy="command"
    ):
        """
        This function is used to retrieve not yet done deployements of a team.
        This team is found based on the login of a member.

        Args:
            login: The login of the user
            intervalsearch: The interval on which we search the deploys.
            minimum: Minimum value ( for pagination )
            maximum: Maximum value ( for pagination )
            filt: Filter of the search
            Returns:
                It returns all the deployement not yet started of a specific team.
                It can be done by time search too.
        """

        if minimum == "":
            minimum = None
        if maximum == "":
            maximum = None
        if filt == "":
            filt = None
        # call xmppmaster search users list of team
        pulse_usersidlist = XmppMasterDatabase().get_teammembers_from_login(login)
        # call msc search no deploy
        return MscDatabase().get_deploy_inprogress_by_team_member(
            pulse_usersidlist, intervalsearch, minimum, maximum, filt, typedeploy
        )


    def get_deploy_xmpp_teamscheduler(self, login, minimum=None, maximum=None, filt=None):
        """
        This function is used to retrieve the depoyement from a team.
        Args:
            login: The login of the user
            minimum: Minimum value ( for pagination )
            maximum: Maximum value ( for pagination )
            filt: Filter of the search
        Returns:
            It returns the deploys of a team. Defined by the login of one user of this team.
        """

        if minimum == "":
            minimum = None
        if maximum == "":
            maximum = None
        if filt == "":
            filt = None

        pulse_usersidlist = XmppMasterDatabase().get_teammembers_from_login(login)
        result = MscDatabase().deployxmppscheduler(
            pulse_usersidlist, minimum, maximum, filt
        )
        return result


    def get_deploy_by_team_finished(self,
        login, intervalsearch, minimum=None, maximum=None, filt=None, typedeploy="command"
    ):
        """
        This function is used to retrieve all the deployments done by a team.
        Args:
            login: The login of the user
            intervalsearch: The interval on which we search the deploys.
            minimum: Minimum value ( for pagination )
            maximum: Maximum value ( for pagination )
            filt: Filter of the search
        Returns:
            It returns all the deployment done by a team
        """
        if minimum == "":
            minimum = None
        if maximum == "":
            maximum = None
        pulse_usersidlist = XmppMasterDatabase().get_teammembers_from_login(login)
        return XmppMasterDatabase().get_deploy_by_user_finished(
            pulse_usersidlist, intervalsearch, minimum, maximum, filt, typedeploy
        )


    def get_deploy_by_user_with_interval(self,
        login,
        state,
        intervalsearch,
        minimum=None,
        maximum=None,
        filt=None,
        typedeploy="command",
    ):
        """
        This function is used to retrive the recent deployment done by a user.

        Args:
            login: The login of the user
            intervalsearch: The interval on which we search the deploys.
            minimum: Minimum value ( for pagination )
            maximum: Maximum value ( for pagination )
            filt: Filter of the search

        Returns:
            It returns all the deployment done by a user.
            If intervalsearch is not used it is by default in the last 24 hours."""
        if minimum == "":
            minimum = None
        if maximum == "":
            maximum = None
        if filt == "":
            filt = None
        return XmppMasterDatabase().get_deploy_by_user_with_interval(
            login, state, intervalsearch, minimum, maximum, filt, typedeploy
        )


    def get_deploy_convergence(self,
        login,
        intervalsearch,
        minimum=None,
        maximum=None,
        filt=None,
        typedeploy="command"
    ):
        if minimum == "":
            minimum = None
        if maximum == "":
            maximum = None
        return XmppMasterDatabase().get_deploy_convergence(
            login, intervalsearch, minimum, maximum, filt, typedeploy
        )


    def get_deploy_by_user_finished(self,
        login, intervalsearch, minimum=None, maximum=None, filt=None, typedeploy="command"
    ):
        """
        This function is used to retrieve all the deployments done by a user (or a team).

        Args:
            login: The login of the user
            state: State of the deployment (Started, Error, etc.)
            intervalsearch: The interval on which we search the deploys.
            minimum: Minimum value ( for pagination )
            maximum: Maximum value ( for pagination )
            filt: Filter of the search
        Returns:
            There is 3 scenario.
                If login is empty, this returns all the past deploys for everyone
                If login is a string, this returns all the past deploys for this user
                If login is a list, this returns all the past deploys for the group this user belong to.
        """
        if minimum == "":
            minimum = None
        if maximum == "":
            maximum = None
        return XmppMasterDatabase().get_deploy_by_user_finished(
            login, intervalsearch, minimum, maximum, filt, typedeploy
        )


    def getdeploybyuser(self, login, numrow, offset, typedeploy="command"):
        if not numrow:
            numrow = None
        if not offset:
            offset = None
        return XmppMasterDatabase().getdeploybyuser(login, numrow, offset, typedeploy)


    def getshowmachinegrouprelayserver(self):
        def Nonevalue(x):
            if x == None:
                return ""
            else:
                return x

        machinelist = XmppMasterDatabase().showmachinegrouprelayserver()
        array = []
        for t in machinelist:
            z = [Nonevalue(x) for x in list(t)]
            ob = {
                "jid": z[0],
                "type": z[1],
                "os": z[2],
                "rsdeploy": z[3],
                "hostname": z[4],
                "uuid": z[5],
                "ip": z[6],
                "subnet": z[7],
            }
            array.append(ob)
        return array


    def get_qaction(self, groupname, user, grp, completename):
        return XmppMasterDatabase().get_qaction(groupname, user, grp, completename)


    def setCommand_qa(self,
        command_name,
        command_action,
        command_login,
        command_grp="",
        command_machine="",
        command_os="",
        jid="",
    ):
        return XmppMasterDatabase().setCommand_qa(
            command_name,
            command_action,
            command_login,
            command_grp,
            command_machine,
            command_os,
            jid,
        )



    def setCommand_action(self,
        target, command_id, sessionid, command_result, typemessage, jid=""
    ):
        return XmppMasterDatabase().setCommand_action(
            target, command_id, sessionid, command_result, typemessage, jid
        )


    def _has_quick_action_target_access(self, ctx, uuidmachine='', jid=''):
        return _has_machine_access(ctx, uuidmachine, jid)

    @with_optional_xmpp_context
    def getCommand_qa_by_cmdid(self, cmdid, uuidmachine='', jid='', ctx=None):
        if not self._has_quick_action_target_access(ctx, uuidmachine, jid):
            return {}
        if uuidmachine:
            target_uuid = str(uuidmachine).strip()
            if target_uuid[:4].upper() == 'UUID':
                target_uuid = 'UUID' + target_uuid[4:]
            else:
                target_uuid = 'UUID' + target_uuid
            target_results = XmppMasterDatabase().getQAforMachine(cmdid, target_uuid)
        else:
            target_results = XmppMasterDatabase().getQAforMachineByJid(cmdid, jid)
        if not target_results:
            return {}
        return XmppMasterDatabase().getCommand_qa_by_cmdid(cmdid)

    @with_optional_xmpp_context
    def getQAforMachine(self, cmd_id, uuidmachine, ctx=None):
        if not self._has_quick_action_target_access(ctx, uuidmachine):
            return []
        target_uuid = str(uuidmachine).strip()
        if target_uuid[:4].upper() == 'UUID':
            target_uuid = 'UUID' + target_uuid[4:]
        else:
            target_uuid = 'UUID' + target_uuid
        return XmppMasterDatabase().getQAforMachine(cmd_id, target_uuid)

    @with_optional_xmpp_context
    def getQAforMachineByJid(self, cmd_id, jid, ctx=None):
        if not self._has_quick_action_target_access(ctx, jid=jid):
            return []
        resultdata = XmppMasterDatabase().getQAforMachineByJid(cmd_id, jid)
        if resultdata and resultdata[0][3] == "result":
            # encode 64 str? to transfer xmlrpc if string with sequence escape
            resultdata[0][4] = base64.b64encode(resultdata[0][4])
        return resultdata

    @with_optional_xmpp_context
    def runXmppAsyncCommand(self, cmd, infomachine, ctx=None):
        if ctx is None or not isinstance(infomachine, dict):
            return False
        if not isinstance(cmd, str) or not cmd.strip():
            return False

        requested_uuid = str(
            infomachine.get("uuid_inventorymachine") or ""
        ).strip()
        requested_jid = str(infomachine.get("jid") or "").strip()
        if requested_uuid[:4].upper() == "UUID":
            requested_uuid = "UUID" + requested_uuid[4:]

        database = XmppMasterDatabase()
        if requested_uuid:
            machine = database.getMachinefromuuid(requested_uuid)
        elif requested_jid:
            machine = database.getMachinefromjid(requested_jid)
        else:
            return False

        if not isinstance(machine, dict):
            return False
        target_uuid = str(machine.get("uuid_inventorymachine") or "").strip()
        target_jid = str(machine.get("jid") or "").strip()
        if (
            not target_uuid
            or not target_jid
            or (requested_uuid and target_uuid != requested_uuid)
            or (requested_jid and target_jid != requested_jid)
            or not self._has_quick_action_target_access(ctx, target_uuid)
        ):
            return False

        trusted_machine_info = dict(infomachine)
        trusted_machine_info["uuid_inventorymachine"] = target_uuid
        trusted_machine_info["jid"] = target_jid
        return _runXmppAsyncCommand(cmd, trusted_machine_info)


    def runXmppApplicationDeployment(self, *args, **kwargs):
        for count, thing in enumerate(args):
            print("{0}. {1}".format(count, thing))
        for name, value in list(kwargs.items()):
            print("{0} = {1}".format(name, value))
        return callXmppFunction(*args, **kwargs)



####################
    @with_optional_xmpp_context
    def CallXmppPlugin(self, *args, ctx=None, **kwargs):
        if args and args[0] in ("wakeonlan", "wakeonlangroup"):
            data = args[1] if len(args) > 1 else kwargs.get("data", {})
            macs = data.get("macadress") if isinstance(data, dict) else None
            if isinstance(macs, str):
                macs = [macs]
            if not isinstance(macs, list) or not macs:
                return False
            for mac in macs:
                if not isinstance(mac, str) or not re.fullmatch(
                    r"(?:[0-9A-Fa-f]{12}|(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2})",
                    mac.strip(),
                ):
                    return False
                machine = XmppMasterDatabase().getMachinefrommacadress(mac.strip())
                if not _has_machine_access(
                    ctx, uuidmachine=machine.get("uuid_inventorymachine")
                ):
                    return False
        if args and args[0] == "guacamole":
            data = args[1] if len(args) > 1 else kwargs.get("data", {})
            if not isinstance(data, dict) or not _has_machine_access(
                ctx, uuidmachine=data.get("uuid")
            ):
                return False
            # The connection is the one of the machine, never the one sent by the browser
            target_uuid = str(data.get("uuid")).strip()
            if target_uuid[:4].upper() == "UUID":
                target_uuid = "UUID" + target_uuid[4:]
            else:
                target_uuid = "UUID" + target_uuid
            machine = XmppMasterDatabase().getGuacamoleConnectionMachine(
                target_uuid, str(data.get("cux_type") or "").strip().lower()
            )
            if not machine or machine["idguacamole"] is None:
                return False
            data["cux_id"] = machine["idguacamole"]
        return callXmppPlugin(*args, **kwargs)


    @with_optional_xmpp_context
    def delete_machines(self, selection, with_imaging=False, ctx=None):
        """Remove the selected machines (see machine_removal.delete_machines)."""
        return machine_removal.delete_machines(selection, with_imaging, ctx)

    @with_optional_xmpp_context
    def callInstallKeyAM(self, jidAM, jidARS, ctx=None):
        if not _has_machine_access(ctx, jid=jidAM):
            return "access denied"
        if jidARS != "" and jidAM != "":
            callInstallKey(jidAM, jidARS)
            return jidAM
        logging.getLogger().error(
            "for machine %s : install key ARS %s" % (jidAM, jidARS)
        )
        return "jid (AM or ARS) missing"

    @with_optional_xmpp_context
    def callrestart(self, uuid, jid_type=False, ctx=None):
        if jid_type is False:
            if not _has_machine_access(ctx, uuidmachine=uuid):
                return "access denied"
            jid = XmppMasterDatabase().getjidMachinefromuuid(uuid)
        else:
            if not _has_machine_access(ctx, jid=uuid):
                return "access denied"
            jid = uuid
        if jid != "":
            callrestartbymaster(jid)
            return jid
        logging.getLogger().error(
            "callrestartbymaster for machine %s : jid xmpp missing" % uuid
        )
        return "jid missing"

    @with_optional_xmpp_context
    def callshutdown(self, uuid, time, msg, ctx=None):
        if not _has_machine_access(ctx, uuidmachine=uuid):
            return "access denied"
        jid = XmppMasterDatabase().getjidMachinefromuuid(uuid)
        if jid != "":
            callshutdownbymaster(jid, time, msg)
            return jid
        logging.getLogger().error(
            "callshutdownbymaster for machine %s : jid xmpp missing" % uuid
        )
        return "jid missing"

    @with_optional_xmpp_context
    def callvncchangeperms(self, uuid, askpermission, ctx=None):
        if not _has_machine_access(ctx, uuidmachine=uuid):
            return "access denied"
        if (
            isinstance(askpermission, bool)
            or not isinstance(askpermission, (int, str))
            or str(askpermission) not in ("0", "1")
        ):
            return "access denied"
        askpermission = int(askpermission)
        jid = XmppMasterDatabase().getjidMachinefromuuid(uuid)
        if jid != "":
            # The agent reads this setting as a string
            callvncchangepermsbymaster(jid, str(askpermission))
            return jid
        logging.getLogger().error(
            "callvncchangepermsbymaster for machine %s : jid xmpp missing" % uuid
        )
        return "jid missing"

    @with_optional_xmpp_context
    def runXmppWolforuuidsarray(self, uuids, ctx=None):
        if isinstance(uuids, dict) and "jid" in uuids:
            if not _has_machine_access(ctx, jid=uuids["jid"]):
                return False
            mach_infos = XmppMasterDatabase().getMacsMachinefromjid(
                str(uuids["jid"])
            )
        elif isinstance(uuids, list):
            if not uuids or any(
                not _has_machine_access(ctx, uuidmachine=uuid) for uuid in uuids
            ):
                return False
            mach_infos = XmppMasterDatabase().getMacsMachinefromjid(uuids)
        else:
            return False
        if mach_infos is None:
            return False
        macaddresslist = []
        broadcastlist = []
        groupdeploylist = []
        for element in mach_infos:
            macaddresslist.append(element["macaddress"])
            broadcastlist.append(element["broadcast"])
            groupdeploylist.append(element["groupdeploy"].split("/")[0])
        callXmppPlugin(
            "wakeonlangroup",
            {
                "macadress": macaddresslist,
                "broadcast": broadcastlist,
                "groupdeploy": groupdeploylist,
            },
        )
        return True


#############


def listremotefileedit(jidmachine):
    aa = calllistremotefileedit(jidmachine)
    objout = json.loads(aa)
    return objout["data"]["result"]


def remotefileeditaction(jidmachine, data):
    resultjsonstr = callremotefileeditaction(jidmachine, data)
    if not isinstance(resultjsonstr, str):
        return resultjsonstr
    objout = json.loads(resultjsonstr)
    if "data" in objout:
        return objout["data"]
    return objout


def getcontentfile(pathfile, deletefile):
    if os.path.isfile(pathfile):
        data = file_get_contents(pathfile)
        if deletefile == True:
            os.remove(pathfile)
        return data
    else:
        return False


def remotecommandshell(command, jidmachine, timeout):
    return callremotecommandshell(jidmachine, command, timeout=timeout)


def remoteXmppMonitoring(subject, jidmachine, timeout):
    """Send an IQ to the remote machine. The IQ asks which subject the remote agent has to monitor.

    Args:
        subject (str): The subject to monitor. It can be "cpu", "memory", "disk", "network", etc.
        jidmachine (str): The JID of the remote machine to monitor.
        timeout (int): The time in seconds to wait for a response from the remote machine.

    Returns:
        dict: A dictionary containing the result of the monitoring. The dictionary will have the shape:
    """
    data = callremoteXmppMonitoring(jidmachine, subject, timeout=timeout)
    result = json.loads(data)
    if "error" not in result:
        # When the IQ can't be sent, there is an error status and no "result" key in result dict.
        resultdata = zlib.decompress(base64.b64decode(result["result"]))
        resultdata_str = resultdata.decode("utf-8")
        dataresult = [x for x in resultdata_str.split("\n")]
        result["result"] = dataresult
    else:
        result["result"] = {}
    return result

def _runXmppAsyncCommand(cmd, infomachine):
    sessionid = name_random(8, "quick_")
    cmd = cmd.strip()
    if cmd.startswith("plugin_"):
        # call plugin master
        lineplugincalling = [x.strip() for x in cmd.split("@_@")]
        plugincalling = lineplugincalling[0]
        del lineplugincalling[0]
        action = plugincalling.strip().split("_")
        action.pop(0)
        action = "_".join(action)
        data = {
            "action": action,
            "sessionid": sessionid,
            "data": [infomachine["jid"], infomachine, lineplugincalling],
        }
        XmppMasterDatabase().setCommand_action(
            infomachine["uuid_inventorymachine"],
            infomachine["cmdid"],
            sessionid,
            "call plugin %s for Quick Action" % (action),
            "log",
        )
        callXmppPlugin(action, data)
    else:
        data = {
            "action": "asynchroremoteQA",
            "sessionid": sessionid,
            "data": infomachine,
            "base64": False,
        }
        callXmppPlugin("asynchroremoteQA", data)


def runXmppCommand(cmd, machine, information=""):
    data = {
        "action": "cmd",
        "sessionid": name_random(8, "quick_"),
        "data": [machine, information],
        "base64": False,
    }
    cmd = cmd.strip()
    if cmd.startswith("plugin_"):
        # call plugin master
        lineplugincalling = [x.strip() for x in cmd.split("@_@")]
        plugincalling = lineplugincalling[0]
        del lineplugincalling[0]
        action = plugincalling.strip().split("_")[1]
        data = {
            "action": action,
            "sessionid": name_random(8, "quick_"),
            "data": [machine, information, lineplugincalling],
            "base64": False,
        }
        callXmppPlugin(action, data)
        return {
            "action": "resultshellcommand",
            "sessionid": "mcc_221n4h6h",
            "base64": False,
            "data": {"result": "call plugin : %s to machine : %s" % (action, machine)},
            "ret": 0,
        }
    else:
        data = {
            "action": "shellcommand",
            "sessionid": name_random(8, "mcc_"),
            "data": {"cmd": cmd},
            "base64": False,
        }
        a = XmppSimpleCommand(machine, data, 70)
        d = a.t2.join()  # pylint: disable=assignment-from-no-return
        print(type(a.result))
    return a.result


def runXmppScript(cmd, machine):
    data = {
        "action": "shellcommand",
        "sessionid": name_random(8, "mcc_"),
        "data": {"cmd": cmd},
        "base64": False,
    }
    a = XmppSimpleCommand(machine, data, 70)
    d = a.t2.join()  # pylint: disable=assignment-from-no-return
    return a.result


def getCountOnlineMachine():
    return XmppMasterDatabase().getCountOnlineMachine()


############### package #####################
def xmppGetAllPackages(login, filter, start, end):
    return apimanagepackagemsc.loadpackagelistmsc(login, filter, start, end)


def get_pkg_path(login, pkgName):
    return apimanagepackagemsc.get_path_from_title(login, pkgName)


def xmpp_getPackageDetail(pid_package):
    return apimanagepackagemsc.getPackageDetail(pid_package)


############### synchro syncthing package #####################


def pkgs_delete_synchro_package(uuidpackage):
    return PkgsDatabase().pkgs_delete_synchro_package(uuidpackage)


# def xmpp_delete_synchro_package(uuidpackage):
# return XmppMasterDatabase().xmpp_delete_synchro_package(uuidpackage)


def xmpp_get_info_synchro_packageid(uuidpackage):
    list_relayservernosync = (
        XmppMasterDatabase().get_relayservers_no_sync_for_packageuuid(uuidpackage)
    )
    list_relayserver = XmppMasterDatabase().getRelayServer(enable=True)
    return [list_relayservernosync, list_relayserver]


def get_agent_descriptor_base():
    # Sending IQ request and data reception
    data = ObjectXmpp().iqsendpulse(
        "rspulse@pulse/mainrelay",
        {"action": "remotexmppmonitoring", "data": "agentinfos"},
        300,
    )

    result = json.loads(data)

    if "result" in result:
        resultdata = zlib.decompress(base64.b64decode(result["result"]))
        resultdata_str = resultdata.decode("utf-8")
        resultdata = json.loads(resultdata_str)

        logger.debug("get_agent_descriptor_base resultdata: %s" %
                     str(resultdata))

        agent_descriptor = resultdata.get("agentdescriptor", "{}")
        pathagent = resultdata.get("pathagent", "")

        if isinstance(agent_descriptor, str):
            agent_descriptor = json.loads(agent_descriptor)

        lib_agent_sorted = {
            k: agent_descriptor["lib_agent"][k]
            for k in sorted(
                agent_descriptor.get("lib_agent", {}),
                key=lambda x: (x.startswith("__"), x),
            )
        }

        new_structure = {
            "autoupdate": True,
            "directory": {
                "program_agent": agent_descriptor.get("program_agent", {}),
                "version": agent_descriptor.get("version", ""),
                "version_agent": agent_descriptor.get("version_agent", ""),
                "lib_agent": lib_agent_sorted,
                "script_agent": agent_descriptor.get("script_agent", {}),
                "fingerprint": agent_descriptor.get("fingerprint", ""),
            },
            "dir_agent_base": pathagent,
        }

        return new_structure
    else:
        logger.error(
            "The 'Result' key is missing in the result. Check the logs of the agent."
        )
        return {}


def get_plugin_lists():
    """This function is used to retrieve the list of plugins available in the system.

    return:
        dict: A dictionary containing the list of plugins available in the system. The dictionary is structured as follows:
        {
            "plugin": {
                "base_path": str, # The base path of the plugin type
                "plugins": {
                    "plugin_name": {
                        "file": str, # The file name of the plugin
                        "fullpath": str, # The full path of the plugin file
                        "VERSIONAGENT": str, # The version of the agent required by the plugin (default value is "0.0.0" if not specified in the plugin meta)
                        # Other meta information of the plugin can be added here
                    },
                    ...
                }
            },
            "scheduling": {
                "base_path": str, # The base path of the scheduling plugin type
                "plugins": {
                    "plugin_name": {
                        "file": str, # The file name of the plugin
                        "fullpath": str, # The full path of the plugin file
                        "VERSIONAGENT": str, # The version of the agent required by the plugin (default value is "0.0.0" if not specified in the plugin meta)
                        # Other meta information of the plugin can be added here
                    },
                    ...
                }
            }
        }
    """
    paths = {
        "plugin": os.path.join("/", "var", "lib", "pulse2", "xmpp_baseplugin"),
        "scheduling": os.path.join("/", "var", "lib", "pulse2", "xmpp_basepluginscheduler")
    }

    result = {}

    for type_plugin, base_path in paths.items():
        offset = len(type_plugin) + 1  # to remove "{type_plugin}_" from the name
        limit = -3

        result[type_plugin] = {
            "base_path": base_path,
            "plugins": {} # here the meta of plugins will be stored
        }
        for _, dir, _files in os.walk(base_path):
            if dir == "__pycache__":
                continue

            # Process on every plugin files in function on the plugin type
            for file in _files:
                # Ignore non plugin files
                if not file.startswith(f"{type_plugin}_") and not file.endswith(".py"):
                    continue
                name = file[offset:limit]  # remove "{type_plugin}_" and ".py"
                fullpath = os.path.join(base_path, file)

                result[type_plugin]["plugins"][name] = {
                    "file": file,
                    "fullpath": fullpath,
                    "VERSIONAGENT" : "0.0.0" # default value if not specified in the plugin meta
                }

                line = ""
                with open(fullpath, "r") as fb:
                    # Get the line starting with plugin =  to extract the meta of the plugin
                    while _line := fb.readline():
                        if isinstance(_line, str) and line.startswith("plugin = "):
                            line = _line.split("#")[0]
                    fb.close()

                # We got the line we want, now we need to parse it
                meta = {}
                line = line.replace("plugin = ", "").strip()
                try:
                    meta = json.loads(line)
                except Exception as error_loading:
                    logger.error(f"The file {file} is not loaded correctly : %s" % str(error_loading))
                    try:
                        meta = eval(line)
                    except:
                        meta = {}

                # Aggregate the meta information of the plugin in the result.
                for k, v in meta.items():
                    result[type_plugin]["plugins"][name][k] = v
            # To avoid to walk in other directories.
            break

    for type_plugin in result:
        # Sorting of plugins in alphabetical order
        result[type_plugin]["plugins"] = {
            k: result[type_plugin]["plugins"][k] for k in sorted(result[type_plugin]["plugins"], key=lambda x: (x.startswith("__"), x))
        }

    return result


def get_conf_master_agent():
    rest = {}
    conf = dict(getXmppConfiguration())
    for t in conf:
        if t in ["passwordconnection", "dbpasswd", "confpasswordmuc"]:
            continue
        if isinstance(conf[t], (dict, list, tuple, int, str)):
            rest[t] = conf[t]
    return json.dumps(rest, indent=4)


def get_list_of_users_for_shared_qa(namecmd):
    return XmppMasterDatabase().get_list_of_users_for_shared_qa(namecmd)




def get_log_status():
    return XmppMasterDatabase().get_log_status()


def get_xmppmachines_list(start, limit, filter, presence):
    return XmppMasterDatabase().get_xmppmachines_list(start, limit, filter, presence)


def get_xmpprelays_list(start, limit, filter, presence):
    return XmppMasterDatabase().get_xmpprelays_list(start, limit, filter, presence)

def get_clusters_list(start, limit, filter):
    return XmppMasterDatabase().get_clusters_list(start, limit, filter)


def change_relay_switch(jid, switch, propagate):
    return XmppMasterDatabase().change_relay_switch(jid, switch, propagate)


def is_relay_online(jid):
    return XmppMasterDatabase().is_relay_online(jid)


def get_qa_for_relays(login=""):
    return XmppMasterDatabase().get_qa_for_relays(login)


def get_relay_qa(login, qa_relay_id):
    return XmppMasterDatabase().get_relay_qa(login, qa_relay_id)


def add_command_relay_qa(qa_relay_id, jid, login):
    qa = get_relay_qa(login, qa_relay_id)
    if qa is not None:
        command_creation = XmppMasterDatabase().add_qa_relay_launched(
            qa_relay_id, jid, login, "", []
        )
        return {"command": qa, "launched": command_creation}
    else:
        return None


def get_qa_relay_result(result_id):
    result = XmppMasterDatabase().get_qa_relay_result(result_id)
    return result


def add_qa_relay_launched(qa_relay_id, login, cluster_id, jid):
    result = XmppMasterDatabase().add_qa_relay_launched(
        qa_relay_id, login, cluster_id, jid
    )
    return result


def add_qa_relay_result(jid, exec_date, qa_relay_id, launched_id, session_id=""):
    result = XmppMasterDatabase().add_qa_relay_result(
        jid, exec_date, qa_relay_id, launched_id, session_id
    )
    return result


def get_relay_qa_launched(jid, login, start, maxperpage):
    result = XmppMasterDatabase().get_relay_qa_launched(jid, login, start, maxperpage)
    return result


def create_reverse_ssh_from_am_to_ars(
    jidmachine, remoteport, proxyport=None, ssh_port_machine=22, uninterrupted=False
):
    """
    this function creates a reverse ssh
    The machine exports its "remoteport" port on its ARS
    The port on the ARS to reach the machine local port is proxyport
    If proxyport is not defined, the ARS will be asked to suggest a free port
    The function returns the proxy port
    """
    timeout = 15
    # ssh_port_machine = 22
    machine = XmppMasterDatabase().getMachinefromjid(jidmachine)
    if machine:
        ipARS = XmppMasterDatabase().ippackageserver(machine["groupdeploy"])[0]
    else:
        return -1
    jidARS = machine["groupdeploy"]
    jidAM = jidmachine
    ipAM = machine["ip_xmpp"]

    # logging.getLogger().error("machine %s " % machine)
    # logging.getLogger().error("jidARS %s " % machine['groupdeploy'])
    # logging.getLogger().error("jidAM %s " %jidmachine)
    type_reverse = "R"
    logging.getLogger().debug("proxyport %s " % proxyport)
    iqcomand = {
        "action": "information",
        "data": {
            "listinformation": [
                "get_ars_key_id_rsa_pub",
                "get_ars_key_id_rsa",
                "get_free_tcp_port",
                "clean_reverse_ssh",
            ],
            "param": {},
        },
    }
    logging.getLogger().debug("iq to %s iqcommand is : %s " % (jidARS, iqcomand))
    result = ObjectXmpp().iqsendpulse(jidARS, iqcomand, timeout)

    res = json.loads(result)

    logging.getLogger().debug("result iqcommand : %s" % json.dumps(res, indent=4))
    if res["numerror"] != 0:
        logger.error(
            "iq information error to %s on get_ars_key_id_rsa_pub, get_ars_key_id_rsa ,get_free_tcp_port"
            % jidARS
        )
        logger.error("abandon reverse ssh")
        return

    resultatinformation = res["result"]["informationresult"]
    if proxyport is None or proxyport == 0 or proxyport == "":
        proxyportars = resultatinformation["get_free_tcp_port"]
    else:
        proxyportars = proxyport
    if not uninterrupted:
        uninterruptedstruct = {
            "action": "information",
            "data": {
                "listinformation": ["add_proxy_port_reverse"],
                "param": {"proxyport": proxyportars},
            },
        }
        logging.getLogger().debug(
            "send iqcommand to %s : %s" % (jidARS, uninterruptedstruct)
        )
        result = ObjectXmpp().iqsendpulse(jidARS, uninterruptedstruct, timeout)

        logging.getLogger().debug("result iqcommand : %s" % result)

    boundjidbare = "master@pulse/MASTER"
    structreverse = {
        "action": "reversesshqa",
        "sessionid": name_random(8, "reversshiq"),
        "from": boundjidbare,
        "data": {
            "ipARS": ipARS,
            "jidARS": jidARS,
            "jidAM": jidAM,
            "ipAM": ipAM,
            "remoteport": remoteport,
            "portproxy": proxyportars,
            "type_reverse": type_reverse,
            "port_ssh_ars": ssh_port_machine,
            "private_key_ars": resultatinformation["get_ars_key_id_rsa"],
            "public_key_ars": resultatinformation["get_ars_key_id_rsa_pub"],
        },
    }
    # structreverse = {
    # "action": "reversesshqa",
    # "sessionid": name_random(8, "reversshiq"),
    # "from": ObjectXmpp().boundjid.bare,
    # "data": {
    # "ipARS": ipARS,
    # "jidARS": jidARS,
    # "jidAM": jidAM,
    # "ipAM": ipAM,
    # "remoteport": remoteport,
    # "portproxy": proxyportars,
    # "type_reverse": type_reverse,
    # "port_ssh_ars": ssh_port_machine,
    # "private_key_ars": resultatinformation["get_ars_key_id_rsa"],
    # "public_key_ars": resultatinformation["get_ars_key_id_rsa_pub"],
    # },
    # }
    logging.getLogger().debug("send iqcommand to %s : %s" % (jidAM, structreverse))
    result = ObjectXmpp().iqsendpulse(jidAM, structreverse, timeout)
    logging.getLogger().debug("result iqcommand : %s" % result)
    del structreverse["data"]["private_key_ars"]
    del structreverse["data"]["public_key_ars"]
    structreverse["data"]["uninterrupted"] = uninterrupted
    return structreverse["data"]


def get_packages_list(jid, CGIGET=""):
    filter = ""
    maxperpage = 10
    start = 0
    nb_dataset = 0
    if "filter" in CGIGET:
        filter = CGIGET["filter"]
    if "maxperpage" in CGIGET:
        maxperpage = int(CGIGET["maxperpage"])
    if "start" in CGIGET:
        start = int(CGIGET["start"])
    end = start + maxperpage

    timeout = 15
    result = ObjectXmpp().iqsendpulse(
        jid, {"action": "packageslist",
              "data": "/var/lib/pulse2/packages"}, timeout
    )

    _result = {
        "datas": {
            "files": [],
            "description": [],
            "licenses": [],
            "name": [],
            "uuid": [],
            "os": [],
            "size": [],
            "version": [],
            "methodtransfer": [],
            "metagenerator": [],
            "count_files": [],
        },
        "total": 0,
        "nb_dataset": 0,
    }

    try:
        packages = json.loads(result)
        count = 0
        _result["datas"]["total"] = len(packages["datas"])
        pp = []
        if filter != "":
            for package in packages["datas"]:
                if (
                    re.search(filter, package["description"], re.IGNORECASE)
                    or re.search(filter, package["name"], re.IGNORECASE)
                    or re.search(filter, package["version"], re.IGNORECASE)
                    or re.search(filter, package["targetos"], re.IGNORECASE)
                    or re.search(filter, package["methodtransfer"], re.IGNORECASE)
                    or re.search(filter, package["metagenerator"], re.IGNORECASE)
                ):
                    pp.append(package)
        else:
            pp = packages["datas"]
        for package in pp[start:end]:
            nb_dataset += 1
            package["files"] = [
                [str(elem) for elem in _file] for _file in package["files"]
            ]
            _result["datas"]["files"].append(package["files"])
            _result["datas"]["description"].append(package["description"])
            _result["datas"]["licenses"].append(package["licenses"])
            _result["datas"]["name"].append(package["name"])
            _result["datas"]["uuid"].append(package["uuid"].split("/")[-1])
            _result["datas"]["os"].append(package["targetos"])
            _result["datas"]["size"].append(str(package["size"]))
            _result["datas"]["version"].append(package["version"])
            _result["datas"]["methodtransfer"].append(
                package["methodtransfer"])
            _result["datas"]["metagenerator"].append(package["metagenerator"])
            _result["datas"]["count_files"].append(package["count_files"])
        _result["total"] = len(pp)
        _result["nb_dataset"] = nb_dataset
    except Exception as e:
        logging.error(e)
        pass

    return _result


def getLastOnlineStatus(jid):
    result = XmppMasterDatabase().last_event_presence_xmpp(jid)
    try:
        return result[0]["status"]
    except:
        return False




def dir_exists(path):
    return os.path.isdir(path)


def create_dir(path):
    try:
        os.makedirs(path, 0o755)
        return True
    except OSError:
        return False


def file_exists(path):
    return os.path.isfile(path)


def create_file(path):
    with open(path, "a") as new_file:
        new_file.write("")
        new_file.close()


def get_content(path):
    content = ""
    if path != "" and file_exists(path):
        with open(path, "r") as file:
            content = file.read()
            file.close()
    return content


def write_content(path, datas, mode="w"):
    content = ""
    if mode not in ["a", "w"]:
        mode = "w"

    olddatas = get_content(path)

    md5sum_old = hashlib.md5(olddatas).hexdigest()
    md5sum_new = hashlib.md5(datas).hexdigest()

    if path != "" and file_exists(path):
        try:
            with open(path, mode) as file:
                if md5sum_old != md5sum_new:
                    content = file.write(datas)
                file.close()
                return True
        except:
            return False



def get_ars_from_cluster(id, filter=""):
    result = XmppMasterDatabase().get_ars_from_cluster(id, filter)
    return result


def update_cluster(id, name, description, relay_ids):
    result = XmppMasterDatabase().update_cluster(id, name, description, relay_ids)
    return result

def delete_cluster(id):
    result = XmppMasterDatabase().delete_cluster(id)
    return result

def delete_cluster(id):  # pylint: disable=function-redefined
    result = XmppMasterDatabase().delete_cluster(id)
    return result


def create_cluster(name, description, relay_ids):
    result = XmppMasterDatabase().create_cluster(name, description, relay_ids)
    return result


def get_rules_list(start, end, filter):
    return XmppMasterDatabase().get_rules_list(start, end, filter)


def order_relay_rule(action, id):
    result = XmppMasterDatabase().order_relay_rule(action, id)
    return result


def get_relay_rules(id, start, end, filter):
    return XmppMasterDatabase().get_relay_rules(id, start, end, filter)


def new_rule_order_relay(id):
    return XmppMasterDatabase().new_rule_order_relay(id)


def add_rule_to_relay(relay_id, rule_id, order, subject):
    return XmppMasterDatabase().add_rule_to_relay(relay_id, rule_id, order, subject)


def delete_rule_relay(rule_id):
    return XmppMasterDatabase().delete_rule_relay(rule_id)


def move_relay_rule(relay_id, rule_id, action):
    return XmppMasterDatabase().move_relay_rule(relay_id, rule_id, action)


def get_relay_rule(rule_id):
    return XmppMasterDatabase().get_relay_rule(rule_id)


def get_relays_for_rule(rule_id, start, end, filter):
    return XmppMasterDatabase().get_relays_for_rule(rule_id, start, end, filter)


def edit_rule_to_relay(id, relay_id, rule_id, subject):
    return XmppMasterDatabase().edit_rule_to_relay(id, relay_id, rule_id, subject)


def get_minimal_relays_list(mode):
    return XmppMasterDatabase().get_minimal_relays_list(mode)


def get_machines_ban_state(jid_ars, start=0, end=-1, filter=""):
    result = XmppMasterDatabase().get_machines_ban_state(jid_ars, start, end, filter)
    return result


def get_idmachine_from_name(name):
    result = XmppMasterDatabase().get_idmachine_from_name(name)
    return result


def ban_machines(subaction, jid_ars, machines):
    """
    Ban or unban machines of a relay.

    Args:
        subaction (str): "direct_ban" or "direct_unban"
        jid_ars (str): jid of the relay
        machines (list): jids of the machines

    Returns:
        dict: {"jid_ars": str, "jid_machines": [jids actually processed]}
        False if the request is refused
    """
    if subaction not in ("direct_ban", "direct_unban"):
        logger.error("ban_machines: unknown subaction %s" % subaction)
        return False

    if not isinstance(machines, list) or not machines:
        logger.error("ban_machines: no machine given for relay %s" % jid_ars)
        return False

    for jid in machines:
        if not isinstance(jid, str) or JID_MACHINE_RE.fullmatch(jid) is None:
            logger.error(
                "ban_machines: request refused for relay %s, invalid jid %r"
                % (jid_ars, jid)
            )
            return False

    relay = (
        XmppMasterDatabase().getMachinefromjid(jid_ars)
        if isinstance(jid_ars, str)
        else {}
    )
    if (
        not relay
        or relay.get("jid") != jid_ars
        or relay.get("agenttype") != "relayserver"
    ):
        logger.error("ban_machines: %r is not a relay" % jid_ars)
        return False

    if subaction == "direct_ban":
        result = XmppMasterDatabase().ban_machines(jid_ars, machines)
    else:
        result = XmppMasterDatabase().unban_machines(jid_ars, machines)

    if not result["jid_machines"]:
        return result

    send_message_json(
        jid_ars,
        {
            "action": "banmachines",
            "sessionid": name_random(8, "banmachines"),
            "ret": 0,
            "base64": False,
            "data": {
                "subaction": subaction,
                "jid_ars": jid_ars,
                "jid_machines": result["jid_machines"],
            },
        },
    )
    logger.info(
        "ban_machines: %s sent to relay %s for %s"
        % (subaction, jid_ars, ", ".join(result["jid_machines"]))
    )

    return result


def reload_deploy(
    uuid,
    cmd_id,
    gid,
    sessionid,
    hostname,
    login,
    title,
    start,
    endcmd,
    startcmd,
    force_redeploy,
    rechedule,
):
    result = XmppMasterDatabase().reload_deploy(
        uuid,
        cmd_id,
        gid,
        sessionid,
        hostname,
        login,
        title,
        start,
        endcmd,
        startcmd,
        force_redeploy,
        rechedule,
    )


def get_machines_infos_additif(id, l_value_id, include_keys=None):
    if include_keys is None:
        return XmppMasterDatabase().get_machines_infos_additif(id, l_value_id)
    return XmppMasterDatabase().get_machines_infos_additif(id, l_value_id, include_keys=include_keys)


def get_machines_infos_generic(mom_keys_for_search, data_search, include_keys=None, offset=0, limit=-1, colonne=True):
    return XmppMasterDatabase().get_machines_infos_generic(mom_keys_for_search, data_search, include_keys, offset, limit, colonne)
