<?php
/*
 * (c) 2004-2007 Linbox / Free&ALter Soft, http://linbox.com
 * (c) 2007 Mandriva, http://www.mandriva.com
 * (c) 2016-2023 Siveo, http://www.siveo.net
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
 * file /modules/base/computers/ajaxComputersList.php
 */
?>

<script>
    jQuery(function() {
        jQuery(".infomach").tooltip({
            position: {
                my: "left top",
                at: "left bottom+10",
                collision: "flipfit"
            },
            items: "[mydata]",
            content: function() {
                var element = jQuery(this);
                if (element.is("[mydata]")) {
                    return element.attr("mydata");
                }
            }
        });
    });
</script>
<?php


require_once("modules/base/includes/computers.inc.php");
require_once("modules/base/includes/computers_list.inc.php");

global $conf;



$maxperpage = $conf["global"]["maxperpage"];
$canbedeletedfromgroup = null;
$canbedeleted = true;
$is_group = false;

$filter = array('hostname' => $_GET["filter"]);
$start = $_GET["start"] ?? 0;
if (isset($_SESSION['computerpresence'])  && $_SESSION['computerpresence'] != "all_computer")
    $filter['computerpresence'] = $_SESSION['computerpresence'];

if (isset($_GET['location'])) {
    $filter['location'] = $_GET['location'];
    if (!empty($_GET['gid'])) {
        $_SESSION['computers.selected_location.' . $_GET['gid']] = $_GET['location'];
    } else {
        $_SESSION['computers.selected_location'] = $_GET['location'];
    }
}
if (isset($_SESSION['request'])) {
    $filter['request'] = $_SESSION['request'];
}
if (isset($_GET['equ_bool'])) {
    $filter['equ_bool'] = urldecode($_GET['equ_bool']);
}
if (isset($_GET['imaging_server'])) {
    $filter['imaging_server'] = $_GET['imaging_server'];
}

if (in_array("dyngroup", $_SESSION["modulesList"])) {
    require_once("modules/medulla_server/includes/groups_xmlrpc.inc.php");
    require_once("modules/dyngroup/includes/dyngroup.php");
    if (isset($_GET['gid'])) {
        $filter['gid'] = $_GET['gid'];
        $canbedeletedfromgroup = true;
        $canbedeleted = false;
        $is_group = true;
        if (isrequest_group($_GET['gid'])) {
            $canbedeletedfromgroup = false;
        }
    }
}

$cl = getRestrictedComputersList($start, $start + $maxperpage, $filter, False);
$cl1 = array();
foreach ($cl as $k => $v) {
    $cl1[$v[1]['cn'][0] . $k] = $k;
}
$names = array();

function my_cmp($a, $b)
{
    return strcmp(strtolower($a), strtolower($b));
}


uksort($cl1, "my_cmp");
foreach ($cl1 as $k1 => $k) {
    $names[] = join_value($cl[$k]);
}
$count = getRestrictedComputersListLen($filter);
/* Check:
 *   - if MSC is configured with file download capability
 *   - if MSC is configured with VNC client capability
 * */


$msc_can_download_file = False;
$msc_vnc_show_icon = False;

if (in_array("msc", $_SESSION["supportModList"]) || in_array("xmppmaster", $_SESSION["supportModList"])) {
    require_once("modules/msc/includes/scheduler_xmlrpc.php");
    require_once("modules/msc/includes/mscoptions_xmlrpc.php");
    $msc_can_download_file = msc_can_download_file();
    $msc_vnc_show_icon = web_vnc_show_icon();
}

if (isset($_GET["id"]) && isset($_GET["cmd_id"])) {
    $result = list_computers(
        $names,
        $filter,
        $count,
        $canbedeleted,
        $canbedeletedfromgroup,
        $is_group,
        $msc_can_download_file,
        $msc_vnc_show_icon,
        $_GET["cmd_id"],
        $_GET["login"],
        $_GET["id"],
        $_GET["hos"],
        $_GET["ses"],
        $_GET["sta"]
    );
} else {
    if (isset($_GET["cmd_id"])) {
        list_computers($names, $filter, $count, $canbedeleted, $canbedeletedfromgroup, $is_group, $msc_can_download_file, $msc_vnc_show_icon, $_GET["cmd_id"], $_GET["login"]);
    } else {
        list_computers($names, $filter, $count, $canbedeleted, $canbedeletedfromgroup, $is_group, $msc_can_download_file, $msc_vnc_show_icon);
    }
}

function join_value($n)
{
    $ret = array();
    foreach ($n[1] as $k => $v) {
        if (is_array($v)) {
            $ret[$k] = join(", ", $v);
        } else {
            $ret[$k] = $v;
        }
    }
    return $ret;
}
$_GET['groupname'] = isset($_GET['groupname']) ? $_GET['groupname'] : null;
if (in_array("dyngroup", $_SESSION["modulesList"]) and in_array("glpi", $_SESSION["modulesList"]) and isset($_GET['gid'])) {
    // Custom inventory export (choose the inventory sections)
    // urlStr(..., false): raw "&" separators, escaped once below by htmlspecialchars
    // (urlStr() already returns "&amp;" by default, which was escaped twice).
    $exportUrl = urlStr("base/computers/inventory_export", array('gid' => $_GET['gid'], 'groupname' => $_GET['groupname']), false);
    // Rendered like the group toolbar action (ul.action li.csv) so that it gets
    // the same icon and the same green color filter as the other action icons.
?><ul class="action action-left">
    <li class="csv"><a href="#" title="<?php echo _T("Csv export", "dyngroup"); ?>" onclick="PopupWindow(event, '<?php echo htmlspecialchars($exportUrl, ENT_QUOTES, 'UTF-8'); ?>'); return false;">&nbsp;</a></li>
</ul>
<?php } ?>

<style type="text/css">
    td:hover {
        cursor: pointer;
    }
</style>
<script type="text/javascript">
    jQuery('tbody tr td').not(":has(a)").click(function() {
        jQuery('#param').val(jQuery(this).text().replace(/&nbsp;/g, ' '));
        pushSearch();
    });
</script>
