<?php
/**
 * (c) 2004-2007 Linbox / Free&ALter Soft, http://linbox.com
 * (c) 2007-2008 Mandriva, http://www.mandriva.com
 * (c) 2016 Siveo, http://siveo.net/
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
require_once("modules/msc/includes/commands_xmlrpc.inc.php");

// --- Bulk deletion mode (AJAX POST with gid[] array) ---
if (isset($_POST['gid']) && is_array($_POST['gid'])) {
    header('Content-Type: application/json');

    verifyCSRFToken($_POST);

    $uuids = $_POST['gid'];

    if (empty($uuids)) {
        echo json_encode(['success' => false]);
        exit;
    }

    $successCount = 0;
    $errors = [];

    foreach ($uuids as $uuid) {
        $uuid = trim($uuid);
        if (empty($uuid)) {
            continue;
        }

        $ret = remove_xmpp_package($uuid);

        if ($ret == "1") {
            xmlrpc_pkgs_delete_synchro_package($uuid);
            expire_all_package_commands($uuid);
            $successCount++;

            xmlrpc_setfrompkgslogxmpp(
                _T("The package has been deleted.", "pkgs"),
                "PKG",
                '',
                0,
                'PackageList',
                'Manuel',
                '',
                '',
                '',
                "session user " . $_SESSION["login"],
                'Packaging | Remove | Package | Bulk'
            );
        } else {
            $errors[] = sprintf(
                _T("Failed to delete package %s", "pkgs"),
                htmlspecialchars($uuid, ENT_QUOTES, 'UTF-8')
            );
        }
    }

    if ($successCount > 0) {
        new NotifyWidgetSuccess(sprintf(
            _T("%d package(s) successfully deleted", "pkgs"),
            $successCount
        ));
    }
    foreach ($errors as $err) {
        new NotifyWidgetFailure($err);
    }

    echo json_encode(['success' => empty($errors), 'errors' => $errors]);
    exit;
}

// --- Single deletion mode (popup form) ---
if (isset($_POST["bconfirm"])) {
    verifyCSRFToken($_POST);

    $p_api = $_POST["p_api"];
    $pid = $_POST["pid"];
    $from = $_POST["from"];
    $uuid = isset($_POST["packageUuid"]) ? $_POST["packageUuid"] : base64_decode($pid);
    $ret = remove_xmpp_package($uuid);
    xmlrpc_pkgs_delete_synchro_package($uuid);
    $expire_result = expire_all_package_commands($uuid);
    if ($ret == "1") {
        $str = _T("The package has been deleted.", "pkgs");
        new NotifyWidgetSuccess($str);
        xmlrpc_setfrompkgslogxmpp( $str,
                                    "PKG",
                                    '',
                                    0,
                                    $_POST["from"],
                                    'Manuel',
                                    '',
                                    '',
                                    '',
                                    "session user ".$_SESSION["login"],
                                    'Packaging | Remove | Package | Manual');
    }else{
        new NotifyWidgetFailure(_T("The package failed to delete", "pkgs"));
    }
        $to = "index";
        if ($from) {
            $to = $from;
        }
        header("Location: " . urlStrRedirect("pkgs/pkgs/$to", array('p_api' => $p_api)));
    exit;
} else {
    $p_api = $_GET["p_api"];
    $pid = $_GET["pid"];
    $from = $_GET["from"];
    $uuid =  isset($_GET["packageUuid"]) ? $_GET["packageUuid"] : base64_decode($pid);
    $packageName = isset($_GET["packageName"]) ? htmlspecialchars($_GET["packageName"]) : '';
    $packageVersion = isset($_GET["packageVersion"]) ? htmlspecialchars($_GET["packageVersion"]) : '';
    $packageOs = isset($_GET["packageOs"]) ? OsIcon::render($_GET["packageOs"], 'os-icon-inline') : '';
    $packageSize = isset($_GET["packageSize"]) ? htmlspecialchars(trim(strip_tags($_GET["packageSize"]))) : '';
    $f = new PopupForm(_T("Delete this package", "pkgs"));
    $f->options["action"] = urlStrRedirect("pkgs/pkgs/delete");
    if ($packageName) {
        $details = array_filter([$packageOs, $packageSize], 'strlen');
        $suffix = $packageVersion ? " " . $packageVersion : "";
        if (!empty($details)) {
            $suffix .= " (" . implode(", ", $details) . ")";
        }
        $f->addText(sprintf(_T("Delete the package <b>%s</b>%s?", "pkgs"), $packageName, $suffix));
    }
    if (in_array("dyngroup", $_SESSION["modulesList"])) {
        require_once("modules/dyngroup/includes/dyngroup.php");
        $convergences = xmlrpc_get_active_convergence_commands($uuid);
        if (!empty($convergences)) {
            if (count($convergences) == 1) {
                $f->addText(_T("Its active convergence will also be deleted.", "pkgs"));
            } else {
                $f->addText(sprintf(_T("Its %d active convergences will also be deleted.", "pkgs"), count($convergences)));
            }
        }
    }
    $f->setLevel('danger');
    $hidden = new HiddenTpl("packageUuid");
    $f->add($hidden, array("value" =>$uuid, "hide" => True));
    $hidden = new HiddenTpl("p_api");
    $f->add($hidden, array("value" => $p_api, "hide" => True));
    $hidden = new HiddenTpl("pid");
    $f->add($hidden, array("value" => $pid, "hide" => True));
    $f->add(new HiddenTpl("from"), array("value" => $from, "hide" => True));
    $f->addDangerButton("bconfirm", _T("Delete", "pkgs"));
    $f->addCancelButton("bback");
    $f->display();
}
?>
