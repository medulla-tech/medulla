#!/usr/bin/python3
# -*- coding: utf-8; -*-
# SPDX-FileCopyrightText: 2016-2023 Siveo <support@siveo.net>
# SPDX-License-Identifier: GPL-3.0-or-later

import json
from mmc.plugins.xmppmaster.config import xmppMasterConfig
import logging
import threading
from mmc.agent import PluginManager

logger = logging.getLogger()


def ObjectXmpp():
    return PluginManager().getEnabledPlugins()["xmppmaster"].modulemessagefilexmpp


def getXmppConfiguration():
    return xmppMasterConfig().__dict__


def send_message_json(to, jsonstring):
    ObjectXmpp().send_message_json(to, jsonstring)


def callXmppFunction(functionname, *args, **kwargs):
    logging.getLogger().debug("**call function %s %s %s" % (functionname, args, kwargs))
    return getattr(ObjectXmpp(), functionname)(*args, **kwargs)


def callXmppPlugin(plugin, data):
    logging.getLogger().debug("**call plugin %s" % (plugin))
    ObjectXmpp().callpluginmasterfrommmc(plugin, data)


def callInventory(to):
    ObjectXmpp().callinventory(to)


def callrestartbymaster(to):
    return ObjectXmpp().callrestartbymaster(to)


def callrestartbotbymaster(to):
    return ObjectXmpp().callrestartbotbymaster(to)


def callshutdownbymaster(to, time, msg):
    return ObjectXmpp().callshutdownbymaster(to, time, msg)


def callvncchangepermsbymaster(to, askpermission):
    return ObjectXmpp().callvncchangepermsbymaster(to, askpermission)


##################### call synchronous iq##########################


def calllistremotefileedit(jidmachine):
    return ObjectXmpp().iqsendpulse(
        jidmachine, {"action": "listremotefileedit", "data": ""}, 10
    )


def callscreenlayout(jidmachine):
    return ObjectXmpp().iqsendpulse(
        jidmachine, {"action": "screenlayout", "data": ""}, 10
    )


def callremotecontrolnotify(jidmachine, event):
    return ObjectXmpp().iqsendpulse(
        jidmachine, {"action": "remotecontrolnotify", "data": {"event": event}}, 5
    )


def callremotefileeditaction(jidmachine, data, timeout=10):
    return ObjectXmpp().iqsendpulse(
        jidmachine, {"action": "remotefileeditaction", "data": data}, timeout
    )


def callremotecommandshell(jidmachine, command="", timeout=20):
    return ObjectXmpp().iqsendpulse(
        jidmachine,
        {"action": "remotecommandshell", "data": command, "timeout": timeout},
        timeout,
    )


def callremoteXmppMonitoring(jidmachine, subject, timeout=15):
    return ObjectXmpp().iqsendpulse(
        jidmachine,
        {"action": "remotexmppmonitoring", "data": subject, "timeout": timeout},
        timeout,
    )


def callInstallKey(jidAM, jidARS):
    return ObjectXmpp().callInstallKey(jidAM, jidARS)


# #################################################################


class XmppSimpleCommand:
    """
    Run XMPP command with session and timeout
    Thread waits for timeout or end of session
    Returns command result
    """

    def __init__(self, to, data, timeout):
        # Get reference on master agent xmpp
        self.xmpp = ObjectXmpp()
        self.e = threading.Event()
        self.result = {}
        self.data = data
        self.t = timeout
        self.sessionid = data["sessionid"]
        self.session = self.xmpp.session.createsessiondatainfo(
            data["sessionid"], {}, self.t, self.e
        )
        self.xmpp.send_message(mto=to, mbody=json.dumps(data), mtype="chat")
        self.t2 = threading.Thread(name="command", target=self.resultsession)
        self.t2.start()

    def resultsession(self):
        while not self.e.isSet():
            event_is_set = self.e.wait(self.t)
            logger.debug("The event is set to: %s" % event_is_set)
            if event_is_set:
                self.result = self.session.datasession
            else:
                self.result = {
                    "action": "resultshellcommand",
                    "sessionid": self.sessionid,
                    "base64": False,
                    "data": {"msg": "ERROR command\n timeout %s" % self.t},
                    "ret": 125,
                }
                break
        self.xmpp.session.clearnoevent(self.sessionid)
        return self.result
