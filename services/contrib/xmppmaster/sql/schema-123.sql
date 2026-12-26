-- SPDX-FileCopyrightText: 2026 Medulla, http://www.medulla-tech.io
-- SPDX-License-Identifier: GPL-2.0-or-later
-- file : services/contrib/xmppmaster/sql/schema-123.sql
--
-- =======================================
-- Database xmppmaster
-- =======================================
-- VNC screen selection quick actions: call tvnserver.exe by its full path. Since version 2.8.84, TightVNC
-- refuses the control commands of a program launched from a path other than the one of the service.

USE `xmppmaster`;

START TRANSACTION;

UPDATE `qa_custom_command`
   SET `customcmd` = REPLACE(`customcmd`,
                             '"c:\\Progra~1\\TightVNC\\tvnserver.exe"',
                             '"C:\\Program Files\\TightVNC\\tvnserver.exe"')
 WHERE `os` = 'windows'
   AND INSTR(`customcmd`, '"c:\\Progra~1\\TightVNC\\tvnserver.exe"') > 0;

UPDATE version SET Number = 123;

COMMIT;
