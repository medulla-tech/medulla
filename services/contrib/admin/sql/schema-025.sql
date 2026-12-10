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
-- Schema 025 : ACL entries for the group quick action and the group
-- inventory export
--
-- Three pages had no ACL entry, so only root could open them. Each one
-- joins the feature of its neighbour page, with the same access level.
-- ----------------------------------------------------------------------

-- acl_feature_definitions has no unique constraint: purge before insert
DELETE FROM acl_feature_definitions
 WHERE acl_entry IN ('xmppmaster#xmppmaster#deployquickgroup',
                     'base#computers#inventory_export',
                     'base#computers#inventory_export_csv');

-- Quick action on a group follows the quick action on a machine
INSERT INTO acl_feature_definitions (feature_key, label, description, category, superadmin_only, acl_entry, access_type, install_types)
SELECT feature_key, label, description, category, superadmin_only, 'xmppmaster#xmppmaster#deployquickgroup', access_type, install_types
  FROM acl_feature_definitions
 WHERE acl_entry = 'xmppmaster#xmppmaster#deployquick'
 ORDER BY id
 LIMIT 1;

-- Group inventory export follows the former CSV export
INSERT INTO acl_feature_definitions (feature_key, label, description, category, superadmin_only, acl_entry, access_type, install_types)
SELECT feature_key, label, description, category, superadmin_only, 'base#computers#inventory_export', access_type, install_types
  FROM acl_feature_definitions
 WHERE acl_entry = 'base#computers#csv'
 ORDER BY id
 LIMIT 1;

INSERT INTO acl_feature_definitions (feature_key, label, description, category, superadmin_only, acl_entry, access_type, install_types)
SELECT feature_key, label, description, category, superadmin_only, 'base#computers#inventory_export_csv', access_type, install_types
  FROM acl_feature_definitions
 WHERE acl_entry = 'base#computers#csv'
 ORDER BY id
 LIMIT 1;

UPDATE version SET Number = 25;

COMMIT;
