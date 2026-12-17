<?php
/*
 * (c) 2004-2007 Linbox / Free&ALter Soft, http://linbox.com
 * (c) 2007-2008 Mandriva, http://www.mandriva.com/
 * (c) 2015-2017 Siveo, http://http://www.siveo.net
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
 *
 * file delete.php
 */

$page = (!empty($_GET['from']) && $_GET['from'] != "") ? htmlentities($_GET['from']) : "index";
// Deletion goes through xmppmaster only: without the module, nothing is deleted.
$hasXmppmaster = in_array("xmppmaster", $_SESSION["supportModList"]);
if ($hasXmppmaster) {
    require_once('modules/xmppmaster/includes/html.inc.php');
}
// The lists pass the name in the URL, some already through htmlentities.
$cn = isset($_GET['cn']) ? trim(html_entity_decode((string) $_GET['cn'], ENT_QUOTES, 'UTF-8')) : '';

if (isset($_POST["bconfirm"])) {
    verifyCSRFToken($_POST);

    // Only the form of an uninventoried machine posts its xmppmaster id.
    $xmppId = isset($_POST["xmppid"]) ? (string) $_POST["xmppid"] : null;

    // An inventoried machine may have images: the box has to be checked.
    if ($xmppId === null && !isset($_POST["imageWarning"])) {
        new NotifyWidgetFailure(_("You have to check the box <b>\"I am aware that all related images (non-master) will be deleted\"</b> if you want to remove this computer."));
        header("Location: " . urlStrRedirect("base/computers/".$page));
        exit;
    } else {
        $uuid = isset($_POST["objectUUID"]) ? (string) $_POST["objectUUID"] : '';

        $selection = null;
        $failure = null;
        if (!$hasXmppmaster) {
            $failure = _("The computer has not been deleted.");
        } elseif ($xmppId !== null) {
            if (!ctype_digit($xmppId)) {
                $failure = _("The computer has not been deleted.");
            } elseif (!hasCorrectAcl("base", "computers", MachinesBulkDeleteBar::ACTIONS['xmpp'])) {
                $failure = htmlspecialchars(MachinesBulkDeleteBar::reportLine(
                    array('hostname' => $cn, 'ref' => $xmppId, 'reason' => 'not_allowed')
                ), ENT_QUOTES, 'UTF-8');
            } else {
                $selection = array('kind' => 'xmpp', 'ref' => $xmppId);
            }
        } elseif ($uuid === '') {
            $failure = _T("This machine is not inventoried: it is deleted from the list of uninventoried machines.", "xmppmaster");
        } elseif (preg_match('/^UUID[0-9]+$/D', $uuid) !== 1) {
            $failure = _("The computer has not been deleted.");
        } else {
            $selection = array('kind' => 'glpi', 'ref' => $uuid);
        }

        if ($failure !== null) {
            new NotifyWidgetFailure($failure);
        } else {
            // One machine: the server does the whole removal, imaging included
            // for an inventoried one.
            $answer = xmlrpc_xmppmaster_delete_machines(array($selection), $selection['kind'] === 'glpi');
            $row = (is_array($answer) && isset($answer['results'][0]) && is_array($answer['results'][0]))
                ? $answer['results'][0] : null;
            $status = ($row !== null) ? (string) ($row['status'] ?? '') : '';
            $reason = ($row !== null) ? (string) ($row['reason'] ?? '') : '';

            if ($row === null) {
                new NotifyWidgetFailure(_T("The deletion request returned no report.", "xmppmaster"));
            } elseif ($status === 'deleted') {
                new NotifyWidgetSuccess(_("The computer has been deleted."));
            } elseif ($status === 'partial' && $reason === 'glpi_readonly') {
                new NotifyWidgetSuccess(_("GLPI base is readonly: The computer has been deleted in xmpp not in GLPI"));
            } else {
                // Hostname and names come from the agent and the server.
                $line = htmlspecialchars(MachinesBulkDeleteBar::reportLine($row), ENT_QUOTES, 'UTF-8');
                if ($status === 'partial') {
                    new NotifyWidgetWarning($line);
                } else {
                    new NotifyWidgetFailure($line);
                }
            }
        }
        header("Location: " . urlStrRedirect("base/computers/".$page));
        exit;
    }
} else {
    $uuid = isset($_GET["objectUUID"]) ? urldecode($_GET["objectUUID"]) : '';
    // The list of uninventoried machines names its rows by their xmppmaster id.
    $xmppId = (!empty($_GET['uninventoried']) && isset($_GET['id']) && ctype_digit((string) $_GET['id']))
        ? (string) $_GET['id'] : null;
    $title = ($cn !== '')
        ? sprintf(_T("Delete %s?", "xmppmaster"), htmlspecialchars($cn, ENT_QUOTES, 'UTF-8'))
        : _("Delete this computer");
    $f = new PopupForm($title);
    $f->setLevel('danger');
    if ($xmppId !== null) {
        // No inventory, hence no imaging: nothing to acknowledge.
        $f->add(new HiddenTpl("xmppid"), array("value" => $xmppId, "hide" => true));
    } else {
        $f->push(new Table());

        // this checkbox has to be checked to delete a computer
        $tr = new TrFormElement(_("I am aware that <b>all related images (non-master)</b> will be <b>DELETED</b>.<br />Check this box if it is what you want."), new CheckBoxTpl("imageWarning"), array("value" => ''));
        $tr->setFirstColWidth('100%');
        $f->add($tr);

        $hidden = new HiddenTpl("objectUUID");
        $f->add($hidden, array("value" => htmlspecialchars($uuid, ENT_QUOTES, 'UTF-8'), "hide" => true));
        $f->pop();
    }
    $f->addDangerButton("bconfirm");
    $f->addCancelButton("bback");
    $f->display();
}
