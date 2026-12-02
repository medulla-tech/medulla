-- SPDX-FileCopyrightText: 2026 Medulla, http://www.medulla-tech.io
-- SPDX-License-Identifier: GPL-2.0-or-later
-- file : services/contrib/xmppmaster/sql/schema-121.sql
--
-- =======================================
-- Database xmppmaster
-- =======================================
-- Remove the Syncthing (peer to peer) deployment.

USE `xmppmaster`;

START TRANSACTION;

DROP TRIGGER IF EXISTS `xmppmaster`.`deploy_AFTER_DELETE`;

DROP TABLE IF EXISTS `syncthing_machine`;
DROP TABLE IF EXISTS `syncthing_ars_cluster`;
DROP TABLE IF EXISTS `syncthing_deploy_group`;

ALTER TABLE `xmppmaster`.`deploy`
    DROP INDEX IF EXISTS `ind_syncthing`,
    DROP COLUMN IF EXISTS `syncthing`;

ALTER TABLE `xmppmaster`.`historydeploy`
    DROP COLUMN IF EXISTS `syncthing`;

ALTER TABLE `xmppmaster`.`has_login_command`
    DROP COLUMN IF EXISTS `syncthing`;

DELIMITER $$
USE `xmppmaster`$$
CREATE TRIGGER `xmppmaster`.`deploy_AFTER_DELETE` AFTER DELETE ON `deploy` FOR EACH ROW
BEGIN
INSERT INTO historydeploy
      (id,
      title,
      jidmachine,
      jid_relay,
      pathpackage,state,sessionid,
      start,
      startcmd,
      endcmd,
      inventoryuuid,
      host,
      user,
      command,
      group_uuid,
      login,
      macadress,
      result,
      subdep)
    VALUES
      (OLD.id,
      OLD.title,
      OLD.jidmachine,
      OLD.jid_relay,
      OLD.pathpackage,
      OLD.state,
      OLD.sessionid,
      OLD.start,
      OLD.startcmd,
      OLD.endcmd,
      OLD.inventoryuuid,
      OLD.host,
      OLD.user,
      OLD.command,
      OLD.group_uuid,
      OLD.login,
      OLD.macadress,
      OLD.result,
      OLD.subdep);
END$$
DELIMITER ;

UPDATE version SET Number = 121;

COMMIT;
