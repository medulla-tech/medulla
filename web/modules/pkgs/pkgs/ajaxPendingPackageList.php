<?php
/**
 * (c) 2004-2007 Linbox / Free&ALter Soft, http://linbox.com
 * (c) 2007-2008 Mandriva, http://www.mandriva.com/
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
 * along with MMC; if not, write to the Free Software
 * Foundation, Inc., 51 Franklin St, Fifth Floor, Boston, MA  02110-1301  USA
 */

require_once("modules/pkgs/includes/xmlrpc.php");
require_once("modules/msc/includes/package_api.php");
require_once("modules/xmppmaster/includes/xmlrpc.php");
global $conf;
$maxperpage = $conf["global"]["maxperpage"];

$filter = array('filter'=> $_GET["filter"],  'pending'=>true);//'location'=> $_GET['location'],
$filter1 = $_GET["filter"];//. '##'.$_GET['location']

// if ($_GET['location']) {
//     $filter['packageapi'] = getPApiDetail(base64_decode($_GET['location']));
// //    $_SESSION['PACKAGEAPI'][base64_decode($_GET['location'])];
// }
if (isset($_GET["start"])) $start = $_GET["start"];
else $start = 0;

if (isset($_GET["end"])) $end = $_GET["end"];
else $end = 9;


$packages = xmlrpc_xmppGetAllPackages($filter, $start, $end);
$count = $packages[0];
$packages = $packages[1];

if ($count == 0) {
    EmptyStateBox::show(
        $filter1 != ''
            ? _T("No package matches the search", "pkgs")
            : _T("No pending package", "pkgs")
    );
    return;
}

$empty = new EmptyActionItem();
$assoc = new ActionItem(_T("Associate package", "pkgs"), "associate_files", "associate_files", "pkgs", "pkgs", "pkgs");
//$assoc_list = array();
$desc = $params = $names = $versions = $sizes = $os = array();
foreach ($packages as $p) {
    $p = $p[0];
//     if ($p['why'] || $p['why'] == 'association') {
//         $assoc_list[] = $assoc;
//     } else {
//         $assoc_list[] = $empty;
//     }
    $listfiles = "";
    foreach ($p['files'] as $file) {
        $listfiles .= "\t".$file['name']." : ".ByteSize::text($file['size'])."\n";
    }
    $names[] = PackageName::renderWithFiles($p['label'], $p['metagenerator'] ?? null, safeCount($p['files']), $listfiles);
    $versions[] = $p['version'];
    $desc[] = PackageDescription::render($p['description']);
    $sizes[] = ByteSize::text($p['size'] ?? null);
    $os[] =OsIcon::render($p['targetos']);
    $params[] = array('pid'=>base64_encode($p['id']), 'from'=>'pending', 'plabel'=>base64_encode($p['label']), 'pversion'=>base64_encode($p['version']), 'mode'=>'edit');//, 'why'=>$p['why']
    $uuid = $p['id'];
    $ids[] = 'p_' . $uuid;
}
$n = new OptimizedListInfos($names, _T("Package name", "pkgs"));
$n->setResizable();
$n->setCssIds($ids);
$n->disableFirstColumnActionLink();
$n->addExtraInfo($desc, _T("Description", "pkgs"));
$n->addExtraInfoCentered(VersionPill::renderAll($versions), _T("Version", "pkgs"));
$n->addExtraInfoCentered($sizes, _T("Size", "pkgs"));
$n->addExtraInfoCentered($os, _T("Os", "pkgs"));
$n->setItemCount($count);
$n->setNavBar(new AjaxNavBar($count, $filter1));
$n->setParamInfo($params);
$n->start = 0;
$n->end = $count - 1;
//$n->addActionItem($assoc_list);
if(isExpertMode())
  echo '<div class="action-button-container"><a class="btnPrimary" href="'.urlStrRedirect("pkgs/pkgs/pending", array('delete' => 'all', 'auth_token' => $_SESSION['auth_token'] ?? '')).'">'._T('Remove all packages from pending', 'pkgs').'</a></div>';
$n->addActionItem(new ActionPopupItem(_T("Show mirrors", "pkgs"), "rsync", "info", "pkgs", "pkgs", "pkgs"));
$n->addActionItem(new ActionPopupItem(_T("Remove packages from pending", "pkgs"),"desynchronization","delete","pkgs", "pkgs", "pkgs"));
$n->display();

?>
