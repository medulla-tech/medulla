<?php
/*
 * (c) 2024-2025 Medulla, http://www.medulla-tech.io
 *
 * One GLPI inventory tab (Network, Softwares, Volumes, OS, Components) of a phone,
 * displayed in the GLPI inventory tabs of a phone in the mobile module.
 * Rows come from glpi.getPhoneInventoryPart.
 */

require_once("modules/glpi/includes/xmlrpc.php");
require_once("modules/medulla_server/includes/utilities.php");

$uuid = str_replace('UUID', '', clean_xss($_GET['uuid'] ?? ''));
$part = clean_xss($_GET['part'] ?? '');

$columns = array(
    'Network' => array(
        'name'         => _T('Name', 'glpi'),
        'network_type' => _T('Network Type', 'glpi'),
        'mac'          => _T('MAC Address', 'glpi'),
        'ip'           => _T('IP', 'glpi'),
        'netmask'      => _T('Netmask', 'glpi'),
        'gateway'      => _T('Gateway', 'glpi'),
    ),
    'Softwares' => array(
        'name'    => _T('Name', 'glpi'),
        'version' => _T('Version', 'glpi'),
    ),
    'Volumes' => array(
        'name'       => _T('Name', 'glpi'),
        'device'     => _T('Device', 'glpi'),
        'mountpoint' => _T('Mount Point', 'glpi'),
        'filesystem' => _T('Filesystem', 'glpi'),
        'size'       => _T('Size', 'glpi'),
        'free_size'  => _T('Free Size', 'glpi'),
    ),
    'OS' => array(
        'operating_system' => _T('Operating System', 'glpi'),
        'version'          => _T('Version', 'glpi'),
        'service_pack'     => _T('Service Pack', 'glpi'),
        'architecture'     => _T('Architecture', 'glpi'),
    ),
    'Components' => array(
        'component_type' => _T('Type', 'glpi'),
        'designation'    => _T('Designation', 'glpi'),
        'manufacturer'   => _T('Manufacturer', 'glpi'),
        'serial'         => _T('Serial Number', 'glpi'),
    ),
);

$rows = ($uuid !== '' && isset($columns[$part])) ? xmlrpc_get_phone_inventory_part($uuid, $part) : array();

if (!is_array($rows) || count($rows) == 0) {
    printf('<p>%s</p>', _T('No record found.', 'glpi'));
} else {
    $fields = array_keys($columns[$part]);
    $labels = array_values($columns[$part]);

    $firstColumn = array();
    foreach ($rows as $row) {
        $firstColumn[] = clean_xss($row[$fields[0]] ?? '');
    }
    $n = new ListInfos($firstColumn, $labels[0]);

    for ($i = 1; $i < count($fields); $i++) {
        $column = array();
        foreach ($rows as $row) {
            $column[] = clean_xss($row[$fields[$i]] ?? '');
        }
        $n->addExtraInfo($column, $labels[$i]);
    }

    $n->setRowsPerPage(count($rows));
    $n->drawTable(0);
}
?>
