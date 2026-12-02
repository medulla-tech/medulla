<?php
/*
 * (c) 2021 Siveo, http://www.siveo.net
 *
 * $Id$
 *
 * This file is part of MMC, http://www.siveo.net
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
 * along with MMC; if not, write to the Free Software
 * Foundation, Inc., 51 Franklin St, Fifth Floor, Boston, MA  02110-1301  USA
 *
 */

require_once("modules/xmppmaster/includes/xmlrpc.php");

function banNotifyInfo($message)
{
    $n = new NotifyWidget(false);
    $n->setLevel(4);
    $n->add('<div class="alert alert-info">' . $message . '</div>');
}

if (($_SERVER['REQUEST_METHOD'] ?? '') === 'POST') {
    verifyCSRFToken($_POST);

    $jid_ars = isset($_POST['jid']) && is_string($_POST['jid']) ? $_POST['jid'] : '';
    $hostname = isset($_POST['hostname']) && is_string($_POST['hostname']) ? $_POST['hostname'] : '';
    $machine = isset($_POST['machine']) && is_string($_POST['machine']) ? $_POST['machine'] : '';
    $machineName = isset($_POST['machine_name']) && is_string($_POST['machine_name']) ? $_POST['machine_name'] : '';
    $subactions = ['ban' => 'direct_ban', 'unban' => 'direct_unban'];
    $subaction = isset($_POST['subaction']) && is_string($_POST['subaction']) ? $_POST['subaction'] : '';

    if ($jid_ars === '') {
        banNotifyInfo(_T("Request refused.", "admin"));
        header("Location: " . urlStrRedirect("admin/admin/relaysList"));
        exit;
    }

    if ($machine === '' || !isset($subactions[$subaction])) {
        banNotifyInfo(_T("Request refused.", "admin"));
    } else {
        $result = xmlrpc_ban_machines($subactions[$subaction], $jid_ars, [$machine]);
        $done = is_array($result) && isset($result['jid_machines']) && is_array($result['jid_machines'])
            ? $result['jid_machines']
            : null;

        if ($done === null) {
            banNotifyInfo(_T("Request refused.", "admin"));
        } elseif (in_array($machine, $done, true)) {
            new NotifyWidgetSuccess(sprintf(
                $subaction === 'ban'
                    ? _T("Machine <strong>%s</strong> banned.", "admin")
                    : _T("Machine <strong>%s</strong> unbanned.", "admin"),
                htmlspecialchars($machineName, ENT_QUOTES, 'UTF-8')
            ));
        } else {
            banNotifyInfo(_T("No change: the machine is already in this state.", "admin"));
        }
    }

    header("Location: " . urlStrRedirect("admin/admin/ban", ['jid' => $jid_ars, 'hostname' => $hostname]));
    exit;
}

$jid_ars = isset($_GET['jid']) && is_string($_GET['jid']) ? $_GET['jid'] : '';
$hostname = isset($_GET['hostname']) && is_string($_GET['hostname']) ? $_GET['hostname'] : '';

if ($jid_ars === '') {
    header("Location: " . urlStrRedirect("admin/admin/relaysList"));
    exit;
}

require("graph/navbar.inc.php");
require("modules/admin/admin/localSidebar.php");

$p = new PageGenerator(sprintf(_T("Ban management on relay %s", "admin"), htmlspecialchars($hostname, ENT_QUOTES, 'UTF-8')));
$p->setSideMenu($sidemenu);
$p->display();

$ajax = new AjaxFilter(urlStrRedirect("admin/admin/ajaxban"), "container", ['jid' => $jid_ars, 'hostname' => $hostname], 'formRunning');
$ajax->display();
$ajax->displayDivToUpdate();
?>
