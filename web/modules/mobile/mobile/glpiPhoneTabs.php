<?php
/*
 * (c) 2024-2025 Medulla, http://www.medulla-tech.io
 *
 * GLPI inventory tabs for a phone, displayed within the mobile module
 * (uses the mobile sidebar instead of the computers sidebar).
 *
 * Functionally identical to modules/glpi/glpi/tabs.php but keeping the
 * user inside the mobile module context.
 */

require_once("modules/glpi/includes/xmlrpc.php");
require("modules/mobile/mobile/localSidebar.php");
require("graph/navbar.inc.php");
require_once("modules/medulla_server/includes/utilities.php");

global $conf;
$glpidisplayname = (!empty($conf['global']['glpidisplayname'])) ? htmlentities($conf['global']['glpidisplayname']) : "GLPI";

right_top_shortcuts_display();

if (!isset($_GET['hostname'])) { $_GET['hostname'] = $_GET['cn'] ?? ''; }
if (!isset($_GET['uuid']))     { $_GET['uuid']     = $_GET['objectUUID'] ?? ''; }

$uuid     = isset($_GET['uuid'])     ? $_GET['uuid']              : '';
$hostname = isset($_GET['hostname']) ? clean_xss($_GET['hostname']) : '';

if ($hostname === '' && $uuid !== '') {
    $phone = xmlrpc_get_phone_inventory(str_replace('UUID', '', clean_xss($uuid)));
    if (is_array($phone) && !empty($phone['name'])) {
        $hostname = clean_xss($phone['name']);
    }
}

$uri = getGlpiPhoneUri();
if ($uri) {
    $glpi_link = sprintf('<a href="%s" target="new">%s</a>', $uri . str_replace('UUID', '', clean_xss($uuid)), $glpidisplayname);
} else {
    $glpi_link = $glpidisplayname;
}

$p = new TabbedPageGenerator();
$p->setSideMenu($sidemenu);

if (!xmlrpc_check_saas()) {
    $p->addTop(sprintf(_T("%s's inventory %s", "glpi"), $hostname, $glpi_link), "modules/glpi/glpi/header.php");
} else {
    $p->addTop(sprintf(_T("%s's inventory %s", "glpi"), $hostname, ''), "modules/glpi/glpi/header.php");
}

$p->addTab("tab0", _T('Summary', 'glpi'), "", "modules/mobile/mobile/glpiPhoneSummary.php", ['uuid' => $uuid]);
$p->addTab("tab1", _T('Network', 'glpi'), "", "modules/mobile/mobile/glpiPhonePart.php", ['uuid' => $uuid, 'part' => 'Network']);
$p->addTab("tab2", _T('Software', 'glpi'), "", "modules/mobile/mobile/glpiPhonePart.php", ['uuid' => $uuid, 'part' => 'Softwares']);
$p->addTab("tab3", _T('Volumes', 'glpi'), "", "modules/mobile/mobile/glpiPhonePart.php", ['uuid' => $uuid, 'part' => 'Volumes']);
$p->addTab("tab4", _T('OS', 'glpi'), "", "modules/mobile/mobile/glpiPhonePart.php", ['uuid' => $uuid, 'part' => 'OS']);
$p->addTab("tab5", _T('Components', 'glpi'), "", "modules/mobile/mobile/glpiPhonePart.php", ['uuid' => $uuid, 'part' => 'Components']);

$p->display();
?>
