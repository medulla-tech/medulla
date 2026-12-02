--
--  (c) 2026 Medulla, http://www.medulla-tech.io
--
-- This file is part of MMC, http://www.medulla-tech.io
--
-- MMC is free software; you can redistribute it and/or modify
-- it under the terms of the GNU General Public License as published by
-- the Free Software Foundation; either version 3 of the License, or
-- (at your option) any later version.
--
-- MMC is distributed in the hope that it will be useful,
-- but WITHOUT ANY WARRANTY; without even the implied warranty of
-- MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
-- GNU General Public License for more details.
--
-- You should have received a copy of the GNU General Public License
-- along with MMC; If not, see <http://www.gnu.org/licenses/.>

SET NAMES utf8mb4;
START TRANSACTION;
USE admin;

-- ----------------------------------------------------------------------
-- Schema 024 : suppression des tables _conf
-- ----------------------------------------------------------------------

DROP TABLE IF EXISTS dyngroup_conf;
DROP TABLE IF EXISTS dyngroup_conf_version;
DROP TABLE IF EXISTS glpi_conf;
DROP TABLE IF EXISTS glpi_conf_version;
DROP TABLE IF EXISTS guacamole_conf;
DROP TABLE IF EXISTS guacamole_conf_version;
DROP TABLE IF EXISTS imaging_conf;
DROP TABLE IF EXISTS imaging_conf_version;
DROP TABLE IF EXISTS kiosk_conf;
DROP TABLE IF EXISTS kiosk_conf_version;
DROP TABLE IF EXISTS mastering_conf;
DROP TABLE IF EXISTS mastering_conf_version;
DROP TABLE IF EXISTS medulla_server_conf;
DROP TABLE IF EXISTS medulla_server_conf_version;
DROP TABLE IF EXISTS mmc_conf;
DROP TABLE IF EXISTS mmc_conf_version;
DROP TABLE IF EXISTS mobile_conf;
DROP TABLE IF EXISTS mobile_conf_version;
DROP TABLE IF EXISTS msc_conf;
DROP TABLE IF EXISTS msc_conf_version;
DROP TABLE IF EXISTS pkgs_conf;
DROP TABLE IF EXISTS pkgs_conf_version;
DROP TABLE IF EXISTS security_conf;
DROP TABLE IF EXISTS security_conf_version;
DROP TABLE IF EXISTS support_conf;
DROP TABLE IF EXISTS support_conf_version;
DROP TABLE IF EXISTS updates_conf;
DROP TABLE IF EXISTS updates_conf_version;
DROP TABLE IF EXISTS urbackup_conf;
DROP TABLE IF EXISTS urbackup_conf_version;
DROP TABLE IF EXISTS xmpp_conf;
DROP TABLE IF EXISTS xmpp_conf_version;
-- Schema 024 : drop the backup pages from the ACL features
--
-- base#logview#logsbackup and dashboard#main#backup_dashboard point to
-- pages that no longer exist.
-- ----------------------------------------------------------------------

DELETE FROM acl_feature_definitions
 WHERE acl_entry = 'base#logview#logsbackup';

UPDATE acl_feature_definitions
   SET description = REPLACE(description, '|Sauvegardes', '')
 WHERE feature_key = 'history'
   AND description LIKE '%|Sauvegardes%';

DELETE FROM acl_feature_definitions
 WHERE acl_entry = 'dashboard#main#backup_dashboard';

UPDATE acl_feature_definitions
   SET label = REPLACE(label, ', backup...', '...')
 WHERE feature_key = 'dashboard_superadmin_widgets'
   AND label LIKE '%, backup...%';

UPDATE acl_feature_definitions
   SET description = REPLACE(description, '|Sauvegardes', '')
 WHERE feature_key = 'dashboard_superadmin_widgets'
   AND description LIKE '%|Sauvegardes%';

UPDATE version SET Number = 24;

COMMIT;
