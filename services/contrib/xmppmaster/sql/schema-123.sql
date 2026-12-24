-- SPDX-FileCopyrightText: 2026 Medulla, http://www.medulla-tech.io
-- SPDX-License-Identifier: GPL-2.0-or-later
-- file : services/contrib/xmppmaster/sql/schema-123.sql
--
-- =======================================
-- Database xmppmaster
-- =======================================
-- Remove the VNC screen selection quick actions, the remote control window now selects the screen itself.

USE `xmppmaster`;

START TRANSACTION;

DELETE FROM `qa_custom_command`
 WHERE `user` = 'allusers'
   AND `os` = 'windows'
   AND `namecmd` IN ('VNC view primary screen',
                     'VNC view secondary screen',
                     'VNC view third screen',
                     'VNC view all screen');

UPDATE version SET Number = 123;

COMMIT;
