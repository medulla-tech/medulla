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
 * Popup: choose the inventory sections to export for a group.
 * The export itself is done by inventory_export_csv.php.
 */
require_once("modules/dyngroup/includes/includes.php");
require_once("modules/glpi/includes/xmlrpc.php");

$gid = quickGet('gid');
$group = new Group($gid, true);

// Labels: same texts as the sections of a machine's Inventory tab
$labels = array(
    'Summary'        => _T('Summary', 'glpi'),
    'Administrative' => _T('Administrative', 'glpi'),
    'Processors'     => _T('Processors', 'glpi'),
    'Memory'         => _T('Memory', 'glpi'),
    'Harddrives'     => _T('Hard drives', 'glpi'),
    'Storage'        => _T('Storage', 'glpi'),
    'Network'        => _T('Network', 'glpi'),
    'NetworkCards'   => _T('Network cards', 'glpi'),
    'GraphicCards'   => _T('Graphic cards', 'glpi'),
    'SoundCards'     => _T('Sound cards', 'glpi'),
    'Controllers'    => _T('Controllers', 'glpi'),
    'Drives'         => _T('Drives', 'glpi'),
    'Others'         => _T('Others', 'glpi'),
    'Antivirus'      => _T('Antivirus', 'glpi'),
    'Registry'       => _T('Registry', 'glpi'),
);
$checkedByDefault = array('Summary', 'Processors', 'Memory', 'Storage');
$parts = getGroupInventoryExportParts();
?>
<h2><?php printf(_T("Inventory export of group <b>%s</b>", "dyngroup"), htmlspecialchars($group->getName(), ENT_QUOTES, 'UTF-8')); ?></h2>

<form action="<?php echo urlStr("base/computers/inventory_export_csv"); ?>" method="get" target="_blank">
    <input type="hidden" name="module" value="base" />
    <input type="hidden" name="submod" value="computers" />
    <input type="hidden" name="action" value="inventory_export_csv" />
    <input type="hidden" name="gid" value="<?php echo htmlspecialchars($gid, ENT_QUOTES, 'UTF-8'); ?>" />
    <input type="hidden" name="groupname" value="<?php echo htmlspecialchars($group->getName(), ENT_QUOTES, 'UTF-8'); ?>" />
    <p><?php echo _T("Choose the inventory sections to export (one line per computer):", "dyngroup"); ?></p>
    <ul style="list-style: none; columns: 2; padding-left: 0;">
<?php foreach ($parts as $part) {
    $label = isset($labels[$part]) ? $labels[$part] : $part;
    $checked = in_array($part, $checkedByDefault) ? 'checked' : '';
    $id = 'part_' . htmlspecialchars($part, ENT_QUOTES, 'UTF-8');
    echo '<li><input type="checkbox" name="parts[]" id="' . $id . '" value="' . htmlspecialchars($part, ENT_QUOTES, 'UTF-8') . '" ' . $checked . ' /> ';
    echo '<label for="' . $id . '">' . htmlspecialchars($label, ENT_QUOTES, 'UTF-8') . '</label></li>';
} ?>
    </ul>
    <p><i><?php echo _T("Large groups may take some time.", "dyngroup"); ?></i></p>
    <input type="submit" class="btnPrimary" value="<?php echo _T("Export CSV", "dyngroup"); ?>" onClick="setTimeout(closePopup, 500);" />
    <input name="bback" type="submit" class="btnSecondary" value="<?php echo _T("Cancel", "dyngroup"); ?>" onClick="closePopup(); return false;" />
</form>
