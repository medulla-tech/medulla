<?php
/*
 * (c) 2015 siveo, http://www.siveo.net/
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
 * Remote control of a computer, on guacamole-common-js. Included by vnc_client.php, one mode per request:
 *   vnctype=guacamole          protocol choice, content of the popup of the console
 *   vnctype=remote&screens=1   screen layout of the computer, as JSON
 *   vnctype=remote&mode=1      POST: observation, control or end of a VNC session, as JSON
 *   vnctype=remote&pending=1   window, waiting page shown while the relay prepares the computer
 *   vnctype=remote             window, with the session
 * Behaviour in graph/js/remote_control.js, style in graph/css/remote_control.css.
 */

if (isset($_GET['vnctype']) && $_GET['vnctype'] == "guacamole") {
    remote_control_choice();
    return;
}
if (!empty($_GET['mode'])) {
    remote_control_mode();
}
if (!empty($_GET['screens'])) {
    remote_control_screens();
}
remote_control_window();

function remote_control_json($value)
{
    return json_encode($value, JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT);
}

// Answer to a request of the window: nothing but the JSON
function remote_control_answer($value)
{
    while (ob_get_level() > 0) {
        ob_end_clean();
    }
    header('Content-Type: application/json');
    header('Cache-Control: no-store');
    echo remote_control_json($value);
    exit;
}

// Computer and protocol asked by the window: uuid, cn, cux type, allowed
function remote_control_request()
{
    $cuxType = isset($_GET['cux_type']) ? strtoupper((string) $_GET['cux_type']) : '';
    return array(
        isset($_GET['objectUUID']) ? (string) $_GET['objectUUID'] : '',
        isset($_GET['cn']) ? (string) $_GET['cn'] : '',
        $cuxType,
        in_array($cuxType, array('SSH', 'RDP', 'VNC'), true)
            && in_array('xmppmaster', $_SESSION['supportModList']),
    );
}

/*
 * Protocol choice: content of the popup
 */
