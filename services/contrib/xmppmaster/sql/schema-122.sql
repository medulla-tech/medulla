-- SPDX-FileCopyrightText: 2026 Medulla, http://www.medulla-tech.io
-- SPDX-License-Identifier: GPL-2.0-or-later
-- file : services/contrib/xmppmaster/sql/schema-122.sql
--
-- =======================================
-- Database xmppmaster
-- =======================================
-- Declare the session id parameter in utf8mb3, like logs.sessionname and deploy.sessionid, so that their indexes are used.

USE `xmppmaster`;

START TRANSACTION;

DROP PROCEDURE IF EXISTS `xmppmaster`.`mmc_delete_deploy_session_id`;
DROP PROCEDURE IF EXISTS `xmppmaster`.`mmc_restart_deploy_sessionid`;

DELIMITER $$
USE `xmppmaster`$$
CREATE PROCEDURE `mmc_delete_deploy_session_id`(IN IN_sessid VARCHAR(255) CHARACTER SET utf8mb3)
BEGIN
-- cette procedure supprime les deployement dans la table log et deploysuivant la session passe.
-- delete log information
DELETE FROM `xmppmaster`.`logs` WHERE (`sessionname` like IN_sessid);
DELETE FROM `xmppmaster`.`deploy` WHERE (`sessionid` like IN_sessid);
END$$

CREATE PROCEDURE `mmc_restart_deploy_sessionid`(IN IN_sessid VARCHAR(255) CHARACTER SET utf8mb3, in force_redeploy integer, in rechedule_deploy integer)
BEGIN
-- parameters
-- IN_sessid session id deployement
-- force_redeploy = 1 do not consider ignored status (variable: ignorestatus)
-- rechedule_deploy = 1 Replan the deploiements betwenn not and 1 day
-- TODO: Update the list on which we forbid redeploy.
SET @ignorestatus0 = "DEPLOYMENT SUCCESS";
SET @ignorestatus1 = "WAITING MACHINE ONLINE";
set @total = 0;
 IF force_redeploy > 0 THEN
	set @cmd = (select command from  xmppmaster.deploy where sessionid like IN_sessid limit 1);
 else
     set @cmd = (select command from  xmppmaster.deploy where sessionid like IN_sessid and state not in (@ignorestatus0,@ignorestatus1) limit 1);
 END IF;
 SELECT  COUNT(*) from    xmppmaster.deploy  where sessionid like IN_sessid into @total;
if @total != 0 THEN
	set @grp = (select group_uuid from  xmppmaster.deploy where sessionid like IN_sessid limit 1);
    set @name_mach = (select FS_JIDUSERTRUE(host) as host from  xmppmaster.deploy where sessionid like IN_sessid limit 1);
    set @fk_commands_on_host = (select id from msc.commands_on_host where FS_JIDUSERTRUE(host)=@name_mach and fk_commands = @cmd limit 1);
    DELETE FROM `xmppmaster`.`logs` WHERE (`sessionname` like IN_sessid);
	DELETE FROM `xmppmaster`.`deploy` WHERE (`sessionid` like IN_sessid);
    IF rechedule_deploy > 0 THEN
	   -- sinon recreation des deployement avec meme planification.
	   -- rechedule_deploy is 1 on s assure que le deployement soit rejoue quelque soit sa planification.
	   UPDATE `msc`.`commands` SET `end_date` = now() + INTERVAL 1 DAY WHERE (`id` =  @cmd); -- and  NOW() > end_date;
	END IF;
    UPDATE `msc`.`phase` SET `state` = 'ready' WHERE (`msc`.`phase`.`fk_commands_on_host` = @fk_commands_on_host );
 END IF;
END$$
DELIMITER ;

UPDATE version SET Number = 122;

COMMIT;
