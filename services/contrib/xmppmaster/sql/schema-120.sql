-- SPDX-FileCopyrightText: 2026 Medulla, http://www.medulla-tech.io
-- SPDX-License-Identifier: GPL-2.0-or-later
-- file : services/contrib/xmppmaster/sql/schema-120.sql
--
-- =======================================
-- Database xmppmaster
-- =======================================
-- Remove the file-transfer dependent agent log quick action.

USE `xmppmaster`;

START TRANSACTION;

DELETE FROM `qa_custom_command`
 WHERE `namecmd` = 'Download agent log to file-transfer folder';

UPDATE version SET Number = 120;

COMMIT;
