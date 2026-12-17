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

require_once("modules/xmppmaster/includes/xmlrpc.php");
require_once("modules/xmppmaster/includes/functions.php");

// Get machine info
if(!isset($_GET['os']) && isset($_GET["objectUUID"])) {
    $machine = xmlrpc_getMachinefromuuid($_GET["objectUUID"]);
    $_GET["os"] = $machine["platform"];
}

$cn = htmlspecialchars($_GET['cn'] ?? '', ENT_QUOTES, 'UTF-8', false);
$os = htmlspecialchars($_GET['os'] ?? '', ENT_QUOTES, 'UTF-8', false);
$entity = htmlspecialchars($_GET['entity'] ?? '', ENT_QUOTES, 'UTF-8', false);
$presencemachinexmpp = $_GET['presencemachinexmpp'] ?? false;
?>

<div class="quick-actions-popup">
    <!-- Header with machine info -->
    <h1><?php echo _T("Quick Actions", "xmppmaster"); ?></h1>

    <div class="machine-info">
        <div class="info-item">
            <span class="info-label"><?php echo _T("Machine", "xmppmaster"); ?></span>
            <span class="info-value"><?php echo $cn; ?></span>
        </div>
        <div class="info-item">
            <span class="info-label"><?php echo _T("OS", "xmppmaster"); ?></span>
            <span class="info-value"><?php echo $os; ?></span>
        </div>
        <div class="info-item">
            <span class="info-label"><?php echo _T("Entity", "xmppmaster"); ?></span>
            <span class="info-value"><?php echo $entity; ?></span>
        </div>
    </div>

    <!-- Main Actions -->
    <div class="actions-section" data-title="<?php echo _T("Actions", "xmppmaster"); ?>">
        <div class="actions-grid">
            <?php if ($presencemachinexmpp): ?>
                <div class="action-item" id="shutdown0" title="<?php echo _T("Click here to shut down the remote machine:", "xmppmaster") . " " . $cn; ?>">
                    <img src="img/actions/power.svg" alt="<?php echo _T("Shutdown", "xmppmaster"); ?>">
                    <span id="shutdown"><?php echo _T("Shutdown", "xmppmaster"); ?></span>
                </div>
                <div class="action-item" id="reboot0" title="<?php echo _T("Click here to reboot the remote machine:", "xmppmaster") . " " . $cn; ?>">
                    <img src="img/actions/restart.svg" alt="<?php echo _T("Reboot", "xmppmaster"); ?>">
                    <span id="reboot"><?php echo _T("Reboot", "xmppmaster"); ?></span>
                </div>
                <div class="action-item" id="inventory0" title="<?php echo _T("Click here to refresh the inventory for the remote machine:", "xmppmaster") . " " . $cn; ?>">
                    <img src="img/actions/inventory.svg" alt="<?php echo _T("Run inventory", "xmppmaster"); ?>">
                    <span id="inventory"><?php echo _T("Run inventory", "xmppmaster"); ?></span>
                </div>
                <div class="action-item" id="vncchangeperms0" title="<?php echo _T("Click here to change the settings for the VNC connection to the remote machine:", "xmppmaster") . " " . $cn; ?>">
                    <img src="img/actions/control.svg" alt="<?php echo _T("Change VNC settings", "xmppmaster"); ?>">
                    <span id="vncchangeperms"><?php echo _T("Change VNC settings", "xmppmaster"); ?></span>
                    <label class="action-option" onclick="event.stopPropagation();">
                        <input type="checkbox" id="checkboxvncchangeperms" checked> <?php echo _T("Ask user approval", "xmppmaster"); ?>
                    </label>
                </div>
                <div class="action-item" id="installkey0" title="<?php echo _T("Click here to install an SSH key on the remote machine:", "xmppmaster") . " " . $cn; ?>">
                    <img src="img/actions/key.svg" alt="<?php echo _T("Install ARS key", "xmppmaster"); ?>">
                    <span id="installkey"><?php echo _T("Install ARS key", "xmppmaster"); ?></span>
                </div>
            <?php else: ?>
                <div class="action-item" id="wol0" title="<?php echo _T("Click here to start the remote machine if it is not already running:", "xmppmaster") . " " . $cn; ?>">
                    <img src="img/actions/power.svg" alt="<?php echo _T("Wake on LAN", "xmppmaster"); ?>">
                    <span id="wol"><?php echo _T("Wake on LAN", "xmppmaster"); ?></span>
                    <label class="action-option" onclick="event.stopPropagation();">
                        <input type="checkbox" id="checkboxwol"> <?php echo _T("Imaging", "xmppmaster"); ?>
                    </label>
                </div>
            <?php endif; ?>
        </div>
    </div>

    <?php if ($presencemachinexmpp): ?>
    <!-- Custom Command Section -->
    <?php
    $qacomand = array();
    $mm = array();
    $os_up_case = strtoupper($os);

    if (strpos($os_up_case, "WINDOW") !== false) {
        $qacomand = xmlrpc_getlistcommandforuserbyos($_SESSION['login'], "windows");
    } elseif (strpos($os_up_case, "LINUX") !== false || strpos($os_up_case, "UBUNTU") !== false || strpos($os_up_case, "ZORIN") !== false) {
        $qacomand = xmlrpc_getlistcommandforuserbyos($_SESSION['login'], "linux");
    } elseif (strpos($os_up_case, "MACOS") !== false) {
        $qacomand = xmlrpc_getlistcommandforuserbyos($_SESSION['login'], "macos");
    }
    ?>

    <div class="custom-command-section">
        <h3><?php echo _T("Custom command", "xmppmaster"); ?></h3>
        <div class="command-row">
            <select id="select">
                <option value="" data-placeholder="1" selected><?php echo htmlspecialchars(_T("Choose a command", "xmppmaster")); ?></option>
                <?php
                foreach($qacomand['command'] as $tabblecommand) {
                    if($tabblecommand['namecmd'] != "Restart machine agent") {
                        $tabblecommand['customcmd'] = preg_replace('/\r?\n|\r/',' ', $tabblecommand['customcmd']);
                        $tabblecommand['customcmd'] = trim($tabblecommand['customcmd'], " \t\n\r");
                        echo '<option value="'.htmlspecialchars($tabblecommand['customcmd']).'" data-namecmd="'.htmlspecialchars($tabblecommand['namecmd']).'">'.htmlspecialchars(xmppmaster_qa_label($tabblecommand['namecmd'])).'</option>';
                        $mm[] = "'".addslashes($tabblecommand['namecmd'])."': {
                            'description' : '".addslashes($tabblecommand['description'])."',
                            'customcmd' : '".addslashes($tabblecommand['customcmd'])."',
                            'os' : '".addslashes($tabblecommand['os'])."',
                            'user' : '".addslashes($tabblecommand['user'])."'}";
                    }
                }
                ?>
            </select>
            <button id="buttoncmd" class="btn btn-primary" disabled><?php echo _T("Send custom command", "xmppmaster"); ?></button>
        </div>
    </div>
    <?php endif; ?>
