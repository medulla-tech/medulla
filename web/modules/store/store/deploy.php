<?php
/*
 * (c) 2024-2025 Medulla, http://www.medulla-tech.io
 *
 * $Id$
 *
 * This file is part of MMC, http://www.medulla-tech.io
 *
 * MMC is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation; either version 3 of the License, or
 * any later version.
 *
 * MMC is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with MMC; If not, see <http://www.gnu.org/licenses/>.
 *
 * Medulla Store - Deploy package
 * Deploy a store package to machines or groups
 */

require("graph/navbar.inc.php");
require("localSidebar.php");
require_once("modules/store/includes/xmlrpc.php");
require_once("modules/pkgs/includes/xmlrpc.php");

// Get package parameters
$packageUuid = $_GET['packageUuid'] ?? '';
$pid = $_GET['pid'] ?? '';

if (empty($packageUuid)) {
    $p = new PageGenerator(_T("Deploy Package", 'store'));
    $p->setSideMenu($sidemenu);
    $p->display();
    new NotifyWidgetFailure(_T('No package selected', 'store'));
    return;
}

// Get package info from xmppdeploy.json (local package)
$packageName = '';
$packageVersion = '';
try {
    $json = json_decode(get_xmpp_package($packageUuid), true);
    if ($json && isset($json['info'])) {
        $packageName = $json['info']['name'] ?? '';
        $packageVersion = $json['info']['version'] ?? '';
    }
} catch (Exception $e) {
    // Package not found
}

// Enrich with store metadata (category, vendor, description, os)
// Linear scan of all software to find the one matching this package_uuid.
// For ~50 packages it's negligible; if the catalog grows a lot, consider
// adding a dedicated XML-RPC endpoint that resolves a package_uuid directly.
$packageCategory = '';
$packageVendor = '';
$packageDescription = '';
$packageOs = '';
try {
    $allSoft = xmlrpc_get_all_software(true, 0, 0, 'name');
    if (!empty($allSoft['data'])) {
        foreach ($allSoft['data'] as $soft) {
            $uuids = $soft['package_uuids'] ?? '';
            if (!empty($soft['package_uuid']) && $soft['package_uuid'] === $packageUuid
                || (is_string($uuids) && strpos($uuids, $packageUuid) !== false)) {
                $packageCategory = $soft['category'] ?? '';
                $packageVendor = $soft['vendor'] ?? '';
                $packageDescription = $soft['short_desc'] ?? '';
                $packageOs = $soft['os'] ?? '';
                break;
            }
        }
    }
} catch (Exception $e) {
    // Best-effort: tolerate failure of store enrichment
}

function deployOsLabel($os) {
    $label = OsIcon::text($os);
    if ($label !== '') {
        return $label;
    }
    return $os ? ucfirst($os) : '';
}

// Page title
$pageTitle = new PageGenerator(_T("Deploy Package", 'store'));
$pageTitle->setSideMenu($sidemenu);
$pageTitle->display();

// Tabbed content
$p = new TabbedPageGenerator();

// Package info displayed above tabs
$metaParts = array();
if ($packageCategory) $metaParts[] = '<span>' . htmlspecialchars($packageCategory) . '</span>';
if ($packageVendor)   $metaParts[] = '<span>' . htmlspecialchars($packageVendor) . '</span>';
$osLbl = deployOsLabel($packageOs);
if ($osLbl)           $metaParts[] = '<span>' . htmlspecialchars($osLbl) . '</span>';
$metaLine = !empty($metaParts)
    ? '<div style="margin-top:6px;font-size:12px;color:var(--color-text-medium);display:flex;flex-wrap:wrap;gap:14px;">' . implode('<span style="color:#bbb;">|</span>', $metaParts) . '</div>'
    : '';

$descLine = $packageDescription
    ? '<div style="margin-top:4px;font-size:13px;color:var(--color-text-medium);font-style:italic;">' . htmlspecialchars($packageDescription) . '</div>'
    : '';

$versionBadge = $packageVersion
    ? ' <span style="background:#e9ecef;padding:2px 10px;border-radius:4px;font-family:monospace;font-size:12px;color:var(--color-text-medium);vertical-align:middle;">v' . htmlspecialchars($packageVersion) . '</span>'
    : '';

$p->setDescription(
    '<div style="background:var(--gray-50);border:1px solid var(--gray-200);border-radius:8px;padding:14px 18px;margin-bottom:15px;display:flex;align-items:center;gap:12px;">'
    . '<img src="img/other/package.svg" width="28" height="28"/>'
    . '<div style="flex:1;">'
    . '<div style="font-size:16px;font-weight:600;color:var(--color-text-dark);">' . htmlspecialchars($packageName ?: $packageUuid) . $versionBadge . '</div>'
    . $metaLine
    . $descLine
    . '</div>'
    . '</div>'
);

// Tabs — pass package params to each tab
$deployOs = !empty($_GET['os']) ? $_GET['os'] : $packageOs;
$tabParams = array('packageUuid' => $packageUuid, 'pid' => $pid, 'packageName' => $packageName, 'packageVersion' => $packageVersion, 'os' => $deployOs);
$p->addTab("tabmachines", _T("Machines", "store"), "", "modules/store/store/tabMachinesDeploy.php", $tabParams);
$p->addTab("tabgroups", _T("Groups", "store"), "", "modules/store/store/tabGroupsDeploy.php", $tabParams);

// The default tab is shown without its link parameters
$_GET = array_merge($_GET, $tabParams);

$p->display();
?>