function remote_control_choice()
{
    $cux = array();
    if(isset($_GET['agenttype']) && $_GET['agenttype'] == 'relayserver' or isset($_GET['uninventoried'])) {
        $_GET['cn'] = $_GET['hostname'];
    }

    // Raw name for the script, which encodes it itself
    $cnRaw = !empty($_GET['cn']) ? (string) $_GET['cn'] : (string) ($_GET['hostname'] ?? '');

    $hostname = !empty($_GET['hostname']) ? htmlentities($_GET['hostname']) : "";
    $_GET['cn'] = !empty($_GET['cn']) ? htmlentities($_GET['cn']) : $hostname;

    $zz = xmlrpc_getGuacamoleRelayServerMachineHostnameProto($_GET['cn']);
    // Not an array: the user has no access to this computer, nothing of it is shown
    if (!is_array($zz) || !isset($zz['machine'], $zz['proto']) || !is_array($zz['machine']) || !is_array($zz['proto'])) {
?>
<link rel="stylesheet" href="modules/msc/graph/css/remote_control.css?v=<?php echo filemtime(__DIR__ . "/../graph/css/remote_control.css"); ?>" type="text/css" />
<div class="remote-popup">
    <h1><?php echo _T("Remote", "msc"); ?></h1>
    <p><?php echo htmlspecialchars(_T("Remote control of this computer is not allowed.", "msc"), ENT_QUOTES, 'UTF-8'); ?></p>
</div>
<?php
        return;
    }
    $dd = $zz['machine'];
    foreach ($zz['proto'] as $k) {
        if (is_array($k) && isset($k[0], $k[1])) {
            $cux[$k[0]] = $k[1];
        }
    }

    $isServer = ($dd['agenttype'] == "relayserver");
    $os_up_case = strtoupper($dd["platform"]);
    $isWindows = (strpos($os_up_case, "WINDOW") !== false);
    // Tiles in the alphabetical order of their labels (SSH reads CMD on Windows)
    uksort($cux, function ($a, $b) use ($isWindows) {
        $label = function ($key) use ($isWindows) {
            return ($key == "SSH" && $isWindows) ? "CMD" : $key;
        };
        return strcmp($label($a), $label($b));
    });

    // Read by remote_control.js
    $config = array(
        "uuid" => (string) ($_GET['objectUUID'] ?? ''),
        "cn" => $cnRaw,
        "authToken" => $_SESSION['auth_token'] ?? '',
        "connections" => array_intersect_key($cux, array_flip(array('SSH', 'RDP', 'VNC'))),
        // null: system unknown
        "windows" => trim($os_up_case) === '' ? null : $isWindows,
        "failed" => _T("Connection failed", "msc"),
        "blocked" => _T("The browser blocked the window.", "msc"),
    );
?>
<link rel="stylesheet" href="modules/msc/graph/css/remote_control.css?v=<?php echo filemtime(__DIR__ . "/../graph/css/remote_control.css"); ?>" type="text/css" />
<div class="remote-popup" data-remote-control="<?php echo htmlspecialchars(remote_control_json($config), ENT_QUOTES, 'UTF-8'); ?>">
    <h1><?php echo _T("Remote", "msc"); ?></h1>

    <!-- Connection methods -->
    <div class="remote-actions">
        <div class="remote-items">
            <?php foreach ($cux as $clef => $val): ?>
                <?php if ($clef == "VNC"): ?>
                    <div class="remote-item" id="vnc">
                        <img src="img/actions/vnc.svg" alt="VNC">
                        <span>VNC</span>
                    </div>
                <?php endif; ?>
                <?php if ($clef == "SSH"): ?>
                    <div class="remote-item" id="ssh">
                        <img src="<?php echo $isWindows ? 'img/actions/cmd.svg' : 'img/actions/ssh.svg'; ?>" alt="<?php echo $isWindows ? 'CMD' : 'SSH'; ?>">
                        <span><?php echo $isWindows ? 'CMD' : 'SSH'; ?></span>
                    </div>
                <?php endif; ?>
                <?php if ($clef == "RDP"): ?>
                    <div class="remote-item" id="rdp">
                        <img src="img/actions/rdp.svg" alt="RDP">
                        <span>RDP</span>
                    </div>
                <?php endif; ?>
            <?php endforeach; ?>
        </div>
        <?php if ($isWindows && isset($cux['VNC'])): ?>
            <div class="remote-ask">
                <span class="remote-ask-label"><?php echo htmlspecialchars(_T("VNC: user approval", "msc")); ?></span>
                <div class="remote-ask-buttons">
                    <button type="button" class="btn btnPrimary" data-askpermission="1"><?php echo htmlspecialchars(_T("With approval", "msc")); ?></button>
                    <button type="button" class="btn btnSecondary" data-askpermission="0"><?php echo htmlspecialchars(_T("Without approval", "msc")); ?></button>
                </div>
                <button type="button" class="btn btn-link remote-ask-back"><?php echo htmlspecialchars(_T("Back", "msc")); ?></button>
            </div>
        <?php endif; ?>
    </div>

    <div class="remote-pending" hidden>
        <span class="spinner spinner-sm" aria-hidden="true"></span>
        <span><?php echo _T("Opening the session…", "msc"); ?></span>
    </div>

    <!-- Machine info -->
    <div class="remote-machine-info">
        <div class="info-header">
            <?php echo $isServer ? _T("Server", "msc") : _T("Computer", "msc"); ?>
        </div>
        <div class="info-grid">
            <div class="info-row">
                <span class="info-label"><?php echo _T("Hostname", "msc"); ?></span>
                <span class="info-value"><?php echo htmlspecialchars($dd['hostname']); ?></span>
            </div>
            <div class="info-row">
                <span class="info-label"><?php echo _T("Platform", "msc"); ?></span>
                <span class="info-value"><?php echo htmlspecialchars($dd['platform']); ?></span>
            </div>
            <div class="info-row">
                <span class="info-label"><?php echo _T("Architecture", "msc"); ?></span>
                <span class="info-value"><?php echo htmlspecialchars($dd['archi']); ?></span>
            </div>
            <div class="info-row">
                <span class="info-label"><?php echo _T("IP", "msc"); ?></span>
                <span class="info-value"><?php echo htmlspecialchars($dd['ip_xmpp'] . '/' . $dd['subnetxmpp']); ?></span>
            </div>
            <div class="info-row">
                <span class="info-label"><?php echo _T("MAC Address", "msc"); ?></span>
                <span class="info-value"><?php echo htmlspecialchars($dd['macaddress']); ?></span>
            </div>
        </div>
    </div>
</div>
<script type="text/javascript" src="modules/msc/graph/js/remote_control.js?v=<?php echo filemtime(__DIR__ . "/../graph/js/remote_control.js"); ?>"></script>
<?php
}