</div>

<!-- Hidden forms -->
<form name="formcmdcustom" id="formcmdcustom" action="main.php?module=xmppmaster&amp;submod=xmppmaster&amp;action=ActionQuickconsole" method="POST" style="display:none;">
    <?php foreach ($_GET as $key => $valu): ?>
        <?php if (!in_array($key, ['module', 'submod', 'displayName', 'owner_realname', 'owner_firstname', 'mod', 'action'])): ?>
            <input type="hidden" name="<?php echo htmlspecialchars($key); ?>" value="<?php echo htmlspecialchars($valu); ?>">
        <?php endif; ?>
    <?php endforeach; ?>
    <input type="hidden" name="auth_token" value="<?php echo htmlspecialchars($_SESSION['auth_token'] ?? '', ENT_QUOTES, 'UTF-8'); ?>">
    <input id="namecmd" type="hidden" name="namecmd" value="">
    <input id="customcmd" type="hidden" name="customcmd" value="">
    <input id="description" type="hidden" name="description" value="">
    <input id="os" type="hidden" name="os" value="">
    <input id="user" type="hidden" name="user" value="">
</form>

<script type="text/javascript">
<?php if ($presencemachinexmpp): ?>
var myObject = {<?php echo implode(",", $mm); ?>};

function qaSelectedCommand() {
    var opt = jQuery('#select option:selected');
    if (!opt.length || opt.is('[data-placeholder]')) {
        return null;
    }
    var t = opt.attr('data-namecmd');
    if (typeof t === 'undefined' || !Object.prototype.hasOwnProperty.call(myObject, t)) {
        return null;
    }
    return {name: t, data: myObject[t]};
}

