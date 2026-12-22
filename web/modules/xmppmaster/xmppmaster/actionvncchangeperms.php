<?php
session_name("PULSESESSION");
session_start();
?>
<?php
/*
 * (c) 2017 Siveo, http://http://www.siveo.net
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

// Same right as the remote control itself; the approval setting is 0 or 1 only
if (!hasCorrectAcl('base', 'computers', 'vnc_client')
    || !isset($_POST['askpermission'])
    || !in_array($_POST['askpermission'], array('0', '1'), true)) {
    http_response_code(403);
    echo json_encode(array("status" => "denied"));
    exit;
}

switch($_POST['action']){
    case "deployquick":
        // work for one machine
        echo xmlrpc_callvncchangeperms($_POST['objectUUID'], $_POST['askpermission']);
        xmlrpc_setfromxmppmasterlogxmpp("QA : user ".$_SESSION['login']." requests VNC permissions change on machine : ".$_POST['cn'],
                                    "QA",
                                    '',
                                    0,
                                    $_POST['cn'],
                                    'Manuel',
                                    '',
                                    '',
                                    '',
                                    "session user ".$_SESSION["login"],
                                    'QuickAction | VNC permissions change');
        $result = $_POST;
        echo json_encode($result);
        break;
}
?>