/*
 * Screen layout of the computer, asked by the window: no token issued, no document
 */
function remote_control_screens()
{
    list($uuid, , $cuxType, $allowed) = remote_control_request();

    $layout = array();
    if ($allowed && $cuxType == 'VNC') {
        require_once('modules/xmppmaster/includes/xmlrpc.php');
        // The call may last: the PHP session is released so the other pages of the user are not held
        session_write_close();
        $found = xmlrpc_getRemoteScreenLayout($uuid);
        foreach (is_array($found) ? $found : array() as $screen) {
            if (is_array($screen) && isset($screen['x'], $screen['y'], $screen['width'], $screen['height'])
                && is_numeric($screen['x']) && is_numeric($screen['y'])
                && is_numeric($screen['width']) && is_numeric($screen['height'])) {
                $layout[] = array(
                    "x" => (int) $screen['x'],
                    "y" => (int) $screen['y'],
                    "width" => (int) $screen['width'],
                    "height" => (int) $screen['height'],
                );
            }
        }
    }
    remote_control_answer(array("screens" => $layout));
}

/*
 * Observation, control or end of a VNC session, asked by the window: the token goes to the session through its tunnel
 */
function remote_control_mode()
{
    list($uuid, , $cuxType, $allowed) = remote_control_request();

    $answer = array("granted" => false, "token" => "");
    // Compared here and not by verifyCSRFToken(), which ends the session of the user on a stale token
    $expected = isset($_SESSION['auth_token']) ? (string) $_SESSION['auth_token'] : '';
    $posted = isset($_POST['auth_token']) && is_string($_POST['auth_token']) ? $_POST['auth_token'] : '';
    $mode = isset($_POST['mode']) && is_string($_POST['mode']) ? $_POST['mode'] : '';
    if ($_SERVER['REQUEST_METHOD'] === 'POST' && $expected !== '' && hash_equals($expected, $posted)
        && $allowed && $cuxType == 'VNC' && in_array($mode, array('observe', 'control', 'end'), true)) {
        require_once('modules/xmppmaster/includes/xmlrpc.php');
        session_write_close();
        $found = xmlrpc_setRemoteControlMode($uuid, $mode);
        // No token for a mode: the session stays in observation, so it is a refusal
        if (is_array($found) && isset($found['token']) && is_string($found['token'])
            && ($mode === 'end' || $found['token'] !== '')) {
            $answer = array("granted" => true, "token" => $found['token']);
        }
    }
    remote_control_answer($answer);
}

/*
 * Window: a whole document, which ends the request itself
 */
