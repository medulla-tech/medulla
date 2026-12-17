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
 * along with MMC; If not, see <http://www.gnu.org/licenses/>.
 *
 * Bulk machine deletion endpoint, called by the selection bar of the
 * machines lists. An empty errors array makes the bar reload the page, a
 * filled one makes it show the report.
 */

require_once("modules/xmppmaster/includes/html.inc.php");

verifyCSRFToken($_POST);

header('Content-Type: application/json');

// Answer the bar and stop before main.php appends anything to the body.
function machines_bulk_delete_reply($errors, $done = 0)
{
    echo json_encode(array('success' => empty($errors), 'errors' => $errors, 'done' => $done));
    exit;
}

// The bar posts its selection under a fixed 'gid[]' name, whatever the module.
$posted = (isset($_POST['gid']) && is_array($_POST['gid'])) ? $_POST['gid'] : array();

// Each page carries its own ACL and accepts only its own kind of value.
$acceptedKind = array_search($_GET['action'] ?? '', MachinesBulkDeleteBar::ACTIONS, true);

$selection = array();
foreach (array_unique(array_filter($posted, 'is_string')) as $value) {
    if (!MachinesBulkDeleteBar::isValidValue($value)) {
        continue;
    }
    list($kind, $ref) = explode(':', $value, 2);
    if ($kind !== $acceptedKind) {
        continue;
    }
    $selection[] = array('kind' => $kind, 'ref' => $ref);
}

if (empty($selection)) {
    machines_bulk_delete_reply(array(_T("No machine was selected.", "xmppmaster")));
}

$answer = xmlrpc_xmppmaster_delete_machines($selection);
$results = (is_array($answer) && isset($answer['results']) && is_array($answer['results']))
    ? $answer['results'] : null;

if ($results === null) {
    // Not a 200: the bar names the machines of the request in its own line.
    http_response_code(500);
    machines_bulk_delete_reply(array(_T("The deletion request returned no report.", "xmppmaster")));
}

// The bar escapes every line itself: escaping here would show entities.
$asked = count($selection);
$deleted = 0;
$lines = array();
foreach ($results as $row) {
    if (!is_array($row)) {
        continue;
    }
    if (($row['status'] ?? '') === 'deleted') {
        $deleted++;
        continue;
    }
    $lines[] = MachinesBulkDeleteBar::reportLine($row);
}

// The bar sends the selection in successive requests: it adds up "done" and
// writes the summary itself, the last request alone announces the success.
if (isset($_POST['batch_total'])) {
    $total = intval($_POST['batch_total']);
    $isLast = intval($_POST['batch_sent'] ?? 0) + count($posted) >= $total;
    $allDone = intval($_POST['batch_done'] ?? 0) + $deleted;
    if ($isLast && empty($lines) && $total > 0 && $allDone === $total) {
        new NotifyWidgetSuccess(sprintf(_T("%d machine(s) deleted", "xmppmaster"), $total));
    }
    machines_bulk_delete_reply($lines, $deleted);
}

if ($deleted === $asked && empty($lines)) {
    new NotifyWidgetSuccess(sprintf(_T("%d machine(s) deleted", "xmppmaster"), $deleted));
    machines_bulk_delete_reply(array(), $deleted);
}

array_unshift($lines, sprintf(
    _T("%d machine(s) fully deleted out of %d.", "xmppmaster"),
    $deleted,
    $asked
));
machines_bulk_delete_reply($lines, $deleted);
