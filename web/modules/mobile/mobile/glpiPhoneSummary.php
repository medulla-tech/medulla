<?php
/*
 * (c) 2024-2025 Medulla, http://www.medulla-tech.io
 *
 * Summary of a GLPI phone (glpi_phones row), displayed in the GLPI
 * inventory tab of a phone in the mobile module.
 */

require_once("modules/glpi/includes/xmlrpc.php");
require_once("modules/medulla_server/includes/utilities.php");

$uuid = str_replace('UUID', '', clean_xss($_GET['uuid'] ?? ''));
$phone = ($uuid !== '') ? xmlrpc_get_phone_inventory($uuid) : array();

if (!is_array($phone) || count($phone) == 0) {
    printf('<p>%s</p>', _T('No record found.', 'glpi'));
} else {
    $labels = array(
        'name'                  => _T('Name', 'glpi'),
        'entity'                => _T('Entity', 'glpi'),
        'location'              => _T('Location', 'glpi'),
        'phone_type'            => _T('Type', 'glpi'),
        'manufacturer'          => _T('Manufacturer', 'glpi'),
        'brand'                 => _T('Brand', 'glpi'),
        'model'                 => _T('Model', 'glpi'),
        'serial'                => _T('Serial number', 'mobile'),
        'otherserial'           => _T('Inventory number', 'glpi'),
        'number_line'           => _T('Phone number', 'glpi'),
        'username'              => _T('User', 'glpi'),
        'contact'               => _T('Contact', 'glpi'),
        'contact_num'           => _T('Contact number', 'glpi'),
        'comment'               => _T('Comments', 'glpi'),
        'date_mod'              => _T('Last update', 'glpi'),
        'last_inventory_update' => _T('Last inventory update', 'glpi'),
    );

    $keys = array();
    $values = array();
    foreach ($labels as $field => $label) {
        $keys[] = $label;
        $values[] = clean_xss($phone[$field] ?? '');
    }

    $n = new ListInfos($keys, _T("Properties", "glpi"));
    $n->addExtraInfo($values, _T("Value", "glpi"));
    $n->setRowsPerPage(count($keys));
    $n->drawTable(0);
}
?>