function remote_control_window()
{
    list($uuid, $cn, $cuxType, $allowed) = remote_control_request();

    $access = false;
    $notice = '';

    // Waiting page, shown while the relay prepares the computer: no token issued
    $pending = $allowed && !empty($_GET['pending']);
    // VNC opened with the approval of the user of the computer
    $approval = $cuxType === 'VNC' && isset($_GET['approval']) && $_GET['approval'] === '1';

    if ($allowed && !$pending) {
        require_once('modules/xmppmaster/includes/xmlrpc.php');
        $access = xmlrpc_getRemoteControlToken($uuid, $cuxType);
    }

    if ($pending) {
        $access = false;
    } elseif (!is_array($access) || !isset($access['token'], $access['tunnel'])) {
        $access = false;
        $notice = _T("Remote control of this computer is not allowed.", "msc");
    } elseif ($access['token'] === '' || $access['tunnel'] === '') {
        // Not configured on this server: the Guacamole application, as before
        $access = false;
        $notice = _T("Remote control is not available for this computer.", "msc");
        $legacy = xmlrpc_getGuacamoleRelayServerMachineHostnameProto($cn);
        if (!is_array($legacy)) {
            // No access to this computer
            $notice = _T("Remote control of this computer is not allowed.", "msc");
        } elseif (isset($legacy['machine'], $legacy['proto']) && is_array($legacy['machine']) && is_array($legacy['proto'])
            && !empty($legacy['machine']['urlguacamole'])) {
            // Current connection of the protocol; the last one listed, as in the popup
            $legacyCux = null;
            foreach ($legacy['proto'] as $proto) {
                if (is_array($proto) && isset($proto[0], $proto[1]) && $proto[0] == $cuxType) {
                    $legacyCux = $proto[1];
                }
            }
            if ($legacyCux !== null) {
                $legacyId = base64_encode($legacyCux . "\0c\0mysql");
                header('Location: ' . str_replace('@@CUX_ID@@', $legacyId, $legacy['machine']['urlguacamole']));
                exit;
            }
        }
    }

    header('Cache-Control: no-store');

    $safe = function ($value) {
        return htmlspecialchars((string) $value, ENT_QUOTES, 'UTF-8');
    };
?>
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8" />
    <title><?php echo $safe($cn); ?> - <?php echo _T("Remote control", "msc"); ?></title>
    <link rel="icon" href="img/common/favicon.ico" />
    <link rel="stylesheet" href="graph/master.css" type="text/css" />
    <link rel="stylesheet" href="modules/msc/graph/css/remote_control.css?v=<?php echo filemtime(__DIR__ . "/../graph/css/remote_control.css"); ?>" type="text/css" />
</head>
<body class="remote-control">
    <div class="remote-control-toolbar">
        <div class="remote-control-identity">
            <span class="remote-control-machine"><?php echo $safe($cn); ?></span>
<?php if ($access !== false || $pending): ?>
            <span class="remote-control-protocol"><?php echo $safe($cuxType); ?></span>
            <span class="remote-control-state" id="remote-control-state" data-state="connecting">
                <span class="remote-control-state-dot" aria-hidden="true"></span>
                <span class="remote-control-state-text" id="remote-control-state-text"><?php echo $safe(_T("Connecting…", "msc")); ?></span>
            </span>
            <span class="remote-control-clipboard" id="remote-control-clipboard" hidden></span>
<?php endif; ?>
        </div>
<?php if ($access !== false): ?>
        <div class="remote-control-actions" id="remote-control-actions" hidden>
<?php if ($cuxType == 'VNC'): ?>
            <button type="button" class="remote-control-action remote-control-action-mode" id="remote-control-mode" data-action="mode">
                <svg class="remote-control-icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 2.5l9 4.5-3.8 1.4L7.3 12.5z" /></svg>
                <span id="remote-control-mode-label"><?php echo $safe(_T("Take control", "msc")); ?></span>
            </button>
<?php endif; ?>
            <button type="button" class="remote-control-action" data-action="fullscreen">
                <svg class="remote-control-icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M2 6V2h4M10 2h4v4M14 10v4h-4M6 14H2v-4" /></svg>
                <span id="remote-control-fullscreen-label"><?php echo $safe(_T("Full screen", "msc")); ?></span>
            </button>
<?php if ($cuxType != 'SSH'): ?>
            <button type="button" class="remote-control-action" data-action="ctrlaltdel"<?php echo $cuxType == 'VNC' ? ' hidden' : ''; ?>>
                <svg class="remote-control-icon" viewBox="0 0 16 16" aria-hidden="true"><rect x="1.5" y="4" width="13" height="8" rx="1.5" /><path d="M4.5 7h.01M8 7h.01M11.5 7h.01M5 9.5h6" /></svg>
                <span><?php echo $safe(_T("Ctrl+Alt+Del", "msc")); ?></span>
            </button>
<?php endif; ?>
            <button type="button" class="remote-control-action remote-control-action-leave" data-action="disconnect">
                <svg class="remote-control-icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1.5v6M4.6 3.8a5.5 5.5 0 1 0 6.8 0" /></svg>
                <span><?php echo $safe(_T("Disconnect", "msc")); ?></span>
            </button>
        </div>
<?php endif; ?>
    </div>
<?php if ($access === false && !$pending): ?>
    <div class="remote-control-stage">
        <div class="remote-control-status" role="status">
            <svg class="remote-control-icon remote-control-info" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.5" /><path d="M8 7.2v4M8 4.8h.01" /></svg>
            <span class="remote-control-message"><?php echo $safe($notice); ?></span>
        </div>
    </div>
<?php else: ?>
    <div class="remote-control-stage" id="remote-control-stage">
        <div class="remote-control-status" id="remote-control-status" role="status">
            <span class="remote-control-spinner" id="remote-control-spinner" aria-hidden="true"></span>
            <span class="remote-control-message" id="remote-control-message"><?php echo $safe(_T("Preparing the connection…", "msc")); ?></span>
<?php if (!$pending): ?>
            <button type="button" class="remote-control-action remote-control-action-retry" id="remote-control-retry" hidden><?php echo $safe(_T("Reconnect", "msc")); ?></button>
<?php endif; ?>
        </div>
<?php if (!$pending): ?>
        <form class="remote-control-credentials" id="remote-control-credentials" autocomplete="off" hidden>
            <span class="remote-control-message"><?php echo $safe(_T("Identification required", "msc")); ?></span>
            <div class="remote-control-fields" id="remote-control-fields"></div>
            <button type="submit" class="remote-control-action remote-control-action-submit"><?php echo $safe(_T("Log in", "msc")); ?></button>
        </form>
<?php endif; ?>
    </div>
<?php if (!$pending): ?>
    <script type="text/javascript">
    var remoteControlConfig = <?php echo remote_control_json(array(
        "token" => (string) $access['token'],
        "tunnel" => (string) $access['tunnel'],
        "protocol" => $cuxType,
        "approval" => $approval,
        // False on a computer known not to run Windows: no domain asked
        "windows" => !isset($_GET['windows']) || $_GET['windows'] !== '0',
        // VNC opens in observation; the window asks for the control with this token
        "authToken" => $cuxType == 'VNC' ? (string) ($_SESSION['auth_token'] ?? '') : '',
        "messages" => array(
            "preparing" => _T("Preparing the connection…", "msc"),
            "connected" => _T("Connected", "msc"),
            "waiting" => _T("Waiting for the computer…", "msc"),
            "disconnected" => _T("Disconnected", "msc"),
            "failed" => _T("Connection failed", "msc"),
            "unreachable" => _T("The computer does not answer.", "msc"),
            "approval" => _T("The user did not approve the remote control.", "msc"),
            "closed" => _T("The computer closed the connection.", "msc"),
            "refused" => _T("The connection was refused.", "msc"),
            "busy" => _T("The relay server is busy.", "msc"),
            "conflict" => _T("The session was taken over by another connection.", "msc"),
            "inactive" => _T("The session ended after a period of inactivity.", "msc"),
            "required" => _T("Identification required", "msc"),
            "fullscreen" => _T("Full screen", "msc"),
            "exitFullscreen" => _T("Exit full screen", "msc"),
            "clipboard" => _T("Clipboard: paste with %s", "msc"),
            "screen" => _T("Screen %s", "msc"),
            "observation" => _T("Observation", "msc"),
            "control" => _T("Control", "msc"),
            "takeControl" => _T("Take control", "msc"),
            "releaseControl" => _T("Release control", "msc"),
            "modeRefused" => _T("The mode change was refused.", "msc"),
        ),
        "fields" => array(
            "username" => _T("Username", "msc"),
            "password" => _T("Password", "msc"),
            "domain" => _T("Domain (optional)", "msc"),
        ),
    )); ?>;
    </script>
    <script type="text/javascript" src="modules/msc/graph/js/guacamole-common.min.js"></script>
    <script type="text/javascript" src="modules/msc/graph/js/remote_control.js?v=<?php echo filemtime(__DIR__ . "/../graph/js/remote_control.js"); ?>"></script>
<?php endif; ?>
<?php endif; ?>
</body>
</html>
<?php
    // Nothing of the framework after the document
    exit;
}
