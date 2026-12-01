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
