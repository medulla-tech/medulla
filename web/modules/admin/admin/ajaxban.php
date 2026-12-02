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

global $conf;

$jid_ars = isset($_GET['jid']) && is_string($_GET['jid']) ? $_GET['jid'] : '';
$hostname = isset($_GET['hostname']) && is_string($_GET['hostname']) ? $_GET['hostname'] : '';
$filter = isset($_GET['filter']) && is_string($_GET['filter']) ? $_GET['filter'] : '';
$start = isset($_GET['start']) ? max(0, (int)$_GET['start']) : 0;
$maxperpage = isset($_GET['maxperpage']) ? (int)$_GET['maxperpage'] : 0;
if ($maxperpage <= 0) {
    $maxperpage = (int)$conf["global"]["maxperpage"];
}

$machines = xmlrpc_get_machines_ban_state($jid_ars, $start, $maxperpage, $filter);
$total = is_array($machines) && !empty($machines['total']) ? (int)$machines['total'] : 0;
$datas = is_array($machines) && !empty($machines['datas']) && is_array($machines['datas']) ? $machines['datas'] : [];

if ($total == 0 || empty($datas)) {
    EmptyStateBox::show(
        $filter === ''
            ? _T("No machine on this relay", "admin")
            : _T("No machine matches the search", "admin")
    );
    return;
}

$names = [];
$presences = [];
$states = [];
$dates = [];
$actions = [];
$params = [];

foreach ($datas as $machine) {
    $jid = !empty($machine['jid']) ? (string)$machine['jid'] : '';
    $name = !empty($machine['hostname']) ? (string)$machine['hostname'] : $jid;
    $banned = !empty($machine['banned']);
    $safeName = htmlspecialchars($name, ENT_QUOTES, 'UTF-8');

    $names[] = '<span title="' . htmlspecialchars($jid, ENT_QUOTES, 'UTF-8') . '">' . $safeName . '</span>';
    $presences[] = !empty($machine['enabled']) ? "machineNamepresente" : "machineName";
    $states[] = $banned ? '<span class="relay-ban-badge">' . _T("Banned", "admin") . '</span>' : '';
    $dates[] = ($banned && !empty($machine['date'])) ? htmlspecialchars((string)$machine['date'], ENT_QUOTES, 'UTF-8') : '';

    $params[] = [
        'jid' => $jid_ars,
        'hostname' => $hostname,
        'machine' => $jid,
        'machine_name' => $name,
        'subaction' => $banned ? 'unban' : 'ban',
    ];

    if ($banned) {
        $confirm = sprintf(_T("Unban machine <strong>%s</strong>?", "admin"), $safeName)
            . '<br>' . _T("The machine will be able to register with the relay again.", "admin");
    } else {
        $confirm = sprintf(_T("Ban machine <strong>%s</strong>?", "admin"), $safeName)
            . '<br>' . _T("The machine will no longer be able to connect to Medulla.", "admin");
    }

    $actions[] = new ActionConfirmItem(
        $banned ? _T("Unban", "admin") : _T("Ban", "admin"),
        "ban",
        $banned ? "unban" : "ban",
        "",
        "admin",
        "admin",
        $confirm,
        null,
        300,
        false,
        'POST'
    );
}

$n = new OptimizedListInfos($names, _T("Machine", "admin"));
$n->disableFirstColumnActionLink();
$n->setMainActionClasses($presences);
$n->addExtraInfoRaw($states, _T("Status", "admin"));
$n->addExtraInfoRaw($dates, _T("Banned since", "admin"));
$n->setItemCount($total);
$n->setNavBar(new AjaxNavBar($total, $filter, "updateSearchParamformRunning"));
$n->addActionItemArray($actions);
$n->setParamInfo($params);
$n->start = 0;
$n->end = $total;

$n->display();
?>
