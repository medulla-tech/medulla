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
-- Schema 026 : ACL entries for the deletion of machines
--
-- Deleting several machines at once joins the feature of the deletion of
-- one machine, with the same access level. Machines without inventory get
-- a feature of their own.
-- ----------------------------------------------------------------------

-- acl_feature_definitions has no unique constraint: purge before insert
DELETE FROM acl_feature_definitions
 WHERE acl_entry IN ('base#computers#ajaxDeleteMachinesBulk',
                     'base#computers#ajaxDeleteUninventoriedBulk');

-- Deleting several machines follows the deletion of one machine
INSERT INTO acl_feature_definitions (feature_key, label, description, category, superadmin_only, acl_entry, access_type, install_types)
SELECT feature_key, label, description, category, superadmin_only, 'base#computers#ajaxDeleteMachinesBulk', access_type, install_types
  FROM acl_feature_definitions
 WHERE acl_entry = 'base#computers#delete'
 ORDER BY id
 LIMIT 1;

-- Machines without inventory belong to no entity: super admin, on-premise only
INSERT INTO acl_feature_definitions (feature_key, label, description, category, superadmin_only, acl_entry, access_type, install_types) VALUES
('computers_uninventoried_bulk_delete', 'Postes non inventoriés - suppression', 'Suppression des machines non inventoriées', 'inventory', 1, 'base#computers#ajaxDeleteUninventoriedBulk', 'rw', 'onpremise');

-- Granted to Super-Admin when the profile exists; uk_profile_feature makes
-- the replay a no-op
INSERT IGNORE INTO acl_profile_features (profile_name, feature_key, access_level, install_type)
SELECT profile_name, 'computers_uninventoried_bulk_delete', 'rw', 'onpremise'
  FROM acl_profiles
 WHERE profile_name = 'Super-Admin';

UPDATE version SET Number = 26;

COMMIT;
