<?php
/*
 * (c) 2026 Medulla, http://www.medulla-tech.io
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
 * along with MMC.  If not, see <http://www.gnu.org/licenses/>.
 */

/*
 * CSV export of the inventory of a group's computers.
 * Computers are selected server side with the logged-in user context
 * (group rights, entities).
 */
require_once("modules/medulla_server/includes/utilities.php"); # quickGet
require_once("modules/glpi/includes/xmlrpc.php");

$gid = quickGet('gid');
$location = quickGet('location');
$parts = isset($_GET['parts']) && is_array($_GET['parts']) ? array_values($_GET['parts']) : array();
$name = preg_replace('/[^A-Za-z0-9_.-]+/', '_', (string) quickGet('groupname'));
if ($name === '' || $name === '_') {
    $name = 'group_' . intval($gid);
}

$export = getGroupInventoryExport($gid, $parts, $location ? $location : "");

ob_end_clean();
header("Pragma: ");
header("Cache-Control: ");
header("Content-Type: text/csv; charset=UTF-8");
header('Content-Disposition: attachment; filename="' . $name . '_inventaire.csv"');

$out = fopen('php://output', 'w');
// UTF-8 BOM + ';' separator: opens directly in Excel with European locales
fwrite($out, "\xEF\xBB\xBF");

$headers = array(_T("Computer Name", "glpi"));
if (is_array($export) && isset($export['headers'])) {
    foreach ($export['headers'] as $h) {
        $headers[] = _T($h[0], "glpi") . " - " . _T($h[1], "glpi");
    }
}
fputcsv($out, $headers, ';');

if (is_array($export) && isset($export['rows'])) {
    foreach ($export['rows'] as $row) {
        fputcsv($out, $row, ';');
    }
}
fclose($out);
exit;
