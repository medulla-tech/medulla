<?php
session_name("PULSESESSION");
session_start();
?>
<?php
/*
 * (c) 2015 Siveo, http://http://www.siveo.net
 *
 * $Id$
 *
 * This file is part of Mandriva Management Console (MMC).
 *
 * MMC is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation; either version 2 of the License, or
 * (at your option) any later version.
 *
 * MMC is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with MMC.  If not, see <http://www.gnu.org/licenses/>.

 * file : actionreversesshguacamole.php
 */

require_once("../../base/includes/computers.inc.php");
require_once("../../../includes/config.inc.php");
require_once("../../../includes/i18n.inc.php");
require_once("../../../includes/acl.inc.php");
require_once("../../../includes/session.inc.php");
require_once("../../../includes/PageGenerator.php");
require_once("../../../includes/utils.inc.php");

require_once('../includes/xmlrpc.php');

require_once("../../medulla_server/includes/locations_xmlrpc.inc.php");

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') {
    http_response_code(405);
    exit;
}

verifyCSRFToken($_POST);

if (!hasCorrectAcl('base', 'computers', 'vnc_client')) {
    http_response_code(403);
    echo json_encode(array("status" => "denied"));
    exit;
}

// Identifiant de journal : le relais y écrit GUACAMOLE_TUNNEL_READY dès que
// le tunnel inverse écoute (plugin guacamole du relais >= 1.23).
$waitid = "guacwait" . bin2hex(random_bytes(8));
xmlrpc_runXmppReverseSSHforGuacamole($_POST['uuid'], $_POST['cux_id'], $_POST['cux_type'], $waitid);

xmlrpc_setfromxmppmasterlogxmpp('Reverse SSH for Guacamole on machine '. $_POST['cn']."[".$_POST['uuid']."]".', connecion id: '.$_POST['cux_id'].', connection type: '.$_POST['cux_type'],
                                $type = "Remote",
                                $sessionname = '' ,
                                $priority = 0,
                                $who = $_POST['cn'],
                                $how = 'xmpp',
                                $why = '',
                                $action = 'Reverse SSH for Guacamole on machine',
                                $touser =  $_POST['cn'],
                                $fromuser = "session user ".$_SESSION["login"],
                                'Remote_desktop | Guacamole');
// Attente du tunnel inverse avant l'ouverture de Guacamole.
// `reversessh_timeout` (mmc.ini.local, section [guacamole]) est le délai
// MAXIMAL, en secondes (60 par défaut, entre 0 et 120) : on rend la main dès
// que le relais signale que le tunnel écoute. Un relais qui ne le signale pas
// (version précédente) donne le comportement d'origine : délai complet.
$delay = 60;
if (isset($conf['guacamole']['reversessh_timeout'])) {
    $delay = intval($conf['guacamole']['reversessh_timeout']);
}
$delay = max(0, min(120, $delay));

// Libère la session PHP pendant l'attente : sinon toutes les pages de
// l'utilisateur restent bloquées jusqu'à la fin du délai.
session_write_close();

$status = "timeout";
$deadline = microtime(true) + $delay;
while (microtime(true) < $deadline) {
    usleep(500000);
    $logs = xmlrpc_getlinelogssession($waitid);
    if (is_array($logs) && !empty($logs['log'])) {
        foreach ($logs['log'] as $line) {
            if (strpos($line['text'], 'GUACAMOLE_TUNNEL_READY') === 0) {
                $status = "ready";
                break 2;
            }
            if (strpos($line['text'], 'GUACAMOLE_TUNNEL_TIMEOUT') === 0) {
                $status = "failed";
                break 2;
            }
        }
    }
}

echo json_encode(array("status" => $status));
?>
