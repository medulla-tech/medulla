# -*- coding: utf-8; -*-
# SPDX-FileCopyrightText: 2004-2007 Linbox / Free&ALter Soft, http://linbox.com
# SPDX-FileCopyrightText:2007-2014 Mandriva, http://www.mandriva.com
# SPDX-FileCopyrightText: 2016-2023 Siveo <support@siveo.net>
# SPDX-FileCopyrightText: 2024-2025 Medulla, http://www.medulla-tech.io
# SPDX-License-Identifier: GPL-3.0-or-later

"""
This module provides the methods to access the database, it's a wrapper to call the good backend
depending on the version of the database.
"""

# TODO rename location into entity (and locations in location)
from mmc.plugins.glpi.config import GlpiConfig
from mmc.plugins.glpi.database_itsm_ng_14 import Itsmng14
from mmc.plugins.glpi.database_itsm_ng_21 import Itsmng21
from mmc.plugins.glpi.database_100 import Glpi100
from mmc.plugins.glpi.database_110 import Glpi110

from pulse2.database.dyngroup.dyngroup_database_helper import DyngroupDatabaseHelper

import logging

from sqlalchemy import text


def _stringify_row(row):
    return {key: "" if value is None else str(value) for key, value in row.items()}


class Glpi(DyngroupDatabaseHelper):
    """
    Singleton Class to query the glpi database.

    """

    is_activated = False

    # Phone equivalents of the computer inventory tabs (see database_100.py)
    PHONE_PART_QUERIES = {
        "Network": """
            SELECT np.name,
                   REPLACE(np.instantiation_type, 'NetworkPort', '') AS network_type,
                   np.mac,
                   GROUP_CONCAT(DISTINCT ip.name ORDER BY ip.name SEPARATOR ' / ') AS ip,
                   GROUP_CONCAT(DISTINCT NULLIF(NULLIF(ipn.netmask, ''), '0.0.0.0') SEPARATOR ' / ') AS netmask,
                   GROUP_CONCAT(DISTINCT NULLIF(NULLIF(ipn.gateway, ''), '0.0.0.0') SEPARATOR ' / ') AS gateway
            FROM glpi_networkports np
            LEFT JOIN glpi_networknames nn
                ON nn.itemtype = 'NetworkPort' AND nn.items_id = np.id
            LEFT JOIN glpi_ipaddresses ip
                ON ip.itemtype = 'NetworkName' AND ip.items_id = nn.id AND ip.name <> ''
            LEFT JOIN glpi_ipaddresses_ipnetworks ipi ON ipi.ipaddresses_id = ip.id
            LEFT JOIN glpi_ipnetworks ipn ON ipn.id = ipi.ipnetworks_id
            WHERE np.itemtype = 'Phone' AND np.items_id = :phone_id
            GROUP BY np.id, np.name, np.instantiation_type, np.mac
            ORDER BY np.name
            """,
        "Softwares": """
            SELECT s.name AS name, sv.name AS version
            FROM glpi_items_softwareversions isv
            JOIN glpi_softwareversions sv ON sv.id = isv.softwareversions_id
            JOIN glpi_softwares s ON s.id = sv.softwares_id
            WHERE isv.itemtype = 'Phone' AND isv.items_id = :phone_id
            ORDER BY s.name, sv.name
            """,
        "Volumes": """
            SELECT d.name AS name,
                   d.device AS device,
                   d.mountpoint AS mountpoint,
                   fs.name AS filesystem,
                   CASE WHEN d.totalsize > 0 THEN CONCAT(d.totalsize, ' MB') ELSE '' END AS size,
                   CASE WHEN d.freesize > 0 THEN CONCAT(d.freesize, ' MB') ELSE '' END AS free_size
            FROM glpi_items_disks d
            LEFT JOIN glpi_filesystems fs ON fs.id = d.filesystems_id
            WHERE d.itemtype = 'Phone' AND d.items_id = :phone_id AND d.is_deleted = 0
              AND COALESCE(fs.name, '') NOT IN ('rootfs', 'tmpfs', 'devtmpfs')
            ORDER BY d.mountpoint, d.name
            """,
        "OS": """
            SELECT ostype.name AS operating_system,
                   osv.name AS version,
                   ossp.name AS service_pack,
                   osa.name AS architecture
            FROM glpi_items_operatingsystems ios
            LEFT JOIN glpi_operatingsystems ostype ON ostype.id = ios.operatingsystems_id
            LEFT JOIN glpi_operatingsystemversions osv ON osv.id = ios.operatingsystemversions_id
            LEFT JOIN glpi_operatingsystemservicepacks ossp ON ossp.id = ios.operatingsystemservicepacks_id
            LEFT JOIN glpi_operatingsystemarchitectures osa ON osa.id = ios.operatingsystemarchitectures_id
            WHERE ios.itemtype = 'Phone' AND ios.items_id = :phone_id AND ios.is_deleted = 0
            """,
        "Components": """
            SELECT 'Battery' AS component_type, d.designation AS designation,
                   m.name AS manufacturer, i.serial AS serial
            FROM glpi_items_devicebatteries i
            JOIN glpi_devicebatteries d ON d.id = i.devicebatteries_id
            LEFT JOIN glpi_manufacturers m ON m.id = d.manufacturers_id
            WHERE i.itemtype = 'Phone' AND i.items_id = :phone_id AND i.is_deleted = 0
            UNION ALL
            SELECT 'Camera', d.designation, m.name, NULL
            FROM glpi_items_devicecameras i
            JOIN glpi_devicecameras d ON d.id = i.devicecameras_id
            LEFT JOIN glpi_manufacturers m ON m.id = d.manufacturers_id
            WHERE i.itemtype = 'Phone' AND i.items_id = :phone_id AND i.is_deleted = 0
            UNION ALL
            SELECT 'Firmware', d.designation, m.name, i.serial
            FROM glpi_items_devicefirmwares i
            JOIN glpi_devicefirmwares d ON d.id = i.devicefirmwares_id
            LEFT JOIN glpi_manufacturers m ON m.id = d.manufacturers_id
            WHERE i.itemtype = 'Phone' AND i.items_id = :phone_id AND i.is_deleted = 0
            UNION ALL
            SELECT 'Memory', d.designation, m.name, i.serial
            FROM glpi_items_devicememories i
            JOIN glpi_devicememories d ON d.id = i.devicememories_id
            LEFT JOIN glpi_manufacturers m ON m.id = d.manufacturers_id
            WHERE i.itemtype = 'Phone' AND i.items_id = :phone_id AND i.is_deleted = 0
            UNION ALL
            SELECT 'Network card', d.designation, m.name, i.serial
            FROM glpi_items_devicenetworkcards i
            JOIN glpi_devicenetworkcards d ON d.id = i.devicenetworkcards_id
            LEFT JOIN glpi_manufacturers m ON m.id = d.manufacturers_id
            WHERE i.itemtype = 'Phone' AND i.items_id = :phone_id AND i.is_deleted = 0
            UNION ALL
            SELECT 'Processor', d.designation, m.name, i.serial
            FROM glpi_items_deviceprocessors i
            JOIN glpi_deviceprocessors d ON d.id = i.deviceprocessors_id
            LEFT JOIN glpi_manufacturers m ON m.id = d.manufacturers_id
            WHERE i.itemtype = 'Phone' AND i.items_id = :phone_id AND i.is_deleted = 0
            UNION ALL
            SELECT 'Sensor', d.designation, m.name, i.serial
            FROM glpi_items_devicesensors i
            JOIN glpi_devicesensors d ON d.id = i.devicesensors_id
            LEFT JOIN glpi_manufacturers m ON m.id = d.manufacturers_id
            WHERE i.itemtype = 'Phone' AND i.items_id = :phone_id AND i.is_deleted = 0
            UNION ALL
            SELECT 'SIM card', d.designation, m.name, i.serial
            FROM glpi_items_devicesimcards i
            JOIN glpi_devicesimcards d ON d.id = i.devicesimcards_id
            LEFT JOIN glpi_manufacturers m ON m.id = d.manufacturers_id
            WHERE i.itemtype = 'Phone' AND i.items_id = :phone_id AND i.is_deleted = 0
            ORDER BY component_type, designation
            """,
    }

    def db_check(self):
        return self.database.db_check()

    def getPhoneInventoryPart(self, phone_id, part):
        """
        Return the rows of one inventory tab of a phone (a key of
        PHONE_PART_QUERIES), as a list of dicts with string values.
        Returns an empty list for an unknown part.
        """
        query = self.PHONE_PART_QUERIES.get(part)
        if query is None:
            return []
        with self.database.db.connect() as conn:
            rows = conn.execute(text(query), {"phone_id": int(phone_id)}).mappings().all()
        return [_stringify_row(row) for row in rows]

    def getPhoneInventory(self, phone_id):
        """
        Return the GLPI summary of a phone (glpi_phones row), with its
        entity, location, type, model, manufacturer and user resolved to
        names. Returns an empty dict if the phone does not exist.
        """
        query = text(
            """
            SELECT p.name, p.serial, p.otherserial, p.brand, p.number_line,
                   p.contact, p.contact_num, p.comment, p.date_mod,
                   p.last_inventory_update,
                   e.completename AS entity,
                   l.completename AS location,
                   pt.name AS phone_type,
                   pm.name AS model,
                   m.name AS manufacturer,
                   u.name AS username
            FROM glpi_phones p
            LEFT JOIN glpi_entities e ON e.id = p.entities_id
            LEFT JOIN glpi_locations l ON l.id = p.locations_id
            LEFT JOIN glpi_phonetypes pt ON pt.id = p.phonetypes_id
            LEFT JOIN glpi_phonemodels pm ON pm.id = p.phonemodels_id
            LEFT JOIN glpi_manufacturers m ON m.id = p.manufacturers_id
            LEFT JOIN glpi_users u ON u.id = p.users_id
            WHERE p.id = :phone_id
            """
        )
        with self.database.db.connect() as conn:
            row = conn.execute(query, {"phone_id": int(phone_id)}).mappings().first()
        if row is None:
            return {}
        return _stringify_row(row)

    def deletePhone(self, phone_id):
        """
        Soft-delete a phone's GLPI record (is_deleted = 1). HMDM and XMPP
        data are left untouched. Returns True if a phone was marked deleted.
        """
        with self.database.db.begin() as conn:
            result = conn.execute(
                text("UPDATE glpi_phones SET is_deleted = 1 WHERE id = :phone_id AND is_deleted = 0"),
                {"phone_id": int(phone_id)},
            )
        return result.rowcount > 0

    def activate(self, conffile=None):
        self.logger = logging.getLogger()
        if self.is_activated:
            self.logger.info("Glpi don't need activation")
            return None

        self.config = GlpiConfig("glpi", conffile)

        # we choose the good backend for the database
        if Itsmng14().try_activation(self.config):
            self.database = Itsmng14()
        elif Itsmng21().try_activation(self.config):
            self.database = Itsmng21()
        elif Glpi100().try_activation(self.config):
            self.database = Glpi100()
        elif Glpi110().try_activation(self.config):
            self.database = Glpi110()
        else:
            self.logger.warn(
                "Can't load the right database backend for your version of GLPI"
            )
            return False

        # activate the backend
        ret = self.database.activate(self.config)
        self.is_activated = self.database.is_activated
        # Register the panel to the DashboardManager
        try:
            logging.getLogger().debug("Try to load glpi panels")
            from mmc.plugins.dashboard.manager import DashboardManager
            from mmc.plugins.dashboard.panel import Panel

            DM = DashboardManager()
            DM.register_panel(Panel("inventory"))
            if self.database.fusionantivirus is not None:
                DM.register_panel(Panel("antivirus"))
            # Registring OS Repartition panel
            DM.register_panel(Panel("os_repartition"))
        except ImportError:
            logging.getLogger().debug("Failed to load glpi panels")

        return ret

    def __getattr__(self, attr_name):
        return getattr(self.database, attr_name)
