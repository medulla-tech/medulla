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
 *
 */

require_once("modules/medulla_server/includes/xmlrpc.inc.php");

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') {
    http_response_code(405);
    exit;
}

verifyCSRFToken($_POST);

if (!isRootEntityUser()) {
    http_response_code(403);
    exit;
}

// AJAX mode: return JSON response
if (isset($_POST['ajax']) && $_POST['ajax'] == '1') {
    header('Content-Type: application/json');
    $return = installProductUpdates();
    $success = is_array($return) && isset($return['success']) && $return['success'] === true;
    if ($success) {
        session_destroy();
    }
    echo json_encode(['success' => $success]);
    exit;
}

// Standard mode: redirect
$return = installProductUpdates();

if (is_array($return) && isset($return['success']) && $return['success'] === true) {
    session_destroy();
    header("Location: /mmc/index.php?update=success");
    exit;
} else {
    session_destroy();
    header("Location: /mmc/index.php?update=fail");
    exit;
}