function qaSyncCommand() {
    var c = qaSelectedCommand();
    jQuery('#namecmd').val(c ? c.name : '');
    jQuery('#customcmd').val(c ? c.data.customcmd : '');
    jQuery('#description').val(c ? c.data.description : '');
    jQuery('#os').val(c ? c.data.os : '');
    jQuery('#user').val(c ? c.data.user : '');
    jQuery('#buttoncmd').prop('disabled', !c);
    return c;
}

jQuery(qaSyncCommand);

jQuery('#select').on('change', qaSyncCommand);

jQuery('#formcmdcustom').on('submit', function() {
    return qaSelectedCommand() !== null;
});

jQuery('#buttoncmd').click(function() {
    if (!qaSyncCommand()) {
        return;
    }
    jQuery('#formcmdcustom').submit();
});
<?php endif; ?>

var uuid = <?php echo json_encode($_GET, JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT); ?>;
uuid.auth_token = <?php echo json_encode($_SESSION['auth_token'] ?? ''); ?>;

jQuery('#checkboxshutdown').click(function() {
    jQuery('#shutdowninfo').toggle();
});

jQuery('#wol, #wol0').on('click', function() {
    uuid['wol'] = jQuery('#checkboxwol').is(':checked');
    jQuery.post("modules/xmppmaster/xmppmaster/actionwakeonlan.php", uuid)
        .done(function(data) {
            alert(<?php echo json_encode(_T("Wake on LAN sent to:", "xmppmaster")); ?> + " " + uuid['cn'], "", "alert-info");
        });
});

jQuery('#inventory, #inventory0').on('click', function() {
    jQuery.post("modules/xmppmaster/xmppmaster/actioninventory.php", uuid)
        .done(function(data) {
            window.location.href = window.location.href;
        });
});

jQuery('#reboot, #reboot0').on('click', function() {
    jQuery.post("modules/xmppmaster/xmppmaster/actionrestart.php", uuid)
        .done(function(data) {
            alert(<?php echo json_encode(_T("Reboot sent to:", "xmppmaster")); ?> + " " + uuid['cn'], "", "alert-info");
        });
});

jQuery('#shutdown, #shutdown0').on('click', function() {
    uuid['time'] = jQuery('#mytimeshutdown').val();
    uuid['msg'] = jQuery('#msgshutdown').val();
    jQuery.post("modules/xmppmaster/xmppmaster/actionshutdown.php", uuid)
        .done(function(data) {
            alert(<?php echo json_encode(_T("Shutdown sent to:", "xmppmaster")); ?> + " " + uuid['cn'], "", "alert-info");
        });
});

jQuery('#vncchangeperms, #vncchangeperms0').on('click', function() {
    uuid['askpermission'] = jQuery('#checkboxvncchangeperms').is(":checked") ? 1 : 0;
    jQuery.post("modules/xmppmaster/xmppmaster/actionvncchangeperms.php", uuid)
        .done(function(data) {
            alert(<?php echo json_encode(_T("VNC settings changed for:", "xmppmaster")); ?> + " " + uuid['cn'], "", "alert-info");
        });
});

jQuery('#installkey, #installkey0').on('click', function() {
    jQuery.post("modules/xmppmaster/xmppmaster/actionkeyinstall.php", uuid)
        .done(function(data) {
            var obj = jQuery.parseJSON(data);
            alert(<?php echo json_encode(_T("SSH key installed on:", "xmppmaster")); ?> + " " + obj.hostname, "", "alert-info");
        });
});
</script>
