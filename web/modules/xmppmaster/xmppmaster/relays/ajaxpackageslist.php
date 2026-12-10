<?php
/**
 * (c) 2004-2007 Linbox / Free&ALter Soft, http://linbox.com
 * (c) 2007-2008 Mandriva, http://www.mandriva.com
 * (c) 2014-2020 Siveo, http://siveo.net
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

require_once("modules/xmppmaster/includes/html.inc.php");
require_once("modules/msc/includes/utilities.php");

global $conf;

$jid = (isset($_GET['jid'])) ? $_GET['jid'] : "";
$filter = (isset($_GET['filter'])) ? $_GET['filter'] : "";
// The pagination links send maxperpage=null when the page has no selector
$start = filter_var($_GET['start'] ?? 0, FILTER_VALIDATE_INT, ['options' => ['min_range' => 0]]);
$start = ($start === false) ? 0 : $start;
$maxperpage = filter_var($_GET['maxperpage'] ?? null, FILTER_VALIDATE_INT, ['options' => ['min_range' => 1]]);
$maxperpage = ($maxperpage === false) ? (int) $conf["global"]["maxperpage"] : $maxperpage;

$list = xmlrpc_get_packages_list($jid, ['filter' => $filter, 'start' => $start, 'maxperpage' => $maxperpage]);

if (empty($list['total'])) {
    EmptyStateBox::show(
        $filter != ''
            ? _T("No package matches the search", "pkgs")
            : _T("No package", "pkgs")
    );
    return;
}
$prettySize = [];
$row = 0;
$packagesname = [];

foreach($list['datas']['size'] as $size){

  $list['datas']['filesstr'] = [];
  $list['datas']['size'][$row] = ByteSize::text($size);

  $filesstr = "";
  $countfiles = 0;
  foreach($list['datas']['files'][$row] as $file){
    $filesstr .= "\t".$file[0]." : ".ByteSize::text($file[1])."\n";
    $countfiles++;
  }

  $packagesname[] = PackageName::renderWithFiles($list['datas']['name'][$row], $list['datas']['metagenerator'][$row], $countfiles, $filesstr);

  $row++;
}

$n = new ListInfos( $packagesname, _T("Package name", "pkgs"));
$n->setResizable();
$n->addExtraInfo( $list['datas']['description'], _T("Description", "pkgs"));
$n->addExtraInfoCentered( VersionPill::renderAll($list['datas']['version']), _T("Version", "pkgs"));
$n->addExtraInfoCentered( $list['datas']['size'], _T("Size", "pkgs"));
$n->addExtraInfoCentered( OsIcon::renderAll($list['datas']['os']), _T("Os", "pkgs"));
$n->addExtraInfoCentered( $list['datas']['licenses'], _T("Licenses", "pkgs"));
$n->setNavBar(new AjaxNavBar($list['total'], $filter, "updateSearchParamformRunning"));
$n->start = 0;
$n->end = $list['total'];
$n->display();
?>
